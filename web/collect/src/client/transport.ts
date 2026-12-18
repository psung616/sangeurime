// 서버와 주고받기. 페이지는 진행률을 보려고 XHR, 서비스 워커는 fetch를 씁니다.
import type { PhotoMeta } from "../shared/protocol.ts";
import { NetworkError, type TResult, type Transport } from "./queue.ts";

type FetchFn = (url: string, init?: RequestInit) => Promise<Response>;

async function asResult(p: Promise<Response>): Promise<TResult> {
  let res: Response;
  try {
    res = await p;
  } catch {
    throw new NetworkError("network");
  }
  let body: any = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  return { status: res.status, body };
}

export function makeFetchTransport(base: string, key: string, fetchFn: FetchFn = fetch, sender = "sw"): Transport {
  const auth = { authorization: `Bearer ${key}`, "x-sgr-sender": sender };
  return {
    postMeta: (id: string, meta: PhotoMeta) => asResult(fetchFn(`${base}/api/meta/${id}`, {
      method: "POST", headers: { ...auth, "content-type": "application/json" }, body: JSON.stringify(meta),
    })),
    putPhoto: (id: string, blob: Blob) => asResult(fetchFn(`${base}/api/photo/${id}`, {
      method: "PUT", headers: { ...auth, "content-type": "application/octet-stream" }, body: blob,
    })),
    checkPhoto: (id: string) => asResult(fetchFn(`${base}/api/photo/${id}`, { headers: auth })),
  };
}

/** 페이지용: 사진 PUT만 XHR (올라가는 진행률). 나머지는 fetch */
export function makeXhrTransport(base: string, key: string, timeoutMs = 30 * 60_000, sender = "page"): Transport {
  const f = makeFetchTransport(base, key, fetch, sender);
  return {
    ...f,
    putPhoto: (id: string, blob: Blob, onProgress?: (x: number) => void) => new Promise<TResult>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", `${base}/api/photo/${id}`);
      xhr.setRequestHeader("authorization", `Bearer ${key}`);
      xhr.setRequestHeader("content-type", "application/octet-stream");
      xhr.setRequestHeader("x-sgr-sender", sender);
      xhr.timeout = timeoutMs;
      xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress?.(e.loaded / e.total); };
      xhr.onload = () => {
        let body: any = null;
        try { body = JSON.parse(xhr.responseText); } catch { body = null; }
        resolve({ status: xhr.status, body });
      };
      xhr.onerror = () => reject(new NetworkError("network"));
      xhr.ontimeout = () => reject(new NetworkError("timeout"));
      xhr.onabort = () => reject(new NetworkError("abort"));
      xhr.send(blob);
    }),
  };
}

export async function pingKey(base: string, key: string, fetchFn: FetchFn = fetch): Promise<TResult> {
  return asResult(fetchFn(`${base}/api/ping`, { headers: { authorization: `Bearer ${key}` } }));
}
