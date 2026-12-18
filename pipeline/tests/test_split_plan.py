"""split_plan 테스트 (가짜 값만, 네트워크와 실제 데이터 안 씀)."""

from pipeline import candidates as C
from pipeline import split_plan as S

GROUPS = [
    {"id": "g1", "name": "가", "radius_km": 3.0, "members": [{"name": "a", "lat": 38.0, "lon": 127.0}]},
    {"id": "g2", "name": "나", "radius_km": 3.0, "members": [{"name": "b", "lat": 38.0, "lon": 127.08}]},  # 약 7 km
    {"id": "g3", "name": "다", "radius_km": 3.0, "members": [{"name": "c", "lat": 38.5, "lon": 127.5}]},
]


def _w(pid, group, lat, lon, use="train_ok", uploader="u1", heading=False, nonscene=False):
    return {"pageid": pid, "group": group, "lat": lat, "lon": lon, "use": use, "uploader": uploader,
            "heading_tag": heading, "nonscene_flag": nonscene, "license": "CC0-1.0", "est_thumb_bytes": 1_000_000}


def test_conflicts_10km():
    split = {"g1": "eval", "g2": "train", "g3": "train"}
    assert S.conflicts(_w(1, "g1", 38.0, 127.0), GROUPS, split) == ["g2"]       # 7 km 옆이 다른 쪽
    assert S.conflicts(_w(2, "g3", 38.5, 127.5), GROUPS, split) == []
    split2 = {"g1": "eval", "g2": "eval", "g3": "train"}
    assert S.conflicts(_w(1, "g1", 38.0, 127.0), GROUPS, split2) == []          # 같은 쪽이면 괜찮음


def test_annotate_bysa_only_usable_in_eval():
    split = {"g1": "eval", "g2": "train", "g3": "val"}
    rows = S.annotate([_w(1, "g1", 38.0, 127.0, use="eval_only"), _w(2, "g3", 38.5, 127.5, use="eval_only"),
                       _w(3, "g3", 38.5, 127.5)], GROUPS, split)
    assert [r["usable"] for r in rows] == [True, False, True]


def test_select_caps_and_heading_first():
    rows = [_w(i, "g3", 38.5, 127.5, uploader="u1" if i < 8 else "u2", heading=(i == 9)) for i in range(10)]
    pick = S.select(rows, n=5, per_group=None, per_uploader=3)
    assert len(pick) == 5
    assert pick[0]["pageid"] == 9                                     # 방향 표시 먼저
    assert sum(1 for r in pick if r["uploader"] == "u1") == 3          # 올린 사람 상한
    assert S.select(rows, n=5, per_group=None, per_uploader=3) == pick  # 늘 같은 결과


def test_select_round_robin_groups():
    rows = [_w(i, "g1", 38.0, 127.0, uploader=str(i)) for i in range(10)] + \
           [_w(100 + i, "g3", 38.5, 127.5, uploader=str(i)) for i in range(2)]
    pick = S.select(rows, n=6, per_group=3, per_uploader=None)
    assert sum(r["group"] == "g1" for r in pick) == 3 and sum(r["group"] == "g3" for r in pick) == 2


def test_select_mly_spreads_within_sequence():
    rows = [{"id": f"{i:03d}", "sequence": "s1"} for i in range(10)] + [{"id": "x", "sequence": "s2"}]
    pick = S.select_mly(rows, per_sequence=3)
    s1 = [r["id"] for r in pick if r["sequence"] == "s1"]
    assert len(s1) == 3 and s1[0] == "000" and len(set(s1)) == 3
    assert len(pick) == 4


def test_plan_excludes_conflicts_and_nonscene():
    split = {"g1": "eval", "g2": "train", "g3": "train"}
    wiki = [_w(1, "g1", 38.0, 127.0), _w(2, "g3", 38.5, 127.5), _w(3, "g3", 38.5, 127.5, nonscene=True),
            _w(4, "g2", 38.0, 127.08)]
    p = S.plan(wiki, [], GROUPS, split, S.OPTIONS["C_all"])
    assert p["count"] == {"train": 1, "val": 0, "eval": 0, "mly": 0}
