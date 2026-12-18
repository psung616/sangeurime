// 노트북 시험: wrangler dev(로컬)로 띄운 Worker에 사진을 폰과 같은 순서로 올려 봅니다.
//   node scripts/smoke-upload.ts <사진 파일...>   (기본 주소 http://127.0.0.1:8787)
// 키는 .dev.vars.keys.json(가짜 키)에서 읽고 출력하지 않습니다. 좌표도 출력하지 않습니다.
import { readFileSync } from "node:fs";
import { basename, resolve } from "node:path";
import { createHash, randomBytes } from "node:crypto";
import { makeFetchTransport, pingKey } from "../src/client/transport.ts";
import { readExifSummary } from "../src/client/exif.ts";
import { makeConsent } from "../src/client/consent.ts";
import { extFromName, type PhotoMeta } from "../src/shared/protocol.ts";

const BASE = process.env.SMOKE_BASE ?? "http://127.0.0.1:8787";
const keys = JSON.parse(readFileSync(resolve(import.meta.dirname, "..", ".dev.vars.keys.json"), "utf8"));
const userKey: string = keys.users.u90;

function metaFor(bytes: Uint8Array, name: string, exif: Awaited<ReturnType<typeof readExifSummary>>): PhotoMeta {
  const now = new Date().toISOString();
  return {
    schema: "sangeurime.collect.meta.v1",
    photo_id: createHash("sha256").update(bytes).digest("hex"),
    ext: extFromName(name, "image/jpeg")!, size: bytes.byteLength, mime: "image/jpeg",
    consent: makeConsent({ collect: true, exif_location: true, overseas: true, age14: true }, new Date()),
    exif: { has_gps: exif.has_gps, taken_at: exif.taken_at, make: exif.make, model: exif.model },
    live: { location: null, orientation: null, location_status: "off", orientation_status: "off" },
    picked_at: now, queued_at: now, upload_at: now,
    device: { os: "Windows", os_version: "", browser: "smoke" }, pick_path: "files",
    mountain: "시험", memo: "", app_version: "smoke",
  };
}

const t = makeFetchTransport(BASE, userKey, (u, i) => {
  const init = { ...i } as RequestInit & { duplex?: string };
  return fetch(u, init);
});
const line = (label: string, v: unknown) => console.log(`${label}: ${typeof v === "string" ? v : JSON.stringify(v)}`);

line("키 확인(맞는 키)", (await pingKey(BASE, userKey)).status);
line("키 확인(틀린 키)", (await pingKey(BASE, randomBytes(32).toString("base64url"))).status);

for (const p of process.argv.slice(2)) {
  const bytes = new Uint8Array(readFileSync(p));
  const exif = await readExifSummary(bytes);
  const meta = metaFor(bytes, basename(p), exif);
  const mb = (bytes.byteLength / 1_000_000).toFixed(2);
  line(`[${basename(p)} ${mb}MB] EXIF 위치`, exif.has_gps ? "있음" : "없음");
  line("  사진 먼저 보내기(거부돼야 함)", (await t.putPhoto(meta.photo_id, new Blob([bytes]))).status);
  const bad = structuredClone(meta); bad.consent.items.overseas = false;
  line("  국외 이전 동의 빠짐(거부돼야 함)", (await t.postMeta(bad.photo_id, bad)).status);
  const m1 = await t.postMeta(meta.photo_id, meta);
  line("  메타데이터", `${m1.status} ${JSON.stringify(m1.body)}`);
  const t0 = Date.now();
  const p1 = await t.putPhoto(meta.photo_id, new Blob([bytes]));
  line("  사진", `${p1.status} ${JSON.stringify(p1.body)} ${Date.now() - t0}ms`);
  const p2 = await t.putPhoto(meta.photo_id, new Blob([bytes]));
  line("  같은 사진 다시(중복)", `${p2.status} ${JSON.stringify(p2.body)}`);
  line("  서버 상태", (await t.checkPhoto(meta.photo_id)).body);
}

// 시험용 실패 흉내 (.dev.vars 의 DEV_TEST_HOOKS=1 일 때만)
const r503 = await fetch(`${BASE}/api/ping`, { headers: { authorization: `Bearer ${userKey}`, "x-test-fail": "503" } });
line("실패 흉내 503", r503.status);
