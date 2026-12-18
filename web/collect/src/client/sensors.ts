// (선택 항목) 올리는 순간의 폰 위치와 방향. 선택 항목에 동의한 사람만 이 코드가 돕니다 (D-026).
// 아이폰: 방향 센서는 사용자 동작(버튼 누름) 안에서 바로 권한을 요청해야 합니다.
//         그래서 startLiveCapture()는 클릭 처리기의 맨 처음, await 전에 불러야 합니다.
// 권한이 없거나 거절되어도 업로드는 그대로 진행합니다.
import type { LiveLocation, LiveOrientation } from "../shared/protocol.ts";

export interface LiveCapture {
  location: LiveLocation | null;
  orientation: LiveOrientation | null;
  location_status: string;
  orientation_status: string;
}

export const LIVE_OFF: LiveCapture = {
  location: null, orientation: null, location_status: "off", orientation_status: "off",
};

/** W3C Device Orientation 명세의 예시 식: 폰 뒷면(카메라)이 향한 방위 */
export function compassHeading(alpha: number, beta: number, gamma: number): number {
  const d = Math.PI / 180;
  const x = beta * d, y = gamma * d, z = alpha * d;
  const cX = Math.cos(x), cY = Math.cos(y), cZ = Math.cos(z);
  const sX = Math.sin(x), sY = Math.sin(y), sZ = Math.sin(z);
  const vx = -cZ * sY - sZ * sX * cY;
  const vy = -sZ * sY + cZ * sX * cY;
  let h = Math.atan(vx / vy);
  if (vy < 0) h += Math.PI;
  else if (vx < 0) h += 2 * Math.PI;
  const deg = (h * 180) / Math.PI;
  return ((deg % 360) + 360) % 360;
}

const round = (v: number | null | undefined, n: number) =>
  typeof v === "number" && Number.isFinite(v) ? Math.round(v * 10 ** n) / 10 ** n : null;

function getLocation(timeoutMs: number): Promise<{ loc: LiveLocation | null; status: string }> {
  return new Promise((resolve) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) return resolve({ loc: null, status: "unavailable" });
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({
        loc: {
          lat: p.coords.latitude, lon: p.coords.longitude,
          accuracy_m: round(p.coords.accuracy, 1), alt_m: round(p.coords.altitude, 1),
          alt_accuracy_m: round(p.coords.altitudeAccuracy, 1), at: new Date(p.timestamp).toISOString(),
        },
        status: "granted",
      }),
      (err) => resolve({ loc: null, status: err.code === 1 ? "denied" : err.code === 3 ? "timeout" : "unavailable" }),
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 0 },
    );
  });
}

function readOrientationOnce(timeoutMs: number): Promise<{ o: LiveOrientation | null; status: string }> {
  return new Promise((resolve) => {
    if (typeof window === "undefined" || !("DeviceOrientationEvent" in window)) return resolve({ o: null, status: "unavailable" });
    let done = false;
    const finish = (o: LiveOrientation | null, status: string) => {
      if (done) return;
      done = true;
      window.removeEventListener("deviceorientationabsolute", onAbs as EventListener);
      window.removeEventListener("deviceorientation", onRel as EventListener);
      resolve({ o, status });
    };
    const onAbs = (e: DeviceOrientationEvent) => {
      if (e.alpha == null || e.beta == null || e.gamma == null) return;
      finish({ heading_deg: round(compassHeading(e.alpha, e.beta, e.gamma), 1), heading_accuracy_deg: null,
        beta_deg: round(e.beta, 1), gamma_deg: round(e.gamma, 1), source: "absolute", at: new Date().toISOString() }, "granted");
    };
    const onRel = (e: DeviceOrientationEvent & { webkitCompassHeading?: number; webkitCompassAccuracy?: number }) => {
      if (typeof e.webkitCompassHeading === "number") {
        finish({ heading_deg: round(e.webkitCompassHeading, 1), heading_accuracy_deg: round(e.webkitCompassAccuracy, 1),
          beta_deg: round(e.beta, 1), gamma_deg: round(e.gamma, 1), source: "ios_webkit", at: new Date().toISOString() }, "granted");
      } else if (e.absolute && e.alpha != null && e.beta != null && e.gamma != null) {
        onAbs(e);
      }
    };
    window.addEventListener("deviceorientationabsolute", onAbs as EventListener);
    window.addEventListener("deviceorientation", onRel as EventListener);
    setTimeout(() => finish(null, "timeout"), timeoutMs);
  });
}

/**
 * 클릭 처리기 맨 처음에서 부름 (아이폰 권한 요청이 사용자 동작 안에 있어야 함).
 * enabled=false 면 아무 권한도 묻지 않고 LIVE_OFF.
 */
export function startLiveCapture(enabled: boolean, opts = { locationTimeoutMs: 10_000, orientationTimeoutMs: 1_500 }): Promise<LiveCapture> {
  if (!enabled) return Promise.resolve(LIVE_OFF);
  // 아이폰(iOS 13+): 여기서 바로 요청. await 앞이라 사용자 동작으로 인정됨
  const DOE = (typeof window !== "undefined" ? (window as any).DeviceOrientationEvent : undefined);
  const permP: Promise<string> = DOE && typeof DOE.requestPermission === "function"
    ? DOE.requestPermission().then((r: string) => r, () => "denied")
    : Promise.resolve("granted");
  const locP = getLocation(opts.locationTimeoutMs);
  const oriP = permP.then((perm) => perm === "granted" ? readOrientationOnce(opts.orientationTimeoutMs) : { o: null, status: "denied" });
  return Promise.all([locP, oriP]).then(([l, o]) => ({
    location: l.loc, orientation: o.o, location_status: l.status, orientation_status: o.status,
  }));
}
