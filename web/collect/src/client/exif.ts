// 고른 사진의 EXIF를 폰에서 읽어 "위치 있음 / 위치 없음" 경고에 씁니다.
// 좌표 값은 메타데이터에 넣지 않습니다 (노트북이 원본에서 다시 읽음).
import exifr from "exifr/dist/lite.esm.mjs";

export interface ExifSummary {
  has_gps: boolean;
  taken_at: string | null;
  make: string | null;
  model: string | null;
  /** EXIF를 아예 못 읽었는지 (형식 미지원, 손상) */
  unreadable: boolean;
}

function toIso(v: unknown): string | null {
  if (v instanceof Date && !Number.isNaN(v.getTime())) return v.toISOString();
  return null;
}

export async function readExifSummary(input: Blob | ArrayBuffer | Uint8Array): Promise<ExifSummary> {
  try {
    const data = input instanceof Blob ? await input.arrayBuffer() : input;
    const t = await exifr.parse(data as ArrayBuffer, {
      // pick 을 쓰면 GPSLatitudeRef 가 빠져 latitude 계산이 안 되므로 블록 단위로만 줄임
      tiff: true, exif: true, gps: true, ifd1: false, interop: false, xmp: false, icc: false, iptc: false,
    });
    if (!t) return { has_gps: false, taken_at: null, make: null, model: null, unreadable: false };
    const lat = t.latitude, lon = t.longitude;
    const has = typeof lat === "number" && typeof lon === "number" && Number.isFinite(lat) && Number.isFinite(lon)
      && !(lat === 0 && lon === 0);
    return {
      has_gps: has,
      taken_at: toIso(t.DateTimeOriginal),
      make: typeof t.Make === "string" ? t.Make.slice(0, 60) : null,
      model: typeof t.Model === "string" ? t.Model.slice(0, 60) : null,
      unreadable: false,
    };
  } catch {
    return { has_gps: false, taken_at: null, make: null, model: null, unreadable: true };
  }
}

/** 위치 없음 안내 문장 (기기별) */
export function noLocationHint(os: string): string {
  if (os === "iOS") return "위치 없음: 사진 고르는 화면 위쪽 \"옵션\"에서 위치를 켜고 다시 골라 주세요.";
  if (os === "Android") return "위치 없음: \"파일에서 고르기\"로 다시 골라 보세요. 카메라 앱 설정의 위치 태그도 확인해 주세요.";
  return "위치 없음: 사진에 촬영 위치 정보가 없습니다.";
}
