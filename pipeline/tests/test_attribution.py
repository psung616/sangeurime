"""출처 표시 파일(D-019) 검사. 가짜 값만 씀 (실제 사진, 좌표, 키 없음)."""

import csv

import pytest

from pipeline.manifest import (ATTRIBUTION_COLUMNS, ATTRIBUTION_FILE, COLUMNS,
                               attribution_rows, sanitize_source_url,
                               validate_attribution_file, validate_attribution_row,
                               validate_row, write_attribution)

PID = "a" * 64
COMMONS = "https://commons.wikimedia.org/wiki/File:Example_peak.jpg"
MLY = "https://www.mapillary.com/app/?pKey=123456"


def mrow(**kw):
    """전체 목록(data/manifest/photos.csv) 한 줄."""
    base = {
        "photo_id": PID, "source": "wikimedia", "source_url": COMMONS,
        "author": "Example Photographer", "license": "CC-BY-4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "retrieved": "2026-12-17", "modified": "no", "use": "train_ok",
        "face_check": "clear", "mountain_group": "g01", "split": "train",
        "note": "메모는 출처 표시 파일에 들어가면 안 됨",
    }
    base.update(kw)
    return base


def arow(**kw):
    """출처 표시 파일 한 줄."""
    base = {k: v for k, v in mrow().items() if k in ATTRIBUTION_COLUMNS}
    base.update(kw)
    return base


# ---- 주소 정리 ------------------------------------------------------------

@pytest.mark.parametrize("url", [
    COMMONS,
    "http://commons.wikimedia.org/wiki/File:Example_peak.jpg",
    "https://commons.wikimedia.org/wiki/File:Example peak.jpg",
    "https://commons.wikimedia.org/wiki/File:Example_peak.jpg?uselang=ko#Summary",
    "https://commons.m.wikimedia.org/wiki/File:Example_peak.jpg",
    "https://commons.wikimedia.org/wiki/Image:Example_peak.jpg",
    "https://commons.wikimedia.org/w/index.php?title=File:Example_peak.jpg&oldid=5",
    "https://commons.wikimedia.org/wiki/File%3AExample_peak.jpg",
])
def test_commons_urls_become_canonical(url):
    assert sanitize_source_url("wikimedia", url) == COMMONS


def test_commons_unicode_name_is_stable():
    url = "https://commons.wikimedia.org/wiki/File:북한산_(1).jpg"
    clean = sanitize_source_url("wikimedia", url)
    assert clean.startswith("https://commons.wikimedia.org/wiki/File:")
    assert sanitize_source_url("wikimedia", clean) == clean  # 두 번 해도 같음


def test_commons_curid():
    url = "https://commons.wikimedia.org/w/index.php?curid=12345"
    assert sanitize_source_url("wikimedia", url) == url


@pytest.mark.parametrize("url", [
    "https://commons.wikimedia.org/wiki/Special:Map/15/1.2345/2.3456/en",
    "https://commons.wikimedia.org/w/index.php?title=Special:Map/15/1.2345/2.3456",
    "https://geohack.toolforge.org/geohack.php?params=1_23_45_N_2_34_56_E_",
    "https://wikimap.toolforge.org/?lat=1.2345&lon=2.3456&zoom=15",
    "https://www.openstreetmap.org/?mlat=1.2345&mlon=2.3456#map=15/1.2345/2.3456",
    "https://upload.wikimedia.org/wikipedia/commons/a/ab/Example_peak.jpg",
    "https://commons.wikimedia.org/wiki/Category:Example_mountain",
    "https://commons.wikimedia.org/wiki/File:Peak_at_1.23456,_2.34567.jpg",
    "https://commons.wikimedia.org/wiki/File:Peak_1°23′_N.jpg",
    "https://commons.wikimedia.org/wiki/File:Peak_1_23_N_2_34_E.jpg",
    "ftp://commons.wikimedia.org/wiki/File:Example_peak.jpg",
    "",
])
def test_commons_bad_urls_rejected(url):
    with pytest.raises(ValueError):
        sanitize_source_url("wikimedia", url)


@pytest.mark.parametrize("url", [
    MLY,
    "https://www.mapillary.com/app/?lat=1.2345&lng=2.3456&z=17&pKey=123456&focus=photo",
    "https://mapillary.com/app?pKey=123456&lat=1.2345&lng=2.3456",
])
def test_mapillary_urls_lose_coordinates(url):
    assert sanitize_source_url("mapillary", url) == MLY


@pytest.mark.parametrize("url", [
    "https://www.mapillary.com/app/?lat=1.2345&lng=2.3456&z=17",        # 이미지 ID 없음
    "https://graph.mapillary.com/123456?fields=thumb_2048_url",          # API 주소
    "https://graph.mapillary.com/images?access_token=MLY|1|x&bbox=1,2,3,4",
    "https://www.mapillary.com/app/?pKey=123456&access_token=MLY|1|x",   # 토큰
    "https://www.mapillary.com/app/?pKey=abc",
])
def test_mapillary_bad_urls_rejected(url):
    with pytest.raises(ValueError):
        sanitize_source_url("mapillary", url)


@pytest.mark.parametrize("src", ["own", "collect_web", "flickr", "unsplash"])
def test_other_sources_not_in_attribution(src):
    with pytest.raises(ValueError):
        sanitize_source_url(src, COMMONS)


# ---- 전체 목록 검사도 정규 주소를 요구 ---------------------------------------

def test_manifest_requires_canonical_url():
    assert validate_row(mrow()) == []
    errs = validate_row(mrow(source_url=COMMONS + "?uselang=ko"))
    assert any("정규 주소" in e for e in errs)


def test_manifest_license_url_must_match_license():
    assert validate_row(mrow(license_url="https://creativecommons.org/licenses/by-sa/4.0/")) != []
    assert validate_row(mrow(license="CC0-1.0",
                             license_url="https://creativecommons.org/publicdomain/zero/1.0/")) == []
    assert validate_row(mrow(license_url="https://creativecommons.org/licenses/by/4.0/?x=1")) != []


# ---- 뽑기 ------------------------------------------------------------------

def test_attribution_rows_only_internet_and_only_allowed_columns():
    rows = [
        mrow(photo_id="c" * 64,
             source_url="https://commons.wikimedia.org/wiki/File:Example_peak.jpg?uselang=ko"),
        mrow(photo_id="b" * 64, source="mapillary", license="CC-BY-SA-4.0",
             license_url="https://creativecommons.org/licenses/by-sa/4.0/",
             use="eval_only", split="eval",
             source_url="https://www.mapillary.com/app/?lat=1.2345&lng=2.3456&pKey=123456"),
        mrow(photo_id="d" * 64, source="own", source_url="", license_url="",
             author="owner", license="OWN"),
        mrow(photo_id="e" * 64, source="collect_web", source_url="", license_url="",
             author="u07", license="CONSENT"),
    ]
    out = attribution_rows(rows)
    assert [r["photo_id"][0] for r in out] == ["b", "c"]          # photo_id 순, 인터넷만
    for r in out:
        assert list(r) == ATTRIBUTION_COLUMNS
        assert validate_attribution_row(r) == []
    assert out[0]["source_url"] == MLY                             # 좌표 매개변수 제거
    assert out[1]["source_url"] == COMMONS
    flat = repr(out)
    for secret in ("u07", "owner", "g01", "train", "eval", "메모", "1.2345"):
        assert secret not in flat


def test_attribution_rows_reject_unfixable_url():
    with pytest.raises(ValueError):
        attribution_rows([mrow(source_url="https://geohack.toolforge.org/geohack.php?params=1_2_N_3_4_E")])


def test_write_attribution_end_to_end(tmp_path):
    manifest = tmp_path / "photos.csv"
    with open(manifest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerow(mrow())
        w.writerow(mrow(photo_id="f" * 64, source="collect_web", source_url="",
                        license_url="", author="u03", license="CONSENT"))
    out = tmp_path / "attribution" / "web_photos.csv"
    assert write_attribution(manifest, out) == 1
    assert validate_attribution_file(out) == {}
    text = out.read_text(encoding="utf-8")
    assert text.splitlines()[0] == ",".join(ATTRIBUTION_COLUMNS)
    assert "u03" not in text and "g01" not in text and "train" not in text


def test_write_attribution_refuses_bad_manifest(tmp_path):
    manifest = tmp_path / "photos.csv"
    with open(manifest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerow(mrow(note="1.23456, 2.34567"))  # 좌표가 섞인 줄
    with pytest.raises(ValueError):
        write_attribution(manifest, tmp_path / "out.csv")
    assert not (tmp_path / "out.csv").exists()


# ---- 출처 표시 파일 검사 ------------------------------------------------------

@pytest.mark.parametrize("extra", ["lat", "lon", "mountain_group", "split", "note",
                                   "use", "face_check", "heading"])
def test_attribution_row_rejects_extra_columns(extra):
    assert validate_attribution_row({**arow(), extra: "x"}) != []


@pytest.mark.parametrize("col,val", [
    ("author", "Someone at 1.23456, 2.34567"),
    ("author", "someone@example.com"),
    ("author", "MLY|123|abc"),
    ("source_url", "https://www.mapillary.com/app/?lat=1.2345&lng=2.3456&pKey=1"),
    ("source_url", "https://commons.wikimedia.org/wiki/Special:Map/15/1.2345/2.3456"),
    ("license", "CC-BY-NC-4.0"),
    ("source", "collect_web"),
    ("photo_id", "ABC"),
    ("retrieved", "어제"),
])
def test_attribution_row_rejects_bad_values(col, val):
    assert validate_attribution_row(arow(**{col: val})) != []


def test_attribution_file_header_must_match(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("photo_id,source,source_url,author,license,license_url,retrieved,modified,lat\n",
                 encoding="utf-8")
    assert 1 in validate_attribution_file(p)


def test_committed_attribution_file_is_clean():
    """git에 올라가는 출처 표시 파일 자체를 검사 (D-019)."""
    assert ATTRIBUTION_FILE.exists()
    assert validate_attribution_file(ATTRIBUTION_FILE) == {}
