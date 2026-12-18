// 오프라인 대기열 (IndexedDB). 고른 사진 파일 자체와 메타데이터를 넣고, 신호가 있을 때 보냅니다.
// 순서: 메타데이터(동의 기록) → 사진. 실패하면 5초, 15초, 1분, 5분, 30분 간격으로 다시 시도.
// 페이지와 서비스 워커(안드로이드 Background Sync)가 같이 씁니다.
import { openDB, type DBSchema, type IDBPDatabase } from "idb";
import type { PhotoMeta } from "../shared/protocol.ts";

export type ItemState = "queued" | "uploading" | "done" | "failed";
export type ItemStage = "meta" | "photo" | "done";

export interface QueueItem {
  id: string;            // sha256
  blob: Blob;
  name: string;
  meta: PhotoMeta;
  state: ItemState;
  stage: ItemStage;
  attempts: number;
  next_at: number;       // 다음 시도 가능 시각 (epoch ms)
  retryable: boolean;    // false면 사용자가 "다시 시도"를 눌러야 함
  last_error: string | null;
  done_at: number | null;
  progress: number;      // 0~1
  added_at: number;
}

interface Schema extends DBSchema {
  queue: { key: string; value: QueueItem };
  settings: { key: string; value: { k: string; v: string } };
}

export const DB_NAME = "sgr-collect";
export type QueueDB = IDBPDatabase<Schema>;

export function openQueue(name = DB_NAME): Promise<QueueDB> {
  return openDB<Schema>(name, 1, {
    upgrade(db) {
      db.createObjectStore("queue", { keyPath: "id" });
      db.createObjectStore("settings", { keyPath: "k" });
    },
  });
}

export async function setSetting(db: QueueDB, k: string, v: string): Promise<void> {
  await db.put("settings", { k, v });
}
export async function getSetting(db: QueueDB, k: string): Promise<string | null> {
  return (await db.get("settings", k))?.v ?? null;
}
export async function deleteSetting(db: QueueDB, k: string): Promise<void> {
  await db.delete("settings", k);
}

/** 대기열에 넣음. 같은 사진(같은 sha256)이 이미 있으면 넣지 않고 "dup" */
export async function enqueue(db: QueueDB, blob: Blob, name: string, meta: PhotoMeta, now: number): Promise<"added" | "dup"> {
  const tx = db.transaction("queue", "readwrite");
  const existing = await tx.store.get(meta.photo_id);
  if (existing) {
    await tx.done;
    return "dup";
  }
  await tx.store.put({
    id: meta.photo_id, blob, name, meta, state: "queued", stage: "meta", attempts: 0, next_at: now,
    retryable: true, last_error: null, done_at: null, progress: 0, added_at: now,
  });
  await tx.done;
  return "added";
}

export async function listItems(db: QueueDB): Promise<QueueItem[]> {
  const all = await db.getAll("queue");
  return all.sort((a, b) => a.added_at - b.added_at);
}

export async function patch(db: QueueDB, id: string, p: Partial<QueueItem>): Promise<QueueItem | null> {
  const tx = db.transaction("queue", "readwrite");
  const it = await tx.store.get(id);
  if (!it) {
    await tx.done;
    return null;
  }
  const next = { ...it, ...p };
  await tx.store.put(next);
  await tx.done;
  return next;
}

/** 사용자가 "다시 시도"를 누름 */
export async function retryNow(db: QueueDB, id: string, now: number): Promise<void> {
  await patch(db, id, { state: "queued", retryable: true, next_at: now, attempts: 0, last_error: null });
}

export async function removeItem(db: QueueDB, id: string): Promise<void> {
  await db.delete("queue", id);
}

export const BACKOFF_MS = [5_000, 15_000, 60_000, 300_000, 1_800_000];
export function backoffDelay(attempts: number): number {
  return BACKOFF_MS[Math.min(Math.max(attempts, 1), BACKOFF_MS.length) - 1]!;
}

export interface TResult { status: number; body: any }
export class NetworkError extends Error {}

export interface Transport {
  postMeta(id: string, meta: PhotoMeta): Promise<TResult>;
  putPhoto(id: string, blob: Blob, onProgress?: (f: number) => void): Promise<TResult>;
  checkPhoto(id: string): Promise<TResult>;
}

export interface RunSummary { done: number; failed: number; waiting: number; badKey: boolean; offline: boolean }

/** 사진 1장 시도. 결과에 따라 상태를 바꿈 */
async function attempt(db: QueueDB, it: QueueItem, t: Transport, now: () => number,
  onChange?: (it: QueueItem) => void): Promise<"done" | "retry" | "failed" | "bad_key" | "offline"> {
  let cur = (await patch(db, it.id, { state: "uploading", progress: 0 }))!;
  onChange?.(cur);
  const fail = async (err: string, retryable: boolean) => {
    const attempts = cur.attempts + 1;
    cur = (await patch(db, it.id, {
      state: retryable ? "queued" : "failed", retryable, attempts, last_error: err,
      next_at: now() + (retryable ? backoffDelay(attempts) : 0), progress: 0,
    }))!;
    onChange?.(cur);
  };
  try {
    if (cur.stage === "meta") {
      const r = await t.postMeta(it.id, it.meta);
      if (r.status === 401) { await fail("bad_key", true); return "bad_key"; }
      if (r.status === 400 || r.status === 413) { await fail(`meta_rejected:${(r.body?.fields ?? []).join(",")}`, false); return "failed"; }
      if (r.status !== 200) { await fail(`server_${r.status}`, true); return "retry"; }
      cur = (await patch(db, it.id, { stage: "photo" }))!;
    }
    const r = await t.putPhoto(it.id, it.blob, (f) => {
      cur.progress = f;
      onChange?.(cur);
    });
    if (r.status === 200) {
      cur = (await patch(db, it.id, { state: "done", stage: "done", progress: 1, done_at: now(), last_error: null }))!;
      onChange?.(cur);
      return "done";
    }
    if (r.status === 401) { await fail("bad_key", true); return "bad_key"; }
    if (r.status === 409) { await patch(db, it.id, { stage: "meta" }); await fail("meta_missing", true); return "retry"; }
    if (r.status === 413 || r.status === 411) { await fail("too_large", false); return "failed"; }
    if (r.status === 400) {
      // 전송 중 깨짐(체크섬)일 수 있어 3번까지는 다시 시도
      const again = cur.attempts + 1 < 3;
      await fail(`photo_rejected:${r.body?.error ?? ""}`, again);
      return again ? "retry" : "failed";
    }
    await fail(`server_${r.status}`, true);
    return "retry";
  } catch (e) {
    await fail(e instanceof NetworkError ? "offline" : "error", true);
    return "offline";
  }
}

let running = false;

/** 페이지와 서비스 워커가 같은 대기열을 동시에 보내지 않게 하는 잠금 (Web Locks). 없는 브라우저는 페이지 안 잠금만 씀 */
export interface QueueLocks {
  request(name: string, opts: { ifAvailable: boolean }, cb: (lock: unknown) => Promise<unknown>): Promise<unknown>;
}
export const QUEUE_LOCK = "sgr-upload-queue";

function defaultLocks(): QueueLocks | undefined {
  return (globalThis as { navigator?: { locks?: QueueLocks } }).navigator?.locks;
}

/** 보낼 차례인 사진을 차례로 보냄. 이미 도는 중이면(이 페이지든 서비스 워커든) 바로 돌아감 */
export async function runQueue(db: QueueDB, t: Transport, opts: {
  now?: () => number; onChange?: (it: QueueItem) => void; force?: boolean; locks?: QueueLocks | null;
} = {}): Promise<RunSummary> {
  const sum: RunSummary = { done: 0, failed: 0, waiting: 0, badKey: false, offline: false };
  if (running) return sum;
  const locks = opts.locks === undefined ? defaultLocks() : opts.locks;
  if (!locks) return runQueueLocked(db, t, opts, sum);
  let out = sum;
  await locks.request(QUEUE_LOCK, { ifAvailable: true }, async (lock) => {
    if (lock) out = await runQueueLocked(db, t, opts, sum); // lock 없음 = 다른 쪽이 보내는 중
  });
  return out;
}

async function runQueueLocked(db: QueueDB, t: Transport, opts: {
  now?: () => number; onChange?: (it: QueueItem) => void; force?: boolean;
}, sum: RunSummary): Promise<RunSummary> {
  const now = opts.now ?? Date.now;
  if (running) return sum;
  running = true;
  try {
    for (const it of await listItems(db)) {
      if (it.state === "done") continue;
      if (it.state === "failed" && !it.retryable) { sum.failed++; continue; }
      if (sum.badKey || sum.offline || (!opts.force && it.next_at > now())) { sum.waiting++; continue; }
      const r = await attempt(db, it, t, now, opts.onChange);
      if (r === "done") sum.done++;
      else if (r === "failed") sum.failed++;
      else {
        sum.waiting++;
        if (r === "bad_key") sum.badKey = true;
        if (r === "offline") sum.offline = true; // 신호 없으면 나머지는 다음 기회에
      }
    }
  } finally {
    running = false;
  }
  return sum;
}

/** 끝난 지 7일 지난 사진은 서버에 있는지 확인하고 폰 사본을 지움 */
export const KEEP_DONE_MS = 7 * 24 * 3600 * 1000;
export async function cleanupDone(db: QueueDB, t: Transport, now: number): Promise<number> {
  let n = 0;
  for (const it of await listItems(db)) {
    if (it.state !== "done" || it.done_at === null || now - it.done_at < KEEP_DONE_MS) continue;
    try {
      const r = await t.checkPhoto(it.id);
      if (r.status === 200 && r.body?.photo === true) {
        await removeItem(db, it.id);
        n++;
      }
    } catch {
      /* 신호 없음: 다음에 */
    }
  }
  return n;
}
