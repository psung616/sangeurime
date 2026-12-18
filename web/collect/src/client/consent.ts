// 동의 기록: 판 번호, 시각, 항목별 체크. 문구 판이 바뀌면 다시 받습니다.
import {
  CONSENT_VERSION, OPTIONAL_CONSENT_ITEMS, REQUIRED_CONSENT_ITEMS, consentMissing,
  type ConsentItems, type ConsentRecord,
} from "../shared/protocol.ts";
import type { KeyStore } from "./invite.ts";

export const CONSENT_STORAGE = "sgr.collect.consent";

export const CONSENT_LABELS: Record<keyof ConsentItems, string> = {
  collect: "(필수) 사진과 정보를 수집·이용하는 데 동의",
  exif_location: "(필수) 사진 속 촬영 위치 정보를 수집·이용하는 데 동의",
  overseas: "(필수) 해외(Cloudflare) 보관(개인정보 국외 이전)에 동의",
  age14: "(필수) 만 14세 이상",
  live_location: "(선택) 올리는 순간의 휴대폰 위치와 방향을 함께 보냄",
};

export function makeConsent(items: Partial<ConsentItems>, now: Date): ConsentRecord {
  const full = {} as ConsentItems;
  for (const k of [...REQUIRED_CONSENT_ITEMS, ...OPTIONAL_CONSENT_ITEMS]) full[k] = items[k] === true;
  return { version: CONSENT_VERSION, at: now.toISOString(), items: full };
}

/** 빠진 필수 항목을 사람이 읽는 문장으로 (올리기 잠금 이유) */
export function missingReasons(c: ConsentRecord | null): string[] {
  return consentMissing(c).map((k) =>
    k === "version" ? "동의 문구가 바뀌어 다시 동의가 필요합니다" :
    `${CONSENT_LABELS[k as keyof ConsentItems]} 항목에 동의하지 않아 올릴 수 없습니다`);
}

export function loadConsent(store: KeyStore): ConsentRecord | null {
  try {
    const raw = store.getItem(CONSENT_STORAGE);
    if (!raw) return null;
    const c = JSON.parse(raw) as ConsentRecord;
    return c && c.version === CONSENT_VERSION ? c : null;
  } catch {
    return null;
  }
}
export function saveConsent(store: KeyStore, c: ConsentRecord): void {
  store.setItem(CONSENT_STORAGE, JSON.stringify(c));
}

/** 선택 항목만 바꿈 → 새 동의 시각으로 기록 */
export function withLiveLocation(c: ConsentRecord, on: boolean, now: Date): ConsentRecord {
  return makeConsent({ ...c.items, live_location: on }, now);
}
