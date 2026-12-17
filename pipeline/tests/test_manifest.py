"""manifest 한 줄 검사와 라벨 형식 검사 (가짜 값만 씀, 실제 사진, 좌표 없음)."""

import csv

import pytest

from pipeline.labels import validate_label
from pipeline.manifest import COLUMNS, decide_use, validate_manifest, validate_row

PID = "a" * 64


def row(**kw):
    base = {
        "photo_id": PID, "source": "wikimedia",
        "source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg",
        "author": "Example Photographer", "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "retrieved": "2026-12-17", "modified": "no", "use": "train_ok",
        "face_check": "clear", "mountain_group": "g01", "split": "train", "note": "",
    }
    base.update(kw)
    return base


def test_good_rows_pass():
    assert validate_row(row()) == []
    assert validate_row(row(source="own", source_url="", license_url="", author="owner",
                            license="OWN")) == []
    assert validate_row(row(source="collect_web", source_url="", license_url="",
                            author="u01", license="CONSENT", split="val")) == []
    by_sa = "https://creativecommons.org/licenses/by-sa/4.0/"
    assert validate_row(row(license="CC-BY-SA-4.0", use="eval_only", split="eval",
                            license_url=by_sa)) == []
    assert validate_row(row(source="mapillary", license="CC-BY-SA-4.0", use="eval_only",
                            split="eval", license_url=by_sa,
                            source_url="https://www.mapillary.com/app/?pKey=123")) == []


def test_decide_use():
    assert decide_use("CC0-1.0") == "train_ok"
    assert decide_use("CC-BY-SA-3.0") == "eval_only"
    with pytest.raises(ValueError):
        decide_use("CC-BY-NC-4.0")


@pytest.mark.parametrize("split", ["train", "val"])
def test_by_sa_in_training_rejected(split):
    errs = validate_row(row(license="CC-BY-SA-4.0", use="eval_only", split=split))
    assert any("D-016" in e for e in errs)


def test_by_sa_marked_train_ok_rejected():
    # 용도를 손으로 train_ok로 바꿔도 라이선스와 안 맞으면 거부
    errs = validate_row(row(license="CC-BY-SA-4.0", use="train_ok", split="eval"))
    assert any("use가 라이선스와 맞지 않음" in e for e in errs)


@pytest.mark.parametrize("col", ["photo_id", "author", "license", "retrieved", "use",
                                 "face_check", "split", "source_url", "license_url"])
def test_missing_required_rejected(col):
    assert any(col in e for e in validate_row(row(**{col: ""})))


def test_own_photo_needs_no_url():
    r = row(source="own", source_url="", license_url="", author="owner", license="OWN")
    assert validate_row(r) == []


@pytest.mark.parametrize("lic", ["CC-BY-NC-4.0", "CC-BY-ND-4.0", "GFDL", "unknown", "OWN"])
def test_bad_license_for_internet(lic):
    assert validate_row(row(license=lic)) != []


@pytest.mark.parametrize("src", ["flickr", "unsplash", "pexels", "somewhere"])
def test_blocked_sources(src):
    assert validate_row(row(source=src)) != []


def test_mapillary_must_be_by_sa():
    assert validate_row(row(source="mapillary", license="CC-BY-4.0")) != []


@pytest.mark.parametrize("face", ["face", "plate", "unchecked"])
@pytest.mark.parametrize("split", ["train", "val", "eval"])
def test_face_blocks_split(face, split):
    lic = {"eval": ("CC-BY-SA-4.0", "eval_only")}.get(split, ("CC-BY-4.0", "train_ok"))
    assert validate_row(row(face_check=face, split=split, license=lic[0], use=lic[1])) != []


def test_face_ok_when_excluded_or_inbox():
    assert validate_row(row(face_check="face", split="excluded")) == []
    assert validate_row(row(face_check="unchecked", split="inbox", mountain_group="")) == []


def test_split_needs_group():
    assert any("mountain_group" in e for e in validate_row(row(mountain_group="")))


def test_coordinates_rejected():
    assert validate_row({**row(), "lat": "1"}) != []                 # 좌표 칸
    assert validate_row(row(note="1.23456, 2.34567")) != []        # 값에 섞인 좌표
    assert validate_row(row(source="mapillary", license="CC-BY-SA-4.0", use="eval_only",
                            split="eval",
                            source_url="https://www.mapillary.com/app/?lat=1.5&lng=2.5")) != []


def test_bad_formats():
    assert validate_row(row(photo_id="ABC")) != []
    assert validate_row(row(retrieved="2026/12/17")) != []
    assert validate_row(row(retrieved="2026-13-40")) != []
    assert validate_row(row(modified="maybe")) != []
    assert validate_row(row(split="test")) != []
    assert validate_row({**row(), "extra": "x"}) != []


def test_validate_manifest_file(tmp_path):
    p = tmp_path / "photos.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerow(row())
        w.writerow(row())  # 같은 photo_id
        w.writerow(row(photo_id="b" * 64, license="CC-BY-SA-4.0", use="eval_only"))
    problems = validate_manifest(p)
    assert set(problems) == {3, 4}
    assert any("중복" in e for e in problems[3])


def test_manifest_missing_header(tmp_path):
    p = tmp_path / "photos.csv"
    p.write_text("photo_id,source\n", encoding="utf-8")
    with pytest.raises(ValueError):
        validate_manifest(p)


def label(**kw):
    base = {
        "schema": "sangeurime.label.v1", "photo_id": PID, "image_size": [4000, 3000],
        "status": "confirmed", "truth_grade": "A", "truth_source": "hand_aligned",
        "made_by": "ceo_hand", "reviewed_by": "ceo", "reviewed_at": "2026-12-17",
        "alignment": {"heading_deg": 350.0, "pitch_deg": 2.0, "roll_deg": -0.5,
                      "hfov_deg": 66.0},
        "peaks": [{"peak_id": "osm:node/1", "name": "봉우리A", "x": 1200.5, "y": 800}],
    }
    base.update(kw)
    return base


def test_label_ok():
    assert validate_label(label()) == []
    assert validate_label(label(truth_grade="D", truth_source="exif_location_only",
                                alignment=None, peaks=[], status="draft",
                                made_by="exif", reviewed_by=None)) == []


def test_label_rejects():
    assert validate_label(label(made_by="claude")) != []
    assert validate_label(label(lat=1.0)) != []
    assert validate_label(label(status="confirmed", reviewed_by="")) != []
    assert validate_label(label(alignment={"heading_deg": 360, "pitch_deg": 0,
                                           "roll_deg": 0, "hfov_deg": 60})) != []
    assert validate_label(label(peaks=[{"peak_id": "x", "name": "y", "x": 5000, "y": 1}])) != []
    assert validate_label(label(truth_grade="A", alignment=None)) != []
