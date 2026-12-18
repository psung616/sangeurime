// 폰(PWA)과 Worker가 함께 쓰는 약속: 동의 항목, 메타데이터 모양, 크기 한도.
// 좌표 같은 개인정보를 로그로 내지 않도록, 검사 함수는 값 자체를 오류 문장에 넣지 않습니다.

export const CONSENT_VERSION = "v1";

/** 필수 동의 항목 (henry 판 v1). 하나라도 빠지면 올릴 수 없음 */
export const REQUIRED_CONSENT_ITEMS = ["collect", "exif_location", "overseas", "age14"] as const;
/** 선택 동의 항목: 올리는 순간의 폰 위치와 방향 (D-026, 기본 꺼짐) */
export const OPTIONAL_CONSENT_ITEMS = ["live_location"] as const;

export type RequiredConsentItem = (typeof REQUIRED_CONSENT_ITEMS)[number];
export type OptionalConsentItem = (typeof OPTIONAL_CONSENT_ITEMS)[number];
export type ConsentItems = Record<RequiredConsentItem | OptionalConsentItem, boolean>;

export interface ConsentRecord {
  version: string;
  /** 동의한 시각 (ISO 8601, UTC) */
  at: string;
  items: ConsentItems;
}

/** 한 장 최대 크기. Workers 요청 본문 한도(100MB)보다 조금 작게 */
export const MAX_BYTES = 100_000_000;
/** 이보다 크면 "와이파이에서 올리기 권장" */
export const LARGE_WARN_BYTES = 25_000_000;

/** 받는 파일 종류 → 저장 확장자 */
export const MIME_TO_EXT: Record<string, string> = {
  "image/jpeg": "jpg",
  "image/jpg": "jpg",
  "image/heic": "heic",
  "image/heif": "heif",
  "image/png": "png",
  "image/webp": "webp",
};
export const ALLOWED_EXT = new Set(["jpg", "jpeg", "heic", "heif", "png", "webp"]);

export interface LiveLocation {
  lat: number;
  lon: number;
  accuracy_m: number | null;
  alt_m: number | null;
  alt_accuracy_m: number | null;
  /** 위치를 잰 시각 (ISO) */
  at: string;
}

export interface LiveOrientation {
  /** 나침반 방위(도, 정북 0, 시계 방향). 없으면 null */
  heading_deg: number | null;
  heading_accuracy_deg: number | null;
  /** 앞뒤 기울기 beta(도) */
  beta_deg: number | null;
  /** 좌우 기울기 gamma(도) */
  gamma_deg: number | null;
  /** ios_webkit | absolute | relative */
  source: string;
  at: string;
}

export interface PhotoMeta {
  schema: "sangeurime.collect.meta.v1";
  photo_id: string;
  ext: string;
  size: number;
  mime: string;
  consent: ConsentRecord;
  /** 폰이 읽은 EXIF 요약. 좌표는 넣지 않음 (노트북이 원본에서 다시 읽음) */
  exif: {
    has_gps: boolean;
    taken_at: string | null;
    make: string | null;
    model: string | null;
  };
  /** 선택 항목에 동의했을 때만 채움 */
  live: {
    location: LiveLocation | null;
    orientation: LiveOrientation | null;
    /** 위치 권한/방향 권한 결과 (granted, denied, unavailable, timeout, off) */
    location_status: string;
    orientation_status: string;
  };
  picked_at: string;
  queued_at: string;
  /** 올린 순간 (첫 시도 기준, 폰 시계) */
  upload_at: string;
  device: { os: string; os_version: string; browser: string };
  /** library | files : 어느 버튼으로 골랐는지 (위치가 지워진 원인 분석용) */
  pick_path: string;
  mountain: string;
  memo: string;
  app_version: string;
}

const HEX64 = /^[0-9a-f]{64}$/;
export function isSha256Hex(s: unknown): s is string {
  return typeof s === "string" && HEX64.test(s);
}

export function extFromName(name: string, mime: string): string | null {
  const byMime = MIME_TO_EXT[mime.toLowerCase()];
  if (byMime) return byMime;
  const m = /\.([A-Za-z0-9]{2,5})$/.exec(name);
  if (!m) return null;
  let e = m[1]!.toLowerCase();
  if (e === "jpeg") e = "jpg";
  return ALLOWED_EXT.has(e) ? e : null;
}

export function consentMissing(c: ConsentRecord | null | undefined): string[] {
  if (!c || typeof c !== "object") return [...REQUIRED_CONSENT_ITEMS];
  if (c.version !== CONSENT_VERSION) return ["version"];
  const items = (c.items ?? {}) as Partial<ConsentItems>;
  return REQUIRED_CONSENT_ITEMS.filter((k) => items[k] !== true);
}

function isNum(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x);
}
function isIso(x: unknown): boolean {
  return typeof x === "string" && x.length <= 40 && !Number.isNaN(Date.parse(x));
}
function shortStr(x: unknown, max: number): boolean {
  return typeof x === "string" && x.length <= max;
}

/** 메타데이터 검사. 오류 문장에는 값을 넣지 않고 칸 이름만 씀 */
export function validateMeta(m: unknown, photoId: string): string[] {
  const e: string[] = [];
  if (!m || typeof m !== "object") return ["meta"];
  const x = m as Record<string, any>;
  if (x.schema !== "sangeurime.collect.meta.v1") e.push("schema");
  if (x.photo_id !== photoId || !isSha256Hex(x.photo_id)) e.push("photo_id");
  if (typeof x.ext !== "string" || !ALLOWED_EXT.has(x.ext)) e.push("ext");
  if (!isNum(x.size) || x.size <= 0 || x.size > MAX_BYTES) e.push("size");
  if (!shortStr(x.mime, 60)) e.push("mime");
  const miss = consentMissing(x.consent);
  if (miss.length) e.push("consent:" + miss.join(","));
  else if (!isIso(x.consent.at)) e.push("consent.at");
  const live = x.consent?.items?.live_location === true;
  if (!x.exif || typeof x.exif.has_gps !== "boolean") e.push("exif");
  if (!x.live || typeof x.live !== "object") e.push("live");
  else {
    // 선택 항목에 동의하지 않았으면 위치와 방향이 들어 있으면 안 됨 (위치정보법 15조)
    if (!live && (x.live.location != null || x.live.orientation != null)) e.push("live:not_consented");
    const loc = x.live.location;
    if (loc != null) {
      if (!isNum(loc.lat) || !isNum(loc.lon) || Math.abs(loc.lat) > 90 || Math.abs(loc.lon) > 180) e.push("live.location");
    }
    const o = x.live.orientation;
    if (o != null && !(o.heading_deg === null || isNum(o.heading_deg))) e.push("live.orientation");
  }
  for (const k of ["picked_at", "queued_at", "upload_at"]) if (!isIso(x[k])) e.push(k);
  if (!x.device || !shortStr(x.device.os, 40)) e.push("device");
  if (!shortStr(x.pick_path, 20)) e.push("pick_path");
  if (!shortStr(x.mountain, 100)) e.push("mountain");
  if (!shortStr(x.memo, 1000)) e.push("memo");
  else if (COORD_PAIR.test(x.memo) || COORD_PAIR.test(String(x.mountain ?? ""))) e.push("memo:coords");
  return e;
}

/** 메모에 좌표처럼 보이는 숫자 쌍이 있는지 (pipeline/manifest.py와 같은 규칙) */
export const COORD_PAIR = /-?\d{1,3}\.\d{4,}\s*[,/ ]\s*-?\d{1,3}\.\d{4,}/;
