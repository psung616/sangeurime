"""노트북이 수집 웹페이지(Worker)에서 새 사진을 받아 수집함에 넣습니다 (PLAN.md 7절).

순서: /admin/list → 사진, 메타데이터 받기 → SHA-256 다시 계산(다르면 버림) →
<root>/inbox/collect_web/<photo_id>.<확장자> (바이트 그대로) → 출처 목록 1줄(pipeline.manifest.validate_row 통과한 것만)
→ 위치 파일 → (있으면) 폰 방향 파일 → 처리 기록.

- v0은 --root 로 정한 폴더에만 씁니다. 실제 data/ 에 쓰는 것은 theo와 형식을 맞춘 뒤(PLAN.md 7절 질문)
- 화면에는 장수와 크기만 냅니다. 좌표, 키, 메모는 출력하지 않습니다
- 클라우드 사본은 지우지 않습니다 (삭제는 대표님 승인 사항)
- 표준 라이브러리 + Pillow(.venv에 있음)만 씀

  .venv/Scripts/python web/collect/tools/pull_inbox.py --root <시험 폴더> --base-url http://127.0.0.1:8787 \
      --dev-keys web/collect/.dev.vars.keys.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from pipeline.manifest import COLUMNS, decide_use, validate_row  # noqa: E402  (읽기만, pipeline/ 은 고치지 않음)

SOURCE = "collect_web"
LOC_COLUMNS = ["photo_id", "lat", "lon", "alt_m", "accuracy_m", "loc_source", "captured_at"]
# theo와 정할 제안 형식 (PLAN.md 7절 질문 2)
SENSOR_COLUMNS = ["photo_id", "heading_deg", "heading_accuracy_deg", "beta_deg", "gamma_deg", "sensor_source",
                  "sensor_at", "taken_at", "upload_at", "taken_to_upload_s"]
LOG_HEADER = "date,step,count,seconds,bytes,note\n"
EXT_OK = {"jpg", "jpeg", "heic", "heif", "png", "webp"}


class Client(Protocol):
    def get_json(self, path: str) -> Any: ...
    def get_bytes(self, path: str) -> bytes: ...


class HttpClient:
    """Worker 관리자 주소 호출. 키는 머리글로만 보내고 출력하지 않음."""

    def __init__(self, base_url: str, admin_key: str, timeout: float = 600.0):
        self.base = base_url.rstrip("/")
        self._auth = {"Authorization": f"Bearer {admin_key}", "User-Agent": "sangeurime-pull/0"}
        self.timeout = timeout

    def _get(self, path: str) -> bytes:
        req = urllib.request.Request(self.base + path, headers=self._auth)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"서버 응답 {e.code} ({path.split('?')[0].rsplit('/', 1)[0]})") from None

    def get_json(self, path: str) -> Any:
        return json.loads(self._get(path).decode("utf-8"))

    def get_bytes(self, path: str) -> bytes:
        return self._get(path)


# ---------- EXIF (노트북이 원본에서 다시 읽음) ----------
def _ratio(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return float("nan")


def read_exif_location(path: Path) -> dict | None:
    """원본 EXIF의 위치. 없거나 못 읽으면 None. 값은 호출한 쪽이 파일에만 씀."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            exif = im.getexif()
            gps = exif.get_ifd(0x8825)
            sub = exif.get_ifd(0x8769)
    except Exception:
        return None
    if not gps or 2 not in gps or 4 not in gps:
        return None

    def dms(t: Any) -> float:
        d, m, s = (_ratio(x) for x in t)
        return d + m / 60 + s / 3600

    lat, lon = dms(gps[2]), dms(gps[4])
    if str(gps.get(1, "N")).upper().startswith("S"):
        lat = -lat
    if str(gps.get(3, "E")).upper().startswith("W"):
        lon = -lon
    if not (abs(lat) <= 90 and abs(lon) <= 180) or (lat == 0 and lon == 0):
        return None
    alt = _ratio(gps[6]) if 6 in gps else None
    if alt is not None and gps.get(5) in (1, b"\x01"):
        alt = -alt
    acc = _ratio(gps[31]) if 31 in gps else None
    taken = sub.get(0x9003) if sub else None
    captured = ""
    if isinstance(taken, str):
        try:
            captured = datetime.strptime(taken.strip("\x00 "), "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            captured = ""
    return {"lat": round(lat, 7), "lon": round(lon, 7),
            "alt_m": "" if alt is None or alt != alt else round(alt, 1),
            "accuracy_m": "" if acc is None or acc != acc else round(acc, 1),
            "captured_at": captured}


# ---------- 줄 만들기 ----------
def manifest_row(photo_id: str, meta: dict, today: str) -> dict:
    return {
        "photo_id": photo_id, "source": SOURCE, "source_url": "", "author": str(meta.get("key_id", "")),
        "license": "CONSENT", "license_url": "", "retrieved": today, "modified": "no",
        "use": decide_use("CONSENT"), "face_check": "unchecked", "mountain_group": "", "split": "inbox", "note": "",
    }


def location_row(photo_id: str, exif_loc: dict | None, meta: dict) -> dict | None:
    if exif_loc:
        return {"photo_id": photo_id, **{k: exif_loc[k] for k in ("lat", "lon", "alt_m", "accuracy_m", "captured_at")},
                "loc_source": "exif"}
    consent = (meta.get("consent") or {}).get("items") or {}
    loc = ((meta.get("live") or {}).get("location"))
    if consent.get("live_location") is True and isinstance(loc, dict) and "lat" in loc and "lon" in loc:
        return {"photo_id": photo_id, "lat": loc["lat"], "lon": loc["lon"],
                "alt_m": "" if loc.get("alt_m") is None else loc["alt_m"],
                "accuracy_m": "" if loc.get("accuracy_m") is None else loc["accuracy_m"],
                "loc_source": "upload", "captured_at": loc.get("at", "")}
    return None


def _parse_iso(s: Any) -> datetime | None:
    if not isinstance(s, str) or not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def sensor_row(photo_id: str, meta: dict) -> dict | None:
    consent = (meta.get("consent") or {}).get("items") or {}
    o = (meta.get("live") or {}).get("orientation")
    if consent.get("live_location") is not True or not isinstance(o, dict):
        return None
    taken = (meta.get("exif") or {}).get("taken_at")
    up = meta.get("upload_at")
    t1, t2 = _parse_iso(taken), _parse_iso(up)
    diff = "" if not (t1 and t2) else round((t2 - t1).total_seconds())
    blank = lambda v: "" if v is None else v  # noqa: E731
    return {"photo_id": photo_id, "heading_deg": blank(o.get("heading_deg")),
            "heading_accuracy_deg": blank(o.get("heading_accuracy_deg")), "beta_deg": blank(o.get("beta_deg")),
            "gamma_deg": blank(o.get("gamma_deg")), "sensor_source": o.get("source", ""), "sensor_at": o.get("at", ""),
            "taken_at": taken or "", "upload_at": up or "", "taken_to_upload_s": diff}


# ---------- 파일 쓰기 ----------
def _existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r.get("photo_id", "") for r in csv.DictReader(f)}


def _append_csv(path: Path, columns: list[str], row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="raise")
        if new:
            w.writeheader()
        w.writerow(row)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def pull(client: Client, root: Path, today: str | None = None, clock: Callable[[], float] = time.monotonic) -> dict:
    """새 사진을 받아 root 아래에 씁니다. 장수, 크기만 담은 요약을 돌려줌."""
    t0 = clock()
    today = today or date.today().isoformat()
    paths = {
        "inbox": root / "inbox" / SOURCE,
        "manifest": root / "manifest" / "photos.csv",
        "locations": root / "private" / "locations.csv",
        "sensors": root / "private" / "phone_sensors.csv",
        "meta": root / "private" / "collect_web_meta",
        "state": root / "pipeline" / "collect_web_pull_state.json",
        "log": root / "pipeline" / "log.csv",
    }
    state = json.loads(paths["state"].read_text(encoding="utf-8")) if paths["state"].exists() else {}
    since = state.get("since", "")
    known = _existing_ids(paths["manifest"])
    s = {"listed": 0, "saved": 0, "bytes": 0, "already": 0, "bad_hash": 0, "no_meta": 0, "manifest_rejected": 0,
         "with_exif_location": 0, "with_upload_location": 0, "no_location": 0, "with_sensors": 0, "unreadable_exif": 0}
    newest = since
    cursor = None
    while True:
        q = {"since": since} if since else {}
        if cursor:
            q["cursor"] = cursor
        page = client.get_json("/admin/list" + ("?" + urllib.parse.urlencode(q) if q else ""))
        for item in page.get("items", []):
            s["listed"] += 1
            pid, ext = str(item.get("photo_id", "")), str(item.get("ext", ""))
            if len(pid) != 64 or ext not in EXT_OK:
                continue
            if item.get("uploaded", "") > newest:
                newest = item["uploaded"]
            if pid in known:
                s["already"] += 1
                continue
            try:
                meta = client.get_json(f"/admin/meta/{pid}")
            except RuntimeError:
                s["no_meta"] += 1
                continue
            data = client.get_bytes(f"/admin/photo/{pid}.{ext}")
            if hashlib.sha256(data).hexdigest() != pid:
                s["bad_hash"] += 1
                continue
            row = manifest_row(pid, meta, today)
            if validate_row(row):
                s["manifest_rejected"] += 1
                continue
            dest = paths["inbox"] / f"{pid}.{ext}"
            _atomic_write(dest, data)
            _atomic_write(paths["meta"] / f"{pid}.json", json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"))
            exif_loc = read_exif_location(dest)
            if exif_loc is None and ext in ("heic", "heif"):
                s["unreadable_exif"] += 1  # Pillow가 HEIC를 못 읽음 (theo 질문 5)
            loc = location_row(pid, exif_loc, meta)
            if loc:
                _append_csv(paths["locations"], LOC_COLUMNS, loc)
                s["with_exif_location" if loc["loc_source"] == "exif" else "with_upload_location"] += 1
            else:
                s["no_location"] += 1
            sens = sensor_row(pid, meta)
            if sens:
                _append_csv(paths["sensors"], SENSOR_COLUMNS, sens)
                s["with_sensors"] += 1
            # 출처 목록은 마지막에 (중간에 멈추면 다음에 다시 받음)
            _append_csv(paths["manifest"], COLUMNS, row)
            known.add(pid)
            s["saved"] += 1
            s["bytes"] += len(data)
        cursor = page.get("cursor")
        if not page.get("truncated") or not cursor:
            break
    if newest and newest != since:
        _atomic_write(paths["state"], json.dumps({"since": newest}).encode("utf-8"))
    s["seconds"] = round(clock() - t0, 2)
    paths["log"].parent.mkdir(parents=True, exist_ok=True)
    new = not paths["log"].exists()
    with paths["log"].open("a", encoding="utf-8") as f:
        if new:
            f.write(LOG_HEADER)
        f.write(f"{today},collect_web_pull,{s['saved']},{s['seconds']},{s['bytes']},"
                f"already={s['already']} bad_hash={s['bad_hash']} rejected={s['manifest_rejected']}\n")
    return s


def load_admin_key(args: argparse.Namespace) -> str:
    if args.dev_keys:
        return json.loads(Path(args.dev_keys).read_text(encoding="utf-8"))["admin"]
    env = os.environ.get("SANGEURIME_COLLECT_ADMIN_KEY")
    if env:
        return env.strip()
    return Path(args.admin_key_file).read_text(encoding="utf-8").strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True, help="쓸 폴더 (v0은 시험 폴더만)")
    ap.add_argument("--base-url", default="http://127.0.0.1:8787")
    ap.add_argument("--admin-key-file", default=str(REPO / "data" / "private" / "collect_keys" / "admin_key.txt"))
    ap.add_argument("--dev-keys", help="노트북 시험용 가짜 키 파일 (.dev.vars.keys.json)")
    args = ap.parse_args(argv)
    try:
        s = pull(HttpClient(args.base_url, load_admin_key(args)), args.root)
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    mb = s["bytes"] / 1_000_000
    print(f"받음 {s['saved']}장 ({mb:.1f}MB), 이미 있음 {s['already']}, 해시 다름 {s['bad_hash']}, "
          f"목록 검사 탈락 {s['manifest_rejected']}, 메타데이터 없음 {s['no_meta']}")
    print(f"위치: EXIF {s['with_exif_location']}, 업로드 순간 {s['with_upload_location']}, 없음 {s['no_location']} / "
          f"폰 방향 {s['with_sensors']} / HEIC 못 읽음 {s['unreadable_exif']} / {s['seconds']}초")
    return 0 if s["bad_hash"] == 0 and s["manifest_rejected"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
