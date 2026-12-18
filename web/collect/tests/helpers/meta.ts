import { createHash } from "node:crypto";
import type { PhotoMeta } from "../../src/shared/protocol.ts";

export const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");

export function sampleMeta(bytes: Uint8Array, over: Partial<PhotoMeta> = {}): PhotoMeta {
  const now = "2026-12-18T05:00:00.000Z";
  return {
    schema: "sangeurime.collect.meta.v1",
    photo_id: sha(bytes), ext: "jpg", size: bytes.byteLength, mime: "image/jpeg",
    consent: { version: "v1", at: now, items: { collect: true, exif_location: true, overseas: true, age14: true, live_location: false } },
    exif: { has_gps: true, taken_at: now, make: "TestMake", model: "TestModel" },
    live: { location: null, orientation: null, location_status: "off", orientation_status: "off" },
    picked_at: now, queued_at: now, upload_at: now,
    device: { os: "Android", os_version: "15", browser: "Chrome" },
    pick_path: "library", mountain: "", memo: "", app_version: "test",
    ...over,
  };
}
