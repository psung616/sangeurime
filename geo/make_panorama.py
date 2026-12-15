"""관측 봉우리(기본 백운대)에서 본 360° 파노라마 PNG 와 보이는 봉우리 요약을 만듭니다.

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m geo.make_panorama --peaks data/peaks/osm_peaks_raw.json ^
        --observer 백운대 --out experiments/runs/E001

관측점 좌표는 OSM 봉우리 파일에서 이름으로 찾습니다(기억에 의존하지 않음).
그림과 요약 파일에는 관측점 좌표 숫자를 쓰지 않습니다(이름만).

이름표 규칙 (겹침 방지)
1. 보이는 봉우리 중 이름이 있는 것만 후보
2. 중요도 순으로 정렬: 높이(m) 내림차순 - 거리(km) x 2 (가깝고 높은 봉우리가 먼저)
3. 차례대로 넣되, 이미 넣은 이름표와 방위각 차이가 LABEL_MIN_SEP_DEG 미만이면 뺌
4. 최대 MAX_LABELS 개
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time

import numpy as np

from geo.renderer import Terrain, load_osm_peaks, peak_height, render_panorama, visible_peaks

FONT = r"C:\Windows\Fonts\malgun.ttf"
LABEL_MIN_SEP_DEG = 1.0
MAX_LABELS = 60
PX_PER_DEG = 20          # 가로
V_EXAG = 2.0             # 세로 과장 배수 (능선 겹이 잘 보이도록)
STRIP_DEG = 90
ATTRIBUTION = (
    "Terrain: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.\n"
    "Peaks: © OpenStreetMap contributors, ODbL (openstreetmap.org/copyright)"
)


def importance(v: dict) -> float:
    return v["height_m"] - 2.0 * v["distance_m"] / 1000.0


def choose_labels(vis: list[dict]) -> list[dict]:
    chosen = []
    for v in sorted(vis, key=importance, reverse=True):
        if len(chosen) >= MAX_LABELS:
            break
        if all(abs(((v["azimuth_deg"] - c["azimuth_deg"]) + 180) % 360 - 180) >= LABEL_MIN_SEP_DEG
               for c in chosen):
            chosen.append(v)
    return chosen


def find_observer(peaks, terrain, name):
    cands = [p for p in peaks if p.name == name]
    if not cands:
        raise SystemExit(f"OSM 봉우리 파일에 '{name}' 이 없습니다")
    return max(cands, key=lambda p: peak_height(terrain, p)[0])


def shade(depth: np.ndarray, radius_m: float) -> np.ndarray:
    """거리 영상 -> RGB. 가까울수록 진하고 멀수록 옅게(공기 원근), 능선 경계는 어둡게."""
    sky_top = np.array([0.80, 0.88, 0.96])
    near_c = np.array([0.16, 0.22, 0.28])
    far_c = np.array([0.80, 0.84, 0.89])
    land = np.isfinite(depth)
    d = np.where(land, depth, radius_m)
    t = np.clip(np.log(np.maximum(d, 200.0) / 200.0) / np.log(radius_m / 200.0), 0, 1) ** 1.3
    rgb = near_c[None, None] * (1 - t[..., None]) + far_c[None, None] * t[..., None]
    rgb[~land] = sky_top
    # 능선: 바로 위 화소가 하늘이거나 훨씬 먼 지형이면 경계선
    above = np.vstack([np.full((1, d.shape[1]), np.inf), depth[:-1]])
    ridge = land & ((~np.isfinite(above)) | (above > depth * 1.25 + 300))
    rgb[ridge] = rgb[ridge] * 0.55
    return rgb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem", default="data/dem")
    ap.add_argument("--peaks", default="data/peaks/osm_peaks_raw.json")
    ap.add_argument("--observer", default="백운대")
    ap.add_argument("--out", default="experiments/runs/E001")
    ap.add_argument("--radius", type=float, default=60000)
    ap.add_argument("--k", type=float, default=0.13)
    ap.add_argument("--height", type=float, default=1.6)
    ap.add_argument("--ground", choices=["osm", "dem"], default="osm",
                    help="관측 지면 높이: osm=봉우리 OSM 높이(DEM 보다 높을 때), dem=DEM 보간값")
    a = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties
    fp = FontProperties(fname=FONT)

    t0 = time.perf_counter()
    terrain = Terrain.from_dir(a.dem)
    t_load = time.perf_counter() - t0
    peaks = load_osm_peaks(a.peaks)
    obs = find_observer(peaks, terrain, a.observer)

    t0 = time.perf_counter()
    # 꼭대기 관측: DEM 은 뾰족한 꼭대기를 낮게 잡으므로 OSM 높이가 DEM 보다 높으면 그것을 지면으로 씀
    dem_ground = float(terrain.sample(obs.lat, obs.lon))
    ground = obs.ele if (a.ground == "osm" and obs.ele is not None and obs.ele > dem_ground) else None
    pano = render_panorama(terrain, obs.lat, obs.lon, height_m=a.height, radius_m=a.radius, k=a.k,
                           keep_grid=True, ground_m=ground)
    t_render = time.perf_counter() - t0
    t0 = time.perf_counter()
    vis = visible_peaks(terrain, pano, peaks)
    t_peaks = time.perf_counter() - t0
    labels = choose_labels(vis)

    e_top = float(np.ceil(pano.skyline_elev_deg.max() + 0.5))
    e_bot = -10.0
    n_rows = int((e_top - e_bot) * PX_PER_DEG * V_EXAG)
    t0 = time.perf_counter()
    depth = pano.depth_image(e_top, e_bot, n_rows)
    rgb = shade(depth, a.radius)
    t_depth = time.perf_counter() - t0

    n_strips = 360 // STRIP_DEG
    cols_per_strip = int(STRIP_DEG / (pano.azimuth_deg[1] - pano.azimuth_deg[0]))
    label_h = 5.0  # 이름표 공간(도, 세로 과장 전)
    fig_w = STRIP_DEG * PX_PER_DEG / 100
    strip_h = (e_top - e_bot + label_h) * PX_PER_DEG * V_EXAG / 100
    fig = plt.figure(figsize=(fig_w + 0.6, n_strips * (strip_h + 0.35) + 1.6), dpi=100)
    fig.suptitle(f"{a.observer}에서 본 360° 지형 파노라마 (시험판 0, E001) · 반경 {a.radius/1000:.0f}km · "
                 f"굴절 k={a.k} · 눈높이 지면+{a.height}m · 세로 {V_EXAG:.0f}배 과장",
                 fontproperties=fp, fontsize=13, y=0.995)
    dirs = {0: "북", 45: "북동", 90: "동", 135: "남동", 180: "남", 225: "남서", 270: "서", 315: "북서"}
    for s in range(n_strips):
        ax = fig.add_axes([0.3 / (fig_w + 0.6), 1 - (s + 1) * (strip_h + 0.35) / fig.get_figheight() - 0.02,
                           fig_w / (fig_w + 0.6), strip_h / fig.get_figheight()])
        a0 = s * STRIP_DEG
        img = rgb[:, s * cols_per_strip:(s + 1) * cols_per_strip]
        ax.imshow(img, extent=[a0, a0 + STRIP_DEG, e_bot, e_top], aspect="auto", interpolation="nearest")
        ax.set_xlim(a0, a0 + STRIP_DEG)
        ax.set_ylim(e_bot, e_top + label_h)
        ax.axhspan(e_top, e_top + label_h, color=(0.80, 0.88, 0.96))
        ax.set_yticks([])
        ticks = list(range(a0, a0 + STRIP_DEG + 1, 15))
        ax.set_xticks(ticks)
        ax.set_xticklabels([f"{t % 360}°" + (f" {dirs[t % 360]}" if t % 360 in dirs else "") for t in ticks],
                           fontproperties=fp, fontsize=9)
        for sp in ax.spines.values():
            sp.set_visible(False)
        for v in labels:
            az = v["azimuth_deg"]
            if not (a0 <= az < a0 + STRIP_DEG):
                continue
            ax.plot([az, az], [v["elevation_deg"], e_top + 0.3], color=(0.25, 0.25, 0.25), lw=0.6)
            txt = f"{v['name']} {v['height_m']:.0f}m · {v['distance_m']/1000:.1f}km"
            ax.text(az, e_top + 0.4, txt, rotation=90, ha="center", va="bottom", fontproperties=fp,
                    fontsize=8, color=(0.1, 0.1, 0.1))
    fig.text(0.01, 0.005, ATTRIBUTION, fontsize=7.5, va="bottom", ha="left", color=(0.2, 0.2, 0.2),
             fontproperties=fp)
    os.makedirs(a.out, exist_ok=True)
    png = os.path.join(a.out, "panorama.png")
    fig.savefig(png, dpi=100)
    plt.close(fig)

    with open(os.path.join(a.out, "visible_peaks.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["name", "height_m", "height_src", "osm_ele", "azimuth_deg", "distance_km",
                    "elevation_deg", "labeled"])
        lab = {id(v) for v in labels}
        for v in vis:
            w.writerow([v["name"], f"{v['height_m']:.0f}", v["height_src"], v["osm_ele"],
                        f"{v['azimuth_deg']:.1f}", f"{v['distance_m']/1000:.2f}",
                        f"{v['elevation_deg']:.2f}", int(id(v) in lab)])
    from geo.renderer import distance_azimuth
    dist, _ = distance_azimuth(obs.lat, obs.lon, np.array([p.lat for p in peaks]),
                               np.array([p.lon for p in peaks]))
    n_in = int(((dist > 200) & (dist <= a.radius)).sum())
    summary = dict(
        observer=a.observer, observer_ground_m=round(pano.ground_m, 1), observer_dem_ground_m=round(dem_ground, 1), ground_src=("osm_ele" if ground is not None else "dem"),
        observer_osm_ele=obs.ele, eye_m=round(pano.eye_m, 1), radius_m=a.radius, k=a.k,
        az_step_deg=0.1, n_azimuth=int(pano.azimuth_deg.size), n_range_samples=int(pano.ranges_m.size),
        dem_tiles=terrain.source, n_named_peaks_in_file=len(peaks), n_named_peaks_in_radius=n_in,
        n_visible_peaks=len(vis), n_labeled=len(labels),
        n_height_from_dem=sum(1 for v in vis if v["height_src"] != "osm"),
        seconds=dict(dem_load=round(t_load, 2), panorama=round(t_render, 2),
                     visible_peaks=round(t_peaks, 2), depth_image_and_shading=round(t_depth, 2)),
        label_rule=f"importance = height_m - 2*distance_km, min sep {LABEL_MIN_SEP_DEG} deg, max {MAX_LABELS}",
    )
    with open(os.path.join(a.out, "render_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
