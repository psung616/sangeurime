"""가짜 사진 하늘선 만들기와 섭동 L0~L3 (E001, 명세 M0-13 4.4).

한 표본 = 정답 카메라 자세(방위, 화각, 피치, 롤) + 섭동 값들. 단계마다 쓰는 섭동만 켭니다.
같은 표본 묶음을 모든 단계에 씁니다 (섭동 값도 시드로 미리 뽑아 둠 → L2 는 L1 의 오차를 그대로 포함).

| 단계 | 섭동 |
| L0 | 없음: 매칭에 주는 측정값 = 정답 화각/피치/롤, 사진은 정위치에서 렌더 |
| L1 | 측정 화각 x(1±5%), 측정 롤 ±3°, 측정 피치 ±2° (균등분포) |
| L2 | L1 + 사진은 섭동된 위치(수평 최대 100m, 원판 안 균등) + 높이 ±20m 에서 렌더. 매칭 기준은 정위치 |
| L3 | L2 + 하늘선 잡음(화소 단위 흰 잡음 + 느린 잡음) + 0~30% 구간 가림(나무 모양, 하늘선을 위로 덮음) |
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.ndimage import gaussian_filter1d

from .skyline_match import Camera, render_photo_skyline

LEVELS = ("L0", "L1", "L2", "L3")


@dataclass
class SynthConfig:
    width: int = 1000
    height: int = 750
    hfov_min: float = 50.0
    hfov_max: float = 80.0
    pitch_true_max: float = 4.0     # 정답 피치 ±4° (사람이 살짝 위아래로 듦)
    roll_true_max: float = 2.0      # 정답 롤 ±2°
    err_hfov_rel: float = 0.05      # L1~
    err_roll_deg: float = 3.0
    err_pitch_deg: float = 2.0
    pos_err_max_m: float = 100.0    # L2~
    height_err_max_m: float = 20.0
    noise_white_px: float = 1.0     # L3
    noise_smooth_px: float = 2.0
    noise_smooth_sigma_cols: float = 20.0
    occ_frac_max: float = 0.30
    occ_height_px: tuple = (30.0, 200.0)

    def as_dict(self):
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(self).items()}


@dataclass
class Sample:
    idx: int
    yaw: float
    hfov: float
    pitch: float
    roll: float
    e_hfov_rel: float
    e_roll: float
    e_pitch: float
    pos_dist_m: float
    pos_bearing: float
    dh_m: float
    occ_frac: float
    noise_seed: int


def make_samples(seed: int, n: int, sc: SynthConfig) -> list[Sample]:
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        out.append(Sample(
            idx=i,
            yaw=float(rng.uniform(0, 360)),
            hfov=float(rng.uniform(sc.hfov_min, sc.hfov_max)),
            pitch=float(rng.uniform(-sc.pitch_true_max, sc.pitch_true_max)),
            roll=float(rng.uniform(-sc.roll_true_max, sc.roll_true_max)),
            e_hfov_rel=float(rng.uniform(-sc.err_hfov_rel, sc.err_hfov_rel)),
            e_roll=float(rng.uniform(-sc.err_roll_deg, sc.err_roll_deg)),
            e_pitch=float(rng.uniform(-sc.err_pitch_deg, sc.err_pitch_deg)),
            pos_dist_m=float(sc.pos_err_max_m * np.sqrt(rng.uniform(0, 1))),
            pos_bearing=float(rng.uniform(0, 360)),
            dh_m=float(rng.uniform(-sc.height_err_max_m, sc.height_err_max_m)),
            occ_frac=float(rng.uniform(0, sc.occ_frac_max)),
            noise_seed=int(rng.integers(0, 2**31 - 1)),
        ))
    return out


def measured(s: Sample, level: str):
    """매칭에 주는 측정값 (hfov, pitch, roll)."""
    if level == "L0":
        return s.hfov, s.pitch, s.roll
    return s.hfov * (1 + s.e_hfov_rel), s.pitch + s.e_pitch, s.roll + s.e_roll


def corrupt_l3(y, valid, s: Sample, sc: SynthConfig):
    """하늘선 잡음 + 가림. 반환 (y, valid, occ_mask). 가림은 하늘선을 위로 덮는 나무 모양."""
    rng = np.random.default_rng(s.noise_seed)
    W = y.size
    y = y.copy()
    smooth = gaussian_filter1d(rng.normal(0, 1, W), sc.noise_smooth_sigma_cols, mode="wrap")
    smooth *= sc.noise_smooth_px / max(smooth.std(), 1e-9)
    y = y + rng.normal(0, sc.noise_white_px, W) + smooth
    occ = np.zeros(W, dtype=bool)
    L = int(round(s.occ_frac * W))
    if L >= 2:
        x0 = int(rng.integers(0, W - L + 1))
        t = (np.arange(L) + 0.5) / L
        base = rng.uniform(*sc.occ_height_px)
        crown = gaussian_filter1d(rng.normal(0, 1, L), 6.0)
        crown = crown / max(crown.std(), 1e-9)
        prof = base * np.sqrt(np.sin(np.pi * t)) * (1 + 0.25 * crown) + rng.normal(0, 3.0, L)
        seg = slice(x0, x0 + L)
        ysky = np.where(np.isfinite(y[seg]), y[seg], sc.height)
        # 나무 꼭대기 = 구간 하늘선 중앙값에서 prof 만큼 위. 하늘선보다 위일 때만 덮음
        ref_row = np.nanmedian(ysky)
        y_occ = ref_row - prof
        cover = y_occ < ysky
        new = np.where(cover, y_occ, ysky)
        y[seg] = new
        occ[x0:x0 + L] = cover
        valid = valid.copy()
        valid[seg] = valid[seg] | cover
    bad = ~np.isfinite(y) | (y <= 0.5) | (y >= sc.height - 0.5)
    valid = valid & ~bad
    return y, valid, occ


def photo_for_level(s: Sample, level: str, sc: SynthConfig, ref_az, ref_el_true, ref_el_moved):
    """단계별 가짜 사진 하늘선. ref_el_moved: 섭동 위치에서 렌더한 하늘선 (L2, L3 에서 씀)."""
    el = ref_el_true if level in ("L0", "L1") else ref_el_moved
    cam = Camera(sc.width, sc.height, s.hfov, s.yaw, s.pitch, s.roll)
    y, valid = render_photo_skyline(cam, ref_az, el)
    occ = np.zeros_like(valid)
    if level == "L3":
        y, valid, occ = corrupt_l3(y, valid, s, sc)
    return y, valid, occ
