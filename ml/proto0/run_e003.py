"""E003 겹친 능선 신호 실험 (E001 위에 '능선 신호 추가' 하나만 바꿈).

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m ml.proto0.run_e003 --stage val      # 검증 묶음(시드 7)으로 능선 설정 고르기
    .venv\\Scripts\\python.exe -m ml.proto0.run_e003 --stage report   # 보고 묶음(시드 20261216) 100장

비교 (2026-12-16 대표님 결정 (나))
- 주 결과: E001 L3 대비 (나침반 없음, 하늘선 + 능선)
- 참고: E002 B(나침반 벌점, s=30°, λ=0.03, E002 검증에서 고른 값 그대로) + 능선 vs E002 B. 나침반 모형 G5/G15/G30/O15

규칙
- 가짜 사진 하늘선, 섭동 L0~L3, 매칭 설정은 E001 과 같습니다. 보고 단계는 먼저 능선을 끈 결과가 E001(나침반 없음)과
  E002 B 의 표본별 결과와 같은지 확인하고, 다르면 멈춥니다.
- 능선: 렌더 깊이 영상(depth_image)의 가림 경계 (ml/proto0/ridges.py). L3 에서는 가정한 검출 잡음 모형(연무 3단계).
  주 결과의 연무 단계는 "보통"(실험 전에 정함). 약, 강(거의 안 보임)은 민감도.
- 능선 설정(거리 비, 최소 거리, 가중치, 자르는 값, 세밀 탐색에 쓰는지)은 검증 묶음에서만 고릅니다.
- 좌표 숫자는 어디에도 쓰지 않습니다. 학습이 없어 평가셋(eval/) 해시 검사 대상 파일이 없습니다.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from ml.proto0 import ridges as RG
from ml.proto0.run_e001 import (N_REPORT, N_VAL, OBSERVER, REPORT_SEED, SUCCESS_DEG, VAL_SEED, git_head,
                                observer)
from ml.proto0.run_e002 import COMPASS_MODELS, compass_errors
from ml.proto0.skyline_match import (Camera, CompassPrior, MatchConfig, RidgeInput, angle_diff, coarse_stage,
                                     cost_at, match_skyline, periodic_interp, pixels_to_dirs)
from ml.proto0.synth import LEVELS, SynthConfig, make_samples, measured, photo_for_level

OUT = "experiments/runs/E003"
E001_DIR = "experiments/runs/E001"
E002_DIR = "experiments/runs/E002"
DEM = "data/dem"
BIG_ERR_DEG = 30.0
K_LAYERS = 3              # 열마다 위에서부터 능선 3겹 (가설의 "2~3겹")
CLIP_DEG = 1.0            # 거리 지도 자르는 값 (격자의 가장 큰 tau 보다 큼)
MAIN_HAZE = "mid"
HAZES = tuple(RG.HAZE_LEVELS)          # weak, mid, strong
WORKERS = None            # None 이면 CPU 수 - 2. 점검 때 작게
PROGRESS_LOG = os.path.join(OUT, "progress.log")


def progress(msg):
    """진행 상황을 시각과 함께 로그 파일과 화면에 남김 (메인 세션이 주기적으로 확인)."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    d = os.path.dirname(PROGRESS_LOG)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(PROGRESS_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")

VAL_GRID = [dict(ratio_min=r, dmin_m=d, weight=w, tau_deg=t, in_refine=f)
            for r in (1.5, 2.0) for d in (1000.0, 2000.0, 4000.0) for w in (0.25, 1.0, 4.0)
            for t in (0.3, 0.6) for f in (True, False)]
VAL_RULE = ("L1, L2, L3(연무 약/보통/강) 5칸의 5° 성공률 평균이 가장 높은 것. 0.5%p 안이면 30° 넘게 틀린 수 합이 적은 것. "
            "나침반 없이 고름 (주 결과 조건)")
VAL_HISTORY = "1차(이 파일): 72개 설정 x 40장 x 5칸. 검증 묶음(시드 7)만 씀"


def rspec_name(sp):
    if sp is None:
        return "sky"
    return (f"R{sp['ratio_min']:g}_d{sp['dmin_m'] / 1000:g}k_w{sp['weight']:g}_t{sp['tau_deg']:g}"
            f"_{'ref' if sp['in_refine'] else 'cand'}")


# ---------------------------------------------------------------------------
# 작업자 (프로세스마다 기준 하늘선, 기준 능선 후보, 거리 지도 캐시)
_G = {}


def _init(ref_az, ref_el, ref_cands, sc, mc, rn):
    _G.update(ref_az=ref_az, ref_el=ref_el, ref_cands=ref_cands, sc=sc, mc=mc, rn=rn, maps={})


def _rmap(ratio, dmin):
    key = (ratio, dmin)
    if key not in _G["maps"]:
        sel = _G["ref_cands"].select(ratio, dmin, K_LAYERS)
        step = float(_G["ref_az"][1] - _G["ref_az"][0])
        _G["maps"][key] = RG.reference_map(sel, _G["ref_az"].size, step, CLIP_DEG)
    return _G["maps"][key]


def _work(args):
    (s, level, el_moved, moved_cands, rspecs, cerr, b_spec, keep, sky_extra) = args
    ref_az, ref_el, sc, mc, rn = _G["ref_az"], _G["ref_el"], _G["sc"], _G["mc"], _G["rn"]
    y, valid, occ = photo_for_level(s, level, sc, ref_az, ref_el, el_moved)
    hf, pt, rl = measured(s, level)
    cam = Camera(sc.width, sc.height, s.hfov, s.yaw, s.pitch, s.roll)
    rows = []
    extras = []

    def run(co, t_co, ridge, haze, rname, n_r, n_f):
        out = []
        models = [("-", None)] + ([(m, cerr[m]) for m in cerr] if cerr is not None else [])
        for model, ce in models:
            prior = None
            if ce is not None:
                prior = CompassPrior(compass_deg=float((s.yaw + ce) % 360.0), **b_spec)
            t1 = time.perf_counter()
            res = match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, prior=prior,
                                coarse=co, ridge=ridge)
            dt = time.perf_counter() - t1 + t_co
            err = float(angle_diff(res.yaw_deg, s.yaw))
            row = dict(level=level, haze=haze, ridge=rname, compass_model=model,
                       method="none" if prior is None else "B", idx=s.idx, yaw_true=s.yaw, yaw_est=res.yaw_deg,
                       err_deg=err, abs_err_deg=abs(err),
                       compass_err_deg=float(ce) if ce is not None else float("nan"),
                       cost_est=res.cost, cost_true=float("nan"), n_ridge_pts=n_r, n_false_pts=n_f,
                       occ_frac=float(occ.mean()) if level == "L3" else 0.0, hfov_true=s.hfov,
                       pitch_true=s.pitch, roll_true=s.roll, hfov_est=res.hfov_deg, pitch_est=res.pitch_deg,
                       roll_est=res.roll_deg, match_sec=dt)
            if prior is None:
                row["cost_true"] = cost_at(y, valid, sc.width, sc.height, s.yaw, s.hfov, s.pitch, s.roll,
                                           ref_az, ref_el, mc, ridge=ridge)
            out.append(row)
        return out

    # 하늘선만 (E001 / E002 재현). L3 하늘선은 연무와 무관
    t0 = time.perf_counter()
    co0 = coarse_stage(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
    t_co0 = time.perf_counter() - t0
    rows += run(co0, t_co0, None, "-", "sky", 0, 0)

    src = _G["ref_cands"] if level in ("L0", "L1") else moved_cands
    for sp in rspecs:
        sel = src.select(sp["ratio_min"], sp["dmin_m"], K_LAYERS)
        x0, y0, d0 = RG.project_to_photo(sel, cam)
        rmap = _rmap(sp["ratio_min"], sp["dmin_m"])
        for haze in (HAZES if level == "L3" else ("-",)):
            if level == "L3":
                xr, yr, n_r, n_f = RG.corrupt_ridges(x0, y0, d0, occ, y, valid, s.noise_seed,
                                                     RG.HAZE_LEVELS[haze], rn, sc.width, sc.height)
            else:
                xr, yr, n_r, n_f = x0, y0, int(x0.size), 0
            ridge = RidgeInput(xr, yr, rmap, weight=sp["weight"], tau_deg=sp["tau_deg"], in_refine=sp["in_refine"])
            t0 = time.perf_counter()
            co = coarse_stage(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, ridge=ridge)
            t_co = time.perf_counter() - t0
            rows += run(co, t_co, ridge, haze, rspec_name(sp), n_r, n_f)
            if keep and haze == keep:
                extras.append(dict(idx=s.idx, level=level, haze=haze, y=y, valid=valid, occ=occ, xr=xr, yr=yr,
                                   meas=(hf, pt, rl), co_sky=co0.best, co_ridge=co.best))
    return rows, extras


def run_all(samples, levels, moved, mcands, rspecs, cerrs, b_spec, ref_az, ref_el, ref_cands, sc, mc, rn,
            keep_level=None, keep_haze=None, workers=None, label="실행"):
    jobs = []
    for lv in levels:
        for s, el_m, mc_ in zip(samples, moved, mcands):
            cerr = {m: cerrs[m][s.idx] for m in cerrs} if cerrs is not None else None
            jobs.append((s, lv, el_m, mc_, rspecs, cerr, b_spec, keep_haze if lv == keep_level else None, None))
    workers = workers or WORKERS or max(1, (os.cpu_count() or 2) - 2)
    results = [None] * len(jobs)
    t0 = time.time()
    last = 0.0
    progress(f"{label} 시작: 작업 {len(jobs)}개 (사진 {len(samples)}장 x 단계 {len(levels)}), 작업자 {workers}")
    with ProcessPoolExecutor(max_workers=workers, initializer=_init,
                             initargs=(ref_az, ref_el, ref_cands, sc, mc, rn)) as ex:
        futs = {ex.submit(_work, j): i for i, j in enumerate(jobs)}
        done = 0
        for fu in as_completed(futs):
            results[futs[fu]] = fu.result()
            done += 1
            el = time.time() - t0
            if done % 5 == 0 or done == len(jobs) or el - last >= 60:
                last = el
                eta = el / done * (len(jobs) - done)
                progress(f"{label}: 작업 {done}/{len(jobs)} 끝 (사진 x 단계 기준), 경과 {el / 60:.1f}분, "
                         f"남은 예상 {eta / 60:.1f}분")
    rows, extras = [], []
    for r, e in results:
        rows.extend(r)
        extras.extend(e)
    return rows, extras


def render_moved_grid(T, obs, samples):
    """표본마다 섭동 위치 렌더 (keep_grid=True): 하늘선 + 능선 후보. 하늘선은 E001 render_moved 와 같은 계산."""
    from geo.renderer import destination, render_panorama
    els, cands = [], []
    t0 = time.perf_counter()
    for s in samples:
        la, lo = destination(obs.lat, obs.lon, s.pos_bearing, s.pos_dist_m)
        p = render_panorama(T, float(la), float(lo), ground_m=obs.ele + s.dh_m, keep_grid=True)
        els.append(p.skyline_elev_deg)
        cands.append(RG.ridge_candidates(p))
    return els, cands, (time.perf_counter() - t0) / max(len(samples), 1)


def summarize(rows):
    e = np.array([r["abs_err_deg"] for r in rows])
    return dict(n=len(rows), median_err_deg=float(np.median(e)), p90_err_deg=float(np.percentile(e, 90)),
                success_5deg=float(np.mean(e <= SUCCESS_DEG)), n_over_30deg=int(np.sum(e > BIG_ERR_DEG)),
                sec_per_photo_mean_parallel=float(np.mean([r["match_sec"] for r in rows])),
                median_ridge_pts=float(np.median([r["n_ridge_pts"] for r in rows])))


def compare(rows_new, rows_base):
    """같은 표본끼리: 망가짐(기준 5° 안 -> 5° 밖), 고쳐짐, 1° 넘게 나빠짐/좋아짐."""
    b = {r["idx"]: r["abs_err_deg"] for r in rows_base}
    broke = fixed = worse1 = better1 = 0
    for r in rows_new:
        e0, e1 = b[r["idx"]], r["abs_err_deg"]
        broke += int(e0 <= SUCCESS_DEG < e1)
        fixed += int(e1 <= SUCCESS_DEG < e0)
        worse1 += int(e1 > e0 + 1.0)
        better1 += int(e1 < e0 - 1.0)
    return dict(n_broken=broke, n_fixed=fixed, n_worse_by_1deg=worse1, n_better_by_1deg=better1)


def group(rows, **kw):
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def cells(levels):
    out = []
    for lv in levels:
        if lv == "L3":
            out += [("L3", h) for h in HAZES]
        else:
            out.append((lv, "-"))
    return out


# ---------------------------------------------------------------------------
def stage_val(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn):
    samples = make_samples(VAL_SEED, N_VAL, sc)
    moved, mcands, render_sec = render_moved_grid(T, obs, samples)
    t0 = time.perf_counter()
    progress(f"검증: 섭동 위치 렌더 끝 ({len(samples)}장)")
    rows, _ = run_all(samples, ("L1", "L2", "L3"), moved, mcands, VAL_GRID, None, None, ref_az, ref_el, ref_cands,
                      sc, mc, rn, label=f"검증(설정 {len(VAL_GRID)}개)")
    wall = time.perf_counter() - t0
    results = []
    for sp in [None] + VAL_GRID:
        name = rspec_name(sp)
        per = {}
        for lv, hz in cells(("L1", "L2", "L3")):
            rr = group(rows, level=lv, ridge=name, compass_model="-") if sp is None else \
                group(rows, level=lv, ridge=name, haze=hz, compass_model="-")
            per[f"{lv}{'_' + hz if hz != '-' else ''}"] = summarize(rr)
        score = float(np.mean([v["success_5deg"] for v in per.values()]))
        big = int(np.sum([v["n_over_30deg"] for v in per.values()]))
        results.append(dict(name=name, spec=sp, score_mean_success5=score, n_over_30_total=big,
                            per_cell={k: {kk: v[kk] for kk in ("median_err_deg", "p90_err_deg", "success_5deg",
                                                               "n_over_30deg", "median_ridge_pts")}
                                      for k, v in per.items()}))
        print(f"[val] {name:28s} 5°평균 {score:.3f} >30° {big:3d} | "
              + " ".join(f"{k}:{v['success_5deg']:.2f}" for k, v in per.items()), flush=True)
    cand = [r for r in results if r["spec"] is not None]
    top = max(r["score_mean_success5"] for r in cand)
    near = [r for r in cand if r["score_mean_success5"] >= top - 0.005]
    best = sorted(near, key=lambda r: (r["n_over_30_total"], -r["score_mean_success5"]))[0]
    out = dict(val_seed=VAL_SEED, n_val=N_VAL, levels=["L1", "L2", "L3_weak", "L3_mid", "L3_strong"],
               rule=VAL_RULE, history=VAL_HISTORY, k_layers=K_LAYERS, clip_deg=CLIP_DEG,
               haze_v_m=RG.HAZE_LEVELS, ridge_noise=rn.as_dict(), render_sec_per_moved_pano=render_sec,
               wall_sec=wall, results=results, chosen=best["spec"], chosen_name=best["name"],
               sky_only=results[0])
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "val_selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    progress(f"검증 끝: 고른 것 {best['name']} ({wall / 60:.1f}분)")


# ---------------------------------------------------------------------------
def check_repro(rows):
    """하늘선만 결과가 E001(나침반 없음), E002 B 의 표본별 방위와 같은지."""
    e1, e2 = {}, {}
    with open(os.path.join(E001_DIR, "match_results.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            e1[(r["level"], int(r["idx"]))] = float(r["yaw_est"])
    with open(os.path.join(E002_DIR, "match_results.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["method"].startswith("B_"):
                e2[(r["level"], r["compass_model"], int(r["idx"]))] = float(r["yaw_est"])
    w1 = w2 = 0.0
    n1 = n2 = 0
    for r in rows:
        if r["ridge"] != "sky":
            continue
        if r["method"] == "none":
            w1 = max(w1, abs(float(angle_diff(round(r["yaw_est"], 4), e1[(r["level"], r["idx"])]))))
            n1 += 1
        else:
            w2 = max(w2, abs(float(angle_diff(round(r["yaw_est"], 4),
                                              e2[(r["level"], r["compass_model"], r["idx"])]))))
            n2 += 1
    ok = n1 == 4 * N_REPORT and n2 == 4 * 4 * N_REPORT and w1 <= 2e-4 and w2 <= 2e-4
    return ok, dict(e001_n=n1, e001_max_abs_yaw_diff_deg=w1, e002B_n=n2, e002B_max_abs_yaw_diff_deg=w2,
                    tolerance_deg=2e-4)


def fail_figure(path, title, row, extra, ref_az, ref_el, ref_sel, sc, found_label="찾은 방위 (E003)"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties

    from geo.make_panorama import ATTRIBUTION, FONT
    fp = FontProperties(fname=FONT)
    y, v, occ, xr, yr = extra["y"], extra["valid"], extra["occ"], extra["xr"], extra["yr"]
    fig = plt.figure(figsize=(16, 13))
    gs = fig.add_gridspec(3, 2, height_ratios=[0.8, 1.0, 1.3], hspace=0.42, wspace=0.12)
    ax0 = fig.add_subplot(gs[0, :])
    ax0.plot(ref_az, extra["co_sky"], color="0.55", lw=0.8, label="1단계 비용: 하늘선만 (E001)")
    ax0.plot(ref_az, extra["co_ridge"], color="tab:blue", lw=0.8, label="1단계 비용: 하늘선 + 능선 (E003)")
    ax0.axvline(row["yaw_true"], color="tab:green", ls="--", lw=1.2, label="정답 방위")
    ax0.axvline(row["yaw_est"], color="tab:red", ls=":", lw=1.4, label=found_label)
    ax0.set_xlim(0, 360)
    ax0.set_xticks(range(0, 361, 30))
    ax0.set_xlabel("방위 (도, 0=북)", fontproperties=fp)
    ax0.set_ylabel("비용", fontproperties=fp)
    ax0.legend(prop=fp, fontsize=8, loc="upper right")

    ax1 = fig.add_subplot(gs[1, :])
    xs = np.arange(sc.width) + 0.5
    ax1.plot(xs, y, color="k", lw=0.8, label="가짜 사진 하늘선 (L3 잡음)")
    if occ.any():
        ax1.plot(xs[occ], y[occ], ".", color="tab:olive", ms=2, label="나무 가림 (아래 능선도 가림)")
    ax1.scatter(xr, yr, s=2, color="tab:blue", label="가짜 사진 능선 (검출 잡음 모형, 가짜 능선 포함)")
    ax1.set_xlim(0, sc.width)
    ax1.set_ylim(sc.height, 0)
    ax1.set_xlabel("사진 가로 화소", fontproperties=fp)
    ax1.set_ylabel("세로 화소", fontproperties=fp)
    ax1.legend(prop=fp, fontsize=8, loc="lower right", markerscale=4)

    for j, (cen, ttl, col, pose) in enumerate([
            (row["yaw_est"], "찾은 방위에 댄 사진", "tab:red", (row["hfov_est"], row["pitch_est"], row["roll_est"])),
            (row["yaw_true"], "정답 방위에 댄 사진", "tab:green", (row["hfov_true"], row["pitch_true"], row["roll_true"]))]):
        ax = fig.add_subplot(gs[2, j])
        hf, pt, rl = pose
        half = row["hfov_true"] * 0.7
        q = cen + np.linspace(-half, half, 800)
        ax.plot(q, periodic_interp(q, ref_az, ref_el), color="0.3", lw=1, label="기준 하늘선 (정위치)")
        m = np.abs(angle_diff(ref_sel.az, cen)) <= half
        ax.scatter(cen + angle_diff(ref_sel.az[m], cen), ref_sel.el[m], s=1, color="0.6", label="기준 능선 (정위치)")
        az_s, el_s = pixels_to_dirs(xs[v], y[v], sc.width, sc.height, hf, cen, pt, rl)
        ax.scatter(cen + angle_diff(az_s[0], cen), el_s[0], s=2, color=col, label="사진 하늘선")
        if xr.size:
            az_r, el_r = pixels_to_dirs(xr, yr, sc.width, sc.height, hf, cen, pt, rl)
            ax.scatter(cen + angle_diff(az_r[0], cen), el_r[0], s=2, color="tab:blue", label="사진 능선")
        ax.set_title(f"{ttl} ({cen % 360:.1f}°)", fontproperties=fp, fontsize=10)
        ax.set_xlabel("방위 (도)", fontproperties=fp)
        ax.set_ylabel("올려본 각 (도)", fontproperties=fp)
        ax.legend(prop=fp, fontsize=7, loc="lower right", markerscale=3)
    fig.suptitle(title, fontproperties=fp, fontsize=12)
    fig.text(0.01, 0.005, ATTRIBUTION, fontsize=6.5, va="bottom", ha="left", color=(0.25, 0.25, 0.25),
             fontproperties=fp)
    fig.savefig(path, dpi=100)
    plt.close(fig)


def timing_single(samples, moved, mcands, sp, ref_az, ref_el, ref_cands, sc, mc, rn, n=20):
    """병렬 없이 1장씩 잰 매칭 시간 (L3 보통, 나침반 없음). 능선 검출 시간은 빠짐 (모델이 아직 없음)."""
    _init(ref_az, ref_el, ref_cands, sc, mc, rn)
    t0 = time.perf_counter()
    rmap = _rmap(sp["ratio_min"], sp["dmin_m"])
    t_map = time.perf_counter() - t0
    ts, tr = [], []
    for s, el_m, mc_ in list(zip(samples, moved, mcands))[:n]:
        y, valid, occ = photo_for_level(s, "L3", sc, ref_az, ref_el, el_m)
        hf, pt, rl = measured(s, "L3")
        cam = Camera(sc.width, sc.height, s.hfov, s.yaw, s.pitch, s.roll)
        x0, y0, d0 = RG.project_to_photo(mc_.select(sp["ratio_min"], sp["dmin_m"], K_LAYERS), cam)
        xr, yr, _, _ = RG.corrupt_ridges(x0, y0, d0, occ, y, valid, s.noise_seed, RG.HAZE_LEVELS[MAIN_HAZE], rn,
                                         sc.width, sc.height)
        t = time.perf_counter()
        match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
        ts.append(time.perf_counter() - t)
        ridge = RidgeInput(xr, yr, rmap, weight=sp["weight"], tau_deg=sp["tau_deg"], in_refine=sp["in_refine"])
        t = time.perf_counter()
        match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, ridge=ridge)
        tr.append(time.perf_counter() - t)
    return dict(n=len(ts), sky_only_sec_mean=float(np.mean(ts)), sky_ridge_sec_mean=float(np.mean(tr)),
                sky_ridge_sec_p90=float(np.percentile(tr, 90)), reference_ridge_map_build_sec=t_map,
                note="노트북 CPU, 1 프로세스. 매칭만 (가짜 사진, 능선 검출 제외). 기준 능선 지도는 장소마다 미리 한 번")


def stage_report(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, pano_sec):
    with open(os.path.join(OUT, "val_selection.json"), encoding="utf-8") as f:
        vs = json.load(f)
    sp = vs["chosen"]
    main = rspec_name(sp)
    with open(os.path.join(E002_DIR, "val_selection.json"), encoding="utf-8") as f:
        b_spec = json.load(f)["chosen"]
    samples = make_samples(REPORT_SEED, N_REPORT, sc)
    moved, mcands, render_sec = render_moved_grid(T, obs, samples)
    cerrs = compass_errors(REPORT_SEED, N_REPORT)
    t0 = time.perf_counter()
    progress(f"보고: 섭동 위치 렌더 끝 ({len(samples)}장)")
    rows, extras = run_all(samples, LEVELS, moved, mcands, [sp], cerrs, b_spec, ref_az, ref_el, ref_cands, sc, mc,
                           rn, keep_level="L3", keep_haze=MAIN_HAZE, label="보고")
    wall = time.perf_counter() - t0
    ok, repro = check_repro(rows)
    progress(f"재현 확인(E001 나침반 없음 400건, E002 B 1600건): {'같음' if ok else '다름'} {repro}")
    head, dirty = git_head()
    metrics = dict(experiment="E003",
                   note="합성 하늘선 + 렌더 능선 + 가정한 능선 검출 잡음. 실제 사진 정확도가 아니고 능선 검출 모형은 가정",
                   n=N_REPORT, report_seed=REPORT_SEED, success_threshold_deg=SUCCESS_DEG, big_error_deg=BIG_ERR_DEG,
                   ridge_spec=sp, ridge_spec_name=main, k_layers=K_LAYERS, clip_deg=CLIP_DEG,
                   haze_v_m=RG.HAZE_LEVELS, main_haze=MAIN_HAZE, ridge_noise=rn.as_dict(),
                   compass_B_spec=b_spec, compass_models=[m for m, *_ in COMPASS_MODELS],
                   match_config=mc.as_dict(), reproduction=dict(ok=ok, **repro), git_commit=head,
                   git_worktree_dirty_ml_geo=dirty)
    os.makedirs(OUT, exist_ok=True)
    if not ok:
        metrics["status"] = "failed: E001/E002 재현 안 됨"
        with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, ensure_ascii=False, indent=2)
        raise SystemExit("E001/E002 결과가 재현되지 않아 멈춥니다")

    main_tab, ref_tab = {}, {}
    for lv, hz in cells(LEVELS):
        key = f"{lv}{'_' + hz if hz != '-' else ''}"
        base = group(rows, level=lv, ridge="sky", method="none")
        new = group(rows, level=lv, ridge=main, haze=hz, method="none")
        main_tab[key] = dict(sky_only_E001=summarize(base), sky_ridge=summarize(new), vs_E001=compare(new, base))
        ref_tab[key] = {}
        for m, *_ in COMPASS_MODELS:
            b0 = group(rows, level=lv, ridge="sky", method="B", compass_model=m)
            b1 = group(rows, level=lv, ridge=main, haze=hz, method="B", compass_model=m)
            ref_tab[key][m] = dict(E002_B=summarize(b0), E002_B_plus_ridge=summarize(b1), vs_E002_B=compare(b1, b0),
                                   vs_E001=compare(b1, base))
        t = main_tab[key]
        print(f"[report] {key:10s} 하늘선만 5° {t['sky_only_E001']['success_5deg']:.2f} "
              f">30 {t['sky_only_E001']['n_over_30deg']:2d} | +능선 5° {t['sky_ridge']['success_5deg']:.2f} "
              f"중앙 {t['sky_ridge']['median_err_deg']:.2f} 90% {t['sky_ridge']['p90_err_deg']:.1f} "
              f">30 {t['sky_ridge']['n_over_30deg']:2d} 망가짐 {t['vs_E001']['n_broken']} "
              f"고쳐짐 {t['vs_E001']['n_fixed']} | G15 B {ref_tab[key]['G15']['E002_B']['success_5deg']:.2f} "
              f"-> {ref_tab[key]['G15']['E002_B_plus_ridge']['success_5deg']:.2f}", flush=True)
    metrics["main_no_compass"] = main_tab
    metrics["reference_compass_B"] = ref_tab

    # 틀린 사례 진단 (L3 보통, 능선, 나침반 없음): 정답 비용 vs 찾은 비용
    bad = [r for r in group(rows, level="L3", ridge=main, haze=MAIN_HAZE, method="none")
           if r["abs_err_deg"] > SUCCESS_DEG]
    metrics["failure_diagnosis_L3_mid"] = dict(
        n_fail=len(bad), n_costlier=int(sum(r["cost_true"] > r["cost_est"] * 1.05 for r in bad)),
        n_tie=int(sum(r["cost_est"] * 0.95 <= r["cost_true"] <= r["cost_est"] * 1.05 for r in bad)),
        n_search=int(sum(r["cost_true"] < r["cost_est"] * 0.95 for r in bad)),
        err_hist={k: int(sum(lo < r["abs_err_deg"] <= hi for r in bad))
                  for k, (lo, hi) in {"5-30": (5, 30), "30-90": (30, 90), "90-150": (90, 150),
                                      "150-180": (150, 180)}.items()})

    metrics["timing_sec"] = dict(reference_pano_keep_grid=pano_sec, moved_pano_keep_grid_per_sample=render_sec,
                                 matching_wall_total_parallel=wall,
                                 single_process=timing_single(samples, moved, mcands, sp, ref_az, ref_el, ref_cands,
                                                              sc, mc, rn))
    print("[report] 1장 시간:", metrics["timing_sec"]["single_process"], flush=True)

    # 그림: L3 보통, 능선, 나침반 없음에서 가장 크게 틀린 2장
    ex = {e["idx"]: e for e in extras}
    ref_sel = ref_cands.select(sp["ratio_min"], sp["dmin_m"], K_LAYERS)
    worst = sorted(group(rows, level="L3", ridge=main, haze=MAIN_HAZE, method="none"),
                   key=lambda r: -r["abs_err_deg"])[:2]
    figs = []
    for k, r in enumerate(worst, 1):
        e1 = group(rows, level="L3", ridge="sky", method="none", idx=r["idx"])[0]["err_deg"]
        kind = ("정답 비용이 더 높음(정보 부족)" if r["cost_true"] > r["cost_est"] * 1.05 else
                "정답과 비슷(모호)" if r["cost_true"] >= r["cost_est"] * 0.95 else "탐색 실패")
        title = (f"E003 L3 연무 보통, 하늘선+능선, 나침반 없음: 가장 크게 틀린 {k}번째. 방위 오차 {r['err_deg']:+.1f}° "
                 f"(하늘선만 E001: {e1:+.1f}°)\n화각 {r['hfov_true']:.0f}°, 나무 가림 {r['occ_frac'] * 100:.0f}%, "
                 f"사진 능선 점 {r['n_ridge_pts']}개 + 가짜 {r['n_false_pts']}개, "
                 f"정답 비용 {r['cost_true']:.4f} / 찾은 비용 {r['cost_est']:.4f}: {kind}")
        fail_figure(os.path.join(OUT, f"fail_{k}.png"), title, r, ex[r["idx"]], ref_az, ref_el, ref_sel, sc)
        figs.append(dict(figure=f"fail_{k}.png", idx=r["idx"], err_deg=r["err_deg"], e001_err_deg=e1,
                         hfov_true=r["hfov_true"], occ_frac=r["occ_frac"], n_ridge_pts=r["n_ridge_pts"],
                         n_false_pts=r["n_false_pts"], cost_true=r["cost_true"], cost_est=r["cost_est"], kind=kind))
    metrics["worst_L3_mid_figures"] = figs
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    cols = ["level", "haze", "ridge", "compass_model", "method", "idx", "yaw_true", "yaw_est", "err_deg",
            "abs_err_deg", "compass_err_deg", "cost_est", "cost_true", "n_ridge_pts", "n_false_pts", "occ_frac",
            "hfov_true", "match_sec"]
    with open(os.path.join(OUT, "match_results.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([round(r[c], 4) if isinstance(r[c], float) else r[c] for c in cols])
    write_config(os.path.join(OUT, "config.yaml"), sc, mc, rn, vs, b_spec, head, dirty,
                 dict(reference_pano_keep_grid=pano_sec, moved_pano_keep_grid_per_sample=render_sec,
                      matching_wall_parallel=wall))
    progress(f"보고 끝 ({wall / 60:.1f}분)")


def write_config(path, sc, mc, rn, vs, b_spec, head, dirty, times):
    lines = [
        "# E003 겹친 능선 신호 설정 (ml/proto0/run_e003.py 가 씀)",
        "experiment: E003",
        "compare_to: E001 L3 (주 결과, 나침반 없음). 참고: E002 B (나침반 벌점) + 능선 vs E002 B",
        "changed: 능선 신호 추가 (그 밖의 가짜 사진 하늘선, 섭동, 매칭 설정은 E001 과 같음)",
        f"git_commit: {head}",
        f"git_worktree_dirty_ml_geo: {str(dirty).lower()}  # true 면 ml/ 코드가 아직 커밋 전 (메인 세션이 커밋)",
        "command:",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e003 --stage val",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e003 --stage report",
        f"observer: \"{OBSERVER}\"  # OSM 파일에서 이름으로 읽음 (좌표는 적지 않음)",
        f"report_seed: {REPORT_SEED}",
        f"n_report: {N_REPORT}",
        f"val_seed: {VAL_SEED}",
        f"n_val: {N_VAL}",
        f"success_threshold_deg: {SUCCESS_DEG}",
        f"big_error_deg: {BIG_ERR_DEG}",
        "ridge_definition: depth_image(위 3°~아래 -30°, 0.02° 간격) 에서 위 화소 거리 / 이 화소 거리 >= ratio_min, "
        "가까운 쪽 거리 >= dmin_m, 열마다 위에서부터 k_layers 겹",
        f"k_layers: {K_LAYERS}",
        f"ridge_map_clip_deg: {CLIP_DEG}",
        "ridge_cost: 하늘선 비용 + weight * sum(min(D^2, tau^2)) / N_하늘선, D = 가장 가까운 기준 능선까지 각거리 (EDT)",
        f"val_grid: {json.dumps(VAL_GRID)}",
        f"val_rule: \"{VAL_RULE}\"",
        f"val_history: \"{vs.get('history', '')}\"",
        f"chosen_on_val: {json.dumps(vs['chosen'])}",
        f"compass_B_from_E002: {json.dumps(b_spec)}  # E002 검증에서 고른 값 그대로 (능선과 함께 다시 고르지 않음)",
        f"main_haze: {MAIN_HAZE}  # 실험 전에 정함",
        "haze_detect_prob: exp(-d_near / V)  # 가정",
        "haze_V_m:",
    ]
    for k, v in RG.HAZE_LEVELS.items():
        lines.append(f"  {k}: {v}")
    lines.append(f"ridge_noise_seed: [<표본 noise_seed>, {RG.RIDGE_NOISE_STREAM}]")
    lines.append("ridge_noise:  # L3 능선 검출 잡음 모형 (가정)")
    for k, v in rn.as_dict().items():
        lines.append(f"  {k}: {v}")
    lines.append("synth:")
    for k, v in sc.as_dict().items():
        lines.append(f"  {k}: {v}")
    lines.append("match:")
    for k, v in mc.as_dict().items():
        lines.append(f"  {k}: {str(v).lower() if isinstance(v, bool) else v}")
    lines.append("timing_sec:")
    for k, v in times.items():
        lines.append(f"  {k}: {v:.3f}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main(argv=None):
    from geo.renderer import Terrain, render_panorama
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["val", "report"], required=True)
    a = ap.parse_args(argv)
    progress(f"--stage {a.stage} 시작")
    sc = SynthConfig()
    rn = RG.RidgeNoise()
    with open(os.path.join(E001_DIR, "val_selection.json"), encoding="utf-8") as f:
        mc = MatchConfig(**json.load(f)["chosen"])  # E001 과 같은 매칭 설정
    obs = observer()
    T = Terrain.from_dir(DEM)
    t0 = time.perf_counter()
    ref = render_panorama(T, obs.lat, obs.lon, ground_m=obs.ele, keep_grid=True)
    pano_sec = time.perf_counter() - t0
    ref_az, ref_el = ref.azimuth_deg, ref.skyline_elev_deg
    ref_cands = RG.ridge_candidates(ref)
    del ref
    if a.stage == "val":
        stage_val(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn)
    else:
        stage_report(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, pano_sec)


if __name__ == "__main__":
    sys.exit(main())
