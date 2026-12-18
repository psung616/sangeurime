import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
// @ts-ignore 빌드 스크립트는 일반 JS
import { CONTACT_PLACEHOLDER, readEnvValue, runBuild } from "../scripts/build.mjs";
import { OPTIONAL_CONSENT_ITEMS, REQUIRED_CONSENT_ITEMS } from "../src/shared/protocol.ts";

const ROOT = resolve(import.meta.dirname, "..");

async function buildWith(envText: string | null) {
  const dir = mkdtempSync(join(tmpdir(), "sgr-build-"));
  const envPath = join(dir, ".env");
  if (envText !== null) writeFileSync(envPath, envText);
  const out = join(dir, "out");
  await runBuild({ outDir: out, envPath, quiet: true });
  return { dir, out, read: (f: string) => readFileSync(join(out, f), "utf8") };
}

test("연락처: .env 값이 있으면 dist에만 들어가고, 없으면 [운영자 연락처]", async () => {
  const a = await buildWith("OTHER=1\nSANGEURIME_CONTACT_EMAIL=contact-test@example.invalid\n");
  for (const page of ["index.html", "privacy.html"]) {
    assert.match(a.read(page), /mailto:contact-test@example\.invalid/);
    assert.ok(!a.read(page).includes("{{CONTACT_EMAIL}}"));
  }
  rmSync(a.dir, { recursive: true, force: true });
  const b = await buildWith(null);
  assert.ok(b.read("index.html").includes(CONTACT_PLACEHOLDER));
  rmSync(b.dir, { recursive: true, force: true });
  const c = await buildWith("SANGEURIME_CONTACT_EMAIL=<script>\n");
  assert.ok(!c.read("index.html").includes("<script>\n"), "이메일 모양이 아니면 넣지 않음");
  rmSync(c.dir, { recursive: true, force: true });
});

test("동의 화면: 체크 항목 5개가 약속(protocol)과 같고, henry 필수 문구가 다 있음", async () => {
  const a = await buildWith(null);
  const html = a.read("index.html");
  const names = [...html.matchAll(/<input type="checkbox" name="([a-z0-9_]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(names, [...REQUIRED_CONSENT_ITEMS, ...OPTIONAL_CONSENT_ITEMS].sort());
  for (const phrase of [
    "개인정보 국외 이전", "만 14세 이상", "알아볼 수 있는 사람", "30일 안에 지웁니다", "5년", "7일 안에 지우고",
    "Cloudflare, Inc.", "(선택) 올리는 순간의 휴대폰 위치와 방향", "[운영자 이름]", "판 v1", "개인정보 안내",
    "수익을 낼 수 있는 앱", "철회 전에 학습된 모델은 그대로",
  ]) assert.ok(html.includes(phrase), phrase);
  const privacy = a.read("privacy.html");
  for (const phrase of ["수탁자", "Cloudflare, Inc.", "철회하시면", "7일 안에", "국외 이전"]) assert.ok(privacy.includes(phrase), phrase);
  // 선택 항목 체크박스는 기본 꺼짐 (checked 없음)
  assert.ok(!/name="live_location"[^>]*checked/.test(html));
  assert.ok(a.read("sw.js").includes("sgr-shell-"));
  assert.ok(a.read("app.js").length > 1000);
  rmSync(a.dir, { recursive: true, force: true });
});

test("저장소에 올라가는 파일에 실제 연락처 이메일이 없음", () => {
  const real = readEnvValue(resolve(ROOT, "..", "..", ".env"), "SANGEURIME_CONTACT_EMAIL");
  const src = readFileSync(join(ROOT, "src", "consent", "consent-v1.html"), "utf8");
  assert.ok(src.includes("{{CONTACT_EMAIL}}"));
  if (!real) return; // .env 없는 환경
  const skip = new Set(["node_modules", "dist", ".wrangler"]);
  const walk = (d: string): string[] => readdirSync(d).flatMap((n) => {
    if (skip.has(n) || n.startsWith(".dev.vars")) return [];
    const p = join(d, n);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
  for (const f of walk(ROOT)) {
    if (/\.(png|jpg)$/i.test(f)) continue;
    assert.ok(!readFileSync(f, "utf8").includes(real), `실제 이메일이 들어 있음: ${f}`);
  }
});

// 노트북 시험(2026-12-18): 서비스 워커가 기억한 옛 app.js가 돌아 고친 코드가 안 쓰인 문제의 재발 방지
test("화면 파일 주소에 판 번호가 붙고, 서비스 워커 보관 목록도 같은 주소", async () => {
  const a = await buildWith(null);
  const html = a.read("index.html");
  const m = html.match(/src="\/app\.js\?v=([0-9a-f]{12})"/);
  assert.ok(m, "app.js 주소에 ?v= 판 번호");
  assert.ok(html.includes(`href="/styles.css?v=${m![1]}"`));
  assert.ok(a.read("privacy.html").includes(`href="/styles.css?v=${m![1]}"`));
  assert.ok(a.read("sw.js").includes(`/app.js?v=${m![1]}`), "서비스 워커가 같은 주소를 보관");
  rmSync(a.dir, { recursive: true, force: true });
});
