import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import worker, { _resetRateLimit, sha256Hex, type Env } from "../src/worker/index.ts";
import { FakeR2 } from "./helpers/fake-r2.ts";
import { makeJpeg } from "./helpers/jpeg.ts";
import { sampleMeta, sha } from "./helpers/meta.ts";
import { MAX_BYTES } from "../src/shared/protocol.ts";

const newKey = () => randomBytes(32).toString("base64url");
const userKey = newKey();
const otherKey = newKey();
const adminKey = newKey();
let env: Env & { BUCKET: FakeR2 };

beforeEach(async () => {
  _resetRateLimit();
  env = {
    BUCKET: new FakeR2() as any,
    KEY_HASHES: JSON.stringify({ u90: await sha256Hex(userKey), u91: await sha256Hex(otherKey) }),
    ADMIN_KEY_HASH: await sha256Hex(adminKey),
  } as any;
});

const call = (path: string, init: RequestInit & { key?: string | null } = {}) => {
  const headers = new Headers(init.headers);
  if (init.key !== null) headers.set("authorization", `Bearer ${init.key ?? userKey}`);
  return worker.fetch(new Request(`http://local${path}`, { ...init, headers }), env);
};
const postMeta = (m: object, key?: string) => call(`/api/meta/${(m as any).photo_id}`, {
  method: "POST", key, headers: { "content-type": "application/json" }, body: JSON.stringify(m),
});
const putPhoto = (id: string, b: Uint8Array, key?: string, headers: Record<string, string> = {}) =>
  call(`/api/photo/${id}`, { method: "PUT", key, body: b, headers: { "content-length": String(b.byteLength), ...headers } });

test("키 없음, 틀린 키, 형식 틀린 키는 401", async () => {
  assert.equal((await call("/api/ping", { key: null })).status, 401);
  assert.equal((await call("/api/ping", { key: newKey() })).status, 401);
  assert.equal((await call("/api/ping", { key: "short" })).status, 401);
});

test("맞는 키는 키 ID를 돌려줌", async () => {
  const r = await call("/api/ping");
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), { ok: true, key_id: "u90" });
});

test("틀린 키를 계속 넣으면 429 (IP별 분당 제한)", async () => {
  for (let i = 0; i < 10; i++) assert.equal((await call("/api/ping", { key: newKey() })).status, 401);
  assert.equal((await call("/api/ping", { key: newKey() })).status, 429);
  assert.equal((await call("/api/ping")).status, 429, "제한 중에는 맞는 키도 잠시 막힘");
});

test("메타데이터 먼저, 그다음 사진: 정상 흐름과 저장 내용", async () => {
  const b = makeJpeg({ gps: [10.5, 20.5] });
  const m = sampleMeta(b);
  assert.equal((await putPhoto(m.photo_id, b)).status, 409, "메타데이터 없이 사진 거부");
  const r1 = await postMeta(m);
  assert.equal(r1.status, 200);
  assert.deepEqual(await r1.json(), { ok: true, dup: false });
  const r2 = await putPhoto(m.photo_id, b);
  assert.equal(r2.status, 200);
  assert.deepEqual(await r2.json(), { ok: true, dup: false });
  const stored = await (await env.BUCKET.get(`meta/${m.photo_id}.json`))!.json();
  assert.equal(stored.key_id, "u90");
  assert.equal(stored.consent.version, "v1");
  assert.ok(stored.received_at);
  const photo = await env.BUCKET.get(`photos/${m.photo_id}.jpg`);
  assert.equal(sha(new Uint8Array(await photo!.arrayBuffer())), m.photo_id, "바이트 그대로 저장");
  const st = await (await call(`/api/photo/${m.photo_id}`)).json();
  assert.deepEqual(st, { meta: true, photo: true });
});

test("중복 업로드: 같은 사진을 다시 보내면 dup, 저장은 한 번", async () => {
  const b = makeJpeg();
  const m = sampleMeta(b);
  await postMeta(m); await putPhoto(m.photo_id, b);
  const puts = env.BUCKET.puts;
  assert.deepEqual(await (await postMeta(m)).json(), { ok: true, dup: true });
  assert.deepEqual(await (await putPhoto(m.photo_id, b)).json(), { ok: true, dup: true });
  assert.equal(env.BUCKET.puts, puts);
  // 다른 사람이 같은 사진을 올려도 처음 기록(동의, 키 ID)을 덮어쓰지 않음
  assert.deepEqual(await (await postMeta(m, otherKey)).json(), { ok: true, dup: true });
  assert.equal((await (await env.BUCKET.get(`meta/${m.photo_id}.json`))!.json()).key_id, "u90");
});

test("내용이 sha256과 다르면 거부 (전송 중 깨짐)", async () => {
  const b = makeJpeg();
  const m = sampleMeta(b);
  await postMeta(m);
  const broken = b.slice(); broken[broken.length - 3] ^= 0xff;
  const r = await putPhoto(m.photo_id, broken);
  assert.equal(r.status, 400);
  assert.equal(await env.BUCKET.head(`photos/${m.photo_id}.jpg`), null);
});

test("크기: 메타데이터와 다르면 400, 한도 넘으면 413, 길이 없으면 411", async () => {
  const b = makeJpeg();
  const m = sampleMeta(b);
  await postMeta(m);
  assert.equal((await putPhoto(m.photo_id, b.slice(0, b.length - 1))).status, 400);
  // 본문 없이 content-length 머리글만으로 한도 검사 (본문을 받기 전에 거부)
  const req = new Request(`http://local/api/photo/${m.photo_id}`, { method: "PUT", headers: { authorization: `Bearer ${userKey}`, "content-length": String(MAX_BYTES + 1) } });
  const r = await worker.fetch(req, env);
  assert.equal(r.status, 413);
  const noLen = new Request(`http://local/api/photo/${m.photo_id}`, { method: "PUT", headers: { authorization: `Bearer ${userKey}` } });
  assert.equal((await worker.fetch(noLen, env)).status, 411);
  assert.equal((await postMeta(sampleMeta(b, { size: MAX_BYTES + 1 }))).status, 400);
});

test("필수 동의가 빠지면 메타데이터 거부, 선택 항목은 없어도 됨", async () => {
  const b = makeJpeg();
  for (const k of ["collect", "exif_location", "overseas", "age14"] as const) {
    const m = sampleMeta(b);
    (m.consent.items as any)[k] = false;
    const r = await postMeta(m);
    assert.equal(r.status, 400, k);
    assert.match(JSON.stringify(await r.json()), new RegExp(`consent:.*${k}`));
  }
  const old = sampleMeta(b); old.consent.version = "v0";
  assert.equal((await postMeta(old)).status, 400);
  assert.equal((await postMeta(sampleMeta(b))).status, 200);
});

test("선택 항목에 동의 안 했는데 위치가 들어 있으면 거부 (위치정보법)", async () => {
  const b = makeJpeg();
  const loc = { lat: 1.5, lon: 2.5, accuracy_m: 5, alt_m: null, alt_accuracy_m: null, at: "2026-12-18T05:00:00Z" };
  const m = sampleMeta(b, { live: { location: loc, orientation: null, location_status: "granted", orientation_status: "off" } });
  const r = await postMeta(m);
  assert.equal(r.status, 400);
  assert.match(JSON.stringify(await r.json()), /live:not_consented/);
  m.consent.items.live_location = true;
  assert.equal((await postMeta(m)).status, 200);
});

test("메모에 좌표처럼 보이는 숫자 쌍이 있으면 거부", async () => {
  const b = makeJpeg();
  const r = await postMeta(sampleMeta(b, { memo: "여기 12.34567, 123.45678" }));
  assert.equal(r.status, 400);
});

test("오류 응답과 저장물에 접속 키가 들어가지 않음", async () => {
  const b = makeJpeg();
  const m = sampleMeta(b);
  const r = await postMeta(m);
  const all = [JSON.stringify(await r.json())];
  for (const [, o] of env.BUCKET.objects) all.push(new TextDecoder().decode(o.data));
  for (const s of all) assert.ok(!s.includes(userKey));
});

test("관리자 주소: 관리자 키만, 목록·메타·사진 받기, since 걸러내기", async () => {
  const b = makeJpeg({ gps: [3.25, 4.75] });
  const m = sampleMeta(b);
  await postMeta(m); await putPhoto(m.photo_id, b);
  assert.equal((await call("/admin/list")).status, 401, "올리는 사람 키로는 안 됨");
  const list = await (await call("/admin/list", { key: adminKey })).json();
  assert.equal(list.items.length, 1);
  assert.equal(list.items[0].photo_id, m.photo_id);
  assert.equal(list.items[0].ext, "jpg");
  const later = new Date(Date.now() + 60_000).toISOString();
  assert.equal((await (await call(`/admin/list?since=${later}`, { key: adminKey })).json()).items.length, 0);
  assert.equal((await call(`/admin/list?since=nope`, { key: adminKey })).status, 400);
  const meta = await (await call(`/admin/meta/${m.photo_id}`, { key: adminKey })).json();
  assert.equal(meta.key_id, "u90");
  const photo = new Uint8Array(await (await call(`/admin/photo/${m.photo_id}.jpg`, { key: adminKey })).arrayBuffer());
  assert.equal(sha(photo), m.photo_id);
  assert.equal((await call(`/admin/photo/${"0".repeat(64)}.jpg`, { key: adminKey })).status, 404);
});

test("시험용 실패 흉내는 DEV_TEST_HOOKS=1 일 때만", async () => {
  assert.equal((await call("/api/ping", { headers: { "x-test-fail": "500" } })).status, 200);
  env.DEV_TEST_HOOKS = "1";
  assert.equal((await call("/api/ping", { headers: { "x-test-fail": "500" } })).status, 500);
  assert.equal((await call("/api/ping", { headers: { "x-test-fail": "503" } })).status, 503);
});

test("모르는 주소와 잘못된 사진 ID", async () => {
  assert.equal((await call("/api/photo/abc")).status, 404);
  assert.equal((await call("/api/nothing/" + "a".repeat(64))).status, 404);
  assert.equal((await worker.fetch(new Request("http://local/index.html"), env)).status, 404, "ASSETS 없으면 404");
});
