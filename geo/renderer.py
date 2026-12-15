"""360° 지형 파노라마 렌더러 (시험판 0, DESIGN.md 4.1).

사용법 (nadia용 요약)
---------------------
    from geo.renderer import Terrain, render_panorama

    terrain = Terrain.from_dir("data/dem")          # 한 번만 불러 두고 재사용 (약 1~2초, 200MB)
    pano = render_panorama(terrain, lat, lon)       # 기본: 지면 위 1.6m, 0.1° 간격, 반경 60km, k=0.13
    pano.azimuth_deg       # (3600,) 0=북, 시계 방향, 0.0 ~ 359.9
    pano.skyline_elev_deg  # (3600,) 하늘선 올려본 각(도, 수평선 아래면 음수)
    pano.skyline_dist_m    # (3600,) 그 하늘선을 만든 지형까지의 거리(m)

    # 섭동된 위치를 반복 생성할 때는 terrain 을 재사용하고 lat/lon/height_m 만 바꿉니다.
    # 봉우리: peaks = load_osm_peaks("data/peaks/osm_peaks_raw.json")
    #        vis = visible_peaks(terrain, pano, peaks)  -> 보이는 봉우리 dict 목록

좌표 규칙
- 위도, 경도: WGS84 (DEM 은 EPSG:4326, Copernicus GLO-30 높이는 EGM2008 지오이드 기준)
- 거리: 관측점에서 그 지점까지의 지표 위 거리(대원 거리, 구 반지름 R=6371km)
- 올려본 각: atan((h - h0 - d^2 (1-k) / 2R) / d)
  h0 = 관측 눈높이(지면 + height_m), k = 대기 굴절 계수(기본 0.13).
  d^2/2R 은 지구 곡률로 내려가는 양, 굴절이 그중 k 만큼을 되돌려 줍니다.

방법
- 방위각마다 관측점에서 바깥으로 거리 표본을 찍고(가까운 곳은 촘촘히, 먼 곳은 거리 비례),
  DEM 을 쌍선형 보간해 올려본 각을 계산합니다. 하늘선 = 방위각별 최대 올려본 각.
- 모두 numpy 벡터 연산입니다 (방위각 x 거리 표본 2차원 배열).
"""

from __future__ import annotations

import glob
import json
import math
import os
from dataclasses import dataclass, field

import numpy as np

EARTH_RADIUS_M = 6_371_000.0
DEFAULT_K = 0.13


# ---------------------------------------------------------------------------
# 기본 계산식
# ---------------------------------------------------------------------------
def curvature_drop_m(dist_m, k: float = DEFAULT_K, radius_m: float = EARTH_RADIUS_M):
    """곡률 + 굴절 보정량(m): 거리 d 에서 지형이 내려가 보이는 양 = d^2 (1-k) / 2R."""
    d = np.asarray(dist_m, dtype=np.float64)
    return d * d * (1.0 - k) / (2.0 * radius_m)


def elevation_angle_deg(target_h_m, observer_h_m, dist_m, k: float = DEFAULT_K,
                        radius_m: float = EARTH_RADIUS_M):
    """관측 눈높이 observer_h_m 에서 거리 dist_m, 높이 target_h_m 지점의 올려본 각(도)."""
    d = np.asarray(dist_m, dtype=np.float64)
    dh = np.asarray(target_h_m, dtype=np.float64) - observer_h_m - curvature_drop_m(d, k, radius_m)
    return np.degrees(np.arctan2(dh, d))


def destination(lat_deg, lon_deg, az_deg, dist_m, radius_m: float = EARTH_RADIUS_M):
    """구면에서 (lat, lon) 에서 방위각 az 로 dist 만큼 간 점. 배열 브로드캐스트 가능."""
    phi1 = math.radians(lat_deg)
    lam1 = math.radians(lon_deg)
    th = np.radians(az_deg)
    delta = np.asarray(dist_m, dtype=np.float64) / radius_m
    sin_phi1, cos_phi1 = math.sin(phi1), math.cos(phi1)
    sin_d, cos_d = np.sin(delta), np.cos(delta)
    sin_phi2 = sin_phi1 * cos_d + cos_phi1 * sin_d * np.cos(th)
    phi2 = np.arcsin(np.clip(sin_phi2, -1.0, 1.0))
    lam2 = lam1 + np.arctan2(np.sin(th) * sin_d * cos_phi1, cos_d - sin_phi1 * sin_phi2)
    return np.degrees(phi2), np.degrees(lam2)


def distance_azimuth(lat1, lon1, lat2, lon2, radius_m: float = EARTH_RADIUS_M):
    """(lat1, lon1) 에서 (lat2, lon2) 까지 대원 거리(m)와 처음 방위각(도, 0=북, 시계 방향)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(np.asarray(lon2, dtype=np.float64) - lon1)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    dist = 2 * radius_m * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    az = np.degrees(np.arctan2(np.sin(dl) * np.cos(p2),
                               np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl)))
    return dist, np.mod(az, 360.0)


def range_samples(radius_m: float, near_step_m: float = 15.0, rel_step: float = 0.002,
                  min_dist_m: float = 15.0) -> np.ndarray:
    """거리 표본: 가까운 곳은 near_step_m 간격, 먼 곳은 거리의 rel_step 배 간격."""
    out = []
    d = min_dist_m
    while d <= radius_m:
        out.append(d)
        d += max(near_step_m, rel_step * d)
    return np.asarray(out, dtype=np.float64)


# ---------------------------------------------------------------------------
# 지형 (DEM)
# ---------------------------------------------------------------------------
@dataclass
class Terrain:
    """위경도 격자 DEM. elev[i, j] 는 위도 lat0 - i*dlat, 경도 lon0 + j*dlon 의 격자점 높이(m).

    lat0, lon0 는 첫 행/열 격자점(픽셀 중심) 좌표. dlat, dlon > 0.
    """

    elev: np.ndarray
    lat0: float
    lon0: float
    dlat: float
    dlon: float
    source: str = ""

    @classmethod
    def from_dir(cls, dem_dir: str, pattern: str = "*.tif") -> "Terrain":
        """폴더 안 GeoTIFF 타일(같은 해상도, EPSG:4326)을 하나로 이어 붙입니다."""
        import rasterio
        from rasterio.merge import merge

        files = sorted(glob.glob(os.path.join(dem_dir, pattern)))
        if not files:
            raise FileNotFoundError(f"DEM 타일이 없습니다: {dem_dir}")
        srcs = [rasterio.open(f) for f in files]
        try:
            mosaic, tr = merge(srcs, nodata=np.nan)
        finally:
            for s in srcs:
                s.close()
        elev = mosaic[0].astype(np.float32)
        elev = np.where(np.isfinite(elev), elev, 0.0).astype(np.float32)  # 빈 곳은 해수면으로
        dlon, dlat = tr.a, -tr.e
        return cls(elev=elev, lat0=tr.f - dlat / 2, lon0=tr.c + dlon / 2,
                   dlat=dlat, dlon=dlon, source=f"{len(files)} tiles from {dem_dir}")

    def sample(self, lat, lon) -> np.ndarray:
        """쌍선형 보간 높이(m). 범위 밖은 nan."""
        r = (self.lat0 - np.asarray(lat)) / self.dlat
        c = (np.asarray(lon) - self.lon0) / self.dlon
        nr, nc = self.elev.shape
        r0 = np.floor(r).astype(np.int64)
        c0 = np.floor(c).astype(np.int64)
        fr = (r - r0).astype(np.float32)
        fc = (c - c0).astype(np.float32)
        inside = (r0 >= 0) & (c0 >= 0) & (r0 < nr - 1) & (c0 < nc - 1)
        r0 = np.clip(r0, 0, nr - 2)
        c0 = np.clip(c0, 0, nc - 2)
        e = self.elev
        z00 = e[r0, c0]
        z01 = e[r0, c0 + 1]
        z10 = e[r0 + 1, c0]
        z11 = e[r0 + 1, c0 + 1]
        z = (z00 * (1 - fc) + z01 * fc) * (1 - fr) + (z10 * (1 - fc) + z11 * fc) * fr
        return np.where(inside, z, np.nan)

    def local_max(self, lat, lon, radius_px: int = 2) -> float:
        """(lat, lon) 근처 (2*radius_px+1)^2 격자의 최고 높이. 봉우리 DEM 높이에 씀."""
        r = int(round((self.lat0 - lat) / self.dlat))
        c = int(round((lon - self.lon0) / self.dlon))
        nr, nc = self.elev.shape
        if not (0 <= r < nr and 0 <= c < nc):
            return float("nan")
        win = self.elev[max(r - radius_px, 0):r + radius_px + 1, max(c - radius_px, 0):c + radius_px + 1]
        return float(win.max())


# ---------------------------------------------------------------------------
# 파노라마
# ---------------------------------------------------------------------------
@dataclass
class Panorama:
    lat: float
    lon: float
    ground_m: float              # 관측점 지면 높이(DEM)
    eye_m: float                 # 눈높이 = ground_m + height_m
    k: float
    radius_m: float
    azimuth_deg: np.ndarray      # (n_az,)
    skyline_elev_deg: np.ndarray  # (n_az,)
    skyline_dist_m: np.ndarray   # (n_az,)
    ranges_m: np.ndarray = field(repr=False)        # (n_r,)
    elev_grid_deg: np.ndarray | None = field(default=None, repr=False)  # (n_az, n_r), keep_grid=True 일 때

    def depth_image(self, elev_top_deg: float, elev_bottom_deg: float, n_rows: int) -> np.ndarray:
        """(n_rows, n_az) 거리 영상(m). 하늘은 inf. 위쪽 행이 elev_top_deg.

        각 화소 광선(방위각, 올려본 각 e)이 처음 닿는 지형 = 누적 최대 올려본 각이 e 이상이 되는
        첫 거리 표본. keep_grid=True 로 렌더해야 씁니다.
        """
        if self.elev_grid_deg is None:
            raise ValueError("render_panorama(..., keep_grid=True) 로 렌더하세요")
        g = np.nan_to_num(self.elev_grid_deg, nan=-90.0)
        cummax = np.maximum.accumulate(g, axis=1)  # (n_az, n_r) 거리 방향으로 증가
        rows = np.linspace(elev_top_deg, elev_bottom_deg, n_rows)
        out = np.full((n_rows, g.shape[0]), np.inf, dtype=np.float32)
        for j in range(g.shape[0]):
            idx = np.searchsorted(cummax[j], rows, side="left")
            ok = idx < g.shape[1]
            out[ok, j] = self.ranges_m[idx[ok]]
        return out


def render_panorama(terrain: Terrain, lat: float, lon: float, height_m: float = 1.6,
                    az_step_deg: float = 0.1, az_start_deg: float = 0.0, az_end_deg: float = 360.0,
                    radius_m: float = 60_000.0, k: float = DEFAULT_K,
                    near_step_m: float = 15.0, rel_step: float = 0.002,
                    keep_grid: bool = False, chunk: int = 600,
                    ground_m: float | None = None) -> Panorama:
    """관측점 (lat, lon), 지면 위 height_m 에서 본 하늘선을 렌더합니다.

    ground_m: 관측점 지면의 해발 높이(m)를 직접 줄 때. None 이면 DEM 쌍선형 보간값.
      뾰족한 봉우리 꼭대기는 30m DEM 에서 수십 m 낮게 나옵니다 (백운대: DEM 794.9m, 실제 835.6m).
      그러면 바로 옆 지형이 시야를 막아 먼 봉우리가 사라지므로, 꼭대기에서는 알려진 높이를 주세요.
    반환 Panorama: azimuth_deg, skyline_elev_deg, skyline_dist_m (모두 길이 n_az 배열).
    DEM 범위를 벗어난 표본은 무시합니다 (관측점이 DEM 가장자리 근처면 그 방향 하늘선이 낮게 나옴).
    """
    dem_ground = float(terrain.sample(lat, lon))
    if not np.isfinite(dem_ground):
        raise ValueError("관측점이 DEM 범위 밖입니다")
    ground = dem_ground if ground_m is None else float(ground_m)
    eye = ground + height_m
    az = np.arange(az_start_deg, az_end_deg - 1e-9, az_step_deg)
    rng = range_samples(radius_m, near_step_m, rel_step)
    drop = curvature_drop_m(rng, k)                 # (n_r,)
    sky_e = np.empty(az.size)
    sky_d = np.empty(az.size)
    grid = np.empty((az.size, rng.size), dtype=np.float32) if keep_grid else None
    for s in range(0, az.size, chunk):              # 메모리 절약용 조각 처리
        a = az[s:s + chunk, None]
        la, lo = destination(lat, lon, a, rng[None, :])
        h = terrain.sample(la, lo)
        e = np.degrees(np.arctan2(h - eye - drop[None, :], rng[None, :]))
        e = np.where(np.isfinite(e), e, -90.0)
        i = np.argmax(e, axis=1)
        sky_e[s:s + chunk] = e[np.arange(e.shape[0]), i]
        sky_d[s:s + chunk] = rng[i]
        if keep_grid:
            grid[s:s + chunk] = e
    return Panorama(lat=lat, lon=lon, ground_m=ground, eye_m=eye, k=k, radius_m=radius_m,
                    azimuth_deg=az, skyline_elev_deg=sky_e, skyline_dist_m=sky_d,
                    ranges_m=rng, elev_grid_deg=grid)


# ---------------------------------------------------------------------------
# 봉우리
# ---------------------------------------------------------------------------
@dataclass
class Peak:
    name: str
    lat: float
    lon: float
    ele: float | None = None     # 출처(OSM) 높이, 없으면 None
    osm_id: int | None = None


def load_osm_peaks(path: str) -> list[Peak]:
    """Overpass JSON(out body) 에서 이름 있는 봉우리만 읽습니다. 이름은 name:ko > name."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    peaks = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name:ko") or tags.get("name")
        if not name or "lat" not in el:
            continue
        ele = None
        raw = tags.get("ele")
        if raw:
            try:
                ele = float(str(raw).replace("m", "").replace(",", ".").strip().split(";")[0])
            except ValueError:
                ele = None
        peaks.append(Peak(name=name, lat=el["lat"], lon=el["lon"], ele=ele, osm_id=el.get("id")))
    return peaks


ELE_MAX_DIFF_M = 100.0  # OSM ele 와 DEM 이 이보다 많이 다르면 "이상"으로 보고 DEM 을 씀


def peak_height(terrain: Terrain, p: Peak) -> tuple[float, str]:
    """봉우리 높이와 그 출처. OSM ele 가 없거나 DEM 근처 최고점과 100m 넘게 다르면 DEM."""
    dem = terrain.local_max(p.lat, p.lon)
    if p.ele is None:
        return dem, "dem(no_ele)"
    if not np.isfinite(dem) or abs(p.ele - dem) <= ELE_MAX_DIFF_M:
        return p.ele, "osm"
    return dem, "dem(ele_mismatch)"


def visible_peaks(terrain: Terrain, pano: Panorama, peaks: list[Peak],
                  tol_deg: float = 0.02, top_margin_m: float = 100.0,
                  rel_step: float = 0.001, near_step_m: float = 10.0,
                  min_dist_m: float = 200.0) -> list[dict]:
    """파노라마 관측점에서 꼭대기가 보이는 봉우리 목록 (거리 순).

    가림 판정: 봉우리 방향으로 관측점~(봉우리 거리 - top_margin_m) 사이 지형의 최대 올려본 각이
    봉우리 꼭대기 올려본 각 + tol_deg 보다 크면 가려진 것으로 봅니다.
    (꼭대기 바로 앞 top_margin_m 는 봉우리 자신의 비탈이라 뺍니다.)
    봉우리 꼭대기 높이는 peak_height() 규칙(OSM ele, 이상하면 DEM).
    """
    if not peaks:
        return []
    lats = np.array([p.lat for p in peaks])
    lons = np.array([p.lon for p in peaks])
    dist, az = distance_azimuth(pano.lat, pano.lon, lats, lons)
    out = []
    for p, d, a in zip(peaks, dist, az):
        if d < min_dist_m or d > pano.radius_m:
            continue
        h, h_src = peak_height(terrain, p)
        if not np.isfinite(h):
            continue
        e_top = float(elevation_angle_deg(h, pano.eye_m, d, pano.k))
        rng = range_samples(max(d - top_margin_m, near_step_m), near_step_m, rel_step, near_step_m)
        la, lo = destination(pano.lat, pano.lon, a, rng)
        hh = terrain.sample(la, lo)
        e_path = elevation_angle_deg(hh, pano.eye_m, rng, pano.k)
        e_block = float(np.nanmax(e_path)) if np.isfinite(e_path).any() else -90.0
        if e_block > e_top + tol_deg:
            continue
        out.append(dict(name=p.name, height_m=float(h), height_src=h_src, azimuth_deg=float(a),
                        distance_m=float(d), elevation_deg=e_top, osm_id=p.osm_id,
                        osm_ele=p.ele))
    out.sort(key=lambda r: r["distance_m"])
    return out
