// 수집 웹페이지 Worker: 접속 키 확인(해시만 보관), 메타데이터(동의 기록) 저장, 사진을 R2에 저장,
// 노트북 전용 관리자 주소. 정적 파일(PWA)은 wrangler assets가 제공합니다.
//
// 지키는 것
// - 접속 키는 저장하지 않고 SHA-256 해시만 비교합니다 (KEY_HASHES, ADMIN_KEY_HASH 비밀값)
// - 키, 메타데이터(좌표 포함)를 로그로 내지 않습니다. console.* 를 쓰지 않습니다
// - 메타데이터(동의 기록)가 먼저 저장되어야 사진을 받습니다
import { MAX_BYTES, isSha256Hex, validateMeta } from "../shared/protocol.ts";

export interface Env {
  BUCKET: R2Bucket;
  ASSETS?: Fetcher;
  /** JSON: {"u01": "<sha256 hex>", ...} */
  KEY_HASHES?: string;
  /** 관리자(노트북 pull) 키의 sha256 hex */
  ADMIN_KEY_HASH?: string;
  /** "1"이면 시험용 실패 흉내(x-test-fail 머리글)를 받음. .dev.vars 에서만 켬 */
  DEV_TEST_HOOKS?: string;
}

const META_MAX_BYTES = 64 * 1024;
const KEY_RE = /^[A-Za-z0-9_-]{32,128}$/;
const BAD_AUTH_LIMIT = 10; // 분당 틀린 키 허용 횟수 (IP별, 이 isolate 안에서만. 배포 시 Rate Limiting 바인딩 검토)
const BAD_AUTH_WINDOW_MS = 60_000;

const badAuth = new Map<string, { n: number; t: number }>();
export function _resetRateLimit(): void {
  badAuth.clear();
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
    },
  });
}

const enc = new TextEncoder();
export async function sha256Hex(s: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", enc.encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

function clientIp(req: Request): string {
  return req.headers.get("cf-connecting-ip") ?? "local";
}

function rateLimited(ip: string, now: number): boolean {
  const r = badAuth.get(ip);
  if (!r || now - r.t > BAD_AUTH_WINDOW_MS) return false;
  return r.n >= BAD_AUTH_LIMIT;
}
function noteBadAuth(ip: string, now: number): void {
  const r = badAuth.get(ip);
  if (!r || now - r.t > BAD_AUTH_WINDOW_MS) badAuth.set(ip, { n: 1, t: now });
  else r.n++;
}

function bearer(req: Request): string | null {
  const h = req.headers.get("authorization") ?? "";
  const m = /^Bearer\s+(\S+)$/.exec(h);
  return m && KEY_RE.test(m[1]!) ? m[1]! : null;
}

function parseHashes(env: Env): Record<string, string> {
  try {
    const o = JSON.parse(env.KEY_HASHES ?? "{}");
    return o && typeof o === "object" ? o : {};
  } catch {
    return {};
  }
}

/** 올리는 사람 키 확인 → 키 ID. 틀리면 null */
async function userKeyId(req: Request, env: Env): Promise<string | null> {
  const key = bearer(req);
  if (!key) return null;
  const h = await sha256Hex(key);
  let found: string | null = null;
  for (const [id, hash] of Object.entries(parseHashes(env))) {
    if (typeof hash === "string" && safeEqual(h, hash.toLowerCase())) found = id;
  }
  return found;
}

async function isAdmin(req: Request, env: Env): Promise<boolean> {
  const key = bearer(req);
  if (!key || !env.ADMIN_KEY_HASH) return false;
  return safeEqual(await sha256Hex(key), env.ADMIN_KEY_HASH.toLowerCase());
}

const metaKey = (id: string) => `meta/${id}.json`;
const photoKey = (id: string, ext: string) => `photos/${id}.${ext}`;

async function readMeta(env: Env, id: string): Promise<Record<string, any> | null> {
  const o = await env.BUCKET.get(metaKey(id));
  if (!o) return null;
  try {
    return (await o.json()) as Record<string, any>;
  } catch {
    return null;
  }
}

async function readLimited(req: Request, max: number): Promise<string | null> {
  const len = Number(req.headers.get("content-length") ?? "0");
  if (len > max) return null;
  const buf = await req.arrayBuffer();
  if (buf.byteLength > max) return null;
  return new TextDecoder().decode(buf);
}

async function testHook(req: Request, env: Env): Promise<Response | null> {
  if (env.DEV_TEST_HOOKS !== "1") return null;
  const f = req.headers.get("x-test-fail");
  if (!f) return null;
  if (f === "500" || f === "503") return json({ error: "test_fail" }, Number(f));
  const m = /^delay:(\d{1,5})$/.exec(f);
  if (m) await new Promise((r) => setTimeout(r, Number(m[1])));
  return null;
}

async function handleApi(req: Request, env: Env, url: URL): Promise<Response> {
  const now = Date.now();
  const ip = clientIp(req);
  if (rateLimited(ip, now)) return json({ error: "too_many_attempts" }, 429);
  const keyId = await userKeyId(req, env);
  if (!keyId) {
    noteBadAuth(ip, now);
    return json({ error: "bad_key" }, 401);
  }
  const hooked = await testHook(req, env);
  if (hooked) return hooked;

  const parts = url.pathname.split("/").filter(Boolean); // ["api", ...]
  if (parts[1] === "ping" && req.method === "GET") return json({ ok: true, key_id: keyId });

  const id = parts[2] ?? "";
  if (parts.length !== 3 || !isSha256Hex(id)) return json({ error: "not_found" }, 404);

  // 사진 상태: 이미 있는지 (중복 업로드 방지, 폰 사본 정리 전 확인)
  if (parts[1] === "photo" && req.method === "GET") {
    const meta = await readMeta(env, id);
    if (!meta) return json({ meta: false, photo: false });
    const head = await env.BUCKET.head(photoKey(id, meta.ext));
    return json({ meta: true, photo: head !== null });
  }

  // 1단계: 메타데이터(동의 기록 포함) 저장
  if (parts[1] === "meta" && req.method === "POST") {
    const text = await readLimited(req, META_MAX_BYTES);
    if (text === null) return json({ error: "meta_too_large" }, 413);
    let meta: unknown;
    try {
      meta = JSON.parse(text);
    } catch {
      return json({ error: "bad_json" }, 400);
    }
    const errors = validateMeta(meta, id);
    if (errors.length) return json({ error: "bad_meta", fields: errors }, 400);
    const existing = await env.BUCKET.head(metaKey(id));
    if (existing) return json({ ok: true, dup: true });
    const stored = { ...(meta as object), key_id: keyId, received_at: new Date(now).toISOString() };
    await env.BUCKET.put(metaKey(id), JSON.stringify(stored), {
      httpMetadata: { contentType: "application/json" },
      customMetadata: { key_id: keyId },
    });
    return json({ ok: true, dup: false });
  }

  // 2단계: 사진 원본 (바이트 그대로). R2가 sha256을 확인해 다르면 거부
  if (parts[1] === "photo" && req.method === "PUT") {
    const lenHeader = req.headers.get("content-length");
    const len = lenHeader === null ? NaN : Number(lenHeader);
    if (!Number.isFinite(len) || len <= 0) return json({ error: "length_required" }, 411);
    if (len > MAX_BYTES) return json({ error: "too_large", max: MAX_BYTES }, 413);
    const meta = await readMeta(env, id);
    if (!meta) return json({ error: "meta_first" }, 409);
    if (meta.size !== len) return json({ error: "size_mismatch" }, 400);
    const pk = photoKey(id, meta.ext);
    if (await env.BUCKET.head(pk)) return json({ ok: true, dup: true });
    if (!req.body) return json({ error: "no_body" }, 400);
    try {
      await env.BUCKET.put(pk, req.body, {
        sha256: id,
        httpMetadata: { contentType: typeof meta.mime === "string" ? meta.mime : "application/octet-stream" },
        customMetadata: { key_id: keyId },
      });
    } catch {
      // 체크섬 불일치 또는 전송 중 끊김
      return json({ error: "checksum_or_transfer" }, 400);
    }
    return json({ ok: true, dup: false });
  }
  return json({ error: "not_found" }, 404);
}

async function handleAdmin(req: Request, env: Env, url: URL): Promise<Response> {
  const now = Date.now();
  const ip = clientIp(req);
  if (rateLimited(ip, now)) return json({ error: "too_many_attempts" }, 429);
  if (!(await isAdmin(req, env))) {
    noteBadAuth(ip, now);
    return json({ error: "bad_key" }, 401);
  }
  if (req.method !== "GET") return json({ error: "method" }, 405);
  const parts = url.pathname.split("/").filter(Boolean); // ["admin", ...]

  if (parts[1] === "list" && parts.length === 2) {
    const since = url.searchParams.get("since");
    const sinceMs = since ? Date.parse(since) : 0;
    if (Number.isNaN(sinceMs)) return json({ error: "bad_since" }, 400);
    const cursor = url.searchParams.get("cursor") ?? undefined;
    const listed = await env.BUCKET.list({ prefix: "photos/", cursor, limit: 500 });
    const items = [];
    for (const o of listed.objects) {
      const m = /^photos\/([0-9a-f]{64})\.([a-z]+)$/.exec(o.key);
      if (!m) continue;
      if (o.uploaded.getTime() <= sinceMs) continue;
      items.push({ photo_id: m[1], ext: m[2], size: o.size, uploaded: o.uploaded.toISOString() });
    }
    return json({ items, truncated: listed.truncated, cursor: listed.truncated ? listed.cursor : null });
  }

  if (parts[1] === "meta" && parts.length === 3 && isSha256Hex(parts[2])) {
    const o = await env.BUCKET.get(metaKey(parts[2]));
    if (!o) return json({ error: "not_found" }, 404);
    return new Response(o.body, { headers: { "content-type": "application/json", "cache-control": "no-store" } });
  }

  if (parts[1] === "photo" && parts.length === 3) {
    const m = /^([0-9a-f]{64})\.([a-z]{2,5})$/.exec(parts[2] ?? "");
    if (!m) return json({ error: "not_found" }, 404);
    const o = await env.BUCKET.get(photoKey(m[1]!, m[2]!));
    if (!o) return json({ error: "not_found" }, 404);
    return new Response(o.body, {
      headers: {
        "content-type": "application/octet-stream",
        "content-length": String(o.size),
        "cache-control": "no-store",
      },
    });
  }
  return json({ error: "not_found" }, 404);
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const url = new URL(req.url);
    if (url.pathname.startsWith("/api/")) {
      // 노트북 시험 때만: 누가 보냈는지(페이지 탭/서비스 워커) 기록. 키, 좌표는 찍지 않음
      if (env.DEV_TEST_HOOKS === "1") console.log(`[sender] ${req.method} ${url.pathname.slice(0, 20)} ${(req.headers.get("x-sgr-sender") ?? "?").slice(0, 24)}`);
      return handleApi(req, env, url);
    }
    if (url.pathname.startsWith("/admin/")) return handleAdmin(req, env, url);
    if (env.ASSETS) return env.ASSETS.fetch(req);
    return new Response("not found", { status: 404 });
  },
};
