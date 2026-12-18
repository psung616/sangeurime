import "fake-indexeddb/auto";
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import {
  BACKOFF_MS, KEEP_DONE_MS, NetworkError, backoffDelay, cleanupDone, enqueue, getSetting, listItems, openQueue,
  retryNow, runQueue, setSetting, type QueueDB, type TResult, type Transport,
} from "../src/client/queue.ts";
import { makeFetchTransport } from "../src/client/transport.ts";
import worker, { _resetRateLimit, sha256Hex } from "../src/worker/index.ts";
import { FakeR2 } from "./helpers/fake-r2.ts";
import { makeJpeg } from "./helpers/jpeg.ts";
import { sampleMeta } from "./helpers/meta.ts";

let db: QueueDB;
let n = 0;
beforeEach(async () => { db = await openQueue(`test-${n++}`); _resetRateLimit(); });

const blobOf = (b: Uint8Array) => new Blob([b], { type: "image/jpeg" });

/** 상태 코드를 차례로 돌려주는 가짜 전송 */
function scripted(meta: (number | "net")[], photo: (number | "net")[]): Transport & { calls: string[] } {
  const calls: string[] = [];
  const res = (s: number | "net"): Promise<TResult> => s === "net" ? Promise.reject(new NetworkError("x")) : Promise.resolve({ status: s, body: {} });
  return {
    calls,
    postMeta: () => { calls.push("meta"); return res(meta.shift() ?? 200); },
    putPhoto: () => { calls.push("photo"); return res(photo.shift() ?? 200); },
    checkPhoto: () => { calls.push("check"); return Promise.resolve({ status: 200, body: { photo: true } }); },
  };
}

test("다시 시도 간격: 5초, 15초, 1분, 5분, 이후 30분", () => {
  assert.deepEqual([1, 2, 3, 4, 5, 9].map(backoffDelay), [5_000, 15_000, 60_000, 300_000, 1_800_000, 1_800_000]);
  assert.equal(BACKOFF_MS.length, 5);
});

test("같은 사진은 대기열에 한 번만", async () => {
  const b = makeJpeg();
  assert.equal(await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0), "added");
  assert.equal(await enqueue(db, blobOf(b), "a-copy.jpg", sampleMeta(b), 0), "dup");
  assert.equal((await listItems(db)).length, 1);
});

test("정상: 메타데이터 → 사진 순서로 보내고 완료", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  const t = scripted([200], [200]);
  const s = await runQueue(db, t, { now: () => 0 });
  assert.equal(s.done, 1);
  assert.deepEqual(t.calls, ["meta", "photo"]);
  const [it] = await listItems(db);
  assert.equal(it!.state, "done");
  assert.ok(it!.blob instanceof Blob, "완료 후 7일은 폰에 사본 유지");
});

test("신호 없음: 대기로 남고 다음 시도는 5초 뒤, 나머지 사진은 건드리지 않음", async () => {
  const b1 = makeJpeg({ make: "A" }), b2 = makeJpeg({ make: "B" });
  await enqueue(db, blobOf(b1), "1.jpg", sampleMeta(b1), 0);
  await enqueue(db, blobOf(b2), "2.jpg", sampleMeta(b2), 1);
  const t = scripted(["net"], []);
  const s = await runQueue(db, t, { now: () => 1000 });
  assert.ok(s.offline);
  assert.equal(s.waiting, 2);
  assert.deepEqual(t.calls, ["meta"], "첫 장에서 신호 없음을 알면 멈춤");
  const items = await listItems(db);
  assert.equal(items[0]!.state, "queued");
  assert.equal(items[0]!.next_at, 1000 + 5_000);
  assert.equal(items[0]!.last_error, "offline");
  // 다음 차례: 첫 장은 시간이 안 돼 건너뛰고, 아직 시도 안 한 둘째 장만 보냄
  const t2 = scripted([], []);
  const s2 = await runQueue(db, t2, { now: () => 2000 });
  assert.deepEqual(t2.calls, ["meta", "photo"]);
  assert.equal(s2.done, 1);
  assert.equal((await listItems(db))[0]!.state, "queued");
  // 신호가 돌아오면(online 이벤트 → force) 시간 전이라도 바로 보냄
  const t3 = scripted([], []);
  const s3 = await runQueue(db, t3, { now: () => 2000, force: true });
  assert.equal(s3.done, 1);
});

test("서버 500 → 다시 시도, 사진 단계에서 끊기면 메타데이터를 다시 보내지 않음", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  const t = scripted([200], [500, "net", 200]);
  await runQueue(db, t, { now: () => 0 });
  let [it] = await listItems(db);
  assert.equal(it!.stage, "photo");
  assert.equal(it!.last_error, "server_500");
  await runQueue(db, t, { now: () => 10_000 });
  [it] = await listItems(db);
  assert.equal(it!.attempts, 2);
  assert.equal(it!.next_at, 10_000 + 15_000);
  await runQueue(db, t, { now: () => 100_000 });
  [it] = await listItems(db);
  assert.equal(it!.state, "done");
  assert.deepEqual(t.calls, ["meta", "photo", "photo", "photo"]);
});

test("영구 실패(너무 큼, 메타데이터 거부)는 자동 재시도 안 함, '다시 시도'로 풀림", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  await runQueue(db, scripted([200], [413]), { now: () => 0 });
  let [it] = await listItems(db);
  assert.equal(it!.state, "failed");
  assert.equal(it!.retryable, false);
  const t = scripted([], []);
  const s = await runQueue(db, t, { now: () => 1e12 });
  assert.equal(s.failed, 1);
  assert.deepEqual(t.calls, []);
  await retryNow(db, it!.id, 5);
  [it] = await listItems(db);
  assert.equal(it!.state, "queued");
  const b2 = makeJpeg({ make: "X" });
  await enqueue(db, blobOf(b2), "b.jpg", sampleMeta(b2), 0);
  await runQueue(db, scripted([400], []), { now: () => 0 });
  assert.equal((await listItems(db)).find((x) => x.name === "b.jpg")!.state, "failed");
});

test("409(메타데이터 없음) → 메타데이터부터 다시", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  const t = scripted([200, 200], [409, 200]);
  await runQueue(db, t, { now: () => 0 });
  await runQueue(db, t, { now: () => 1e9 });
  assert.deepEqual(t.calls, ["meta", "photo", "meta", "photo"]);
  assert.equal((await listItems(db))[0]!.state, "done");
});

test("키가 틀리면(401) 멈추고 대기로 남음", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  const s = await runQueue(db, scripted([401], []), { now: () => 0 });
  assert.ok(s.badKey);
  assert.equal((await listItems(db))[0]!.state, "queued");
});

test("7일 지난 완료 사진은 서버 확인 후 폰에서 지움", async () => {
  const b = makeJpeg();
  await enqueue(db, blobOf(b), "a.jpg", sampleMeta(b), 0);
  await runQueue(db, scripted([200], [200]), { now: () => 0 });
  const t = scripted([], []);
  assert.equal(await cleanupDone(db, t, KEEP_DONE_MS - 1), 0);
  assert.equal(await cleanupDone(db, t, KEEP_DONE_MS + 1), 1);
  assert.equal((await listItems(db)).length, 0);
});

test("설정(키) 보관: 서비스 워커가 읽는 곳", async () => {
  await setSetting(db, "key", "k");
  assert.equal(await getSetting(db, "key"), "k");
});

// ---- 실제 Worker 코드와 이어서 (네트워크 없이 함수 호출) ----
async function wired(failEvery = 0) {
  const key = randomBytes(32).toString("base64url");
  const env: any = { BUCKET: new FakeR2(), KEY_HASHES: JSON.stringify({ u90: await sha256Hex(key) }), DEV_TEST_HOOKS: "1" };
  let i = 0;
  const fetchFn = async (url: string, init?: RequestInit) => {
    i++;
    const headers = new Headers(init?.headers);
    if (failEvery && i % failEvery === 0) headers.set("x-test-fail", "503");
    let body = init?.body as any;
    if (body instanceof Blob) { headers.set("content-length", String(body.size)); body = new Uint8Array(await body.arrayBuffer()); }
    return worker.fetch(new Request(url, { ...init, headers, body }), env);
  };
  return { env, t: makeFetchTransport("http://local", key, fetchFn) };
}

test("Worker까지: 큰 사진 30MB, 60MB 통과 / 100MB 초과는 폰에서 거르고 서버도 거부", async () => {
  const { env, t } = await wired();
  for (const mb of [30, 60]) {
    const b = new Uint8Array(mb * 1_000_000); b.set(makeJpeg({ make: `M${mb}` }));
    b[b.length - 1] = mb; // 내용을 다르게
    await enqueue(db, blobOf(b), `${mb}.jpg`, sampleMeta(b), 0);
  }
  const s = await runQueue(db, t, { now: () => 0 });
  assert.equal(s.done, 2);
  assert.equal([...env.BUCKET.objects.keys()].filter((k: string) => k.startsWith("photos/")).length, 2);
  const huge = sampleMeta(new Uint8Array(10), { size: 100_000_001 });
  const r = await t.postMeta(huge.photo_id, huge);
  assert.equal(r.status, 400);
});

test("Worker까지: 서버가 가끔 503을 내도 결국 모두 올라감, 중복 없음", async () => {
  const { env, t } = await wired(3);
  for (let k = 0; k < 5; k++) {
    const b = makeJpeg({ make: `P${k}` });
    await enqueue(db, blobOf(b), `${k}.jpg`, sampleMeta(b), 0);
  }
  let clock = 0;
  for (let round = 0; round < 20; round++) {
    await runQueue(db, t, { now: () => clock });
    clock += 2_000_000;
  }
  const items = await listItems(db);
  assert.ok(items.every((x) => x.state === "done"), JSON.stringify(items.map((x) => x.state)));
  assert.equal([...env.BUCKET.objects.keys()].filter((k: string) => k.startsWith("photos/")).length, 5);
  assert.equal([...env.BUCKET.objects.keys()].filter((k: string) => k.startsWith("meta/")).length, 5);
});

// 노트북 시험(2026-12-18)에서 페이지와 서비스 워커가 같은 사진을 두 번씩 보낸 문제의 재발 방지
test("다른 쪽(서비스 워커 등)이 잠금을 쥐고 있으면 보내지 않고, 풀리면 보냄", async () => {
  const b = makeJpeg({ make: "L" });
  await enqueue(db, blobOf(b), "l.jpg", sampleMeta(b), 0);
  let held = true;
  const locks = {
    async request(_n: string, _o: { ifAvailable: boolean }, cb: (l: unknown) => Promise<unknown>) {
      return cb(held ? null : {});
    },
  };
  const t1 = scripted([200], [200]);
  const s1 = await runQueue(db, t1, { now: () => 0, locks });
  assert.equal(s1.done, 0);
  assert.deepEqual(t1.calls, []);
  held = false;
  const t2 = scripted([200], [200]);
  const s2 = await runQueue(db, t2, { now: () => 0, locks });
  assert.equal(s2.done, 1);
  assert.deepEqual(t2.calls, ["meta", "photo"]);
});
