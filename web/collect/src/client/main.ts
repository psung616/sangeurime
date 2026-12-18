// 수집 웹페이지 화면. 초대 링크 → 동의 → 사진 고르기(EXIF 경고) → 대기열 → 전송.
// 접속 키와 좌표를 화면, 콘솔에 내지 않습니다.
import {
  COORD_PAIR, LARGE_WARN_BYTES, MAX_BYTES, REQUIRED_CONSENT_ITEMS, extFromName,
  type ConsentItems, type ConsentRecord, type PhotoMeta,
} from "../shared/protocol.ts";
import { captureKeyFromLocation, forgetKey, loadKey, parseInvite, saveKey } from "./invite.ts";
import { loadConsent, makeConsent, missingReasons, saveConsent, withLiveLocation } from "./consent.ts";
import { noLocationHint, readExifSummary, type ExifSummary } from "./exif.ts";
import { deviceFromUA } from "./device.ts";
import { startLiveCapture } from "./sensors.ts";
import { sha256HexOfBlob } from "./sha.ts";
import {
  cleanupDone, deleteSetting, enqueue, listItems, openQueue, retryNow, runQueue, setSetting,
  type QueueDB, type QueueItem,
} from "./queue.ts";
import { makeXhrTransport, pingKey } from "./transport.ts";

declare const __APP_VERSION__: string;
const APP_VERSION = typeof __APP_VERSION__ === "string" ? __APP_VERSION__ : "dev";
const BASE = location.origin;
const store = localStorage;
const device = deviceFromUA(navigator.userAgent, navigator.maxTouchPoints, navigator.platform);

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

interface Picked {
  file: File;
  path: "library" | "files";
  pickedAt: string;
  exif: ExifSummary | null;
  ext: string | null;
  include: boolean;
}

let db: QueueDB;
let key: string | null = null;
let consent: ConsentRecord | null = null;
let picked: Picked[] = [];

function show(screen: "key" | "consent" | "main") {
  for (const s of ["key", "consent", "main"]) $(`screen-${s}`).hidden = s !== screen;
}

function fmtMB(n: number) {
  return `${(n / 1_000_000).toFixed(n < 10_000_000 ? 1 : 0)}MB`;
}

function el(tag: string, cls?: string, text?: string) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function updateNet() {
  $("net").textContent = navigator.onLine ? "연결됨" : "신호 없음";
}

// ---------- 1. 초대 링크 ----------
async function onKeySave() {
  const k = parseInvite(($("key-input") as HTMLInputElement).value);
  const msg = $("key-msg");
  if (!k) {
    msg.textContent = "초대 링크 모양이 맞지 않습니다. 받은 링크 전체를 붙여 넣어 주세요.";
    return;
  }
  try {
    const r = await pingKey(BASE, k);
    if (r.status === 401) {
      msg.textContent = "이 초대 링크는 쓸 수 없습니다. 운영자에게 새 링크를 받아 주세요.";
      return;
    }
  } catch {
    msg.textContent = "신호가 없어 확인하지 못했습니다. 일단 저장하고 나중에 확인합니다.";
  }
  ($("key-input") as HTMLInputElement).value = "";
  await useKey(k);
  route();
}

async function useKey(k: string) {
  key = k;
  saveKey(store, k);
  await setSetting(db, "key", k); // 서비스 워커(안드로이드 백그라운드 전송)가 읽음
}

// ---------- 2. 동의 ----------
function consentFormItems(): Partial<ConsentItems> {
  const f = $("consent-form") as HTMLFormElement;
  const out: Partial<ConsentItems> = {};
  for (const input of Array.from(f.querySelectorAll<HTMLInputElement>("input[type=checkbox]"))) {
    out[input.name as keyof ConsentItems] = input.checked;
  }
  return out;
}

function requiredBoxes(): HTMLInputElement[] {
  const f = $("consent-form") as HTMLFormElement;
  return REQUIRED_CONSENT_ITEMS.map((k) => f.querySelector<HTMLInputElement>(`input[name=${k}]`)!);
}

// 빠진 항목을 빨간 글로 늘어놓지 않고 버튼만 잠급니다 (대표님 지시, 2026-12-18)
function refreshConsentForm() {
  const draft = makeConsent(consentFormItems(), new Date());
  ($("consent-save") as HTMLButtonElement).disabled = missingReasons(draft).length > 0;
  ($("consent-all") as HTMLInputElement).checked = requiredBoxes().every((b) => b.checked);
}

/** "필수 항목 전체 동의": 필수 4개만 함께 켜고 끕니다. 선택 항목(업로드 순간 위치)은 따로 고릅니다 (D-026) */
function onConsentAll(e: Event) {
  const on = (e.target as HTMLInputElement).checked;
  for (const b of requiredBoxes()) b.checked = on;
  refreshConsentForm();
}

function onConsentSave() {
  const c = makeConsent(consentFormItems(), new Date());
  if (missingReasons(c).length) return;
  consent = c;
  saveConsent(store, c);
  route();
}

function openConsentReview() {
  const f = $("consent-form") as HTMLFormElement;
  for (const input of Array.from(f.querySelectorAll<HTMLInputElement>("input[type=checkbox]"))) {
    input.checked = consent?.items[input.name as keyof ConsentItems] === true;
  }
  refreshConsentForm();
  show("consent");
}

// ---------- 3. 고르기 ----------
async function onPick(input: HTMLInputElement, path: "library" | "files") {
  const files = Array.from(input.files ?? []);
  input.value = "";
  const now = new Date().toISOString();
  for (const file of files) {
    const ext = extFromName(file.name, file.type);
    const p: Picked = { file, path, pickedAt: now, exif: null, ext, include: false };
    picked.push(p);
    renderPicked();
    if (ext) {
      p.exif = await readExifSummary(file.slice(0, Math.min(file.size, 1_000_000)));
      if ((p.exif.unreadable || !p.exif.has_gps) && file.size > 1_000_000) p.exif = await readExifSummary(file);
      p.include = p.exif.has_gps && file.size <= MAX_BYTES;
    }
    renderPicked();
  }
  await checkStorage();
}

function renderPicked() {
  const ul = $("picked");
  ul.replaceChildren(...picked.map((p, i) => {
    const li = el("li");
    li.append(el("div", "name", `${p.file.name} (${fmtMB(p.file.size)})`));
    if (!p.ext) {
      li.append(el("div", "bad", "이 파일 종류는 받을 수 없습니다 (사진 파일만)."));
      return li;
    }
    if (p.file.size > MAX_BYTES) {
      li.append(el("div", "bad", `너무 큽니다. 한 장 최대 ${fmtMB(MAX_BYTES)}.`));
      return li;
    }
    if (!p.exif) li.append(el("div", "small", "사진 정보를 읽는 중..."));
    else if (p.exif.has_gps) li.append(el("div", "ok", "위치 있음"));
    else {
      const w = el("div", "bad");
      w.append(el("strong", undefined, noLocationHint(device.os)));
      li.append(w);
      const lab = el("label");
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = p.include;
      cb.addEventListener("change", () => { picked[i]!.include = cb.checked; void checkStorage(); });
      lab.append(cb, document.createTextNode(" 위치 없이 그래도 올리기"));
      li.append(lab);
    }
    if (p.file.size >= LARGE_WARN_BYTES) li.append(el("div", "small", "큰 사진입니다. 와이파이에서 올리기를 권합니다."));
    const rm = el("button", undefined, "빼기");
    rm.addEventListener("click", () => { picked.splice(i, 1); renderPicked(); void checkStorage(); });
    li.append(rm);
    return li;
  }));
  $("picked-extra").hidden = picked.length === 0;
}

async function checkStorage() {
  const warn = $("storage-warn");
  warn.hidden = true;
  const need = picked.filter((p) => p.include).reduce((s, p) => s + p.file.size, 0);
  try {
    const est = await navigator.storage?.estimate?.();
    if (est?.quota && est.usage !== undefined && est.quota - est.usage < need * 1.2) {
      warn.textContent = `폰의 남은 저장 공간이 부족할 수 있습니다 (필요 약 ${fmtMB(need)}). 몇 장씩 나눠 올려 주세요.`;
      warn.hidden = false;
    }
  } catch { /* 모름 */ }
}

function onMemoInput() {
  const bad = COORD_PAIR.test(($("memo") as HTMLTextAreaElement).value) || COORD_PAIR.test(($("mountain") as HTMLInputElement).value);
  $("memo-warn").hidden = !bad;
  ($("upload") as HTMLButtonElement).disabled = bad;
}

// ---------- 4. 올리기 ----------
function onUpload() {
  if (!consent || missingReasons(consent).length) { openConsentReview(); return; }
  if (COORD_PAIR.test(($("memo") as HTMLTextAreaElement).value) || COORD_PAIR.test(($("mountain") as HTMLInputElement).value)) return;
  // 아이폰 방향 권한은 사용자 동작 안에서 바로 요청해야 하므로 await 전에 시작
  const liveP = startLiveCapture(consent.items.live_location === true);
  void finishUpload(liveP, consent);
}

async function finishUpload(liveP: ReturnType<typeof startLiveCapture>, c: ConsentRecord) {
  const btn = $("upload") as HTMLButtonElement;
  btn.disabled = true;
  btn.textContent = "저장하는 중...";
  const uploadAt = new Date().toISOString();
  const chosen = picked.filter((p) => p.include && p.ext && p.file.size <= MAX_BYTES);
  try {
    const [live, ids] = await Promise.all([liveP, Promise.all(chosen.map((p) => sha256HexOfBlob(p.file)))]);
    let added = 0, dup = 0;
    for (let i = 0; i < chosen.length; i++) {
      const p = chosen[i]!;
      const meta: PhotoMeta = {
        schema: "sangeurime.collect.meta.v1",
        photo_id: ids[i]!,
        ext: p.ext!,
        size: p.file.size,
        mime: (p.file.type || "application/octet-stream").slice(0, 60),
        consent: c,
        exif: { has_gps: p.exif?.has_gps ?? false, taken_at: p.exif?.taken_at ?? null, make: p.exif?.make ?? null, model: p.exif?.model ?? null },
        live: c.items.live_location ? live : { location: null, orientation: null, location_status: "off", orientation_status: "off" },
        picked_at: p.pickedAt,
        queued_at: new Date().toISOString(),
        upload_at: uploadAt,
        device,
        pick_path: p.path,
        mountain: ($("mountain") as HTMLInputElement).value.trim().slice(0, 100),
        memo: ($("memo") as HTMLTextAreaElement).value.trim().slice(0, 1000),
        app_version: APP_VERSION,
      };
      (await enqueue(db, p.file, p.file.name, meta, Date.now())) === "added" ? added++ : dup++;
    }
    picked = picked.filter((p) => !chosen.includes(p));
    renderPicked();
    const all = await listItems(db);
    const waiting = all.filter((x) => x.state !== "done").length;
    setStatus(`저장됨 (대기 ${waiting}장)${dup ? `, 이미 대기열에 있던 사진 ${dup}장은 뺐습니다` : ""}`);
    if (added) await requestBackgroundSync();
    await renderQueue();
    void pump();
  } catch {
    setStatus("저장하지 못했습니다. 폰 저장 공간을 확인해 주세요.");
  } finally {
    btn.disabled = false;
    btn.textContent = "올리기";
  }
}

async function requestBackgroundSync() {
  try {
    const reg = await navigator.serviceWorker?.ready;
    await (reg as any)?.sync?.register("sgr-upload");
  } catch { /* 아이폰 등 지원 안 함 */ }
}

// ---------- 5. 대기열 ----------
function setStatus(t: string) {
  $("queue-status").textContent = t;
}

const STATE_TEXT: Record<string, string> = { queued: "대기", uploading: "올리는 중", done: "완료", failed: "실패" };
const ERROR_TEXT: Record<string, string> = {
  offline: "신호 없음", bad_key: "초대 링크가 끊겼거나 틀림", too_large: "너무 큼",
  meta_missing: "다시 보내는 중", error: "알 수 없는 오류",
};
function errText(e: string | null) {
  if (!e) return "";
  if (e.startsWith("server_")) return `서버 오류 (${e.slice(7)})`;
  if (e.startsWith("meta_rejected")) return "서버가 사진 정보를 거부함";
  if (e.startsWith("photo_rejected")) return "전송 중 깨짐";
  return ERROR_TEXT[e] ?? e;
}

async function renderQueue(live?: QueueItem) {
  const items = await listItems(db);
  if (live) {
    const idx = items.findIndex((x) => x.id === live.id);
    if (idx >= 0) items[idx] = live;
  }
  const ul = $("queue");
  ul.replaceChildren(...items.slice().reverse().map((it) => {
    const li = el("li");
    li.append(el("div", "name", `${it.name} (${fmtMB(it.meta.size)})`));
    const s = el("div", it.state === "failed" ? "bad" : it.state === "done" ? "ok" : undefined,
      STATE_TEXT[it.state] + (it.last_error && it.state !== "done" ? ` · ${errText(it.last_error)}` : ""));
    li.append(s);
    if (it.state === "uploading") {
      const pr = document.createElement("progress");
      pr.max = 1;
      pr.value = it.progress;
      li.append(pr);
    }
    if (it.state === "failed" || (it.state === "queued" && it.attempts > 0)) {
      const b = el("button", undefined, "다시 시도");
      b.addEventListener("click", async () => { await retryNow(db, it.id, Date.now()); void pump(true); });
      li.append(b);
    }
    return li;
  }));
  const waiting = items.filter((x) => x.state === "queued" || x.state === "uploading").length;
  const failed = items.filter((x) => x.state === "failed").length;
  if (!live) {
    const parts = [`대기 ${waiting}장`];
    if (failed) parts.push(`실패 ${failed}장`);
    if (!navigator.onLine && waiting) parts.push("신호 없음");
    if (waiting && device.os === "iOS") parts.push("신호가 잡히면 이 앱을 한 번 열어 주세요");
    setStatus(parts.join(", "));
  }
}

/** 탭마다 다른 짧은 번호 (보낸 쪽 구분용, 개인 정보 아님) */
const TAB_ID = Math.random().toString(36).slice(2, 8);
let pumping = false;
async function pump(force = false) {
  if (!key || pumping) return;
  pumping = true;
  try {
    const t = makeXhrTransport(BASE, key, undefined, `page-${TAB_ID}`);
    const sum = await runQueue(db, t, { force, onChange: (it) => void renderQueue(it) });
    if (sum.badKey) setStatus("초대 링크가 맞지 않습니다. 설정에서 지우고 새 링크를 붙여 넣어 주세요.");
    await cleanupDone(db, t, Date.now());
  } finally {
    pumping = false;
    await renderQueue();
  }
}

// ---------- 시작 ----------
function route() {
  if (!key) { show("key"); return; }
  if (!consent || missingReasons(consent).length) { openConsentReview(); return; }
  show("main");
  ($("live-toggle") as HTMLInputElement).checked = consent.items.live_location === true;
  void renderQueue();
  void pump();
  void pingKey(BASE, key).then((r) => {
    if (r.status === 200 && typeof r.body?.key_id === "string") $("key-id").textContent = r.body.key_id;
    else if (r.status === 401) $("key-id").textContent = "초대 링크가 맞지 않음";
  }).catch(() => { /* 오프라인 */ });
}

async function init() {
  db = await openQueue();
  captureKeyFromLocation(location, store, (u) => history.replaceState(null, "", u));
  key = loadKey(store);
  if (key) await setSetting(db, "key", key);
  consent = loadConsent(store);

  $("os-hint").textContent = device.os === "iOS"
    ? "아이폰: \"사진 고르기\" 화면 위쪽 \"옵션\"에서 위치를 켜야 사진 위치가 함께 옵니다."
    : device.os === "Android"
      ? "안드로이드: 사진 고르기에서 위치가 빠지면 \"파일에서 고르기\"를 써 보세요."
      : "";

  $("key-save").addEventListener("click", () => void onKeySave());
  $("consent-form").addEventListener("change", refreshConsentForm);
  $("consent-all").addEventListener("change", onConsentAll);
  $("consent-save").addEventListener("click", onConsentSave);
  $("pick-library").addEventListener("change", (e) => void onPick(e.target as HTMLInputElement, "library"));
  $("pick-files").addEventListener("change", (e) => void onPick(e.target as HTMLInputElement, "files"));
  $("memo").addEventListener("input", onMemoInput);
  $("mountain").addEventListener("input", onMemoInput);
  $("upload").addEventListener("click", onUpload);
  $("review-consent").addEventListener("click", openConsentReview);
  $("live-toggle").addEventListener("change", (e) => {
    if (!consent) return;
    consent = withLiveLocation(consent, (e.target as HTMLInputElement).checked, new Date());
    saveConsent(store, consent);
  });
  $("forget-key").addEventListener("click", async () => {
    forgetKey(store);
    await deleteSetting(db, "key");
    key = null;
    route();
  });

  updateNet();
  window.addEventListener("online", () => { updateNet(); void pump(true); });
  window.addEventListener("offline", () => { updateNet(); void renderQueue(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") void pump(); });
  setInterval(() => void pump(), 30_000);

  try { await navigator.storage?.persist?.(); } catch { /* 무시 */ }
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => { /* 서비스 워커 없이도 동작 */ });
    navigator.serviceWorker.addEventListener("message", (e) => { if (e.data === "queue-changed") void renderQueue(); });
  }
  route();
}

// 필수 항목 목록이 바뀌면 화면 체크박스도 같이 바꿔야 함 (빌드 테스트가 확인)
export const _REQUIRED_FOR_TEST = REQUIRED_CONSENT_ITEMS;
void init();
