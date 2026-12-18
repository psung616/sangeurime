"""인터넷 사진 후보 목록 만들기 (메타데이터만, 사진 0장). D-020 (4), (5).

계획: pipeline/COLLECTION-PLAN.md 2.5, 3.3, 4절. 사진 파일과 썸네일은 받지 않습니다.

    .venv/Scripts/python -m pipeline.candidates --plan          # 산 묶음 확인만 (요청 0회)
    .venv/Scripts/python -m pipeline.candidates --run all       # 위키미디어 + Mapillary + 범위 밖 개수

지키는 것
- 좌표와 후보 목록은 data/inbox/_candidates/ 에만 씁니다. 화면과 진행 기록에는 묶음 이름과 개수만
- .env 의 연락처 이메일은 User-Agent 머리글에만, Mapillary 토큰은 Authorization 머리글에만 넣습니다.
  두 값은 화면, 기록, 파일 어디에도 쓰지 않습니다 (redact 로 한 번 더 막음)
- 위키미디어: 한 번에 1개 요청, 요청 사이 WIKI_DELAY 초, maxlag=5, 429/503 이면 Retry-After 만큼 쉬고
  같은 요청은 1번만 다시. 연달아 3번 실패하면 멈춤
- 전체 요청 수와 받은 바이트에 상한(MAX_CALLS, MAX_BYTES). 넘으면 멈추고 보고
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pipeline.manifest import decide_use

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PEAKS_FILE = DATA / "peaks" / "osm_peaks_raw.json"
DEM_DIR = DATA / "dem"
OUT_DIR = DATA / "inbox" / "_candidates"
PROGRESS_LOG = DATA / "pipeline" / "candidates_progress.log"
STEP_LOG = DATA / "pipeline" / "log.csv"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
KOWIKI_API = "https://ko.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
MAPILLARY_API = "https://graph.mapillary.com/images"

WIKI_DELAY = 1.5        # 초. 1초에 1회 이하 (계획 4.1)
MLY_DELAY = 1.0
MAX_CALLS = 500         # 승인 범위(100~300회)의 약 2배 근처에서 멈춤
MAX_BYTES = 8 * 1024 * 1024  # 앞의 중단된 두 실행(약 11 MB)과 합쳐 20 MB(승인 범위 약 2배) 안
MAX_PAGES_PER_PEAK = 8  # 봉우리 하나에 50개 x 8쪽 = 400개까지
EDGE_KM = 20.0          # 경계에서 20 km 안이면 dem_edge
THUMB_WIDTH = 1920
MIN_SHORT_SIDE = 1000

# ---------------------------------------------------------------------------
# 산 묶음 (계획 6.1). 봉우리는 이름으로만 적고, 위치는 지명 DB 원본에서 메모리로만 읽음
# (이름, 높이 힌트). 같은 이름이 여럿이면 기준 봉우리(첫 줄)에서 15 km 안의 가장 가까운 것
# ---------------------------------------------------------------------------
GROUPS: list[dict] = [
    {"id": "c01", "name": "북한산·도봉산", "radius_km": 3.0,
     "members": [("북한산(백운대)", None), ("인수봉", None), ("도봉산자운봉", None), ("사패산", None), ("노고산", None)]},
    {"id": "c02", "name": "인왕산·북악산", "radius_km": 1.0,
     "members": [("인왕산", None), ("북악산(백악산)", None), ("안산", None)]},
    {"id": "c03", "name": "수락산·불암산", "radius_km": 3.0,
     "members": [("수락산", None), ("불암산", None)]},
    {"id": "c04", "name": "아차산", "radius_km": 2.0,
     "members": [("아차산", None), ("용마산", None)]},
    {"id": "c05", "name": "관악산", "radius_km": 3.0,
     "members": [("관악산", 632), ("삼성산", None), ("호암산(민주동산 국기봉)", None)]},
    {"id": "c06", "name": "청계산", "radius_km": 3.0,
     "members": [("청계산", 618), ("우면산", None)]},
    {"id": "c07", "name": "광교산", "radius_km": 3.0,
     "members": [("광교산 시루봉", None), ("백운산", None), ("바라산", None)]},
    {"id": "c08", "name": "수리산", "radius_km": 3.0,
     "members": [("태을봉", None), ("수암봉", None)]},
    {"id": "c09", "name": "남한산성", "radius_km": 3.0,
     "members": [("남한산", None), ("청량산", None)]},
    {"id": "c10", "name": "검단산·예봉산", "radius_km": 3.0,
     "members": [("검단산", None), ("예봉산", None), ("운길산", None), ("적갑산", None)]},
    {"id": "c11", "name": "천마산", "radius_km": 3.0,
     "members": [("천마산", 810), ("백봉", None), ("철마산", None)]},
    {"id": "c12", "name": "축령산", "radius_km": 3.0,
     "members": [("축령산", None), ("서리산", None), ("주금산", None)]},
    {"id": "c13", "name": "운악산", "radius_km": 3.0,
     "members": [("운악산", None)]},
    {"id": "c14", "name": "명지산·화악산", "radius_km": 3.0,
     "members": [("명지산", None), ("연인산", None), ("국망봉", None), ("화악산", 1468)]},
    {"id": "c15", "name": "소요산", "radius_km": 3.0,
     "members": [("소요산", None), ("마차산", None)]},
    {"id": "c16", "name": "감악산", "radius_km": 3.0,
     "members": [("감악산", None)]},
    {"id": "c17", "name": "용문산", "radius_km": 3.0,
     "members": [("용문산 가섭봉", None), ("중원산 상봉", None), ("용문산 백운봉", None)]},
    {"id": "c18", "name": "유명산", "radius_km": 3.0,
     "members": [("유명산", None), ("중미산", None)]},
    {"id": "c19", "name": "춘천 남쪽(삼악산)", "radius_km": 3.0,
     "members": [("삼악산", None), ("등선봉", None), ("검봉산", None)]},
    {"id": "c20", "name": "춘천 북쪽(오봉산)", "radius_km": 3.0,
     "members": [("오봉산", 778), ("용화산", None)]},
    {"id": "c21", "name": "대룡산", "radius_km": 3.0,
     "members": [("대룡산", None)]},
    {"id": "c22", "name": "가리산(홍천)", "radius_km": 3.0,
     "members": [("가리산", 1051)]},
    {"id": "c23", "name": "계양산(인천)", "radius_km": 3.0,
     "members": [("계양산", None)]},
    {"id": "c24", "name": "마니산(강화)", "radius_km": 3.0,
     "members": [("마니산", None)]},
]

# 지형 데이터 범위 밖 (개수만 셈, D-020 (5)). 위치는 한국어 위키백과 문서 좌표로 메모리에서만 씀
OUTSIDE_MOUNTAINS = ["설악산", "오대산", "치악산", "계방산", "태백산", "소백산",
                     "가리왕산", "방태산", "점봉산", "함백산"]

# 분류 이름으로 "산 경치가 아닐 것 같은" 사진 표시 (제외 후보, 제외하지는 않음)
_NONSCENE_CATS = re.compile(
    r"flower|insect|butterfl|bird|mushroom|fung|food|cuisine|dish|portrait|people|"
    r"interior|statue|festival|protest|sign|plant|leaves|lichen|moss|animal|cat|dog|"
    r"museum|exhibit|inscription|stele|bell|painting|lantern|meal|restaurant|"
    r"꽃|곤충|음식|인물|내부|불상|축제", re.IGNORECASE)
_DELETION_CATS = re.compile(r"deletion|copyright violation|speedy|no permission|no source|no license",
                            re.IGNORECASE)


# ---------------------------------------------------------------------------
# 비밀값 (.env) — 읽기만, 출력 금지
# ---------------------------------------------------------------------------
_SECRETS: list[str] = []


def load_env(path: Path = ROOT / ".env") -> dict[str, str]:
    """KEY=VALUE 줄을 읽습니다. 값은 redact 목록에 등록되고 어디에도 출력되지 않습니다."""
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        env[k.strip()] = v
        if v and len(v) >= 4:
            _SECRETS.append(v)
    return env


def redact(text: str) -> str:
    """등록된 비밀값, 토큰 모양, 이메일 모양을 지웁니다 (기록 쓰기 전에 항상 거침)."""
    for s in _SECRETS:
        text = text.replace(s, "<redacted>")
    text = re.sub(r"MLY\|[\w|]+", "<redacted>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<redacted>", text)
    return text


def user_agent(contact: str) -> str:
    import requests
    if not contact or "@" not in contact:
        raise RuntimeError("SANGEURIME_CONTACT_EMAIL 이 .env 에 없음: 연락처 없이 실행하지 않음 (계획 4.2)")
    return f"sangeurime-collector/0.1 (+{contact}) python-requests/{requests.__version__}"


# ---------------------------------------------------------------------------
# 거리, 지형 데이터 범위
# ---------------------------------------------------------------------------
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def offset(lat: float, lon: float, km: float, bearing_deg: float) -> tuple[float, float]:
    b = math.radians(bearing_deg)
    dlat = km * math.cos(b) / 110.574
    dlon = km * math.sin(b) / (111.320 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


_TILE = re.compile(r"_([NS])(\d{2})_00_([EW])(\d{3})_00_DEM", re.IGNORECASE)


def dem_tiles(dem_dir: Path = DEM_DIR) -> set[tuple[int, int]]:
    """타일 이름에서 (남쪽 위도, 서쪽 경도) 정수 집합을 만듭니다."""
    tiles = set()
    for p in Path(dem_dir).glob("*.tif"):
        m = _TILE.search(p.name)
        if m:
            lat = int(m.group(2)) * (1 if m.group(1).upper() == "N" else -1)
            lon = int(m.group(4)) * (1 if m.group(3).upper() == "E" else -1)
            tiles.add((lat, lon))
    return tiles


def in_tiles(lat: float, lon: float, tiles: set[tuple[int, int]]) -> bool:
    return (math.floor(lat), math.floor(lon)) in tiles


def dem_flag(lat: float, lon: float, tiles: set[tuple[int, int]], edge_km: float = EDGE_KM) -> str:
    """dem_ok / dem_edge / dem_missing (계획 1절)."""
    if not in_tiles(lat, lon, tiles):
        return "dem_missing"
    for b in range(0, 360, 15):
        for frac in (0.5, 1.0):
            la, lo = offset(lat, lon, edge_km * frac, b)
            if not in_tiles(la, lo, tiles):
                return "dem_edge"
    return "dem_ok"


# ---------------------------------------------------------------------------
# 봉우리 위치 찾기 (메모리 안에서만)
# ---------------------------------------------------------------------------
def _ele(tags: dict) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", tags.get("ele") or "") or "nan")
    except ValueError:
        return float("nan")


def resolve_groups(peaks: list[dict], groups: list[dict] = GROUPS, near_km: float = 15.0) -> tuple[list[dict], list[str]]:
    """묶음마다 봉우리 위치를 붙입니다. 돌려주는 값: (묶음 목록, 못 찾은 봉우리 경고).

    peaks: OSM 원소 목록 ({'id', 'lat', 'lon', 'tags'}).
    """
    by_name: dict[str, list[dict]] = {}
    for e in peaks:
        n = (e.get("tags") or {}).get("name")
        if n:
            by_name.setdefault(n, []).append(e)
    out, warnings = [], []
    for g in groups:
        members = []
        anchor = None
        for i, (name, ele_hint) in enumerate(g["members"]):
            cands = by_name.get(name, [])
            if not cands:
                warnings.append(f"{g['id']} {name}: 지명 DB에 없음")
                continue
            if anchor is None:
                if ele_hint is not None:
                    pick = min(cands, key=lambda e: abs((_ele(e["tags"]) if not math.isnan(_ele(e["tags"])) else 1e9) - ele_hint))
                else:
                    pick = max(cands, key=lambda e: (_ele(e["tags"]) if not math.isnan(_ele(e["tags"])) else -1))
            else:
                alat, alon = anchor
                dists = [(haversine_km(alat, alon, float(e["lat"]), float(e["lon"])), e) for e in cands]
                dists = [x for x in dists if x[0] <= near_km]
                if not dists:
                    warnings.append(f"{g['id']} {name}: 기준 봉우리 {near_km:.0f} km 안에 없음")
                    continue
                pick = min(dists, key=lambda x: x[0])[1]
            lat, lon = float(pick["lat"]), float(pick["lon"])
            if anchor is None:
                anchor = (lat, lon)
            members.append({"name": name, "osm_id": pick.get("id"), "lat": lat, "lon": lon})
        out.append({**{k: v for k, v in g.items() if k != "members"}, "members": members})
    return out, warnings


def assign_group(lat: float, lon: float, groups: list[dict]) -> tuple[str | None, float]:
    """가장 가까운 봉우리의 묶음. 그 묶음 반지름 밖이면 (None, 거리)."""
    best = (None, float("inf"), 0.0)
    for g in groups:
        for m in g["members"]:
            d = haversine_km(lat, lon, m["lat"], m["lon"])
            if d < best[1]:
                best = (g["id"], d, g["radius_km"])
    gid, d, r = best
    return (gid if d <= r else None), d


# ---------------------------------------------------------------------------
# 위키미디어 메타데이터 풀기
# ---------------------------------------------------------------------------
_TAG = re.compile(r"<[^>]+>")


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", _TAG.sub("", s or "")).strip()


def normalize_license(license_field: str, short_name: str = "") -> str | None:
    """extmetadata License(예: cc-by-sa-4.0, cc0, pd)를 manifest 라이선스 ID로. 못 쓰면 None.

    나라별 판(예: cc-by-sa-2.0-kr)은 같은 판의 기본 라이선스로 봅니다 (조건이 같음).
    """
    v = (license_field or "").strip().lower()
    s = (short_name or "").strip().lower()
    if re.search(r"\bnc\b|-nc-|noncommercial|\bnd\b|-nd-|noderiv", v + " " + s):
        return None
    m = re.match(r"^cc-by-sa-(\d\.\d)", v)
    if m:
        return f"CC-BY-SA-{m.group(1)}" if m.group(1) in ("2.0", "2.5", "3.0", "4.0") else None
    m = re.match(r"^cc-by-(\d\.\d)", v)
    if m:
        return f"CC-BY-{m.group(1)}" if m.group(1) in ("2.0", "2.5", "3.0", "4.0") else None
    if v in ("cc0", "cc-zero", "cc0-1.0"):
        return "CC0-1.0"
    if v == "pd" or v.startswith("pd-") or s.startswith("public domain"):
        return "PD"
    return None


_HEADING = re.compile(r"\{\{\s*(?:Location|Location dec|Camera location|Camera location dec)\b[^{}]*?heading\s*:\s*([0-9]{1,3}(?:\.[0-9]+)?|[NSEW]{1,3})",
                      re.IGNORECASE)
_COMPASS = {"N": 0, "NNE": 22.5, "NE": 45, "ENE": 67.5, "E": 90, "ESE": 112.5, "SE": 135, "SSE": 157.5,
            "S": 180, "SSW": 202.5, "SW": 225, "WSW": 247.5, "W": 270, "WNW": 292.5, "NW": 315, "NNW": 337.5}


def parse_heading(wikitext: str) -> float | None:
    """카메라 위치 틀의 heading: 값 (도). 없으면 None."""
    m = _HEADING.search(wikitext or "")
    if not m:
        return None
    v = m.group(1).upper()
    if v in _COMPASS:
        return float(_COMPASS[v])
    try:
        f = float(v)
    except ValueError:
        return None
    return f % 360 if 0 <= f <= 360 else None


def _num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v)
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*$", s)
    if m:
        den = float(m.group(2))
        return float(m.group(1)) / den if den else None
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def parse_wiki_page(page: dict) -> dict:
    """API 쪽 하나(formatversion=2)를 후보 한 줄로. 걸러야 할 이유는 'reject'에 적습니다."""
    ii = (page.get("imageinfo") or [{}])[0]
    ext = ii.get("extmetadata") or {}
    gv = lambda k: (ext.get(k) or {}).get("value", "")  # noqa: E731
    common = {d.get("name"): d.get("value") for d in (ii.get("commonmetadata") or []) if isinstance(d, dict)}
    coords = [c for c in (page.get("coordinates") or []) if c.get("primary", True)]
    cats = [c.get("title", "").split(":", 1)[-1] for c in (page.get("categories") or [])]

    lic_raw = str(gv("License"))
    lic = normalize_license(lic_raw, str(gv("LicenseShortName")))
    w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
    size = int(ii.get("size") or 0)
    scale = min(1.0, THUMB_WIDTH / w) if w else 1.0
    date_orig = strip_html(str(gv("DateTimeOriginal"))) or str(common.get("DateTimeOriginal") or "")
    month = None
    m = re.search(r"(\d{4})[-:](\d{2})", date_orig)
    if m and 1 <= int(m.group(2)) <= 12:
        month = int(m.group(2))

    rec = {
        "pageid": page.get("pageid"),
        "title": page.get("title"),
        "source": "wikimedia",
        "license_raw": lic_raw,
        "license": lic,
        "use": decide_use(lic) if lic else None,
        "artist": strip_html(str(gv("Artist")))[:200],
        "uploader": ii.get("user"),
        "width": w, "height": h, "bytes": size, "mime": ii.get("mime"),
        "thumb_width": int(round(w * scale)) if w else None,
        "est_thumb_bytes": int(size * scale * scale) if size else None,
        "lat": coords[0]["lat"] if coords else None,
        "lon": coords[0]["lon"] if coords else None,
        "date_original": date_orig[:20],
        "month": month,
        "camera_model": common.get("Model"),
        "focal_mm": _num(common.get("FocalLength")),
        "focal_35mm": _num(common.get("FocalLengthIn35mmFilm")),
        "exif_direction": _num(common.get("GPSImgDirection")),
        "categories": cats[:40],
        "nonscene_flag": any(_NONSCENE_CATS.search(c) for c in cats),
    }
    reject = []
    if not lic:
        reject.append("license")
    if any(_DELETION_CATS.search(c) for c in cats):
        reject.append("deletion")
    if not rec["artist"] and not rec["uploader"]:
        reject.append("no_author")
    if rec["lat"] is None:
        reject.append("no_camera_location")
    if rec["mime"] != "image/jpeg":
        reject.append("not_jpeg")
    if min(w, h) < MIN_SHORT_SIDE:
        reject.append("small")
    rec["reject"] = reject
    return rec


# ---------------------------------------------------------------------------
# HTTP (예의 지키기, 상한, 진행 기록)
# ---------------------------------------------------------------------------
class StopRun(RuntimeError):
    pass


@dataclass
class Budget:
    max_calls: int = MAX_CALLS
    max_bytes: int = MAX_BYTES
    calls: dict = field(default_factory=lambda: {"wikimedia": 0, "kowiki": 0, "wikidata": 0, "mapillary": 0})
    bytes: int = 0
    started: float = field(default_factory=time.time)

    @property
    def total(self) -> int:
        return sum(self.calls.values())


class Progress:
    def __init__(self, path: Path = PROGRESS_LOG, every_s: float = 60.0):
        self.path = Path(path)
        self.every_s = every_s
        self.last = 0.0
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, msg: str, force: bool = True) -> None:
        now = time.time()
        if not force and now - self.last < self.every_s:
            return
        self.last = now
        line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {redact(msg)}"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


class Client:
    """요청 한 번에 하나. 상한, 쉬는 시간, Retry-After, 연속 실패 3번이면 멈춤."""

    def __init__(self, session, budget: Budget, progress: Progress, sleep=time.sleep):
        self.s = session
        self.budget = budget
        self.progress = progress
        self.sleep = sleep
        self.last_call: dict[str, float] = {}
        self.fail_streak = 0

    def get(self, kind: str, url: str, params: dict | None = None, headers: dict | None = None,
            delay: float = WIKI_DELAY) -> dict:
        if "access_token" in url or any("token" in str(k).lower() for k in (params or {})):
            raise StopRun("토큰을 주소에 넣으려 함 (머리글로만 보냄)")
        for attempt in range(2):
            if self.budget.total >= self.budget.max_calls:
                raise StopRun(f"요청 상한 {self.budget.max_calls}회에 닿음")
            if self.budget.bytes >= self.budget.max_bytes:
                raise StopRun(f"받은 크기 상한 {self.budget.max_bytes // 1048576} MB에 닿음")
            wait = delay - (time.time() - self.last_call.get(kind, 0.0))
            if wait > 0:
                self.sleep(wait)
            self.last_call[kind] = time.time()
            self.budget.calls[kind] = self.budget.calls.get(kind, 0) + 1
            try:
                r = self.s.get(url, params=params, headers=headers or {}, timeout=60)
            except Exception as e:  # 네트워크 오류: 주소 없이 종류만 기록
                self._fail(kind, f"network {type(e).__name__}")
                continue
            self.budget.bytes += len(r.content or b"")
            if r.status_code in (429, 503) or (r.status_code == 200 and _is_maxlag(r)):
                ra = _retry_after(r)
                self._fail(kind, f"HTTP {r.status_code} (쉬기 {ra:.0f}s)")
                self.sleep(ra)
                continue
            if r.status_code != 200:
                self._fail(kind, f"HTTP {r.status_code}")
                if r.status_code in (400, 401, 403):
                    try:
                        return {"_error": r.status_code, "_body": r.json()}
                    except Exception:
                        return {"_error": r.status_code}
                continue
            self.fail_streak = 0
            self.progress.write(self.status(), force=False)
            return r.json()
        raise StopRun(f"{kind}: 같은 요청 2번 실패")

    def _fail(self, kind: str, why: str) -> None:
        self.fail_streak += 1
        self.progress.write(f"[{kind}] 실패 {why}, 연속 {self.fail_streak}")
        if self.fail_streak >= 3:
            raise StopRun(f"연달아 3번 실패 ({kind}: {why})")

    def status(self) -> str:
        b = self.budget
        return (f"요청 {b.total}회 (wikimedia {b.calls.get('wikimedia', 0)}, kowiki {b.calls.get('kowiki', 0)}, "
                f"wikidata {b.calls.get('wikidata', 0)}, mapillary {b.calls.get('mapillary', 0)}), 받은 크기 {b.bytes / 1048576:.2f} MB, "
                f"{time.time() - b.started:.0f}s")


def _is_maxlag(r) -> bool:
    try:
        return (r.json().get("error") or {}).get("code") == "maxlag"
    except Exception:
        return False


def _retry_after(r) -> float:
    try:
        return max(5.0, min(300.0, float(r.headers.get("Retry-After", 30))))
    except (TypeError, ValueError):
        return 30.0


# ---------------------------------------------------------------------------
# 위키미디어 조회
# ---------------------------------------------------------------------------
EXT_FILTER = "License|LicenseShortName|Artist|DateTimeOriginal"


def wiki_search_params(lat: float, lon: float, radius_km: float) -> dict:
    return {
        "action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
        "generator": "search",
        "gsrsearch": f"filemime:image/jpeg nearcoord:{radius_km:g}km,{lat:.5f},{lon:.5f}",
        "gsrnamespace": "6", "gsrlimit": "50",
        "prop": "imageinfo|coordinates|categories",
        "iiprop": "size|mime|extmetadata|user",
        "iiextmetadatafilter": EXT_FILTER,
        "iiextmetadatalanguage": "en",
        "coprimary": "primary", "colimit": "max",
        "cllimit": "max", "clshow": "!hidden",
    }


def wiki_member_pages(client: Client, lat: float, lon: float, radius_km: float,
                      max_pages: int = MAX_PAGES_PER_PEAK) -> tuple[dict[int, dict], int | None, bool]:
    """봉우리 하나 둘레 파일 메타데이터. 돌려줌: ({pageid: page}, 검색 총수, 잘렸는지)."""
    base = wiki_search_params(lat, lon, radius_km)
    pages: dict[int, dict] = {}
    cont: dict = {}
    gen_pages = 0
    total = None
    while True:
        data = client.get("wikimedia", COMMONS_API, params={**base, **cont})
        if "_error" in data:
            break
        for p in (data.get("query") or {}).get("pages", []):
            pid = p.get("pageid")
            if pid is None:
                continue
            old = pages.get(pid)
            if old is None:
                pages[pid] = p
            else:  # 하위 속성 이어받기: 분류, 좌표 합치기
                for k in ("categories", "coordinates"):
                    if p.get(k):
                        old.setdefault(k, []).extend(p[k])
                for k in ("imageinfo",):
                    if p.get(k) and not old.get(k):
                        old[k] = p[k]
        c = data.get("continue")
        if not c:
            return pages, total, False
        if "gsroffset" in c and c.get("gsroffset") != cont.get("gsroffset"):
            gen_pages += 1
            if gen_pages >= max_pages:
                return pages, total, True
        cont = c
    return pages, total, False


def wiki_count(client: Client, lat: float, lon: float, radius_km: float) -> int | None:
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
              "list": "search", "srnamespace": "6", "srlimit": "1", "srinfo": "totalhits", "srprop": "",
              "srsearch": f"filemime:image/jpeg nearcoord:{radius_km:g}km,{lat:.5f},{lon:.5f}"}
    data = client.get("wikimedia", COMMONS_API, params=params)
    return ((data.get("query") or {}).get("searchinfo") or {}).get("totalhits")


def wiki_heading_ids(client: Client, lat: float, lon: float, radius_km: float, max_pages: int = 3) -> set[int]:
    """원문에 'heading'이 든 파일의 pageid만 (검색, 원문은 받지 않음). 값은 내려받기 단계에서 wiki_details로."""
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
              "list": "search", "srnamespace": "6", "srlimit": "500", "srprop": "", "srinfo": "",
              "srsearch": f'filemime:image/jpeg nearcoord:{radius_km:g}km,{lat:.5f},{lon:.5f} insource:"heading"'}
    out: set[int] = set()
    cont: dict = {}
    for _ in range(max_pages):
        data = client.get("wikimedia", COMMONS_API, params={**params, **cont})
        out.update(r["pageid"] for r in (data.get("query") or {}).get("search", []) if "pageid" in r)
        cont = data.get("continue") or {}
        if not cont:
            break
    return out


def wiki_details(client: Client, pageids: list[int]) -> dict[int, dict]:
    """걸러진 후보만: 원문의 방향(heading)과 EXIF(초점거리, 기종, 나침반 방향)."""
    out: dict[int, dict] = {}
    for i in range(0, len(pageids), 50):
        chunk = pageids[i:i + 50]
        params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
                  "prop": "revisions|imageinfo", "rvprop": "content", "rvslots": "main",
                  "iiprop": "commonmetadata",
                  "pageids": "|".join(str(x) for x in chunk)}
        data = client.get("wikimedia", COMMONS_API, params=params)
        for p in (data.get("query") or {}).get("pages", []):
            revs = p.get("revisions") or []
            text = ((revs[0].get("slots") or {}).get("main") or {}).get("content", "") if revs else ""
            ii = (p.get("imageinfo") or [{}])[0]
            common = {d.get("name"): d.get("value") for d in (ii.get("commonmetadata") or []) if isinstance(d, dict)}
            out[p.get("pageid")] = {
                "heading": parse_heading(text),
                "camera_model": common.get("Model"),
                "focal_mm": _num(common.get("FocalLength")),
                "focal_35mm": _num(common.get("FocalLengthIn35mmFilm")),
                "exif_direction": _num(common.get("GPSImgDirection")),
            }
    return out


def kowiki_coords(client: Client, titles: list[str]) -> dict[str, tuple[float, float]]:
    """한국어 위키백과 문서 → 위키데이터 ID → P625 좌표 (메모리에서만 씀). 동음이의 문서는 건너뜀."""
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
              "prop": "pageprops", "ppprop": "wikibase_item|disambiguation", "redirects": "1",
              "titles": "|".join(titles)}
    data = client.get("kowiki", KOWIKI_API, params=params, delay=WIKI_DELAY)
    q = data.get("query") or {}
    back = {r["to"]: r["from"] for r in q.get("redirects", [])}
    out = {}
    for p in q.get("pages", []):
        pp = p.get("pageprops") or {}
        qid = pp.get("wikibase_item")
        if not qid or "disambiguation" in pp:
            continue
        d = client.get("wikidata", WIKIDATA_API, params={"action": "wbgetclaims", "format": "json", "entity": qid,
                                                          "property": "P625", "maxlag": "5"}, delay=WIKI_DELAY)
        claims = (d.get("claims") or {}).get("P625") or []
        if claims:
            v = ((claims[0].get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
            if "latitude" in v:
                out[back.get(p["title"], p["title"])] = (v["latitude"], v["longitude"])
    return out


# ---------------------------------------------------------------------------
# Mapillary 조회 (토큰은 머리글로만)
# ---------------------------------------------------------------------------
MLY_FIELDS = ("id,geometry,computed_geometry,compass_angle,computed_compass_angle,camera_type,is_pano,"
              "captured_at,sequence,creator,width,height")


def mly_headers(token: str) -> dict:
    if not token:
        raise RuntimeError("MAPILLARY_CLIENT_TOKEN 이 .env 에 없음")
    return {"Authorization": f"OAuth {token}"}


def mly_bbox(lat: float, lon: float, km: float) -> str:
    s, _ = offset(lat, lon, km, 180)
    n, _ = offset(lat, lon, km, 0)
    _, w = offset(lat, lon, km, 270)
    _, e = offset(lat, lon, km, 90)
    return f"{w:.5f},{s:.5f},{e:.5f},{n:.5f}"


def mly_images(client: Client, token: str, lat: float, lon: float, km: float, limit: int = 2000) -> tuple[list[dict], bool, str | None]:
    params = {"fields": MLY_FIELDS, "bbox": mly_bbox(lat, lon, km), "limit": str(limit)}
    data = client.get("mapillary", MAPILLARY_API, params=params, headers=mly_headers(token), delay=MLY_DELAY)
    if "_error" in data:
        body = data.get("_body") or {}
        msg = ((body.get("error") or {}).get("message") or "")[:120]
        return [], False, f"HTTP {data['_error']} {redact(msg)}"
    items = data.get("data") or []
    return items, len(items) >= limit, None


def mly_count_ids(client: Client, token: str, groups: list[dict], progress: "Progress", out: dict | None = None) -> dict:
    """Mapillary 개수만 (fields=id). 좌표를 받지 않아 묶음은 봉우리 둘레 네모(bbox)로 정함.

    같은 이미지가 두 묶음 네모에 들면 먼저 센 묶음에만 넣습니다. 2000장(한 번 상한)에 닿으면 '잘림'.
    """
    seen: set[str] = set()
    out = {} if out is None else out  # 중간에 멈춰도 센 묶음은 남음
    for g in groups:
        ids_g: set[str] = set()
        trunc, errs = [], []
        for m in g["members"]:
            params = {"fields": "id", "bbox": mly_bbox(m["lat"], m["lon"], g["radius_km"]), "limit": "2000"}
            data = client.get("mapillary", MAPILLARY_API, params=params, headers=mly_headers(token), delay=MLY_DELAY)
            if "_error" in data:
                errs.append(m["name"])
                continue
            items = data.get("data") or []
            if len(items) >= 2000:
                trunc.append(m["name"])
            ids_g.update(str(i.get("id")) for i in items)
        new = ids_g - seen
        seen |= ids_g
        out[g["id"]] = {"name": g["name"], "mly_count": len(new), "truncated": trunc, "errors": errs}
        progress.write(f"[mapillary-id] {g['id']} {g['name']} {len(new)}장{' (잘림)' if trunc else ''} | {client.status()}")
    return out


def parse_mly(item: dict) -> dict:
    cgeo = (item.get("computed_geometry") or {}).get("coordinates")
    rgeo = (item.get("geometry") or {}).get("coordinates")
    geo = cgeo or rgeo or [None, None]  # 보정 위치가 없으면 원래 위치
    cap = item.get("captured_at")
    month = None
    if isinstance(cap, (int, float)):
        month = datetime.fromtimestamp(cap / 1000, tz=timezone.utc).month
    creator = item.get("creator") or {}
    return {
        "id": str(item.get("id")),
        "source": "mapillary",
        "license": "CC-BY-SA-4.0",
        "use": decide_use("CC-BY-SA-4.0"),
        "lat": geo[1], "lon": geo[0],
        "compass": item.get("computed_compass_angle") if item.get("computed_compass_angle") is not None
        else item.get("compass_angle"),
        "computed_geo": cgeo is not None,
        "computed_compass": item.get("computed_compass_angle") is not None,
        "camera_type": item.get("camera_type"),
        "is_pano": bool(item.get("is_pano")),
        "month": month,
        "sequence": item.get("sequence"),
        "creator": creator.get("username") or creator.get("id"),
        "width": item.get("width"), "height": item.get("height"),
    }


# ---------------------------------------------------------------------------
# 요약 (좌표 없음)
# ---------------------------------------------------------------------------
def summarize(wiki: list[dict], mly: list[dict], groups: list[dict]) -> dict:
    out = {}
    for g in groups:
        w = [r for r in wiki if r.get("group") == g["id"] and r.get("dem") != "dem_missing"]
        mm = [r for r in mly if r.get("group") == g["id"] and r.get("dem") != "dem_missing"]
        up = {}
        for r in w:
            up[r.get("uploader") or r.get("artist")] = up.get(r.get("uploader") or r.get("artist"), 0) + 1
        top = max(up.values()) if up else 0
        creators = {}
        for r in mm:
            creators[r.get("creator")] = creators.get(r.get("creator"), 0) + 1
        out[g["id"]] = {
            "name": g["name"],
            "wiki_total": len(w),
            "wiki_scene_likely": sum(1 for r in w if not r.get("nonscene_flag")),
            "wiki_train_ok": sum(1 for r in w if r.get("use") == "train_ok"),
            "wiki_eval_only": sum(1 for r in w if r.get("use") == "eval_only"),
            "wiki_heading": sum(1 for r in w if r.get("heading_tag") or r.get("heading") is not None),
            "wiki_exif_dir": sum(1 for r in w if r.get("exif_direction") is not None),
            "wiki_dem_edge": sum(1 for r in w if r.get("dem") == "dem_edge"),
            "wiki_uploaders": len(up),
            "wiki_top_uploader_share": round(top / len(w), 2) if w else None,
            "wiki_winter": sum(1 for r in w if r.get("month") in (12, 1, 2)),
            "wiki_est_bytes": sum(r.get("est_thumb_bytes") or 0 for r in w),
            "mly_total": len(mm),
            "mly_compass": sum(1 for r in mm if r.get("compass") is not None),
            "mly_pano": sum(1 for r in mm if r.get("is_pano")),
            "mly_computed_geo": sum(1 for r in mm if r.get("computed_geo")),
            "mly_computed_compass": sum(1 for r in mm if r.get("computed_compass")),
            "mly_top_creator_share": round(max(creators.values()) / len(mm), 2) if mm else None,
            "mly_sequences": len({r.get("sequence") for r in mm}),
            "mly_creators": len(creators),
            "mly_winter": sum(1 for r in mm if r.get("month") in (12, 1, 2)),
        }
    return out


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------
def _load_peaks() -> list[dict]:
    return json.loads(PEAKS_FILE.read_text(encoding="utf-8"))["elements"]


def _write_jsonl(path: Path, rows: list[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path.stat().st_size


def run(which: str, today: str, max_mb: float | None = None, max_calls: int | None = None,
        only_groups: set[str] | None = None, tag: str = "") -> int:
    import requests

    env = load_env()
    progress = Progress()
    budget = Budget()
    if max_mb:
        budget.max_bytes = int(max_mb * 1048576)
    if max_calls:
        budget.max_calls = max_calls
    sess = requests.Session()
    sess.headers["User-Agent"] = user_agent(env.get("SANGEURIME_CONTACT_EMAIL", ""))
    client = Client(sess, budget, progress)
    tiles = dem_tiles()
    groups, warns = resolve_groups(_load_peaks())
    progress.write(f"시작: {which}, 묶음 {len(groups)}개, 봉우리 {sum(len(g['members']) for g in groups)}개, 경고 {len(warns)}건")
    for w in warns:
        progress.write("경고 " + w)

    wiki_rows: list[dict] = []
    mly_rows: list[dict] = []
    stats = {"wiki_rejects": {}, "wiki_unassigned": 0, "wiki_dem_missing_in_groups": 0,
             "mly_unassigned": 0, "mly_dem_missing_in_groups": 0, "truncated": [], "mly_errors": [],
             "outside": {}}
    stopped = None
    try:
        if which in ("wikimedia", "all"):
            seen: dict[int, dict] = {}
            head_ids: set[int] = set()
            for g in groups:
                for m in g["members"]:
                    pages, _, trunc = wiki_member_pages(client, m["lat"], m["lon"], g["radius_km"])
                    if trunc:
                        stats["truncated"].append(f"wikimedia {g['id']} {m['name']}")
                    for pid, p in pages.items():
                        seen.setdefault(pid, p)
                    if pages:
                        head_ids |= wiki_heading_ids(client, m["lat"], m["lon"], g["radius_km"])
                progress.write(f"[wikimedia] {g['id']} {g['name']} 끝, 지금까지 파일 {len(seen)}개 | {client.status()}")
            for pid, p in seen.items():
                rec = parse_wiki_page(p)
                for why in rec["reject"]:
                    stats["wiki_rejects"][why] = stats["wiki_rejects"].get(why, 0) + 1
                if rec["lat"] is None:
                    continue
                rec["dem"] = dem_flag(rec["lat"], rec["lon"], tiles)
                rec["group"], rec["dist_km"] = assign_group(rec["lat"], rec["lon"], groups)
                rec["dist_km"] = round(rec["dist_km"], 2)
                if rec["reject"]:
                    continue
                if rec["group"] is None:
                    stats["wiki_unassigned"] += 1
                    continue
                if rec["dem"] == "dem_missing":
                    stats["wiki_dem_missing_in_groups"] += 1
                    continue
                wiki_rows.append(rec)
            for r in wiki_rows:
                r["heading_tag"] = r["pageid"] in head_ids
            _write_jsonl(OUT_DIR / f"wikimedia_{today}.jsonl", wiki_rows)
            progress.write(f"[wikimedia] 끝, 통과 후보 {len(wiki_rows)}개 (방향 표시 {sum(r['heading_tag'] for r in wiki_rows)}) | {client.status()}")

        if which in ("mapillary", "all"):
            token = env.get("MAPILLARY_CLIENT_TOKEN", "")
            seen_ids: set[str] = set()
            sel = [g for g in groups if not only_groups or g["id"] in only_groups]
            for g in sel:
                for m in g["members"]:
                    items, trunc, err = mly_images(client, token, m["lat"], m["lon"], g["radius_km"])
                    if err:
                        stats["mly_errors"].append(f"{g['id']} {m['name']}: {err}")
                        progress.write(f"[mapillary] {g['id']} 오류 {err}")
                        if len(stats["mly_errors"]) >= 3 and not seen_ids:
                            raise StopRun("Mapillary 오류가 이어짐")
                        continue
                    if trunc:
                        stats["truncated"].append(f"mapillary {g['id']} {m['name']}")
                    for it in items:  # 바로 풀어 둠: 중간에 멈춰도 받은 것은 남음
                        iid = str(it.get("id"))
                        if iid in seen_ids:
                            continue
                        seen_ids.add(iid)
                        rec = parse_mly(it)
                        if rec["lat"] is None:
                            continue
                        rec["dem"] = dem_flag(rec["lat"], rec["lon"], tiles)
                        rec["group"], d = assign_group(rec["lat"], rec["lon"], groups)
                        rec["dist_km"] = round(d, 2)
                        if rec["group"] is None:
                            stats["mly_unassigned"] += 1
                            continue
                        if rec["dem"] == "dem_missing":
                            stats["mly_dem_missing_in_groups"] += 1
                            continue
                        mly_rows.append(rec)
                progress.write(f"[mapillary] {g['id']} {g['name']} 끝, 후보 {len(mly_rows)}장 | {client.status()}")

        if which == "mapillary_count":
            mly_count_ids(client, env.get("MAPILLARY_CLIENT_TOKEN", ""), groups, progress, stats.setdefault("mly_counts", {}))

        if which in ("outside", "all", "mapillary_count"):
            coords = kowiki_coords(client, OUTSIDE_MOUNTAINS)
            for name in OUTSIDE_MOUNTAINS:
                if name not in coords:
                    stats["outside"][name] = "위치 못 찾음"
                    continue
                lat, lon = coords[name]
                if in_tiles(lat, lon, tiles):
                    stats["outside"][name] = "범위 안(제외)"
                    continue
                stats["outside"][name] = wiki_count(client, lat, lon, 3.0)
            progress.write(f"[outside] 끝 | {client.status()}")
    except StopRun as e:
        stopped = str(e)
        progress.write(f"멈춤: {stopped}")

    out_bytes = 0
    if wiki_rows and which in ("wikimedia", "all"):
        out_bytes += _write_jsonl(OUT_DIR / f"wikimedia_{today}.jsonl", wiki_rows)
    if mly_rows:
        out_bytes += _write_jsonl(OUT_DIR / f"mapillary{tag}_{today}.jsonl", mly_rows)
    summary = {
        "date": today, "which": which, "stopped": stopped,
        "calls": budget.calls, "calls_total": budget.total,
        "received_bytes": budget.bytes, "seconds": round(time.time() - budget.started),
        "written_bytes": out_bytes,
        "group_warnings": warns,
        "groups": summarize(wiki_rows, mly_rows, groups),
        **stats,
    }
    spath = OUT_DIR / f"summary_{which}{tag}_{today}.json"
    spath.parent.mkdir(parents=True, exist_ok=True)
    spath.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    STEP_LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not STEP_LOG.exists()
    with STEP_LOG.open("a", encoding="utf-8") as f:
        if new:
            f.write("date,step,count,seconds,bytes,note\n")
        f.write(f"{today},candidates_{which},{len(wiki_rows) + len(mly_rows)},{summary['seconds']},"
                f"{budget.bytes},calls={budget.total}{' stopped' if stopped else ''}\n")
    progress.write(f"끝: 위키미디어 후보 {len(wiki_rows)}, Mapillary 후보 {len(mly_rows)} | {client.status()}")
    return 0 if not stopped else 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plan", action="store_true", help="산 묶음만 확인 (요청 없음, 좌표 출력 없음)")
    ap.add_argument("--run", choices=["wikimedia", "mapillary", "mapillary_count", "outside", "all"])
    ap.add_argument("--max-mb", type=float, default=None, help="이번 실행의 받은 크기 상한 (MB)")
    ap.add_argument("--max-calls", type=int, default=None, help="이번 실행의 요청 수 상한")
    ap.add_argument("--groups", default="", help="이 묶음만 (쉼표로, 예: c01,c03)")
    a = ap.parse_args(argv)
    if a.plan:
        groups, warns = resolve_groups(_load_peaks())
        for g in groups:
            print(g["id"], g["name"], f"반지름 {g['radius_km']} km", "봉우리:", ", ".join(m["name"] for m in g["members"]))
        for w in warns:
            print("경고:", w)
        return 0
    if a.run:
        only = {x.strip() for x in a.groups.split(",") if x.strip()} or None
        tag = ("_" + "_".join(sorted(only))) if only else ""
        rc = run(a.run, datetime.now().strftime("%Y-%m-%d"), a.max_mb, a.max_calls, only, tag)
        print("끝 (자세한 내용은 data/pipeline/candidates_progress.log, data/inbox/_candidates/summary_*.json)")
        return rc
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
