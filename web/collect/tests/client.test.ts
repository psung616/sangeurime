import { test } from "node:test";
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { captureKeyFromLocation, loadKey, parseInvite, KEY_STORAGE } from "../src/client/invite.ts";
import { loadConsent, makeConsent, missingReasons, saveConsent, withLiveLocation } from "../src/client/consent.ts";
import { noLocationHint, readExifSummary } from "../src/client/exif.ts";
import { deviceFromUA } from "../src/client/device.ts";
import { compassHeading, startLiveCapture, LIVE_OFF } from "../src/client/sensors.ts";
import { makeJpeg } from "./helpers/jpeg.ts";

class Mem { m = new Map<string, string>(); getItem(k: string) { return this.m.get(k) ?? null; } setItem(k: string, v: string) { this.m.set(k, v); } removeItem(k: string) { this.m.delete(k); } }

test("초대 링크에서 키 꺼내기", () => {
  const k = randomBytes(32).toString("base64url");
  assert.equal(parseInvite(`https://example.invalid/#k=${k}`), k);
  assert.equal(parseInvite(`  #k=${k} `), k);
  assert.equal(parseInvite(k), k);
  assert.equal(parseInvite("https://example.invalid/#k=short"), null);
  assert.equal(parseInvite(""), null);
});

test("주소창의 #k= 를 보관하고 주소에서 지움", () => {
  const k = randomBytes(32).toString("base64url");
  const s = new Mem();
  let replaced = "";
  assert.ok(captureKeyFromLocation({ hash: `#k=${k}`, pathname: "/", search: "" }, s, (u) => { replaced = u; }));
  assert.equal(replaced, "/");
  assert.equal(loadKey(s), k);
  assert.ok(!captureKeyFromLocation({ hash: "", pathname: "/", search: "" }, s, () => {}));
  s.setItem(KEY_STORAGE, "bad");
  assert.equal(loadKey(s), null);
});

test("동의: 필수 4개가 다 있어야 하고, 선택 항목은 기본 꺼짐", () => {
  const now = new Date("2026-12-18T00:00:00Z");
  const none = makeConsent({}, now);
  assert.equal(none.items.live_location, false);
  assert.equal(missingReasons(none).length, 4);
  const ok = makeConsent({ collect: true, exif_location: true, overseas: true, age14: true }, now);
  assert.deepEqual(missingReasons(ok), []);
  const noOverseas = makeConsent({ collect: true, exif_location: true, age14: true }, now);
  assert.match(missingReasons(noOverseas)[0]!, /국외 이전/);
  const s = new Mem();
  saveConsent(s, ok);
  assert.deepEqual(loadConsent(s), ok);
  const on = withLiveLocation(ok, true, new Date("2026-12-19T00:00:00Z"));
  assert.equal(on.items.live_location, true);
  assert.notEqual(on.at, ok.at, "선택 항목을 바꾸면 새 동의 시각");
});

test("EXIF: 위치 있음 / 없음 / 깨진 파일", async () => {
  const withGps = await readExifSummary(makeJpeg({ gps: [12.5, 45.25] }));
  assert.equal(withGps.has_gps, true);
  assert.equal(withGps.make, "TestMake");
  assert.ok(withGps.taken_at);
  assert.ok(!("latitude" in withGps), "요약에 좌표를 넣지 않음");
  const noGps = await readExifSummary(makeJpeg());
  assert.equal(noGps.has_gps, false);
  const junk = await readExifSummary(new Uint8Array([1, 2, 3, 4]));
  assert.equal(junk.has_gps, false);
  assert.match(noLocationHint("iOS"), /옵션/);
  assert.match(noLocationHint("Android"), /파일에서 고르기/);
});

test("기기 판정", () => {
  assert.deepEqual(deviceFromUA("Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"),
    { os: "iOS", os_version: "18.2", browser: "Safari" });
  assert.deepEqual(deviceFromUA("Mozilla/5.0 (Linux; Android 15; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0 Mobile Safari/537.36"),
    { os: "Android", os_version: "15", browser: "Samsung" });
  assert.equal(deviceFromUA("Mozilla/5.0 (Linux; Android 14) Chrome/131.0 Mobile Safari/537.36").browser, "Chrome");
});

test("방위 계산 (W3C 식): 폰을 세워 들었을 때", () => {
  // 세워 듦(beta=90), alpha=0 → 북쪽, alpha=90 → 서쪽(270)
  assert.ok(Math.abs(compassHeading(0, 90, 0) - 0) < 1e-6 || Math.abs(compassHeading(0, 90, 0) - 360) < 1e-6);
  assert.ok(Math.abs(compassHeading(90, 90, 0) - 270) < 1e-6);
  assert.ok(Math.abs(compassHeading(270, 90, 0) - 90) < 1e-6);
});

test("선택 항목이 꺼져 있으면 위치·방향 권한을 묻지 않음", async () => {
  let asked = false;
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: { geolocation: { getCurrentPosition: () => { asked = true; } } } });
  assert.deepEqual(await startLiveCapture(false), LIVE_OFF);
  assert.equal(asked, false);
});

test("선택 항목을 켜면 위치를 묻고, 거절해도 결과를 돌려줌 (업로드는 계속)", async () => {
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: {
    geolocation: { getCurrentPosition: (_ok: unknown, err: (e: { code: number }) => void) => err({ code: 1 }) },
  } });
  const r = await startLiveCapture(true, { locationTimeoutMs: 50, orientationTimeoutMs: 50 });
  assert.equal(r.location, null);
  assert.equal(r.location_status, "denied");
  assert.equal(r.orientation_status, "unavailable");
});
