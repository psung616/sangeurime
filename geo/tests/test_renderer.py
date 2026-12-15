"""렌더러 테스트: 정답을 아는 합성 지형 (실데이터 없이)."""

import math

import numpy as np
import pytest

from geo.renderer import (EARTH_RADIUS_M, Peak, Terrain, curvature_drop_m, destination,
                          distance_azimuth, elevation_angle_deg, render_panorama, visible_peaks)

LAT, LON = 37.5, 127.0  # 합성 장면 기준점 (실제 지형과 무관)


def synth_terrain(half_deg: float, res_arcsec: float, mesas) -> Terrain:
    """평평한 땅(0m) 위에 꼭대기가 평평한 원뿔 산(mesa)들을 올린 위경도 격자.

    mesas: (center_lat, center_lon, H, top_radius_m, base_radius_m)
    """
    d = res_arcsec / 3600.0
    n = int(round(2 * half_deg / d)) + 1
    lats = LAT + half_deg - np.arange(n) * d
    lons = LON - half_deg + np.arange(n) * d
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    z = np.zeros_like(LA)
    for clat, clon, H, rt, rb in mesas:
        r, _ = distance_azimuth(clat, clon, LA, LO)
        z = np.maximum(z, np.clip(H * (rb - r) / (rb - rt), 0.0, H))
    return Terrain(elev=z.astype(np.float32), lat0=lats[0], lon0=lons[0], dlat=d, dlon=d)


def az_index(pano, az):
    return int(np.argmin(np.abs(((pano.azimuth_deg - az) + 180) % 360 - 180)))


def test_flat_ground_cone_elevation_angle():
    """평평한 땅, 북쪽 8km 원뿔 산(높이 500m): 하늘선 올려본 각 = 계산식."""
    H, D, rt, rb = 500.0, 8000.0, 40.0, 2000.0
    clat, clon = destination(LAT, LON, 0.0, D)
    t = synth_terrain(0.12, 1.0, [(float(clat), float(clon), H, rt, rb)])
    pano = render_panorama(t, LAT, LON, radius_m=15000)
    assert pano.ground_m == pytest.approx(0.0, abs=1e-6)
    near = D - rt  # 평평한 꼭대기의 가장 가까운 가장자리가 가장 높게 보임
    expected = math.degrees(math.atan((H - 1.6 - curvature_drop_m(near)) / near))
    j = az_index(pano, 0.0)
    assert pano.skyline_elev_deg[j] == pytest.approx(expected, abs=0.05)
    assert pano.skyline_dist_m[j] == pytest.approx(near, abs=120)
    # 산이 없는 남쪽은 평평한 땅: 하늘선은 0° 바로 아래
    assert -0.5 < pano.skyline_elev_deg[az_index(pano, 180.0)] < 0.0
    vis = visible_peaks(t, pano, [Peak("원뿔", float(clat), float(clon), ele=H)])
    assert len(vis) == 1
    assert vis[0]["azimuth_deg"] == pytest.approx(0.0, abs=0.01) or vis[0]["azimuth_deg"] > 359.99
    assert vis[0]["distance_m"] == pytest.approx(D, rel=1e-6)


def test_front_peak_hides_back_peak():
    """같은 방향 앞 산(3km, 600m)이 뒤 산(10km, 700m) 꼭대기를 가림. 옆 방향 뒤 산은 보임."""
    front = destination(LAT, LON, 90.0, 3000.0)
    back = destination(LAT, LON, 90.0, 10000.0)
    side = destination(LAT, LON, 150.0, 10000.0)
    mesas = [(float(front[0]), float(front[1]), 600.0, 40.0, 1500.0),
             (float(back[0]), float(back[1]), 700.0, 40.0, 1500.0),
             (float(side[0]), float(side[1]), 700.0, 40.0, 1500.0)]
    t = synth_terrain(0.15, 1.0, mesas)
    pano = render_panorama(t, LAT, LON, radius_m=14000)
    peaks = [Peak("앞산", *map(float, front), ele=600.0),
             Peak("뒷산", *map(float, back), ele=700.0),
             Peak("옆뒷산", *map(float, side), ele=700.0)]
    names = {v["name"] for v in visible_peaks(t, pano, peaks)}
    assert names == {"앞산", "옆뒷산"}
    # 하늘선도 앞 산이 만듦
    assert pano.skyline_dist_m[az_index(pano, 90.0)] < 4000


def test_far_curvature_correction():
    """50km 밖 산: 곡률+굴절 보정 d^2(1-k)/2R 이 계산식과 맞고, 렌더 결과에도 반영됨."""
    d = 50_000.0
    assert curvature_drop_m(d, k=0.13) == pytest.approx(d * d * 0.87 / (2 * EARTH_RADIUS_M))
    assert curvature_drop_m(d, k=0.13) == pytest.approx(170.7, abs=0.1)
    assert curvature_drop_m(d, k=0.0) == pytest.approx(196.2, abs=0.1)
    H, rt, rb = 1000.0, 300.0, 3000.0
    clat, clon = destination(LAT, LON, 0.0, d)
    t = synth_terrain(0.5, 3.0, [(float(clat), float(clon), H, rt, rb)])
    for k in (0.13, 0.0):
        pano = render_panorama(t, LAT, LON, radius_m=55000, az_start_deg=-1.0, az_end_deg=1.05,
                               rel_step=0.0005, k=k)
        near = d - rt
        expected = math.degrees(math.atan((H - 1.6 - curvature_drop_m(near, k)) / near))
        flat_earth = math.degrees(math.atan((H - 1.6) / near))
        got = pano.skyline_elev_deg[az_index(pano, 0.0)]
        assert got == pytest.approx(expected, abs=0.02)
        assert flat_earth - got > 0.15  # 보정을 빼먹으면 이 테스트가 깨짐
    # 함수 자체도 같은 식
    assert elevation_angle_deg(H, 1.6, near, k=0.13) == pytest.approx(
        math.degrees(math.atan((H - 1.6 - curvature_drop_m(near, 0.13)) / near)))


def test_ground_override_for_sharp_summit():
    """뾰족한 꼭대기: DEM 이 낮게 잡으면 옆 지형에 가려 먼 산이 안 보임. 실제 높이를 주면 보임."""
    # 관측점 옆 150m 에 DEM 지면보다 20m 높은 둔덕, 그 너머 북쪽 10km 에 낮은 산(꼭대기가 수평선 아래)
    knob = destination(LAT, LON, 0.0, 150.0)
    far = destination(LAT, LON, 0.0, 10000.0)
    mesas = [(LAT, LON, 100.0, 5.0, 60.0),                       # 관측 봉우리(DEM 에선 깎여 낮음)
             (float(knob[0]), float(knob[1]), 120.0, 10.0, 60.0),  # 옆 바위
             (float(far[0]), float(far[1]), 60.0, 40.0, 1500.0)]   # 먼 낮은 산
    t = synth_terrain(0.12, 1.0, mesas)
    peak = [Peak("먼산", float(far[0]), float(far[1]), ele=60.0)]
    low = render_panorama(t, LAT, LON, radius_m=12000)              # DEM 지면 약 100m
    assert visible_peaks(t, low, peak) == []
    high = render_panorama(t, LAT, LON, radius_m=12000, ground_m=160.0)
    assert high.eye_m == pytest.approx(161.6)
    assert [v["name"] for v in visible_peaks(t, high, peak)] == ["먼산"]
