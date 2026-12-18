import { test } from "node:test";
import assert from "node:assert/strict";
import { consentMissing, extFromName, isSha256Hex, validateMeta } from "../src/shared/protocol.ts";
import { makeJpeg } from "./helpers/jpeg.ts";
import { sampleMeta } from "./helpers/meta.ts";

test("확장자 판정", () => {
  assert.equal(extFromName("a.JPG", ""), "jpg");
  assert.equal(extFromName("a.jpeg", ""), "jpg");
  assert.equal(extFromName("IMG_1.HEIC", ""), "heic");
  assert.equal(extFromName("x", "image/heic"), "heic");
  assert.equal(extFromName("x.pdf", "application/pdf"), null);
  assert.equal(extFromName("x.gif", "image/gif"), null);
});

test("sha256 형식", () => {
  assert.ok(isSha256Hex("a".repeat(64)));
  assert.ok(!isSha256Hex("A".repeat(64)));
  assert.ok(!isSha256Hex("a".repeat(63)));
});

test("동의: 빠진 필수 항목", () => {
  assert.deepEqual(consentMissing(null), ["collect", "exif_location", "overseas", "age14"]);
  const m = sampleMeta(makeJpeg());
  assert.deepEqual(consentMissing(m.consent), []);
  m.consent.items.age14 = false;
  assert.deepEqual(consentMissing(m.consent), ["age14"]);
});

test("메타데이터 검사: 정상 / 사진 ID 다름 / 오류 문장에 값이 없음", () => {
  const m = sampleMeta(makeJpeg());
  assert.deepEqual(validateMeta(m, m.photo_id), []);
  assert.ok(validateMeta(m, "b".repeat(64)).includes("photo_id"));
  const bad = sampleMeta(makeJpeg(), { live: { location: { lat: 99, lon: 1, accuracy_m: 1, alt_m: null, alt_accuracy_m: null, at: "x" }, orientation: null, location_status: "granted", orientation_status: "off" } });
  bad.consent.items.live_location = true;
  const errs = validateMeta(bad, bad.photo_id);
  assert.ok(errs.includes("live.location"));
  assert.ok(!errs.join(" ").includes("99"));
});
