"""승인된 내려받기 계획안대로 썸네일을 받습니다 (D-023). 이어받기 가능.

    .venv/Scripts/python -m pipeline.download --plan data/inbox/_candidates/download_plan_A_basic.jsonl

- 위키미디어: 1920 px 표준 썸네일. Mapillary: thumb_2048_url
- 동시 연결 최대 2, 전체 1초에 2장 이하, 약 10 Mbps 이하, 429/503이면 Retry-After만큼 쉼,
  같은 파일은 1번만 다시, 연달아 3번 실패하면 모두 멈춤 (계획 4.1)
- 상한: 장수 MAX_PHOTOS, 크기 MAX_MB. 넘으려 하면 멈춤
- 저장: 학습·검증은 data/inbox/<source>/<photo_id>.jpg, 평가는 data/eval_private/inbox/<source>/<photo_id>.jpg
  (평가 사진은 eval/README.md 1절대로 data/eval_private/ 아래에만)
- 받은 기록: data/pipeline/download_state.jsonl (이어받기용, 좌표 없음)
- 토큰은 Mapillary API 요청 머리글에만 넣고, 사진 서버(CDN)에는 보내지 않습니다
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from pipeline import candidates as C

DATA = C.DATA
STATE_FILE = DATA / "pipeline" / "download_state.jsonl"
MAX_PHOTOS = 850
MAX_MB = 900.0
WORKERS = 2
MIN_INTERVAL = 0.5        # 초. 전체 1초에 2장 이하
MAX_RATE = 1.2e6          # 바이트/초 (약 10 Mbps)
LOG_EVERY = 60.0


def dest_dir(split: str, source: str) -> Path:
    base = DATA / "eval_private" / "inbox" if split == "eval" else DATA / "inbox"
    return base / source


def key_of(item: dict) -> str:
    return f"wikimedia:{item['pageid']}" if item["source"] == "wikimedia" else f"mapillary:{item['id']}"


def load_state(path: Path = STATE_FILE) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if Path(r["path"]).exists():
                    done[r["key"]] = r
    return done


def is_jpeg(data: bytes) -> bool:
    if not data.startswith(b"\xff\xd8"):
        return False
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 썸네일 주소 얻기 (API, 한 번에 하나)
# ---------------------------------------------------------------------------
def wiki_thumb_urls(client: C.Client, pageids: list[int]) -> dict[int, dict]:
    out = {}
    for i in range(0, len(pageids), 50):
        chunk = pageids[i:i + 50]
        params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
                  "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": str(C.THUMB_WIDTH),
                  "pageids": "|".join(str(x) for x in chunk)}
        data = client.get("wikimedia", C.COMMONS_API, params=params)
        for p in (data.get("query") or {}).get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]
            url = ii.get("thumburl") or ii.get("url")
            if url:
                out[p["pageid"]] = {"url": url, "title": p.get("title")}
    return out


def mly_thumb_urls(client: C.Client, token: str, ids: list[str]) -> dict[str, str]:
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        params = {"image_ids": ",".join(chunk), "fields": "id,thumb_2048_url"}
        data = client.get("mapillary", C.MAPILLARY_API, params=params, headers=C.mly_headers(token),
                          delay=C.MLY_DELAY)
        for it in data.get("data") or []:
            if it.get("thumb_2048_url"):
                out[str(it["id"])] = it["thumb_2048_url"]
    return out


# ---------------------------------------------------------------------------
# 받기 (동시 2개)
# ---------------------------------------------------------------------------
class Downloader:
    def __init__(self, ua: str, progress: C.Progress, max_photos: int = MAX_PHOTOS, max_mb: float = MAX_MB,
                 already_n: int = 0, already_bytes: int = 0, session_factory=None, sleep=time.sleep):
        import requests
        self.ua = ua
        self.progress = progress
        self.max_photos = max_photos
        self.max_bytes = int(max_mb * 1e6)
        self.n = already_n
        self.bytes = already_bytes
        self.new_n = 0
        self.new_bytes = 0
        self.failed: list[str] = []
        self.fail_streak = 0
        self.stop = threading.Event()
        self.stop_reason = ""
        self.lock = threading.Lock()
        self.last_start = 0.0
        self.t0 = time.time()
        self.last_log = 0.0
        self.sleep = sleep
        self._tls = threading.local()
        self._factory = session_factory or (lambda: requests.Session())

    def _session(self):
        s = getattr(self._tls, "s", None)
        if s is None:
            s = self._factory()
            s.headers["User-Agent"] = self.ua
            self._tls.s = s
        return s

    def _pace(self) -> None:
        with self.lock:
            now = time.time()
            wait = max(MIN_INTERVAL - (now - self.last_start),
                       self.new_bytes / MAX_RATE - (now - self.t0))
            if wait > 0:
                self.sleep(wait)
            self.last_start = time.time()

    def _fail(self, key: str, why: str) -> None:
        with self.lock:
            self.fail_streak += 1
            self.progress.write(f"[download] 실패 {key} {why}, 연속 {self.fail_streak}")
            if self.fail_streak >= 3:
                self.stop_reason = f"연달아 3번 실패 ({why})"
                self.stop.set()

    def fetch(self, item: dict, url: str, on_saved) -> None:
        key = key_of(item)
        for attempt in range(2):
            if self.stop.is_set():
                return
            with self.lock:
                if self.n >= self.max_photos:
                    self.stop_reason = f"장수 상한 {self.max_photos}장"
                    self.stop.set()
                    return
                if self.bytes >= self.max_bytes:
                    self.stop_reason = f"크기 상한 {self.max_bytes / 1e6:.0f} MB"
                    self.stop.set()
                    return
            self._pace()
            try:
                r = self._session().get(url, timeout=120)
            except Exception as e:
                self._fail(key, f"network {type(e).__name__}")
                continue
            if r.status_code in (429, 503):
                ra = C._retry_after(r)
                self._fail(key, f"HTTP {r.status_code} (쉬기 {ra:.0f}s)")
                self.sleep(ra)
                continue
            if r.status_code != 200:
                self._fail(key, f"HTTP {r.status_code}")
                continue
            data = r.content or b""
            if not is_jpeg(data):
                self._fail(key, "JPEG 아님")
                continue
            pid = hashlib.sha256(data).hexdigest()
            d = dest_dir(item["split"], item["source"])
            d.mkdir(parents=True, exist_ok=True)
            path = d / f"{pid}.jpg"
            tmp = path.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(path)
            with self.lock:
                self.fail_streak = 0
                self.n += 1
                self.bytes += len(data)
                self.new_n += 1
                self.new_bytes += len(data)
                on_saved({"key": key, "photo_id": pid, "bytes": len(data), "path": str(path),
                          "source": item["source"], "split": item["split"], "group": item["group"],
                          "retrieved": datetime.now().strftime("%Y-%m-%d")})
                if time.time() - self.last_log >= LOG_EVERY:
                    self.last_log = time.time()
                    self.progress.write(self.status())
            return
        with self.lock:
            self.failed.append(key)

    def status(self) -> str:
        return (f"[download] 받은 사진 {self.n}장 ({self.bytes / 1e6:.1f} MB), 이번 실행 {self.new_n}장, "
                f"실패 {len(self.failed)}, {time.time() - self.t0:.0f}s")


def run(plan_path: Path, max_photos: int, max_mb: float) -> int:
    import requests

    env = C.load_env()
    progress = C.Progress()
    ua = C.user_agent(env.get("SANGEURIME_CONTACT_EMAIL", ""))
    plan = [json.loads(l) for l in Path(plan_path).read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(plan) > max_photos:
        progress.write(f"[download] 계획 {len(plan)}장이 상한 {max_photos}장보다 많아 시작하지 않음")
        return 3
    done = load_state()
    todo = [it for it in plan if key_of(it) not in done]
    progress.write(f"[download] 시작: 계획 {len(plan)}장, 이미 받음 {len(done)}장, 남음 {len(todo)}장")

    sess = requests.Session()
    sess.headers["User-Agent"] = ua
    client = C.Client(sess, C.Budget(max_calls=60, max_bytes=5 * 1024 * 1024), progress)
    urls: dict[str, str] = {}
    try:
        wiki_ids = [it["pageid"] for it in todo if it["source"] == "wikimedia"]
        for pid, v in wiki_thumb_urls(client, wiki_ids).items():
            urls[f"wikimedia:{pid}"] = v["url"]
        mly_ids = [it["id"] for it in todo if it["source"] == "mapillary"]
        if mly_ids:
            for iid, u in mly_thumb_urls(client, env.get("MAPILLARY_CLIENT_TOKEN", ""), mly_ids).items():
                urls[f"mapillary:{iid}"] = u
    except C.StopRun as e:
        progress.write(f"[download] 주소 조회 멈춤: {e}")
        return 3
    progress.write(f"[download] 썸네일 주소 {len(urls)}개 얻음 | {client.status()}")
    no_url = [key_of(it) for it in todo if key_of(it) not in urls]

    dl = Downloader(ua, progress, max_photos, max_mb, already_n=len(done),
                    already_bytes=sum(r["bytes"] for r in done.values()))
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state_f = STATE_FILE.open("a", encoding="utf-8")

    def on_saved(rec: dict) -> None:
        state_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        state_f.flush()

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for it in todo:
            k = key_of(it)
            if k in urls:
                ex.submit(dl.fetch, it, urls[k], on_saved)
    state_f.close()
    progress.write(dl.status() + (f" | 멈춤: {dl.stop_reason}" if dl.stop.is_set() else " | 끝"))
    summary = {"planned": len(plan), "received_total": dl.n, "bytes_total": dl.bytes,
               "this_run": dl.new_n, "this_run_bytes": dl.new_bytes, "failed": dl.failed, "no_url": no_url,
               "stopped": dl.stop_reason or None, "api_calls": client.budget.calls,
               "seconds": round(time.time() - dl.t0)}
    (DATA / "pipeline" / "download_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                             encoding="utf-8")
    new = not C.STEP_LOG.exists()
    with C.STEP_LOG.open("a", encoding="utf-8") as f:
        if new:
            f.write("date,step,count,seconds,bytes,note\n")
        f.write(f"{datetime.now():%Y-%m-%d},download,{dl.new_n},{summary['seconds']},{dl.new_bytes},"
                f"failed={len(dl.failed)} no_url={len(no_url)}{' stopped' if dl.stop_reason else ''}\n")
    return 0 if not dl.stop_reason and not dl.failed and not no_url else 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="승인된 계획안대로 썸네일 받기 (이어받기 가능)")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--max-photos", type=int, default=MAX_PHOTOS)
    ap.add_argument("--max-mb", type=float, default=MAX_MB)
    a = ap.parse_args(argv)
    rc = run(Path(a.plan), a.max_photos, a.max_mb)
    print("끝 (자세한 내용: data/pipeline/candidates_progress.log, data/pipeline/download_summary.json)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
