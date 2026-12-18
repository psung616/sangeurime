// 초대 링크(https://<주소>/#k=<접속 키>)에서 키를 꺼내 폰에 보관합니다.
// 키는 # 뒤에 있어 서버 로그에 남지 않습니다. 키를 화면이나 콘솔에 출력하지 않습니다.

const KEY_RE = /^[A-Za-z0-9_-]{32,128}$/;
export const KEY_STORAGE = "sgr.collect.key";

/** 초대 링크 전체, "#k=..." 조각, 또는 키만 붙여 넣어도 키를 꺼냄. 형식이 틀리면 null */
export function parseInvite(text: string): string | null {
  const t = text.trim();
  if (!t) return null;
  const m = /(?:^|[#&?])k=([A-Za-z0-9_-]+)/.exec(t);
  const cand = m ? m[1]! : t;
  return KEY_RE.test(cand) ? cand : null;
}

export interface KeyStore {
  getItem(k: string): string | null;
  setItem(k: string, v: string): void;
  removeItem(k: string): void;
}

export function loadKey(store: KeyStore): string | null {
  const v = store.getItem(KEY_STORAGE);
  return v && KEY_RE.test(v) ? v : null;
}
export function saveKey(store: KeyStore, key: string): void {
  store.setItem(KEY_STORAGE, key);
}
export function forgetKey(store: KeyStore): void {
  store.removeItem(KEY_STORAGE);
}

/** 주소창 #k= 를 읽어 보관하고 주소에서 지움. 보관했으면 true */
export function captureKeyFromLocation(loc: { hash: string; pathname: string; search: string },
  store: KeyStore, replace: (url: string) => void): boolean {
  if (!loc.hash.includes("k=")) return false;
  const key = parseInvite(loc.hash);
  replace(loc.pathname + loc.search); // 형식이 틀려도 주소에서는 지움
  if (!key) return false;
  saveKey(store, key);
  return true;
}
