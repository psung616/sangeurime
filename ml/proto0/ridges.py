"""겹친 능선(가림 경계) 뽑기, 사진으로 투영, L3 검출 잡음 모형 (E003).

능선 정의
- 렌더 깊이 영상(geo.renderer.Panorama.depth_image, keep_grid=True)에서 열(방위)마다 위에서 아래로 내려가며
  "위 화소의 거리 / 이 화소의 거리 >= ratio_min" 인 곳 = 가까운 능선이 뒤의 먼 지형을 가리는 경계.
  능선 점의 올려본 각은 두 행의 가운데, d_near = 가리는 쪽(가까운 능선) 거리, d_far = 가려지는 쪽 거리.
- 하늘선(하늘 -> 지형)은 능선에 넣지 않습니다 (하늘선은 따로 씀). d_near < dmin_m 인 아주 가까운 경계는 뺍니다
  (위치 오차 100m 에서 시차가 너무 큼).
- 열마다 위에서부터 k_layers 개(기본 3겹)만 씁니다.

기준 쪽: 정위치 360° 파노라마의 능선 -> 거리 지도(skyline_match.ridge_distance_map).
가짜 사진 쪽: 섭동된 위치(L2, L3) 또는 정위치(L0, L1) 파노라마에서 같은 방식으로 뽑은 능선 점을 핀홀 카메라로 투영.

L3 검출 잡음 모형 (가정, 실제 능선 검출 모델의 오차가 아님)
- 나무 가림: 하늘선 가림(나무)이 덮은 열의 능선은 안 보임 (나무 몸통이 아래를 가림)
- 연무: 능선이 보일 확률 = exp(-d_near / V). V 는 연무 단계별 값. 거리 구간마다 가로로 매끈한 난수장으로 정해
  같은 능선이 토막 단위로 빠짐. 같은 사진은 모든 연무 단계에서 같은 난수를 씀 (진한 연무가 옅은 연무의 부분집합)
- 위치 잡음: 세로로 흰 잡음 + 느린 잡음 (거리 구간마다 따로)
- 가짜 능선(잘못 검출): 사진마다 포아송 개수, 하늘선 아래 아무 곳에 짧은 곡선
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.special import ndtr

from .skyline_match import Camera, RidgeMap, ridge_distance_map

# 깊이 영상 범위 (올려본 각). 백운대 하늘선은 약 -1.0~+0.4°. 사진 아래쪽 끝이 -30° 보다 낮아도 그 아래 능선은 안 씀
EL_TOP = 3.0
EL_BOTTOM = -30.0
EL_STEP = 0.02
CAND_RATIO_MIN = 1.3     # 후보로 모아 두는 최소 거리 비 (설정은 이보다 같거나 큼)
CAND_DMIN_M = 500.0      # 후보로 모아 두는 최소 거리
RIDGE_NOISE_STREAM = 3003


@dataclass
class RidgeCands:
    """파노라마 하나의 능선 후보 (가장 느슨한 기준으로 모아 둠). 설정마다 select() 로 고름."""
    col: np.ndarray      # 방위 칸 번호
    az: np.ndarray
    el: np.ndarray
    d_near: np.ndarray
    d_far: np.ndarray

    def select(self, ratio_min: float, dmin_m: float, k_layers: int) -> "RidgeCands":
        ok = (self.d_far / self.d_near >= ratio_min) & (self.d_near >= dmin_m)
        c, el = self.col[ok], self.el[ok]
        o = np.lexsort((-el, c))   # 열마다 위(올려본 각 큰 것)부터
        c = c[o]
        start = np.r_[True, c[1:] != c[:-1]]
        grp = np.cumsum(start) - 1
        first = np.nonzero(start)[0]
        rank = np.arange(c.size) - first[grp]
        keep = o[rank < k_layers]
        keep.sort()
        idx = np.nonzero(ok)[0][keep]
        return RidgeCands(col=self.col[idx], az=self.az[idx], el=self.el[idx], d_near=self.d_near[idx],
                          d_far=self.d_far[idx])


def ridge_candidates(pano, el_top=EL_TOP, el_bottom=EL_BOTTOM, el_step=EL_STEP,
                     ratio_min=CAND_RATIO_MIN, dmin_m=CAND_DMIN_M) -> RidgeCands:
    """Panorama(keep_grid=True) 의 깊이 영상에서 가림 경계 후보를 뽑습니다."""
    n_rows = int(round((el_top - el_bottom) / el_step)) + 1
    D = pano.depth_image(el_top, el_bottom, n_rows)          # (rows, n_az), 하늘 inf
    rows = np.linspace(el_top, el_bottom, n_rows)
    up, lo = D[:-1], D[1:]
    with np.errstate(invalid="ignore", divide="ignore"):
        m = np.isfinite(up) & np.isfinite(lo) & (lo > 0) & (up >= ratio_min * lo) & (lo >= dmin_m)
    i, j = np.nonzero(m)
    return RidgeCands(col=j.astype(np.int64), az=pano.azimuth_deg[j].astype(np.float64),
                      el=0.5 * (rows[i] + rows[i + 1]), d_near=lo[i, j].astype(np.float64),
                      d_far=up[i, j].astype(np.float64))


def reference_map(cands: RidgeCands, n_az: int, az_step: float, clip_deg: float) -> RidgeMap:
    return ridge_distance_map(cands.az, cands.el, az_step, n_az, EL_TOP, EL_BOTTOM, EL_STEP, clip_deg)


def project_to_photo(cands: RidgeCands, cam: Camera):
    """능선 점을 카메라로 투영. 반환 (x, y, d_near) 화면 안 점만."""
    if cands.az.size == 0:
        z = np.zeros(0)
        return z, z, z
    x, y = cam.dir_to_pixel(cands.az, cands.el)
    ok = np.isfinite(x) & np.isfinite(y) & (x >= 0) & (x < cam.width) & (y >= 0) & (y < cam.height)
    return x[ok], y[ok], cands.d_near[ok]


@dataclass
class RidgeNoise:
    """L3 능선 검출 잡음 모형 (가정)."""
    white_px: float = 1.0
    smooth_px: float = 3.0
    smooth_sigma_cols: float = 20.0
    drop_sigma_cols: float = 30.0          # 연무로 빠지는 토막의 가로 길이 척도
    dist_bins_km: tuple = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
    false_mean: float = 3.0                # 사진당 가짜 능선 평균 개수 (포아송)
    false_len_px: tuple = (40.0, 200.0)
    false_wiggle_px: float = 5.0

    def as_dict(self):
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(self).items()}


# 연무 단계 (가정): 능선이 보일 확률 exp(-d_near / V)
HAZE_LEVELS = {"weak": 20_000.0, "mid": 7_000.0, "strong": 1_500.0}
HAZE_KO = {"weak": "약", "mid": "보통", "strong": "강(거의 안 보임)"}


def corrupt_ridges(x, y, d_near, occ, y_sky, valid_sky, noise_seed: int, haze_v_m: float, rn: RidgeNoise,
                   width: int, height: int):
    """L3 능선 검출 잡음. 반환 (x, y, n_true_kept, n_false_pts).

    occ: 하늘선 가림(나무)이 덮은 열 (W,). y_sky/valid_sky: 잡음 넣은 사진 하늘선 (가짜 능선을 그 아래에 둠).
    난수는 noise_seed 와 RIDGE_NOISE_STREAM 으로만 정함 (연무 단계와 무관, 하늘선 잡음 난수와 별개).
    """
    rng = np.random.default_rng([noise_seed, RIDGE_NOISE_STREAM])
    W = width
    edges = np.asarray(rn.dist_bins_km) * 1000.0
    nb = edges.size + 1
    # 난수장은 항상 같은 순서로 모두 뽑음 (점 개수와 무관하게 재현)
    drop_f = gaussian_filter1d(rng.normal(0, 1, (nb, W)), rn.drop_sigma_cols, axis=1, mode="wrap")
    drop_u = ndtr(drop_f / np.maximum(drop_f.std(axis=1, keepdims=True), 1e-9))
    sm = gaussian_filter1d(rng.normal(0, 1, (nb, W)), rn.smooth_sigma_cols, axis=1, mode="wrap")
    sm = sm * (rn.smooth_px / np.maximum(sm.std(axis=1, keepdims=True), 1e-9))
    white = rng.normal(0, rn.white_px, max(x.size, 1))
    n_false = int(rng.poisson(rn.false_mean))
    false_par = [(rng.uniform(*rn.false_len_px), rng.uniform(0, 1), rng.uniform(0, 1),
                  rng.normal(0, 1, 400)) for _ in range(n_false)]

    xi = np.clip(x.astype(np.int64), 0, W - 1)
    b = np.searchsorted(edges, d_near)
    p_det = np.exp(-d_near / haze_v_m) if np.isfinite(haze_v_m) else np.ones_like(d_near)
    keep = (~occ[xi]) & (drop_u[b, xi] < p_det)
    yn = y + white[:x.size] + sm[b, xi]
    xo, yo = x[keep], yn[keep]

    fx, fy = [], []
    sky_cols = np.nonzero(valid_sky)[0]
    for L, u0, v0, wig in false_par:
        if sky_cols.size == 0:
            break
        L = int(L)
        x0 = int(u0 * max(W - L, 1))
        cols = np.arange(x0, min(x0 + L, W))
        ys = np.where(valid_sky[cols], y_sky[cols], np.nan)
        top = np.nanmax(ys) if np.isfinite(ys).any() else 0.0
        y0 = top + 10.0 + v0 * max(height - 1 - top - 10.0, 1.0)
        shape = gaussian_filter1d(wig[:cols.size], 8.0)
        shape = shape / max(shape.std(), 1e-9) * rn.false_wiggle_px
        yy = y0 + shape
        ok = (yy < height) & (~occ[cols]) & (yy > np.nan_to_num(ys, nan=height) + 2.0)
        fx.append(cols[ok] + 0.5)
        fy.append(yy[ok])
    if fx:
        fx, fy = np.concatenate(fx), np.concatenate(fy)
    else:
        fx, fy = np.zeros(0), np.zeros(0)
    xo = np.concatenate([xo, fx])
    yo = np.concatenate([yo, fy])
    ok = (yo >= 0) & (yo < height)
    return xo[ok], yo[ok], int(keep.sum()), int(fx.size)
