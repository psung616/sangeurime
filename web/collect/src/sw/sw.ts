// 서비스 워커: 앱 화면을 저장해 오프라인에서도 열리게 하고,
// 안드로이드 Chrome의 Background Sync로 앱을 닫아도 대기열을 보냅니다. (아이폰은 Background Sync 없음)
/// <reference lib="webworker" />
import { getSetting, openQueue, runQueue } from "../client/queue.ts";
import { makeFetchTransport } from "../client/transport.ts";

declare const self: ServiceWorkerGlobalScope;
declare const __SHELL__: string[];
declare const __APP_VERSION__: string;
const CACHE = `sgr-shell-${__APP_VERSION__}`;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(__SHELL__)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith("sgr-shell-") && k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin/")) return; // 서버 요청은 저장 안 함
  if (e.request.mode === "navigate") {
    // 초대 링크(#k=)는 서버로 가지 않으므로 화면은 늘 같은 index.html
    e.respondWith(fetch(e.request).catch(async () => (await caches.match(url.pathname)) ?? (await caches.match("/")) ?? Response.error()));
    return;
  }
  e.respondWith(caches.match(e.request).then((hit) => hit ?? fetch(e.request)));
});

async function backgroundUpload(): Promise<void> {
  const db = await openQueue();
  const key = await getSetting(db, "key");
  if (!key) return;
  const sum = await runQueue(db, makeFetchTransport(self.location.origin, key, (u, i) => fetch(u, i)), { force: true });
  for (const c of await self.clients.matchAll()) c.postMessage("queue-changed");
  if (sum.offline || sum.waiting) throw new Error("retry later"); // 실패로 알려 브라우저가 나중에 다시 부르게 함
}

self.addEventListener("sync", (e: any) => {
  if (e.tag === "sgr-upload") e.waitUntil(backgroundUpload());
});
