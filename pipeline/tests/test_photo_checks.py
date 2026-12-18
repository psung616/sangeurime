"""photo_checks 테스트: 정답을 아는 합성 지형과 가짜 사진만 씀."""

import numpy as np
import pytest

from geo.renderer import Terrain, render_panorama
from pipeline import photo_checks as P

LAT0, LON0, STEP = 38.10, 127.00, 1 / 3600  # 약 30 m 격자


def _terrain(ridge_m: float = 600.0, ridge_lat: float = 38.045, base: float = 50.0, high_ground: bool = False):
    """남북 0.2°, 동서 0.2° 평지(base m). ridge_lat 근처 동서 방향 능선."""
    n = 720
    lats = LAT0 - np.arange(n) * STEP
    elev = np.full((n, n), base, np.float32)
    band = np.abs(lats - ridge_lat) < 0.003
    elev[band, :] = ridge_m
    if high_ground:  # 관측점 주변만 높은 대지
        elev[300:420, 300:420] = 400.0
    return Terrain(elev=elev, lat0=LAT0, lon0=LON0, dlat=STEP, dlon=STEP)


OBS = (38.0, 127.1)  # 능선은 북쪽 약 5 km


def _pano(t, lat=OBS[0], lon=OBS[1]):
    return render_panorama(t, lat, lon, az_step_deg=1.0, keep_grid=True, radius_m=20_000)


def test_ridge_north_visible_south_not():
    t = _terrain()
    p = _pano(t)
    assert P.terrain_verdict(p, 0.0, t)["terrain_visible"] == "yes"       # 북쪽: 능선 약 6° 위
    south = P.terrain_verdict(p, 180.0, t)
    assert south["terrain_visible"] == "no" and south["max_elev_far_deg"] < 0.3
    assert P.terrain_verdict(p, None, t)["terrain_visible"] == "yes"     # 방향 모르면 360°


def test_near_slope_does_not_count():
    t = _terrain(ridge_m=50.0)                       # 능선 없음
    t.elev[358:362, 358:362] = 70.0                   # 관측점 바로 옆(100 m 안) 둔덕
    p = _pano(t, lat=LAT0 - 360 * STEP - 0.0005, lon=LON0 + 360 * STEP)
    v = P.terrain_verdict(p, None, t)
    assert v["terrain_visible"] == "no" and v["max_elev_near_deg"] > v["max_elev_far_deg"]


def test_high_viewpoint_is_maybe():
    t = _terrain(ridge_m=50.0, high_ground=True)
    p = _pano(t, lat=LAT0 - 360 * STEP, lon=LON0 + 360 * STEP)
    v = P.terrain_verdict(p, None, t)
    assert v["terrain_visible"] in ("maybe", "yes")
    if v["terrain_visible"] == "maybe":
        assert v["reason"] == "high_viewpoint"


def test_sector_mask_wraps():
    az = np.array([0.0, 30.0, 40.0, 340.0, 320.0])
    assert P.sector_mask(az, 0.0).tolist() == [True, True, False, True, False]
    assert P.sector_mask(az, None).all()


def _img(seed=0, size=256):
    rng = np.random.default_rng(seed)
    return (rng.random((size, size)) * 255).astype(np.uint8)


def test_blur_score_orders():
    import cv2
    sharp = np.kron((np.indices((32, 32)).sum(0) % 2).astype(np.uint8) * 255, np.ones((16, 16), np.uint8))
    blurred = cv2.GaussianBlur(sharp, (31, 31), 10)
    assert P.blur_score(sharp) > P.blur_score(blurred) * 5


def test_phash_resize_close_different_far():
    import cv2
    a = cv2.GaussianBlur(_img(1, 512), (9, 9), 3)
    a_small = cv2.resize(a, (300, 300))
    b = cv2.GaussianBlur(_img(2, 512), (9, 9), 3)
    assert P.hamming(P.phash(a), P.phash(a_small)) <= P.PHASH_NEAR
    assert P.hamming(P.phash(a), P.phash(b)) > P.PHASH_NEAR


def test_duplicates_drop_training_side():
    items = [{"photo_id": "t", "phash": 0b1111, "split": "train"},
             {"photo_id": "e", "phash": 0b1110, "split": "eval"},
             {"photo_id": "v1", "phash": 0xFFFFFFFF00000000, "split": "val"},
             {"photo_id": "v2", "phash": 0xFFFFFFFF00000001, "split": "val"},
             {"photo_id": "x", "phash": 0x00000000FFFF0000, "split": "train"}]
    dups = P.find_duplicates(items)
    cross = [d for d in dups if d["cross_split"]]
    assert len(cross) == 1 and cross[0]["drop"] == "t" and cross[0]["keep"] == "e"
    same = [d for d in dups if not d["cross_split"]]
    assert len(same) == 1 and same[0]["drop"] == "v2"


def test_same_split_keeps_higher_resolution_then_sharper():
    items = [{"photo_id": "a", "phash": 1, "split": "eval", "pixels": 100, "blur": 900.0},
             {"photo_id": "b", "phash": 1, "split": "eval", "pixels": 200, "blur": 10.0}]
    assert P.find_duplicates(items)[0]["keep"] == "b"            # 화소 수 먼저
    items[1]["pixels"] = 100
    assert P.find_duplicates(items)[0]["keep"] == "a"            # 같으면 선명한 쪽


def test_apply_exclusions_marks_only():
    rows = [{"photo_id": "a", "split": "eval", "note": ""}, {"photo_id": "b", "split": "inbox", "note": "얼굴"},
            {"photo_id": "c", "split": "train", "note": ""}, {"photo_id": "d", "split": "excluded", "note": "x"}]
    table = [{"photo_id": "a", "dup_of": "zzzz", "blur_low": ""}, {"photo_id": "b", "dup_of": "", "blur_low": "yes"},
             {"photo_id": "c", "dup_of": "", "blur_low": ""}, {"photo_id": "d", "dup_of": "q", "blur_low": "yes"}]
    out, n = P.apply_exclusions(rows, table, "2026-12-18")
    assert [r["split"] for r in out] == ["excluded", "excluded", "train", "excluded"]
    assert "이전 eval" in out[0]["note"] and out[1]["note"].startswith("얼굴; ") and out[3]["note"] == "x"
    assert n["중복"] == 1 and n["흐림 의심"] == 1
