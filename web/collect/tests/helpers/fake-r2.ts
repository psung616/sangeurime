// 테스트용 R2 흉내 (메모리). sha256 옵션이 있으면 실제 R2처럼 내용과 비교해 다르면 오류.
import { createHash } from "node:crypto";

interface Obj { data: Uint8Array; uploaded: Date; httpMetadata?: unknown; customMetadata?: Record<string, string> }

async function toBytes(v: unknown): Promise<Uint8Array> {
  if (typeof v === "string") return new TextEncoder().encode(v);
  if (v instanceof Uint8Array) return v;
  if (v instanceof ArrayBuffer) return new Uint8Array(v);
  if (v instanceof Blob) return new Uint8Array(await v.arrayBuffer());
  if (v && typeof (v as ReadableStream).getReader === "function") return new Uint8Array(await new Response(v as ReadableStream).arrayBuffer());
  throw new Error("unsupported body");
}

function view(key: string, o: Obj) {
  return {
    key, size: o.data.byteLength, uploaded: o.uploaded, customMetadata: o.customMetadata, httpMetadata: o.httpMetadata,
    get body() { return new Response(o.data).body; },
    json: async () => JSON.parse(new TextDecoder().decode(o.data)),
    text: async () => new TextDecoder().decode(o.data),
    arrayBuffer: async () => o.data.slice().buffer,
  };
}

export class FakeR2 {
  objects = new Map<string, Obj>();
  puts = 0;
  clock = () => new Date();
  async head(key: string) {
    const o = this.objects.get(key);
    return o ? view(key, o) : null;
  }
  async get(key: string) {
    return this.head(key);
  }
  async put(key: string, value: unknown, opts: { sha256?: string; httpMetadata?: unknown; customMetadata?: Record<string, string> } = {}) {
    const data = await toBytes(value);
    if (opts.sha256) {
      const h = createHash("sha256").update(data).digest("hex");
      if (h !== opts.sha256) throw new Error("checksum mismatch");
    }
    this.puts++;
    const o = { data, uploaded: this.clock(), httpMetadata: opts.httpMetadata, customMetadata: opts.customMetadata };
    this.objects.set(key, o);
    return view(key, o);
  }
  async list(opts: { prefix?: string; cursor?: string; limit?: number } = {}) {
    const keys = [...this.objects.keys()].filter((k) => k.startsWith(opts.prefix ?? "")).sort();
    const start = opts.cursor ? Number(opts.cursor) : 0;
    const limit = opts.limit ?? 1000;
    const page = keys.slice(start, start + limit);
    const truncated = start + limit < keys.length;
    return { objects: page.map((k) => view(k, this.objects.get(k)!)), truncated, cursor: truncated ? String(start + limit) : undefined };
  }
}
