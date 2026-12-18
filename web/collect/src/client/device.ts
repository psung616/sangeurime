// 위치가 지워진 원인 분석용 기기 정보. 기기 고유번호는 받지 않습니다.
export interface DeviceInfo { os: string; os_version: string; browser: string }

export function deviceFromUA(ua: string, maxTouchPoints = 0, platform = ""): DeviceInfo {
  let os = "other", ver = "";
  let m: RegExpExecArray | null;
  if ((m = /\b(?:iPhone|iPad|iPod).*? OS (\d+)[_.](\d+)/.exec(ua))) { os = "iOS"; ver = `${m[1]}.${m[2]}`; }
  else if (/Macintosh/.test(ua) && maxTouchPoints > 1) { os = "iOS"; ver = (/Version\/(\d+\.\d+)/.exec(ua)?.[1]) ?? ""; } // iPadOS 데스크톱 모드
  else if ((m = /Android (\d+(?:\.\d+)?)/.exec(ua))) { os = "Android"; ver = m[1]!; }
  else if (/Windows/.test(ua) || platform.startsWith("Win")) os = "Windows";
  else if (/Mac OS X/.test(ua)) os = "macOS";
  else if (/Linux/.test(ua)) os = "Linux";
  let browser = "other";
  if (/SamsungBrowser\//.test(ua)) browser = "Samsung";
  else if (/CriOS\//.test(ua)) browser = "Chrome-iOS";
  else if (/FxiOS\/|Firefox\//.test(ua)) browser = "Firefox";
  else if (/EdgA?\/|Edg\//.test(ua)) browser = "Edge";
  else if (/Chrome\//.test(ua)) browser = "Chrome";
  else if (/Safari\//.test(ua)) browser = "Safari";
  return { os, os_version: ver.slice(0, 10), browser };
}
