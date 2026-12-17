"""사진 출처 목록(manifest) 한 줄 검사.

목록 파일은 `data/manifest/photos.csv` (git 제외, 규칙은 pipeline/README.md 3절).
이 모듈은 표준 라이브러리만 씁니다.

    errors = validate_row(row)      # 빈 리스트면 통과
    problems = validate_manifest(path)  # {줄 번호: [오류, ...]}

판정 근거: docs/LICENSES.md "인터넷 공개 산 사진에서 지킬 공통 조건", D-016.
"""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

# 칸 순서 = CSV 머리줄 순서
COLUMNS = [
    "photo_id",       # 원본 파일 바이트의 SHA-256 (소문자 16진수 64자)
    "source",         # own / collect_web / wikimedia / mapillary / flickr
    "source_url",     # 인터넷 사진의 파일 페이지 주소 (좌표가 든 주소 금지)
    "author",         # 찍은 사람. own=owner, collect_web=올린 사람 키 ID
    "license",        # 아래 LICENSES 중 하나
    "license_url",    # 라이선스 원문 링크 (인터넷 사진만 필수)
    "retrieved",      # 받은 날짜 YYYY-MM-DD
    "modified",       # 원본을 고쳤는지 yes/no (CC 출처 표시용)
    "use",            # eval_only / train_ok. 라이선스로 자동 결정 (decide_use)
    "face_check",     # unchecked / clear / face / plate
    "mountain_group", # 산 묶음 ID (eval/mountain_groups.csv)
    "split",          # inbox / train / val / eval / excluded
    "note",           # 메모 (좌표 금지)
]

SOURCES_OK = {"own", "collect_web", "wikimedia", "mapillary"}
INTERNET_SOURCES = {"wikimedia", "mapillary", "flickr"}
# 판정이 아직이거나 불가인 출처 (LICENSES.md)
SOURCES_BLOCKED = {
    "flickr": "Flickr는 라이선스 확인 중이라 아직 쓸 수 없음",
    "unsplash": "Unsplash는 사용 불가 (LICENSES.md)",
    "pexels": "Pexels는 사용 불가 (LICENSES.md)",
}

# 라이선스 → 분류.  train_ok: 학습 가능, eval_only: 평가셋 전용 (D-016)
LICENSES = {
    "CC0-1.0": "train_ok",
    "PDM-1.0": "train_ok",          # 퍼블릭 도메인 표시
    "PD": "train_ok",               # 퍼블릭 도메인 (위키미디어 PD 틀)
    "CC-BY-2.0": "train_ok",
    "CC-BY-2.5": "train_ok",
    "CC-BY-3.0": "train_ok",
    "CC-BY-4.0": "train_ok",
    "CC-BY-SA-2.0": "eval_only",
    "CC-BY-SA-2.5": "eval_only",
    "CC-BY-SA-3.0": "eval_only",
    "CC-BY-SA-4.0": "eval_only",
    "OWN": "train_ok",              # 대표님이 직접 찍은 사진
    "CONSENT": "train_ok",          # 수집 웹페이지에서 동의를 받은 동료 사진
}
INTERNET_LICENSES = {k for k in LICENSES if k not in ("OWN", "CONSENT")}

FACE_VALUES = {"unchecked", "clear", "face", "plate"}
SPLITS = {"inbox", "train", "val", "eval", "excluded"}
TRAINING_SPLITS = {"train", "val"}  # 검증셋도 모델 고르기에 쓰이므로 학습 쪽으로 봄

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# 좌표처럼 보이는 값: "37.12345, 127.12345" 같은 소수 쌍
_COORD_PAIR = re.compile(r"-?\d{1,3}\.\d{4,}\s*[,/ ]\s*-?\d{1,3}\.\d{4,}")
# 주소 안의 좌표 매개변수 (예: Mapillary 지도 주소 ?lat=..&lng=..)
_COORD_PARAM = re.compile(r"[?&#](lat|lng|lon|latitude|longitude|ll|center)=", re.IGNORECASE)
# 목록에 있으면 안 되는 칸 이름
_COORD_COLUMNS = {"lat", "lon", "lng", "latitude", "longitude", "gps", "alt",
                  "altitude", "location", "coords", "coordinates", "position"}


def decide_use(license_id: str) -> str:
    """라이선스로 용도를 정합니다. 허용되지 않은 라이선스면 ValueError."""
    if license_id not in LICENSES:
        raise ValueError(f"허용되지 않은 라이선스: {license_id!r}")
    return LICENSES[license_id]


def validate_row(row: dict) -> list[str]:
    """manifest 한 줄을 검사해 오류 목록을 돌려줍니다. 빈 리스트면 통과."""
    errors: list[str] = []

    # 0) 좌표 칸이 있으면 거부
    bad_cols = sorted(k for k in row if k and k.strip().lower() in _COORD_COLUMNS)
    if bad_cols:
        errors.append(f"좌표 칸은 목록에 둘 수 없음: {bad_cols}")
    unknown = sorted(k for k in row if k not in COLUMNS and k not in bad_cols)
    if unknown:
        errors.append(f"모르는 칸: {unknown}")

    get = lambda k: (row.get(k) or "").strip()  # noqa: E731

    # 1) 필수 칸
    source = get("source")
    internet = source in INTERNET_SOURCES
    required = ["photo_id", "source", "author", "license", "retrieved", "modified",
                "use", "face_check", "split"]
    if internet:
        required += ["source_url", "license_url"]
    for k in required:
        if not get(k):
            errors.append(f"필수 칸 비어 있음: {k}")

    # 2) 값 형식
    pid = get("photo_id")
    if pid and not _HEX64.match(pid):
        errors.append("photo_id는 SHA-256 소문자 16진수 64자여야 함")

    if source in SOURCES_BLOCKED:
        errors.append(SOURCES_BLOCKED[source])
    elif source and source not in SOURCES_OK:
        errors.append(f"모르는 출처: {source!r}")

    lic = get("license")
    if lic:
        if lic not in LICENSES:
            errors.append(f"허용되지 않은 라이선스: {lic!r} (NC, ND, 불명은 쓰지 않음)")
        elif source == "own" and lic != "OWN":
            errors.append("대표님 사진(own)의 라이선스는 OWN이어야 함")
        elif source == "collect_web" and lic != "CONSENT":
            errors.append("수집 웹페이지 사진의 라이선스는 CONSENT(동의 확인)여야 함")
        elif internet and lic not in INTERNET_LICENSES:
            errors.append("인터넷 사진에는 CC0, PD, CC BY, CC BY-SA만 쓸 수 있음")
        elif source == "mapillary" and lic != "CC-BY-SA-4.0":
            errors.append("Mapillary 사진은 CC-BY-SA-4.0이어야 함")

    retrieved = get("retrieved")
    if retrieved:
        try:
            if not _DATE.match(retrieved):
                raise ValueError
            date.fromisoformat(retrieved)
        except ValueError:
            errors.append("retrieved는 YYYY-MM-DD 날짜여야 함")

    if get("modified") and get("modified") not in ("yes", "no"):
        errors.append("modified는 yes 또는 no")

    face = get("face_check")
    if face and face not in FACE_VALUES:
        errors.append(f"face_check 값이 잘못됨: {face!r}")

    split = get("split")
    if split and split not in SPLITS:
        errors.append(f"split 값이 잘못됨: {split!r}")

    # 3) 용도: 라이선스로 자동 결정된 값과 같아야 함 (D-016)
    use = get("use")
    if lic in LICENSES and use and use != LICENSES[lic]:
        errors.append(f"use가 라이선스와 맞지 않음: {lic}이면 {LICENSES[lic]}")
    eval_only = LICENSES.get(lic) == "eval_only" or use == "eval_only"
    if eval_only and split in TRAINING_SPLITS:
        errors.append("CC BY-SA(평가셋 전용) 사진은 학습/검증에 넣을 수 없음 (D-016)")

    # 4) 얼굴, 번호판
    if split in TRAINING_SPLITS | {"eval"}:
        if face == "unchecked":
            errors.append("얼굴 검사 전 사진은 나눌 수 없음 (inbox에 둠)")
        elif face in ("face", "plate"):
            errors.append("얼굴이나 번호판이 있는 사진은 excluded로 둠 (원칙 5)")

    # 5) 나눈 사진은 산 묶음이 있어야 함 (D-012)
    if split in TRAINING_SPLITS | {"eval"} and not get("mountain_group"):
        errors.append("train/val/eval 사진은 mountain_group이 필요함")

    # 6) 좌표가 값에 섞였는지
    for k, v in row.items():
        v = (v or "").strip() if isinstance(v, str) else ""
        if _COORD_PAIR.search(v):
            errors.append(f"좌표로 보이는 값이 있음: 칸 {k}")
    if _COORD_PARAM.search(get("source_url")):
        errors.append("source_url에 좌표 매개변수가 있음 (파일 페이지 주소를 씀)")
    if internet and source in ATTRIBUTION_SOURCES:
        errors += _check_urls(source, lic, get("source_url"), get("license_url"))

    return errors


# ---------------------------------------------------------------------------
# 출처 표시 파일 (D-019): git에 올리는 것은 이 칸들뿐
# ---------------------------------------------------------------------------
ATTRIBUTION_DIR = Path(__file__).resolve().parent / "attribution"
ATTRIBUTION_FILE = ATTRIBUTION_DIR / "web_photos.csv"
ATTRIBUTION_COLUMNS = [
    "photo_id",     # 원본 바이트 SHA-256
    "source",       # wikimedia / mapillary
    "source_url",   # 좌표 없는 정규 주소 (sanitize_source_url)
    "author",       # 찍은 사람
    "license",      # 라이선스(판 포함)
    "license_url",  # 라이선스 원문 링크
    "retrieved",    # 받은 날짜
    "modified",     # 원본을 고쳤는지 (CC 출처 표시에 필요)
]
ATTRIBUTION_SOURCES = {"wikimedia", "mapillary"}

_COMMONS_HOSTS = {"commons.wikimedia.org", "commons.m.wikimedia.org"}
_MAPILLARY_HOSTS = {"www.mapillary.com", "mapillary.com"}
# 위도경도 도분초가 밑줄로 든 값 (geohack params=37_39_12_N_126_58_E 같은 꼴)
_DMS_UNDERSCORE = re.compile(r"\d{1,3}(_\d{1,2}(\.\d+)?){0,2}_[NS]_\d{1,3}(_\d{1,2}(\.\d+)?){0,2}_[EW]",
                             re.IGNORECASE)
# 도분초 기호가 든 값 (37°39′ 같은 꼴)
_DMS_SYMBOL = re.compile(r"\d{1,3}\s*°\s*\d{1,2}\s*['′]")
# 접속 키, 토큰이 섞인 값
_SECRET = re.compile(r"access_token|client_secret|client_id|token=|apikey|api_key|MLY\|",
                     re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# 라이선스 → 라이선스 링크가 가리켜야 하는 주소 앞부분
_LICENSE_URL_PREFIX = {
    "CC0-1.0": ["https://creativecommons.org/publicdomain/zero/1.0/"],
    "PDM-1.0": ["https://creativecommons.org/publicdomain/mark/1.0/"],
    "PD": ["https://creativecommons.org/publicdomain/mark/1.0/",
           "https://commons.wikimedia.org/wiki/Template:PD"],
}
for _lic in LICENSES:
    _m = re.fullmatch(r"CC-(BY|BY-SA)-(\d\.\d)", _lic)
    if _m:
        _LICENSE_URL_PREFIX[_lic] = [
            f"https://creativecommons.org/licenses/{_m.group(1).lower()}/{_m.group(2)}/"]


def _location_like(value: str) -> str | None:
    """값에 좌표, 접속 키, 이메일이 섞였으면 그 종류를, 아니면 None."""
    v = unquote(value or "")
    if _COORD_PAIR.search(v) or _DMS_UNDERSCORE.search(v) or _DMS_SYMBOL.search(v):
        return "좌표"
    if _COORD_PARAM.search(v):
        return "좌표 매개변수"
    if _SECRET.search(v):
        return "접속 키"
    if _EMAIL.search(v):
        return "이메일"
    return None


def sanitize_source_url(source: str, url: str) -> str:
    """인터넷 사진 주소를 좌표 없는 정규 주소로 바꿉니다. 바꿀 수 없으면 ValueError.

    - wikimedia: 파일 페이지만 허용. https://commons.wikimedia.org/wiki/File:<이름>
      (uselang 같은 매개변수와 #조각은 버림). 지도(Special:Map), geohack, wikimap,
      upload.wikimedia.org 파일 주소, 분류 페이지는 거부
    - mapillary: https://www.mapillary.com/app/?pKey=<이미지 ID> 로 바꿈.
      lat, lng, z 같은 지도 매개변수는 버림. Graph API 주소(토큰이 붙음)는 거부
    """
    raw = (url or "").strip()
    if not raw:
        raise ValueError("주소가 비어 있음")
    if _SECRET.search(unquote(raw)):
        raise ValueError("주소에 접속 키나 토큰이 있음")
    parts = urlsplit(raw)
    if parts.scheme not in ("https", "http"):
        raise ValueError("https 주소가 아님")
    host = (parts.hostname or "").lower()
    query = parse_qs(parts.query)

    if source == "wikimedia":
        if host not in _COMMONS_HOSTS:
            raise ValueError(f"위키미디어 공용 파일 페이지가 아님: {host}")
        if parts.path.startswith("/wiki/"):
            title = unquote(parts.path[len("/wiki/"):])
        elif parts.path == "/w/index.php":
            if "curid" in query and query["curid"][0].isdigit() and "title" not in query:
                return f"https://commons.wikimedia.org/w/index.php?curid={query['curid'][0]}"
            title = (query.get("title") or [""])[0]
        else:
            raise ValueError("위키미디어 파일 페이지 주소가 아님")
        title = title.replace(" ", "_")
        ns, _, name = title.partition(":")
        if ns.lower() not in ("file", "image") or not name:
            raise ValueError("File: 페이지가 아님 (지도, 분류 페이지는 쓰지 않음)")
        if _location_like(name) or _location_like(name.replace("_", " ")):
            raise ValueError("파일 이름에 좌표가 들어 있음")
        return "https://commons.wikimedia.org/wiki/File:" + quote(name, safe="()!*,'-_.~")

    if source == "mapillary":
        if host not in _MAPILLARY_HOSTS:
            raise ValueError(f"Mapillary 웹 주소가 아님: {host} (API 주소는 쓰지 않음)")
        if parts.path.rstrip("/") != "/app":
            raise ValueError("Mapillary 이미지 페이지(/app/?pKey=) 주소가 아님")
        pkey = (query.get("pKey") or [""])[0]
        if not pkey.isdigit():
            raise ValueError("Mapillary 주소에 이미지 ID(pKey)가 없음")
        return f"https://www.mapillary.com/app/?pKey={pkey}"

    raise ValueError(f"출처 표시 파일에 넣지 않는 출처: {source!r}")


def _check_urls(source: str, lic: str, source_url: str, license_url: str) -> list[str]:
    errors = []
    if source_url:
        try:
            clean = sanitize_source_url(source, source_url)
            if clean != source_url:
                errors.append(f"source_url이 정규 주소가 아님 (써야 할 주소: {clean})")
        except ValueError as e:
            errors.append(f"source_url 거부: {e}")
    if license_url:
        prefixes = _LICENSE_URL_PREFIX.get(lic)
        if _location_like(license_url) or "?" in license_url:
            errors.append("license_url에 매개변수나 좌표가 있음")
        elif prefixes and not any(license_url.startswith(p) for p in prefixes):
            errors.append(f"license_url이 {lic} 원문 링크가 아님 (예: {prefixes[0]})")
    return errors


def attribution_rows(rows: list[dict]) -> list[dict]:
    """전체 목록 줄에서 출처 표시 칸만 뽑습니다 (인터넷 사진만, photo_id 순).

    대표님 사진(own)과 수집 웹페이지 사진(collect_web)은 넣지 않습니다 (키 ID 보호).
    주소는 sanitize_source_url로 다시 정리하고, 바꿀 수 없으면 ValueError.
    """
    out = []
    for row in rows:
        source = (row.get("source") or "").strip()
        if source not in ATTRIBUTION_SOURCES:
            continue
        rec = {k: (row.get(k) or "").strip() for k in ATTRIBUTION_COLUMNS}
        pid = rec["photo_id"][:12]
        try:
            rec["source_url"] = sanitize_source_url(source, rec["source_url"])
        except ValueError as e:
            raise ValueError(f"photo_id {pid}…: {e}") from None
        errs = validate_attribution_row(rec)
        if errs:
            raise ValueError(f"photo_id {pid}…: {errs}")
        out.append(rec)
    out.sort(key=lambda r: r["photo_id"])
    return out


def validate_attribution_row(row: dict) -> list[str]:
    """출처 표시 파일 한 줄 검사. 정해진 칸 말고는 아무것도 없어야 합니다."""
    errors: list[str] = []
    extra = sorted(k for k in row if k not in ATTRIBUTION_COLUMNS)
    if extra:
        errors.append(f"출처 표시 파일에 둘 수 없는 칸: {extra}")
    get = lambda k: (row.get(k) or "").strip()  # noqa: E731
    for k in ATTRIBUTION_COLUMNS:
        if not get(k):
            errors.append(f"필수 칸 비어 있음: {k}")
    if get("photo_id") and not _HEX64.match(get("photo_id")):
        errors.append("photo_id는 SHA-256 소문자 16진수 64자여야 함")
    source, lic = get("source"), get("license")
    if source and source not in ATTRIBUTION_SOURCES:
        errors.append(f"출처 표시 파일에 넣지 않는 출처: {source!r}")
    if lic and lic not in INTERNET_LICENSES:
        errors.append(f"허용되지 않은 라이선스: {lic!r}")
    if source == "mapillary" and lic and lic != "CC-BY-SA-4.0":
        errors.append("Mapillary 사진은 CC-BY-SA-4.0이어야 함")
    if get("retrieved"):
        try:
            if not _DATE.match(get("retrieved")):
                raise ValueError
            date.fromisoformat(get("retrieved"))
        except ValueError:
            errors.append("retrieved는 YYYY-MM-DD 날짜여야 함")
    if get("modified") and get("modified") not in ("yes", "no"):
        errors.append("modified는 yes 또는 no")
    for k, v in row.items():
        kind = _location_like(v if isinstance(v, str) else "")
        if kind:
            errors.append(f"{kind}로 보이는 값이 있음: 칸 {k}")
    if source in ATTRIBUTION_SOURCES:
        errors += _check_urls(source, lic, get("source_url"), get("license_url"))
    return errors


def validate_attribution_file(path: str | Path = ATTRIBUTION_FILE) -> dict[int, list[str]]:
    """출처 표시 파일 전체 검사. 머리줄이 정확히 ATTRIBUTION_COLUMNS여야 합니다."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ATTRIBUTION_COLUMNS:
            return {1: [f"머리줄이 정해진 칸 {ATTRIBUTION_COLUMNS}과 다름: {reader.fieldnames}"]}
        rows = list(reader)
    problems: dict[int, list[str]] = {}
    seen: dict[str, int] = {}
    for i, row in enumerate(rows, start=2):
        errs = validate_attribution_row(row)
        pid = (row.get("photo_id") or "").strip()
        if pid in seen:
            errs.append(f"photo_id 중복 (줄 {seen[pid]})")
        else:
            seen[pid] = i
        if errs:
            problems[i] = errs
    return problems


def write_attribution(manifest_path: str | Path,
                      out_path: str | Path = ATTRIBUTION_FILE) -> int:
    """data/ 안 전체 목록에서 출처 표시 파일을 다시 만듭니다. 쓴 줄 수를 돌려줌.

    전체 목록에 오류가 있거나, 만든 파일이 검사를 통과하지 못하면 ValueError.
    """
    problems = validate_manifest(manifest_path)
    if problems:
        raise ValueError(f"전체 목록에 오류 있는 줄 {len(problems)}개. 먼저 고쳐야 함")
    rows = attribution_rows(read_manifest(manifest_path))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ATTRIBUTION_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    bad = validate_attribution_file(tmp)
    if bad:
        tmp.unlink()
        raise ValueError(f"만든 출처 표시 파일이 검사를 통과하지 못함: {bad}")
    tmp.replace(out_path)
    return len(rows)


def read_manifest(path: str | Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"머리줄에 빠진 칸: {missing}")
        return list(reader)


def validate_manifest(path: str | Path) -> dict[int, list[str]]:
    """목록 전체 검사. {줄 번호(머리줄=1): [오류, ...]}. 비어 있으면 통과."""
    problems: dict[int, list[str]] = {}
    seen: dict[str, int] = {}
    for i, row in enumerate(read_manifest(path), start=2):
        errs = validate_row(row)
        pid = (row.get("photo_id") or "").strip()
        if pid in seen:
            errs.append(f"photo_id 중복 (줄 {seen[pid]})")
        else:
            seen[pid] = i
        if errs:
            problems[i] = errs
    return problems


def main(argv: list[str] | None = None) -> int:
    import sys
    args = sys.argv[1:] if argv is None else argv
    usage = ("사용법: python -m pipeline.manifest <photos.csv>            전체 목록 검사\n"
             "        python -m pipeline.manifest attribution <photos.csv>  출처 표시 파일 만들기\n"
             "        python -m pipeline.manifest check-attribution [파일]  출처 표시 파일 검사")
    if args[:1] == ["attribution"] and len(args) in (2, 3):
        n = write_attribution(args[1], *(args[2:] or [ATTRIBUTION_FILE]))
        print(f"출처 표시 파일 {n}줄 씀")
        return 0
    if args[:1] == ["check-attribution"] and len(args) in (1, 2):
        problems = validate_attribution_file(*(args[1:] or [ATTRIBUTION_FILE]))
        for line, errs in problems.items():
            for e in errs:
                print(f"줄 {line}: {e}")
        print("통과" if not problems else f"오류 있는 줄 {len(problems)}개")
        return 0 if not problems else 2
    if len(args) != 1:
        print(usage)
        return 1
    problems = validate_manifest(args[0])
    for line, errs in problems.items():
        for e in errs:
            print(f"줄 {line}: {e}")
    print("통과" if not problems else f"오류 있는 줄 {len(problems)}개")
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
