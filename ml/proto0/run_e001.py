"""E001 합성 방향 추정 실험 (M0-13 시험판 0, 명세 4.4).

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m ml.proto0.run_e001 --stage val      # 검증 묶음으로 매칭 설정 고르기
    .venv\\Scripts\\python.exe -m ml.proto0.run_e001 --stage report   # 고른 설정으로 보고 묶음 100개 x L0~L3

규칙
- 보고 묶음(시드 REPORT_SEED)과 검증 묶음(시드 VAL_SEED)은 다른 시드. 매칭 설정은 검증 묶음 결과로만 고릅니다.
- 관측점은 OSM 파일에서 이름으로 읽습니다. 좌표 숫자는 어디에도 쓰지 않습니다.
- 학습이 없어 평가셋(eval/) 해시 검사 대상 파일이 없습니다 (입력은 DEM 과 OSM 봉우리뿐).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

from geo.renderer import Terrain, destination, load_osm_peaks, render_panorama
from ml.proto0.skyline_match import (MatchConfig, angle_diff, cost_at, match_skyline,
                                     pixels_to_dirs)
from ml.proto0.synth import LEVELS, SynthConfig, make_samples, measured, photo_for_level

OBSERVER = "북한산(백운대)"
PEAKS = "data/peaks/osm_peaks_raw.json"
DEM = "data/dem"
OUT = "experiments/runs/E001"
REPORT_SEED = 20261216
N_REPORT = 100
VAL_SEED = 7
N_VAL = 40
SUCCESS_DEG = 5.0

# 검증 묶음에서 비교할 매칭 설정 (비용의 중앙값 빼기 여부, 자르는 값 tau).
# 1단계 기울기 빼기(coarse_detrend, 잘린 잔차로 맞춤)는 개발 묶음(시드 123, 16개)에서 켜야 L1/L3 탐색이
# 깨지지 않는 것을 확인하고 켠 채로 고정 (끄면 L1 16개 중 4개, 단순 최소제곱이면 L3 가림만으로 10개 실패).
DEV_SEED_USED_FOR_DEBUG = 123
VAL_GRID = [dict(offset=o, tau_deg=t) for o in (True, False) for t in (0.2, 0.5, 1.0, 5.0)]


def observer():
    ps = [p for p in load_osm_peaks(PEAKS) if p.name == OBSERVER]
    if len(ps) != 1 or ps[0].ele is None:
        raise SystemExit(f"관측 봉우리 '{OBSERVER}' 를 하나로 찾지 못했습니다")
    return ps[0]


def render_moved(T, obs, samples):
    """표본마다 섭동된 위치에서 360° 하늘선을 렌더합니다 (L2, L3 용)."""
    out = []
    t0 = time.perf_counter()
    for s in samples:
        la, lo = destination(obs.lat, obs.lon, s.pos_bearing, s.pos_dist_m)
        pano = render_panorama(T, float(la), float(lo), ground_m=obs.ele + s.dh_m)
        out.append(pano.skyline_elev_deg)
    return out, (time.perf_counter() - t0) / max(len(samples), 1)


def run_level(samples, level, sc, mc, ref_az, ref_el, moved, use_occ_mask=False, keep=False):
    rows = []
    for s, el_m in zip(samples, moved):
        y, valid, occ = photo_for_level(s, level, sc, ref_az, ref_el, el_m)
        v = valid & ~occ if use_occ_mask else valid
        hf, pt, rl = measured(s, level)
        t0 = time.perf_counter()
        res = match_skyline(y, v, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
        dt = time.perf_counter() - t0
        err = float(angle_diff(res.yaw_deg, s.yaw))
        row = dict(idx=s.idx, yaw_true=s.yaw, yaw_est=res.yaw_deg, err_deg=err, abs_err_deg=abs(err),
                   hfov_true=s.hfov, hfov_est=res.hfov_deg, pitch_true=s.pitch, pitch_est=res.pitch_deg,
                   roll_true=s.roll, roll_est=res.roll_deg, cost_est=res.cost,
                   cost_true=cost_at(y, v, sc.width, sc.height, s.yaw, s.hfov, s.pitch, s.roll,
                                     ref_az, ref_el, mc),
                   occ_frac=float(occ.mean()) if level == "L3" else 0.0,
                   pos_dist_m=s.pos_dist_m if level in ("L2", "L3") else 0.0,
                   dh_m=s.dh_m if level in ("L2", "L3") else 0.0,
                   n_valid_cols=int(v.sum()), match_sec=dt)
        if keep:
            row["_photo"] = (y, v, occ, res)
        rows.append(row)
    return rows


def summarize(rows):
    e = np.array([r["abs_err_deg"] for r in rows])
    t = np.array([r["match_sec"] for r in rows])
    return dict(n=len(rows), median_err_deg=float(np.median(e)), p90_err_deg=float(np.percentile(e, 90)),
                mean_err_deg=float(e.mean()), max_err_deg=float(e.max()),
                success_5deg=float(np.mean(e <= SUCCESS_DEG)), success_1deg=float(np.mean(e <= 1.0)),
                sec_per_photo_mean=float(t.mean()), sec_per_photo_p90=float(np.percentile(t, 90)),
                median_abs_hfov_err_rel=float(np.median([abs(r["hfov_est"] / r["hfov_true"] - 1) for r in rows])),
                median_abs_roll_err_deg=float(np.median([abs(r["roll_est"] - r["roll_true"]) for r in rows])),
                median_abs_pitch_err_deg=float(np.median([abs(r["pitch_est"] - r["pitch_true"]) for r in rows])))


def git_head():
    try:
        h = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "ml", "geo"], text=True).strip())
        return h, dirty
    except Exception:
        return "unknown", True


def stage_val(T, obs, ref_az, ref_el, sc):
    samples = make_samples(VAL_SEED, N_VAL, sc)
    moved, render_sec = render_moved(T, obs, samples)
    results = []
    for g in VAL_GRID:
        mc = MatchConfig(**g)
        per = {}
        for lv in ("L1", "L2", "L3"):
            per[lv] = summarize(run_level(samples, lv, sc, mc, ref_az, ref_el, moved))
        score = float(np.mean([per[lv]["success_5deg"] for lv in per]))
        tieb = float(np.mean([per[lv]["median_err_deg"] for lv in per]))
        results.append(dict(config=g, score_mean_success5=score, mean_median_err=tieb,
                            per_level={lv: {k: per[lv][k] for k in ("median_err_deg", "p90_err_deg", "success_5deg",
                                                                    "sec_per_photo_mean")} for lv in per}))
        print(f"[val] {g}  success5 평균 {score:.3f}  중앙값 평균 {tieb:.3f}° "
              + " ".join(f"{lv}:{per[lv]['success_5deg']:.2f}/{per[lv]['median_err_deg']:.2f}" for lv in per),
              flush=True)
    best = sorted(results, key=lambda r: (-r["score_mean_success5"], r["mean_median_err"]))[0]
    out = dict(val_seed=VAL_SEED, n_val=N_VAL, levels=["L1", "L2", "L3"],
               rule="L1~L3 의 5° 성공률 평균이 가장 높은 것, 같으면 오차 중앙값 평균이 작은 것",
               render_sec_per_moved_pano=render_sec, results=results, chosen=best["config"])
    with open(os.path.join(OUT, "val_selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("[val] 고른 설정:", best["config"])


def write_config(path, sc, mc, chosen, head, dirty, times):
    lines = [
        "# E001 합성 방향 추정 설정 (ml/proto0/run_e001.py 가 씀)",
        "experiment: E001",
        f"git_commit: {head}",
        f"git_worktree_dirty_ml_geo: {str(dirty).lower()}  # true 면 ml/ 코드가 아직 커밋 전 (메인 세션이 커밋)",
        "command:",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e001 --stage val",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e001 --stage report",
        f"observer: \"{OBSERVER}\"  # OSM 파일에서 이름으로 읽음 (좌표는 적지 않음)",
        "observer_ground: osm_ele  # DEM 이 꼭대기를 41m 낮게 잡아서 (renderer_notes.md)",
        "reference_skyline: 정위치, 지면 OSM 높이 + 1.6m, 방위 0.1° 간격, 반경 60km, k=0.13",
        f"report_seed: {REPORT_SEED}",
        f"n_report: {N_REPORT}",
        f"val_seed: {VAL_SEED}",
        f"n_val: {N_VAL}",
        f"success_threshold_deg: {SUCCESS_DEG}",
        "l3_occlusion_mask_in_main: false  # 주 결과는 가림 구간을 모름 (마스크 없음). 참고용 L3m 은 마스크 사용",
        "synth:",
    ]
    for k, v in sc.as_dict().items():
        lines.append(f"  {k}: {v}")
    lines.append("match:")
    for k, v in mc.as_dict().items():
        lines.append(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}")
    lines.append(f"chosen_on_val: {json.dumps(chosen)}  # val_selection.json")
    lines.append("timing_sec:")
    for k, v in times.items():
        lines.append(f"  {k}: {v:.3f}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def fail_figure(path, rank, row, level, sc, ref_az, ref_el, el_moved):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties

    from geo.make_panorama import ATTRIBUTION, FONT
    fp = FontProperties(fname=FONT)
    y, v, occ, res = row["_photo"]
    xs = np.arange(sc.width) + 0.5
    az_e, el_e = pixels_to_dirs(xs[v], y[v], sc.width, sc.height, res.hfov_deg, res.yaw_deg, res.pitch_deg,
                                res.roll_deg)
    az_t, el_t = pixels_to_dirs(xs[v], y[v], sc.width, sc.height, row["hfov_true"], row["yaw_true"],
                                row["pitch_true"], row["roll_true"])
    occ_v = occ[v]

    fig = plt.figure(figsize=(16, 10))
    gs = fig.add_gridspec(3, 2, height_ratios=[1.0, 1.1, 1.1], hspace=0.45, wspace=0.12)
    ax0 = fig.add_subplot(gs[0, :])
    ax0.plot(ref_az, ref_el, color="0.35", lw=0.8, label="기준 360° 하늘선 (정위치)")
    ax0.scatter(az_e[0], el_e[0], s=2, color="tab:red", label="사진 하늘선: 찾은 방향")
    ax0.scatter(az_t[0], el_t[0], s=2, color="tab:green", label="사진 하늘선: 정답 방향")
    ax0.axvline(row["yaw_true"], color="tab:green", ls="--", lw=1)
    ax0.axvline(row["yaw_est"], color="tab:red", ls="--", lw=1)
    ax0.set_xlim(0, 360)
    ax0.set_xticks(range(0, 361, 30))
    ax0.set_xlabel("방위 (도, 0=북)", fontproperties=fp)
    ax0.set_ylabel("올려본 각 (도)", fontproperties=fp)
    ax0.legend(prop=fp, fontsize=8, loc="lower right", markerscale=4)

    ax1 = fig.add_subplot(gs[1, :])
    ax1.plot(xs, y, color="k", lw=0.8, label="가짜 사진 하늘선")
    if occ.any():
        ax1.plot(xs[occ], y[occ], ".", color="tab:olive", ms=2, label="가림(나무) 구간")
    ax1.set_xlim(0, sc.width)
    ax1.set_ylim(sc.height, 0)
    ax1.set_xlabel("사진 가로 화소", fontproperties=fp)
    ax1.set_ylabel("세로 화소", fontproperties=fp)
    ax1.legend(prop=fp, fontsize=8, loc="lower right")

    for j, (cen, title, col, az_p, el_p) in enumerate([
            (row["yaw_est"], "찾은 방향 주변", "tab:red", az_e[0], el_e[0]),
            (row["yaw_true"], "정답 방향 주변", "tab:green", az_t[0], el_t[0])]):
        ax = fig.add_subplot(gs[2, j])
        half = row["hfov_true"] * 0.7
        q = cen + np.linspace(-half, half, 800)
        from ml.proto0.skyline_match import periodic_interp
        ax.plot(q, periodic_interp(q, ref_az, ref_el), color="0.35", lw=1, label="기준 (정위치)")
        if j == 1 and el_moved is not None:
            ax.plot(q, periodic_interp(q, ref_az, el_moved), color="tab:blue", lw=0.8, ls=":",
                    label="실제 찍은 위치의 하늘선")
        azu = cen + angle_diff(az_p, cen)
        ax.scatter(azu[~occ_v], el_p[~occ_v], s=2, color=col, label="사진 하늘선")
        if occ_v.any():
            ax.scatter(azu[occ_v], el_p[occ_v], s=2, color="tab:olive", label="사진 하늘선(가림)")
        ax.set_title(f"{title} ({cen % 360:.1f}°)", fontproperties=fp, fontsize=10)
        ax.set_xlabel("방위 (도)", fontproperties=fp)
        ax.legend(prop=fp, fontsize=7, loc="lower right", markerscale=3)

    reason = fail_reason(row)
    fig.suptitle(f"E001 {level} 실패 사례 {rank}: 방위 오차 {row['err_deg']:+.1f}°, 화각 {row['hfov_true']:.0f}°, "
                 f"가림 {row['occ_frac'] * 100:.0f}%, 위치 오차 {row['pos_dist_m']:.0f}m / 높이 {row['dh_m']:+.0f}m\n"
                 f"{reason}", fontproperties=fp, fontsize=12)
    fig.text(0.01, 0.005, ATTRIBUTION, fontsize=6.5, va="bottom", ha="left", color=(0.25, 0.25, 0.25),
             fontproperties=fp)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return reason


def fail_kind(row):
    """정답 자세 비용 ct 와 찾은 자세 비용 ce 비교: costlier(정답이 더 나쁨) / tie(5% 안) / search(탐색이 놓침)."""
    ct, ce = row["cost_true"], row["cost_est"]
    if ct > ce * 1.05:
        return "costlier"
    if ct >= ce * 0.95:
        return "tie"
    return "search"


def fail_reason(row):
    """자동 진단 한 줄."""
    ct, ce = row["cost_true"], row["cost_est"]
    k = fail_kind(row)
    if k == "costlier":
        return (f"정답 자세 비용({ct:.3f}) > 찾은 자세({ce:.3f}): 잡음/가림/위치 오차로 사진 하늘선이 다른 방향과 더 닮음 "
                "(정보 부족)")
    if k == "tie":
        return (f"정답 자세 비용({ct:.3f}) ≈ 찾은 자세({ce:.3f}): 하늘선이 평평해 두 방향을 가를 정보가 잡음 수준 (모호)")
    return f"정답 자세 비용({ct:.3f}) < 찾은 자세({ce:.3f}): 1단계 후보에 정답 방향이 없었음 (탐색 실패)"


def stage_report(T, obs, ref_az, ref_el, sc, pano_sec):
    with open(os.path.join(OUT, "val_selection.json"), encoding="utf-8") as f:
        chosen = json.load(f)["chosen"]
    mc = MatchConfig(**chosen)
    samples = make_samples(REPORT_SEED, N_REPORT, sc)
    moved, render_sec = render_moved(T, obs, samples)
    head, dirty = git_head()
    metrics = dict(experiment="E001", note="합성 하늘선 시험. 실제 사진 정확도가 아님", n=N_REPORT,
                   report_seed=REPORT_SEED, success_threshold_deg=SUCCESS_DEG, match_config=mc.as_dict(),
                   levels={}, git_commit=head, git_worktree_dirty_ml_geo=dirty)
    all_rows = {}
    t_all = time.perf_counter()
    for lv, mask in [("L0", False), ("L1", False), ("L2", False), ("L3", False), ("L3m", True)]:
        base = "L3" if lv == "L3m" else lv
        rows = run_level(samples, base, sc, mc, ref_az, ref_el, moved, use_occ_mask=mask, keep=(lv == "L3"))
        all_rows[lv] = rows
        metrics["levels"][lv] = summarize(rows)
        m = metrics["levels"][lv]
        print(f"[report] {lv}: 중앙값 {m['median_err_deg']:.3f}° 90% {m['p90_err_deg']:.2f}° "
              f"5°성공 {m['success_5deg'] * 100:.0f}% 1장 {m['sec_per_photo_mean']:.3f}s", flush=True)
    total = time.perf_counter() - t_all
    metrics["levels"]["L3m"]["note"] = "L3 와 같은 사진, 가림 구간을 마스크로 알려 줌 (참고용)"
    metrics["timing_sec"] = dict(reference_pano=pano_sec, moved_pano_per_sample=render_sec,
                                 matching_all_levels_total=total)

    # 실패 사례 3개 (L3, 주 결과)
    rows3 = sorted(all_rows["L3"], key=lambda r: -r["abs_err_deg"])[:3]
    fails = []
    by_idx = {s.idx: el for s, el in zip(samples, moved)}
    for k, r in enumerate(rows3, 1):
        reason = fail_figure(os.path.join(OUT, f"fail_{k}.png"), k, r, "L3", sc, ref_az, ref_el, by_idx[r["idx"]])
        fails.append(dict(rank=k, idx=r["idx"], err_deg=r["err_deg"], hfov_true=r["hfov_true"],
                          occ_frac=r["occ_frac"], pos_dist_m=r["pos_dist_m"], dh_m=r["dh_m"],
                          cost_true=r["cost_true"], cost_est=r["cost_est"], auto_reason=reason,
                          figure=f"fail_{k}.png"))
    metrics["worst_L3"] = fails
    # 비용 진단: 틀린(>5°) 사례를 costlier(정답 비용이 5% 넘게 큼) / tie(5% 안) / search(정답 비용이 5% 넘게 작음)로 나눔
    diag = {}
    for lv, rows in all_rows.items():
        bad = [r for r in rows if r["abs_err_deg"] > SUCCESS_DEG]
        diag[lv] = dict(n_fail=len(bad), **{f"n_{k}": int(sum(fail_kind(r) == k for r in bad))
                                            for k in ("costlier", "tie", "search")})
    metrics["failure_diagnosis"] = diag
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    # 표본별 결과 (좌표 없음)
    import csv
    with open(os.path.join(OUT, "match_results.csv"), "w", encoding="utf-8", newline="") as f:
        cols = [k for k in all_rows["L0"][0] if not k.startswith("_")]
        w = csv.writer(f)
        w.writerow(["level"] + cols)
        for lv, rows in all_rows.items():
            for r in rows:
                w.writerow([lv] + [round(r[c], 4) if isinstance(r[c], float) else r[c] for c in cols])
    write_config(os.path.join(OUT, "config.yaml"), sc, mc, chosen, head, dirty,
                 dict(reference_pano=pano_sec, moved_pano_per_sample=render_sec, matching_total=total))
    print("[report] 끝. metrics.json, config.yaml, match_results.csv, fail_1~3.png")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["val", "report"], required=True)
    a = ap.parse_args(argv)
    sc = SynthConfig()
    obs = observer()
    T = Terrain.from_dir(DEM)
    t0 = time.perf_counter()
    ref = render_panorama(T, obs.lat, obs.lon, ground_m=obs.ele)
    pano_sec = time.perf_counter() - t0
    ref_az, ref_el = ref.azimuth_deg, ref.skyline_elev_deg
    if a.stage == "val":
        stage_val(T, obs, ref_az, ref_el, sc)
    else:
        stage_report(T, obs, ref_az, ref_el, sc, pano_sec)


if __name__ == "__main__":
    sys.exit(main())
