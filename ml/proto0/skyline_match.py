"""하늘선 방향 추정 (시험판 0, E001). 학습 없는 고전 방법.

카메라 (핀홀)
- 세계 방향: 방위 az (0=북, 시계 방향), 올려본 각 el.  d = (동, 북, 위) = (cos el sin az, cos el cos az, sin el)
- 카메라 자세: yaw(화면 가운데 방위), pitch(위로 +), roll(사진이 시계 방향으로 돌면 +)
- 화면: 가로 W, 세로 H 화소, 가운데 (cx, cy), 초점 f = (W/2) / tan(hfov/2).  x 오른쪽, y 아래쪽

매칭
- 사진 하늘선(열마다 하늘과 지형 경계의 y)을 후보 (hfov, pitch, roll)로 되투영해 (상대 방위, 올려본 각) 점들로 바꾸고,
  기준 360° 하늘선에 yaw 를 돌려 가며 대어 비용이 가장 작은 yaw 를 찾습니다.
- 비용: 잔차 r = el_사진 - el_기준(az + yaw).  offset=True 이면 r 에서 중앙값을 뺀 뒤(높이 오차, 피치 오차 흡수),
  mean(min(r^2, tau^2)) (잘린 제곱, 가림이나 잡음에 덜 민감).
- 1단계(거친): 작은 (hfov, roll) 격자 x 전체 yaw(기준 간격) 를 한꺼번에 계산하고, 서로 nms_deg 넘게 떨어진 후보 K개를 고릅니다.
- 2단계(세밀): 후보마다 (yaw, hfov, roll, pitch) 4차원 패턴 탐색(이웃 3^4, 나아지지 않으면 간격 절반), 가장 비용이 낮은 것을 답으로.
- 나침반 사전정보(E002, CompassPrior): 창(A, 나침반 ± 창 안만) 또는 벌점(B, 전 방향 + 유계 벌점). 없으면 E001 과 똑같이 동작.
  1단계(coarse_stage)는 사전정보와 무관해 여러 설정을 비교할 때 재사용합니다.
- 능선 신호(E003, RidgeInput): 하늘선 아래 겹친 능선(가림 경계) 점들을 기준 능선 거리 지도(RidgeMap)에 대어
  비용에 w * sum(min(D^2, tau_r^2)) / N_하늘선 을 더합니다. D = 가장 가까운 기준 능선까지 각거리(도).
  능선 점의 높이 보정은 하늘선 잔차에서 구한 값(중앙값, 1단계는 기울기까지)을 그대로 씁니다.
  ridge=None 이면 E001, E002 와 똑같이 동작합니다 (계산 경로가 그대로).
- 능선 신뢰도(E004, ridge_inlier_ratio): 찾은 자세에서 사진 능선 점 중 기준 능선과 tol 안으로 겹치는 비율.
  정답 없이 계산되는 값이라 앱에서 "이 사진의 능선을 믿을지" 문턱으로 씁니다. 매칭 자체는 바꾸지 않습니다.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np


# ---------------------------------------------------------------------------
# 카메라
# ---------------------------------------------------------------------------
def _axes(yaw_deg, pitch_deg, roll_deg):
    """세계 좌표(동, 북, 위)에서 카메라 앞(f), 오른쪽(r), 위(u) 단위 벡터. 입력은 (m,) 배열 가능, 반환 각 (3, m)."""
    ps = np.radians(np.atleast_1d(np.asarray(yaw_deg, dtype=np.float64)))
    th = np.radians(np.atleast_1d(np.asarray(pitch_deg, dtype=np.float64)))
    ph = np.radians(np.atleast_1d(np.asarray(roll_deg, dtype=np.float64)))
    ps, th, ph = np.broadcast_arrays(ps, th, ph)
    z = np.zeros_like(ps)
    f0 = np.stack([np.sin(ps), np.cos(ps), z])
    r0 = np.stack([np.cos(ps), -np.sin(ps), z])
    u0 = np.stack([z, z, np.ones_like(ps)])
    f1 = np.cos(th) * f0 + np.sin(th) * u0
    u1 = -np.sin(th) * f0 + np.cos(th) * u0
    # roll: 사진이 시계 방향으로 돌면(+) 카메라 오른쪽 축이 아래로 기움
    r2 = np.cos(ph) * r0 - np.sin(ph) * u1
    u2 = np.sin(ph) * r0 + np.cos(ph) * u1
    return f1, r2, u2


def pixels_to_dirs(x, y, width, height, hfov_deg, yaw_deg, pitch_deg, roll_deg):
    """화소 (x, y) (N,) 를 자세 m개로 되투영. 반환 (m, N) 방위, 올려본 각(도)."""
    f, r, u = _axes(yaw_deg, pitch_deg, roll_deg)                   # (3, m)
    hfov = np.atleast_1d(np.asarray(hfov_deg, dtype=np.float64))
    fp = (width / 2.0) / np.tan(np.radians(hfov) / 2.0)             # (m,) 또는 (1,)
    a = (np.asarray(x, dtype=np.float64).ravel()[None, :] - width / 2.0) / fp[:, None]
    b = -(np.asarray(y, dtype=np.float64).ravel()[None, :] - height / 2.0) / fp[:, None]
    d = [f[i][:, None] + a * r[i][:, None] + b * u[i][:, None] for i in range(3)]
    n = np.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
    az = np.degrees(np.arctan2(d[0], d[1])) % 360.0
    el = np.degrees(np.arcsin(np.clip(d[2] / n, -1.0, 1.0)))
    return az, el


@dataclass(frozen=True)
class Camera:
    width: int
    height: int
    hfov_deg: float
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    roll_deg: float = 0.0

    @property
    def focal_px(self) -> float:
        return (self.width / 2.0) / math.tan(math.radians(self.hfov_deg) / 2.0)

    def pixel_to_dir(self, x, y):
        """화소 (x, y) -> (방위, 올려본 각) 도. x, y 같은 모양."""
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        az, el = pixels_to_dirs(x, y, self.width, self.height, self.hfov_deg,
                                self.yaw_deg, self.pitch_deg, self.roll_deg)
        return az[0].reshape(x.shape), el[0].reshape(x.shape)

    def dir_to_pixel(self, az_deg, el_deg):
        """(방위, 올려본 각) -> 화소 (x, y). 카메라 뒤쪽은 nan."""
        f, r, u = (v[:, 0] for v in _axes(self.yaw_deg, self.pitch_deg, self.roll_deg))
        az = np.radians(np.asarray(az_deg, dtype=np.float64))
        el = np.radians(np.asarray(el_deg, dtype=np.float64))
        d = np.stack([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)])
        zf = np.tensordot(f, d, axes=1)
        xr = np.tensordot(r, d, axes=1)
        yu = np.tensordot(u, d, axes=1)
        fp = self.focal_px
        with np.errstate(divide="ignore", invalid="ignore"):
            x = self.width / 2.0 + fp * xr / zf
            y = self.height / 2.0 - fp * yu / zf
        bad = zf <= 1e-6
        return np.where(bad, np.nan, x), np.where(bad, np.nan, y)


def periodic_interp(az_query, az_grid, values):
    """0~360 주기 선형 보간. az_grid 는 0 부터 등간격, 마지막 값 다음이 360."""
    return np.interp(np.mod(az_query, 360.0), np.append(az_grid, 360.0), np.append(values, values[0]))


def render_photo_skyline(cam: Camera, ref_az, ref_el):
    """360° 하늘선(ref_az, ref_el)을 카메라로 찍은 사진 하늘선.

    열 x(화소 가운데 x+0.5)마다 위에서부터 처음 지형(올려본 각 <= 하늘선)이 되는 y를 화소 아래 정밀도로 구합니다.
    반환: (y (W,), valid (W,) bool). 지형이 화면 맨 위까지 차거나 열 전체가 하늘이면 valid=False.
    """
    xs = np.arange(cam.width) + 0.5
    ys = np.arange(cam.height) + 0.5
    X, Y = np.meshgrid(xs, ys)  # (H, W)
    az, el = cam.pixel_to_dir(X, Y)
    g = el - periodic_interp(az, ref_az, ref_el)  # > 0 하늘, <= 0 지형
    terr = g <= 0
    first = np.argmax(terr, axis=0)
    any_t = terr.any(axis=0)
    valid = any_t & (first > 0)
    y = np.full(cam.width, np.nan)
    cols = np.nonzero(valid)[0]
    i = first[cols]
    g0 = g[i - 1, cols]
    g1 = g[i, cols]
    den = g0 - g1
    t = g0 / np.where(den == 0, 1e-12, den)
    y[cols] = ys[i - 1] + np.clip(t, 0.0, 1.0)
    return y, valid


# ---------------------------------------------------------------------------
# 매칭
# ---------------------------------------------------------------------------
@dataclass
class MatchConfig:
    hfov_range_rel: float = 0.06     # 측정 화각의 ±6%
    roll_range_deg: float = 3.6      # 측정 롤 ±3.6°
    pitch_range_deg: float = 2.4     # 측정 피치 ±2.4°
    n_points: int = 240              # 사진 하늘선에서 쓰는 열 수 (고르게 뽑음)
    coarse_hfov_rel: tuple = (-0.04, 0.0, 0.04)
    coarse_roll_deg: tuple = (-2.4, 0.0, 2.4)
    top_k: int = 6                   # 2단계로 넘길 yaw 후보 수
    nms_deg: float = 2.0             # 후보끼리 최소 방위 차
    offset: bool = True              # 잔차에서 중앙값 빼기
    tau_deg: float = 0.5             # 잘린 제곱 비용의 자르는 값
    coarse_detrend: bool = True      # 1단계에서 잔차의 1차 기울기(롤, 피치 오차가 만드는 기울기)를 빼기
    detrend_clip_deg: float = 1.0    # 기울기를 맞출 때 잔차를 자르는 값
    refine_iters: int = 14
    refine_step0: tuple = (0.4, 0.02, 1.0, 0.8)  # (yaw°, hfov 상대, roll°, pitch°) 처음 간격

    def as_dict(self):
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in self.__dict__.items()}


@dataclass
class MatchResult:
    yaw_deg: float
    hfov_deg: float
    pitch_deg: float
    roll_deg: float
    cost: float
    candidates: list = field(default_factory=list)  # [(yaw, cost)] 1단계 후보
    global_coarse_yaw: float = float("nan")  # 사전정보 없이 1단계 비용이 가장 낮은 방위
    coarse_ratio: float = 1.0                # 사전정보로 고른 1단계 최선 비용 / 전 방향 최소 비용 (>=1)
    prior_edge: bool = False                 # 창 모드에서 답이 창 경계에 붙음 (정답이 창 밖일 수 있다는 신호)


def _residual_cost(el_photo, el_ref, cfg: MatchConfig, detrend_x=None):
    """el_photo, el_ref: (..., N). 반환 (...) 비용.

    detrend_x (N,) 를 주면 잔차에서 x 에 대한 직선을 뺍니다 (1단계 전용).
    직선은 잘린 잔차(±detrend_clip_deg)로 맞추고 2번 반복합니다. 가림(나무)처럼 크게 튀는 구간이
    기울기를 끌고 가지 않게 하려는 것입니다 (단순 최소제곱은 가림 30%에서 탐색을 망침, E001 개발 중 발견).
    """
    r = el_photo - el_ref
    if detrend_x is not None:
        xc = detrend_x - detrend_x.mean()
        sxx = (xc * xc).sum()
        r = r - np.median(r, axis=-1, keepdims=True)
        for _ in range(2):
            rc = np.clip(r, -cfg.detrend_clip_deg, cfg.detrend_clip_deg)
            a = rc.mean(axis=-1, keepdims=True)
            slope = (rc * xc).sum(axis=-1, keepdims=True) / sxx
            r = r - a - slope * xc
    if cfg.offset:
        r = r - np.median(r, axis=-1, keepdims=True)
    return np.mean(np.minimum(r * r, cfg.tau_deg ** 2), axis=-1)


def _residual_cost_shift(el_photo, el_ref, cfg: MatchConfig, detrend_x=None):
    """_residual_cost 와 같은 비용 + 사진 쪽에 적용한 높이 보정(능선 점에 같은 보정을 주기 위해).

    반환 (cost (...), off (..., 1), slope (..., 1), xbar). 보정된 올려본 각 = el - off - slope * (x - xbar).
    """
    r = el_photo - el_ref
    off = np.zeros(r.shape[:-1] + (1,))
    slope_t = np.zeros_like(off)
    xbar = 0.0
    if detrend_x is not None:
        xbar = float(detrend_x.mean())
        xc = detrend_x - xbar
        sxx = (xc * xc).sum()
        m = np.median(r, axis=-1, keepdims=True)
        r = r - m
        off = off + m
        for _ in range(2):
            rc = np.clip(r, -cfg.detrend_clip_deg, cfg.detrend_clip_deg)
            a = rc.mean(axis=-1, keepdims=True)
            slope = (rc * xc).sum(axis=-1, keepdims=True) / sxx
            r = r - a - slope * xc
            off = off + a
            slope_t = slope_t + slope
    if cfg.offset:
        m = np.median(r, axis=-1, keepdims=True)
        r = r - m
        off = off + m
    return np.mean(np.minimum(r * r, cfg.tau_deg ** 2), axis=-1), off, slope_t, xbar


@dataclass
class RidgeMap:
    """기준 능선 거리 지도 (E003). dist[i, j] = 방위 i*az_step, 올려본 각 el_top - j*el_step 에서
    가장 가까운 기준 능선 점까지의 각거리(도, clip_deg 에서 자름). 범위 밖은 clip_deg."""
    dist: np.ndarray
    az_step: float
    el_top: float
    el_step: float
    clip_deg: float

    def lookup_idx(self, ia, el):
        """ia: 방위 칸 번호(정수, 주기), el: 올려본 각. 같은 모양 반환."""
        n_az, n_el = self.dist.shape
        ia, el = np.broadcast_arrays(np.asarray(ia), np.asarray(el, dtype=np.float64))
        j = np.rint((self.el_top - el) / self.el_step).astype(np.int64)
        ok = (j >= 0) & (j < n_el)
        out = np.full(el.shape, self.clip_deg, dtype=np.float64)
        out[ok] = self.dist[np.mod(ia[ok], n_az), j[ok]]
        return out

    def lookup(self, az, el):
        ia = np.rint(np.mod(az, 360.0) / self.az_step).astype(np.int64)
        return self.lookup_idx(ia, el)


def ridge_distance_map(az, el, az_step, n_az, el_top, el_bottom, el_step, clip_deg) -> RidgeMap:
    """기준 능선 점 (az, el) 들로 거리 지도를 만듭니다 (scipy EDT, 방위는 주기로 이어 붙임)."""
    from scipy.ndimage import distance_transform_edt
    n_el = int(round((el_top - el_bottom) / el_step)) + 1
    grid = np.ones((n_az, n_el), dtype=bool)  # True = 능선 아님
    ia = np.rint(np.mod(az, 360.0) / az_step).astype(np.int64) % n_az
    j = np.rint((el_top - np.asarray(el)) / el_step).astype(np.int64)
    ok = (j >= 0) & (j < n_el)
    grid[ia[ok], j[ok]] = False
    pad = int(math.ceil(clip_deg / az_step)) + 2
    g = np.concatenate([grid[-pad:], grid, grid[:pad]], axis=0)
    if g.all():
        d = np.full(g.shape, clip_deg)
    else:
        d = distance_transform_edt(g, sampling=(az_step, el_step))
    d = np.minimum(d[pad:pad + n_az], clip_deg).astype(np.float32)
    return RidgeMap(dist=d, az_step=az_step, el_top=el_top, el_step=el_step, clip_deg=clip_deg)


@dataclass
class RidgeInput:
    """사진 능선 점 (x, y 화소)과 기준 거리 지도, 비용 설정 (E003)."""
    x: np.ndarray
    y: np.ndarray
    rmap: RidgeMap
    weight: float = 1.0
    tau_deg: float = 0.5
    max_points: int = 240
    in_refine: bool = True   # False: 능선은 1단계 후보 고르기와 후보끼리 최종 비교에만 쓰고, 2단계 세밀 탐색은 하늘선만

    def picked(self):
        n = self.x.size
        if n > self.max_points:
            o = np.argsort(self.x, kind="stable")
            k = o[np.round(np.linspace(0, n - 1, self.max_points)).astype(int)]
            return self.x[k] + 0.0, self.y[k] + 0.0
        return self.x + 0.0, self.y + 0.0


def _ridge_terms_sum(d, tau):
    return np.sum(np.minimum(d * d, tau * tau), axis=-1)


def _pick_cols(valid, n_points):
    cols = np.nonzero(valid)[0]
    if cols.size > n_points:
        cols = cols[np.round(np.linspace(0, cols.size - 1, n_points)).astype(int)]
    return cols


@dataclass
class CompassPrior:
    """폰 나침반 방향을 사전정보로 쓰는 방법 (E002).

    mode="window": 나침반 ± window_deg 안에서만 방위를 찾습니다 (A). 정답이 창 밖이면 찾을 수 없습니다.
    mode="penalty": 전 방향을 찾되 비용에 벌점 lam * tau^2 * (1 - exp(-d^2 / (2 s^2))) 를 더합니다 (B).
        d = 나침반과의 방위 차, s = pen_scale_deg. 벌점은 lam * tau^2 에서 멈추므로(유계) 하늘선이
        확실히 더 잘 맞으면 나침반과 먼 방향도 답이 될 수 있습니다.
        pen_in_refine=False 이면 벌점은 "어느 골짜기(후보)를 고를지"에만 쓰이고, 후보 안 위치는 하늘선만으로 정합니다
        (E002 검증에서 벌점이 2단계에서 답을 나침반 쪽으로 끌어 5° 넘게 어긋나는 문제를 보고 추가).
        후보끼리 최종 비교는 벌점을 더한 비용으로 합니다.
    """
    compass_deg: float
    mode: str = "window"
    window_deg: float = 30.0
    pen_lambda: float = 0.5
    pen_scale_deg: float = 30.0
    pen_in_refine: bool = True   # False: 벌점은 1단계 후보 고르기에만 쓰고 2단계 세밀 탐색은 하늘선 비용만으로

    def penalty(self, yaw_deg, tau_deg):
        d = angle_diff(yaw_deg, self.compass_deg)
        if self.mode != "penalty":
            return np.zeros_like(np.asarray(d, dtype=np.float64))
        return self.pen_lambda * tau_deg ** 2 * (1.0 - np.exp(-0.5 * (d / self.pen_scale_deg) ** 2))

    def inside(self, yaw_deg):
        """창 안인지 (window 모드 기준. penalty 모드는 항상 True)."""
        if self.mode != "window":
            return np.ones_like(np.asarray(yaw_deg, dtype=bool), dtype=bool)
        return np.abs(angle_diff(yaw_deg, self.compass_deg)) <= self.window_deg


def truth_in_prior_window(yaw_true, prior: CompassPrior) -> bool:
    """정답 방위가 나침반 창 안에 있는지 (실험 분석용. 앱에서는 정답을 모름)."""
    return bool(prior.inside(yaw_true))


@dataclass
class CoarseOut:
    xs: np.ndarray
    ys: np.ndarray
    best: np.ndarray        # (n_ref,) yaw 마다 거친 격자 최소 비용 (사전정보 없음)


def coarse_stage(y_photo, valid, width, height, hfov_meas, pitch_meas, roll_meas, ref_az, ref_el,
                 cfg: MatchConfig, ridge: RidgeInput | None = None) -> CoarseOut:
    """1단계: 거친 (hfov, roll) 격자 x 전체 yaw (기준 간격, 가장 가까운 표본). 사전정보와 무관해 재사용 가능.

    ridge 를 주면(E003) 비용에 능선 항을 더합니다. None 이면 E001 과 같은 계산.
    """
    cols = _pick_cols(valid, cfg.n_points)
    if cols.size < 10:
        raise ValueError("쓸 수 있는 하늘선 열이 너무 적습니다")
    xs = cols + 0.5
    ys = y_photo[cols]
    step = float(ref_az[1] - ref_az[0])
    n_ref = ref_az.size
    best = np.full(n_ref, np.inf)
    shifts = np.arange(n_ref)[:, None]
    if ridge is not None:
        rx, ry = ridge.picked()
        if abs(ridge.rmap.az_step - step) > 1e-9 or ridge.rmap.dist.shape[0] != n_ref:
            raise ValueError("능선 지도와 기준 하늘선의 방위 간격이 다릅니다")
    for dh, dr in itertools.product(cfg.coarse_hfov_rel, cfg.coarse_roll_deg):
        az_rel, el = pixels_to_dirs(xs, ys, width, height, hfov_meas * (1 + dh), 0.0, pitch_meas, roll_meas + dr)
        k = np.round(az_rel[0] / step).astype(np.int64)
        idx = (k[None, :] + shifts) % n_ref  # (n_yaw, N)
        dx = xs if cfg.coarse_detrend else None
        if ridge is None or rx.size == 0:
            best = np.minimum(best, _residual_cost(el, ref_el[idx], cfg, detrend_x=dx))
            continue
        c, off, slope, xbar = _residual_cost_shift(el, ref_el[idx], cfg, detrend_x=dx)
        azr, elr = pixels_to_dirs(rx, ry, width, height, hfov_meas * (1 + dh), 0.0, pitch_meas, roll_meas + dr)
        kr = np.round(azr[0] / step).astype(np.int64)
        elc = elr[0][None, :] - off - slope * (rx[None, :] - xbar)  # (n_yaw, M)
        d = ridge.rmap.lookup_idx(kr[None, :] + shifts, elc)
        c = c + ridge.weight * _ridge_terms_sum(d, ridge.tau_deg) / xs.size
        best = np.minimum(best, c)
    return CoarseOut(xs=xs, ys=ys, best=best)


def match_skyline(y_photo, valid, width, height, hfov_meas, pitch_meas, roll_meas,
                  ref_az, ref_el, cfg: MatchConfig | None = None, prior: CompassPrior | None = None,
                  coarse: CoarseOut | None = None, ridge: RidgeInput | None = None) -> MatchResult:
    """사진 하늘선 y_photo (W,)와 쓸 열 valid (W,) 로 방위(yaw)와 (hfov, pitch, roll)을 찾습니다.

    hfov/pitch/roll_meas: 휴대폰이 알려 주는 값(EXIF 화각, 기울기 센서). 그 주변만 탐색합니다.
    ref_az: 0부터 등간격인 기준 방위 (n,), ref_el: 기준 하늘선 올려본 각 (n,).
    prior: 나침반 사전정보 (E002). None 이면 E001 과 똑같이 동작합니다.
    coarse: 같은 사진의 coarse_stage 결과 (여러 사전정보 설정을 비교할 때 재사용. 같은 ridge 로 만든 것이어야 함).
    ridge: 사진 능선 점과 기준 능선 지도 (E003). None 이면 하늘선만 씁니다.
    """
    cfg = cfg or MatchConfig()
    if coarse is None:
        coarse = coarse_stage(y_photo, valid, width, height, hfov_meas, pitch_meas, roll_meas, ref_az, ref_el, cfg,
                              ridge=ridge)
    xs, ys, best_raw = coarse.xs, coarse.ys, coarse.best

    best = best_raw
    if prior is not None:
        if prior.mode == "window":
            best = np.where(prior.inside(ref_az), best_raw, np.inf)
        elif prior.mode == "penalty":
            best = best_raw + prior.penalty(ref_az, cfg.tau_deg)
        else:
            raise ValueError(f"모르는 사전정보 방법: {prior.mode}")
    cands = []
    for j in np.argsort(best):
        if not np.isfinite(best[j]):
            break
        yaw = float(ref_az[j])
        if all(abs(angle_diff(yaw, c0)) >= cfg.nms_deg for c0, _ in cands):
            cands.append((yaw, float(best[j])))
        if len(cands) >= cfg.top_k:
            break

    # 2단계: 후보마다 4차원 패턴 탐색 (yaw, hfov, roll, pitch)
    lo = np.array([-np.inf, hfov_meas * (1 - cfg.hfov_range_rel), roll_meas - cfg.roll_range_deg,
                   pitch_meas - cfg.pitch_range_deg])
    hi = np.array([np.inf, hfov_meas * (1 + cfg.hfov_range_rel), roll_meas + cfg.roll_range_deg,
                   pitch_meas + cfg.pitch_range_deg])
    nbr = np.array(list(itertools.product((-1, 0, 1), repeat=4)), dtype=np.float64)  # (81, 4)
    pen_on = prior is not None and prior.mode == "penalty"
    pen_refine = pen_on and prior.pen_in_refine

    has_ridge = ridge is not None and ridge.x.size > 0
    if has_ridge:
        rx, ry = ridge.picked()

    def cost_many(P, use_ridge=has_ridge and ridge.in_refine):
        az_rel, el = pixels_to_dirs(xs, ys, width, height, P[:, 1], 0.0, P[:, 3], P[:, 2])
        if use_ridge:
            c, off, _, _ = _residual_cost_shift(el, periodic_interp(az_rel + P[:, :1], ref_az, ref_el), cfg)
            azr, elr = pixels_to_dirs(rx, ry, width, height, P[:, 1], 0.0, P[:, 3], P[:, 2])
            d = ridge.rmap.lookup(azr + P[:, :1], elr - off)
            c = c + ridge.weight * _ridge_terms_sum(d, ridge.tau_deg) / xs.size
        else:
            c = _residual_cost(el, periodic_interp(az_rel + P[:, :1], ref_az, ref_el), cfg)
        if pen_refine:
            c = c + prior.penalty(P[:, 0], cfg.tau_deg)
        return c

    best_p, best_c = None, np.inf
    for yaw0, _ in cands:
        lo_k, hi_k = lo, hi
        if prior is not None and prior.mode == "window":
            # 나침반 근처로 펼친 방위에서 창 경계로 자름
            yaw0 = float(prior.compass_deg + angle_diff(yaw0, prior.compass_deg))
            lo_k, hi_k = lo.copy(), hi.copy()
            lo_k[0] = prior.compass_deg - prior.window_deg
            hi_k[0] = prior.compass_deg + prior.window_deg
        p = np.array([yaw0, hfov_meas, roll_meas, pitch_meas])
        c = float(cost_many(p[None, :])[0])
        st = np.array(cfg.refine_step0, dtype=np.float64)
        st[1] *= hfov_meas
        for _ in range(cfg.refine_iters):
            P = np.clip(p[None, :] + nbr * st[None, :], lo_k, hi_k)
            cs = cost_many(P)
            j = int(np.argmin(cs))
            if cs[j] < c - 1e-12:
                p, c = P[j], float(cs[j])
            else:
                st = st / 2.0
        if has_ridge and not ridge.in_refine:
            c = float(cost_many(p[None, :], use_ridge=True)[0])
            if pen_refine:
                c = c - float(prior.penalty(p[0], cfg.tau_deg))  # 아래에서 한 번만 더함
        if pen_on and (not pen_refine or (has_ridge and not ridge.in_refine)):
            c = c + float(prior.penalty(p[0], cfg.tau_deg))
        if c < best_c:
            best_p, best_c = p, c
    res = MatchResult(yaw_deg=float(best_p[0] % 360.0), hfov_deg=float(best_p[1]),
                      roll_deg=float(best_p[2]), pitch_deg=float(best_p[3]), cost=float(best_c),
                      candidates=cands)
    # 진단 (사전정보가 있을 때만 의미 있음)
    jg = int(np.argmin(best_raw))
    res.global_coarse_yaw = float(ref_az[jg])
    res.coarse_ratio = float(best_raw[int(np.argmin(best))] / max(best_raw[jg], 1e-12))
    res.prior_edge = bool(prior is not None and prior.mode == "window"
                          and abs(angle_diff(res.yaw_deg, prior.compass_deg)) >= prior.window_deg - 0.5)
    return res


def cost_at(y_photo, valid, width, height, yaw, hfov, pitch, roll, ref_az, ref_el, cfg: MatchConfig,
            ridge: RidgeInput | None = None):
    """주어진 자세에서의 비용 (실패 분석용, 매칭과 같은 열 선택). ridge 를 주면 능선 항 포함 (E003)."""
    cols = _pick_cols(valid, cfg.n_points)
    az_rel, el = pixels_to_dirs(cols + 0.5, y_photo[cols], width, height, hfov, yaw, pitch, roll)
    if ridge is None or ridge.x.size == 0:
        return float(_residual_cost(el[0], periodic_interp(az_rel[0], ref_az, ref_el), cfg))
    c, off, _, _ = _residual_cost_shift(el[0], periodic_interp(az_rel[0], ref_az, ref_el), cfg)
    rx, ry = ridge.picked()
    azr, elr = pixels_to_dirs(rx, ry, width, height, hfov, yaw, pitch, roll)
    d = ridge.rmap.lookup(azr[0], elr[0] - off[0])
    return float(c + ridge.weight * _ridge_terms_sum(d, ridge.tau_deg) / cols.size)


def angle_diff(a, b):
    """방위 차 (-180, 180]."""
    return (np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64) + 180.0) % 360.0 - 180.0


def ridge_inlier_ratio(y_photo, valid, width, height, yaw, hfov, pitch, roll, ref_az, ref_el, cfg: MatchConfig,
                       ridge: RidgeInput, tol_deg: float | None = None) -> float:
    """찾은 자세에서 사진 능선 점(매칭에 쓴 것과 같은 최대 max_points 개) 중 가장 가까운 기준 능선이 tol_deg
    (기본 ridge.tau_deg) 안인 점의 비율 (E004). 높이 보정은 매칭과 같이 하늘선 잔차 중앙값. 능선 점이 없으면 0."""
    if ridge is None or ridge.x.size == 0:
        return 0.0
    tol = ridge.tau_deg if tol_deg is None else tol_deg
    cols = _pick_cols(valid, cfg.n_points)
    az_rel, el = pixels_to_dirs(cols + 0.5, y_photo[cols], width, height, hfov, yaw, pitch, roll)
    _, off, _, _ = _residual_cost_shift(el[0], periodic_interp(az_rel[0], ref_az, ref_el), cfg)
    rx, ry = ridge.picked()
    azr, elr = pixels_to_dirs(rx, ry, width, height, hfov, yaw, pitch, roll)
    d = ridge.rmap.lookup(azr[0], elr[0] - off[0])
    return float(np.mean(d <= tol))
