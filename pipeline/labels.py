"""라벨 파일(사진 1장 = JSON 1개) 형식 검사. 형식은 pipeline/README.md 4절.

    errors = validate_label(obj)   # 빈 리스트면 통과
"""

from __future__ import annotations

import re

SCHEMA = "sangeurime.label.v1"
STATUSES = {"draft", "confirmed", "rejected"}
# 정답 신뢰도 등급 (eval/README.md 5절)
GRADES = {"A", "B", "C", "D"}
TRUTH_SOURCES = {"hand_aligned", "model_confirmed", "mapillary_computed", "phone_sensor",
                 "exif_location_only"}
# 누가 만들었나. Claude가 직접 판단한 값은 학습 라벨로 쓰지 않음 (원칙 2, D-008)
MADE_BY = re.compile(r"^(renderer|model:E\d{3,}|ceo_hand|mapillary|phone_sensor|exif)$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_label(obj: dict) -> list[str]:
    e: list[str] = []
    if obj.get("schema") != SCHEMA:
        e.append(f"schema는 {SCHEMA}")
    if not _HEX64.match(str(obj.get("photo_id", ""))):
        e.append("photo_id는 SHA-256 64자")
    size = obj.get("image_size")
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and v > 0 for v in size)):
        e.append("image_size는 [가로, 세로] 양의 정수")
        size = None
    if obj.get("status") not in STATUSES:
        e.append(f"status는 {sorted(STATUSES)} 중 하나")
    if obj.get("truth_grade") not in GRADES:
        e.append("truth_grade는 A/B/C/D")
    if obj.get("truth_source") not in TRUTH_SOURCES:
        e.append(f"truth_source는 {sorted(TRUTH_SOURCES)} 중 하나")
    if not MADE_BY.match(str(obj.get("made_by", ""))):
        e.append("made_by 값이 잘못됨 (renderer, model:E###, ceo_hand, mapillary, phone_sensor, exif)")

    # 위치(좌표)는 라벨에 넣지 않음 (data/private/locations.csv에만)
    for k in ("lat", "lon", "latitude", "longitude", "camera_position", "location", "gps"):
        if k in obj:
            e.append(f"라벨에 좌표 칸({k})을 넣지 않음")

    al = obj.get("alignment")
    if al is None:
        if obj.get("truth_grade") in ("A", "B", "C"):
            e.append("A~C 등급은 alignment가 필요함")
    else:
        for k in ("heading_deg", "pitch_deg", "roll_deg", "hfov_deg"):
            if not _num(al.get(k)):
                e.append(f"alignment.{k}는 숫자")
        if _num(al.get("heading_deg")) and not 0 <= al["heading_deg"] < 360:
            e.append("heading_deg는 0 이상 360 미만 (정북 0, 시계 방향)")
        if _num(al.get("pitch_deg")) and not -90 <= al["pitch_deg"] <= 90:
            e.append("pitch_deg는 -90~90")
        if _num(al.get("roll_deg")) and not -180 <= al["roll_deg"] <= 180:
            e.append("roll_deg는 -180~180")
        if _num(al.get("hfov_deg")) and not 1 <= al["hfov_deg"] <= 360:
            e.append("hfov_deg는 1~360")

    peaks = obj.get("peaks")
    if not isinstance(peaks, list):
        e.append("peaks는 목록")
        peaks = []
    for i, p in enumerate(peaks):
        if not str(p.get("peak_id", "")).strip() or not str(p.get("name", "")).strip():
            e.append(f"peaks[{i}]: peak_id와 name 필요")
        x, y = p.get("x"), p.get("y")
        if not (_num(x) and _num(y)):
            e.append(f"peaks[{i}]: x, y는 숫자(픽셀)")
        elif size and not (0 <= x < size[0] and 0 <= y < size[1]):
            e.append(f"peaks[{i}]: 화면 밖 좌표")
    if obj.get("status") == "confirmed" and not obj.get("reviewed_by"):
        e.append("confirmed 라벨은 reviewed_by가 필요함")
    return e
