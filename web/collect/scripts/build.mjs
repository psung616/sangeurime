// 빌드: src/ → dist/public/ (wrangler assets가 제공하는 폴더, git 제외)
// - esbuild(wrangler에 함께 들어 있음)로 app.js(모듈), sw.js(일반 스크립트) 묶기
// - public/ 복사, 동의문 넣기, {{CONTACT_EMAIL}} 바꾸기
// 연락처 이메일은 저장소 맨 위 .env 의 SANGEURIME_CONTACT_EMAIL 에서만 읽고 dist/ 에만 씁니다. 화면에 출력하지 않습니다.
import { build } from "esbuild";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const CONTACT_PLACEHOLDER = "[운영자 연락처]";

export function readEnvValue(envPath, name) {
  if (!existsSync(envPath)) return null;
  for (const line of readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const m = /^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/.exec(line);
    if (m && m[1] === name) {
      const v = m[2].replace(/^(['"])(.*)\1$/, "$2").trim();
      return v || null;
    }
  }
  return null;
}

const EMAIL_RE = /^[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']+$/;
function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** 연락처 칸: 이메일이 있으면 mailto 링크, 없으면 [운영자 연락처] */
export function contactHtml(email) {
  if (email && EMAIL_RE.test(email)) {
    const e = escapeHtml(email);
    return `<a href="mailto:${e}">${e}</a>`;
  }
  return CONTACT_PLACEHOLDER;
}

function walk(dir) {
  const out = [];
  for (const n of readdirSync(dir)) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) out.push(...walk(p));
    else out.push(p);
  }
  return out;
}

export async function runBuild({ outDir = join(ROOT, "dist", "public"), envPath = resolve(ROOT, "..", "..", ".env"), quiet = false } = {}) {
  rmSync(outDir, { recursive: true, force: true });
  mkdirSync(outDir, { recursive: true });
  cpSync(join(ROOT, "public"), outDir, { recursive: true });

  // 판 번호 = 소스 내용 해시 (서비스 워커 캐시 이름, 화면 파일 주소의 ?v=)
  const h = createHash("sha256");
  for (const f of [...walk(join(ROOT, "src")), ...walk(join(ROOT, "public"))].sort()) h.update(readFileSync(f));
  const version = h.digest("hex").slice(0, 12);

  const consent = readFileSync(join(ROOT, "src", "consent", "consent-v1.html"), "utf8")
    .replace(/<!--[\s\S]*?-->\s*/, "") // 머리 주석(개발 메모)은 빼기
    .replaceAll("{{CONTACT_EMAIL}}", contactHtml(readEnvValue(envPath, "SANGEURIME_CONTACT_EMAIL")));
  for (const page of ["index.html", "privacy.html"]) {
    const p = join(outDir, page);
    // 화면(HTML)은 늘 새로 받으므로, 그 안의 JS/CSS 주소에 판 번호를 붙여 옛 캐시를 쓰지 않게 함
    // (노트북 시험 2026-12-18: 고친 app.js 대신 서비스 워커가 기억한 옛 app.js가 돈 문제)
    writeFileSync(p, readFileSync(p, "utf8").replace("<!--CONSENT_TEXT-->", consent)
      .replaceAll('src="/app.js"', `src="/app.js?v=${version}"`)
      .replaceAll('href="/styles.css"', `href="/styles.css?v=${version}"`));
  }

  const common = { bundle: true, minify: true, sourcemap: false, legalComments: "none", target: ["safari15", "chrome100"], logLevel: quiet ? "silent" : "warning" };
  await build({ ...common, entryPoints: [join(ROOT, "src", "client", "main.ts")], outfile: join(outDir, "app.js"), format: "esm",
    define: { __APP_VERSION__: JSON.stringify(version) } });

  const shell = ["/", "/privacy", `/app.js?v=${version}`, `/styles.css?v=${version}`, "/manifest.webmanifest",
    ...walk(join(outDir, "icons")).map((f) => "/" + relative(outDir, f).replaceAll("\\", "/"))];
  await build({ ...common, entryPoints: [join(ROOT, "src", "sw", "sw.ts")], outfile: join(outDir, "sw.js"), format: "iife",
    define: { __APP_VERSION__: JSON.stringify(version), __SHELL__: JSON.stringify(shell) } });

  if (!quiet) console.log(`빌드 완료: ${relative(ROOT, outDir)} (판 ${version})`);
  return { outDir, version };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await runBuild();
}
