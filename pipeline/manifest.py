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

    return errors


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
    if len(args) != 1:
        print("사용법: python -m pipeline.manifest <photos.csv>")
        return 1
    problems = validate_manifest(args[0])
    for line, errs in problems.items():
        for e in errs:
            print(f"줄 {line}: {e}")
    print("통과" if not problems else f"오류 있는 줄 {len(problems)}개")
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
