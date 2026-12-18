"""after_download 테스트 (가짜 사진, 가짜 값만)."""

from PIL import Image

from eval.overlap import read_hash_list
from pipeline import after_download as A
from pipeline import manifest as M

P1, P2, P3 = "a" * 64, "b" * 64, "c" * 64


def _wiki(pageid, lic="CC-BY-4.0", cats=(), artist="Some Person"):
    return {"pageid": pageid, "title": f"File:Fake ridge {pageid}.jpg", "license": lic, "artist": artist,
            "uploader": "Up", "lat": 1.0, "lon": 2.0, "date_original": "2020-01-01", "categories": list(cats),
            "source": "wikimedia"}


def _state(key, pid, split, group="g1", source="wikimedia", path="x.jpg"):
    return {"key": key, "photo_id": pid, "split": split, "group": group, "source": source, "path": path,
            "retrieved": "2026-12-18", "bytes": 10}


def test_build_rows_clear_hold_and_dupes():
    wiki = {1: _wiki(1), 2: _wiki(2, "CC-BY-SA-4.0", cats=["Roads in Seoul"]), 3: _wiki(3)}
    mly = {"9": {"id": "9", "license": "CC-BY-SA-4.0", "creator": "mlyuser", "lat": 1.0, "lon": 2.0,
                 "source": "mapillary"}}
    state = [_state("wikimedia:1", P1, "train"), _state("wikimedia:2", P2, "eval"),
             _state("wikimedia:3", P1, "train"), _state("mapillary:9", P3, "eval", source="mapillary")]
    rows, locs, review, skipped = A.build_rows(state, wiki, mly, faces={P1: []})
    by = {r["photo_id"]: r for r in rows}
    assert by[P1]["split"] == "train" and by[P1]["face_check"] == "clear"
    assert by[P2]["split"] == "inbox" and by[P2]["face_check"] == "unchecked" and "도로/사람" in by[P2]["note"]
    assert by[P3]["split"] == "inbox" and by[P3]["source_url"] == "https://www.mapillary.com/app/?pKey=9"
    assert len(skipped) == 1 and "중복" in skipped[0]
    assert all(M.validate_row(r) == [] for r in rows)
    assert {r["photo_id"] for r in review} == {P2, P3}
    assert all("lat" not in r for r in rows) and len(locs) == 3


def test_face_hit_holds_photo():
    rows, _, review, _ = A.build_rows([_state("wikimedia:1", P1, "eval")], {1: _wiki(1)}, {},
                                      faces={P1: [{"score": 0.9, "box": [1, 2, 3, 4]}]})
    assert rows[0]["split"] == "inbox" and "얼굴 검출 1개" in rows[0]["note"]
    assert review[0]["faces"][0]["box"] == [1, 2, 3, 4]


def test_bad_artist_falls_back_to_uploader():
    w = _wiki(1, artist="someone@example.com")
    rows, _, _, skipped = A.build_rows([_state("wikimedia:1", P1, "train")], {1: w}, {}, faces={})
    assert rows[0]["author"] == "Up" and not skipped


def test_hash_list_readable_by_overlap(tmp_path):
    p = tmp_path / "eval_v1.txt"
    A.write_hash_list(p, [P2, P1, P1], ["c02", "c01"], "2026-12-18")
    header, hashes = read_hash_list(p)
    assert header["version"] == "1" and header["count"] == "2" and hashes == {P1, P2}


def test_contact_sheet(tmp_path):
    img = tmp_path / "p.jpg"
    Image.new("RGB", (400, 300), "gray").save(img)
    review = [{"photo_id": P1, "path": str(img), "reasons": ["얼굴 검출 1개"], "faces": [{"box": [10, 10, 50, 50]}],
               "planned_split": "eval", "group": "c01"}] * 17
    sheets = A.contact_sheets(review, tmp_path / "rv")
    assert len(sheets) == 2 and all(s.exists() for s in sheets)
    assert (tmp_path / "rv" / "index.csv").read_text(encoding="utf-8").count("\n") == 18


def test_detect_faces_blank_image(tmp_path):
    import pytest
    if not A.YUNET.exists():
        pytest.skip("YuNet 모델 파일 없음")
    img = tmp_path / "blank.jpg"
    Image.new("RGB", (640, 480), (120, 160, 200)).save(img)
    assert A.detect_faces(img) == []
