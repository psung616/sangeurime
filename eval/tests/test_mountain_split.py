"""eval/mountain_groups.csv, eval/mountain_split.csv 형식 검사 (저장소 파일 그대로)."""

import csv
import re
from pathlib import Path

EVAL = Path(__file__).resolve().parent.parent
COORD = re.compile(r"-?\d{1,3}\.\d{3,}")


def _rows(name):
    with open(EVAL / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_groups_file():
    rows = _rows("mountain_groups.csv")
    assert list(rows[0].keys()) == ["group_id", "name", "members", "peak_ids"]
    ids = [r["group_id"] for r in rows]
    assert len(ids) == len(set(ids))
    for r in rows:
        assert r["members"] and r["peak_ids"]
        assert len(r["members"].split(";")) == len(r["peak_ids"].split(";"))
        assert all(re.fullmatch(r"osm:node/\d+", p) for p in r["peak_ids"].split(";"))


def test_split_file_matches_groups_and_decisions():
    groups = {r["group_id"] for r in _rows("mountain_groups.csv")}
    rows = _rows("mountain_split.csv")
    assert list(rows[0].keys()) == ["group_id", "split", "assigned", "note"]
    assert {r["group_id"] for r in rows} == groups
    assert all(r["split"] in ("train", "val", "eval") for r in rows)
    ev = {r["group_id"] for r in rows if r["split"] == "eval"}
    assert ev == {"c01", "c02", "c03", "c10", "c11"}                 # D-022 + D-023
    assert {r["group_id"] for r in rows if r["split"] == "val"} == {"c19", "c23"}   # D-023
    for r in rows:                                                    # 모두 확정 (날짜 있음)
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["assigned"])


def test_no_coordinates_in_files():
    for name in ("mountain_groups.csv", "mountain_split.csv"):
        assert not COORD.search((EVAL / name).read_text(encoding="utf-8"))
