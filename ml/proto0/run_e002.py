"""E002 나침반 사전정보 실험 (E001 위에 '나침반 사전정보 추가' 하나만 바꿈).

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m ml.proto0.run_e002 --stage val      # 검증 묶음(시드 7)으로 방법(A 창 / B 벌점)과 크기 고르기
    .venv\\Scripts\\python.exe -m ml.proto0.run_e002 --stage report   # 보고 묶음(시드 20261216) 100장 x L0~L3 x 나침반 모형 4개

규칙
- 가짜 사진, 섭동, 매칭 설정(MatchConfig)은 E001 과 같습니다. 보고 단계는 먼저 나침반 없이 E001 결과가
  표본마다 그대로 나오는지 확인하고, 다르면 멈춥니다.
- 나침반 오차는 가정한 모형입니다 (실제 폰 나침반 측정이 아님). 시드 고정, 모든 단계에 같은 값.
- 방법과 창 크기, 벌점 크기는 검증 묶음에서만 고릅니다. 보고 묶음으로는 아무것도 맞추지 않습니다.
- 좌표 숫자는 어디에도 쓰지 않습니다. 학습이 없어 평가셋(eval/) 해시 검사 대상 파일이 없습니다.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ml.proto0.run_e001 import (N_REPORT, N_VAL, OBSERVER, REPORT_SEED, SUCCESS_DEG, VAL_SEED, git_head,
                                observer, render_moved)
from ml.proto0.skyline_match import (CompassPrior, MatchConfig, angle_diff, coarse_stage, match_skyline,
                                     periodic_interp, pixels_to_dirs)
from ml.proto0.synth import LEVELS, SynthConfig, make_samples, measured, photo_for_level

OUT = "experiments/runs/E002"
E001_DIR = "experiments/runs/E001"
DEM = "data/dem"
COMPASS_STREAM = 2002   # 나침반 오차 난수 줄기 (표본 시드와 섞어 씀)
BIG_ERR_DEG = 30.0
WORSE_MARGIN_DEG = 1.0  # "나침반보다 나빠짐" = 매칭 오차 > 나침반 오차 + 1°

# 나침반 오차 모형 (가정). (이름, 가우스 σ, 크게 틀릴 확률, 크게 틀릴 때 더하는 크기 범위)
COMPASS_MODELS = [
    ("G5", 5.0, 0.0, (45.0, 90.0)),
    ("G15", 15.0, 0.0, (45.0, 90.0)),
    ("G30", 30.0, 0.0, (45.0, 90.0)),
    ("O15", 15.0, 0.10, (45.0, 90.0)),   # σ=15° 위에 10% 확률로 ±45~90° 를 더함
]

# 검증에서 비교할 사전정보 설정
VAL_GRID = ([dict(mode="window", window_deg=w) for w in (20.0, 30.0, 45.0, 60.0, 90.0)]
            + [dict(mode="penalty", pen_scale_deg=s, pen_lambda=l)
               for s in (15.0, 30.0, 60.0) for l in (0.003, 0.01, 0.03, 0.1, 0.25)])
VAL_HISTORY = ("1차: A 창 5개 + B 벌점 12개. B 는 2단계 세밀 탐색에서도 벌점이 답을 나침반 쪽으로 끌어 "
               "G15 L3 에서 나침반 없음보다 나빠짐(검증 묶음). 2차: 벌점을 후보 고르기에만 쓰는 B2 12개를 더해 "
               "전체를 다시 돌림 → B2 도 B 와 거의 같음 (val_selection_round2.json). 원인 진단(개발 시드 123, L1, G15 16장): "
               "하늘선 비용이 정답에서도 0.001~0.005 수준인데 벌점은 lam=0.25 에서 최대 0.06 이라 나침반이 10° 넘게 "
               "틀리면 답이 나침반 값으로 끌려감. 벌점 크기 격자가 너무 컸음. 3차(이 파일): B2 는 빼고 B 의 lam 을 "
               "0.003~0.25 로 낮춰 다시 돌림. 세 번 모두 검증 묶음(시드 7)만 씀")
VAL_RULE = ("L1~L3 x 나침반 모형 4개(12칸)의 5° 성공률 평균이 가장 높은 것. 같으면(0.5%p 안) 30° 넘게 틀린 수 "
            "합이 적은 것. A 최선, B 최선도 따로 기록하고 보고 단계에서 둘 다 돌림(주 결과는 전체 최선)")


def compass_errors(seed, n):
    """모형별 나침반 오차 (n,) 도. 같은 기본 난수를 모든 모형이 나눠 씀 (모형끼리 비교가 공정)."""
    rng = np.random.default_rng([seed, COMPASS_STREAM])
    z = rng.normal(0.0, 1.0, n)
    u = rng.uniform(0.0, 1.0, n)
    sign = np.where(rng.uniform(0.0, 1.0, n) < 0.5, -1.0, 1.0)
    t = rng.uniform(0.0, 1.0, n)
    out = {}
    for name, sig, p_out, (a, b) in COMPASS_MODELS:
        e = sig * z + np.where(u < p_out, sign * (a + (b - a) * t), 0.0)
        out[name] = (e + 180.0) % 360.0 - 180.0
    return out


def spec_name(spec):
    if spec is None:
        return "none"
    if spec["mode"] == "window":
        return f"A_win{spec['window_deg']:g}"
    tag = "B" if spec.get("pen_in_refine", True) else "B2"
    return f"{tag}_s{spec['pen_scale_deg']:g}_l{spec['pen_lambda']:g}"


def _work(args):
    """표본 하나 x 단계 하나: 가짜 사진, 1단계 한 번, 그다음 사전정보 설정마다 2단계."""
    (s, level, el_moved, cerr, specs, ref_az, ref_el, sc, mc, keep) = args
    y, valid, occ = photo_for_level(s, level, sc, ref_az, ref_el, el_moved)
    hf, pt, rl = measured(s, level)
    t0 = time.perf_counter()
    co = coarse_stage(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
    t_coarse = time.perf_counter() - t0
    rows = []
    for model, ce in cerr.items():
        model_specs = specs if model != "-" else [None]
        for spec in model_specs:
            prior = None
            if spec is not None:
                prior = CompassPrior(compass_deg=float((s.yaw + ce) % 360.0), **spec)
            t1 = time.perf_counter()
            res = match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc,
                                prior=prior, coarse=co)
            dt = time.perf_counter() - t1 + t_coarse
            err = float(angle_diff(res.yaw_deg, s.yaw))
            row = dict(level=level, compass_model=model, method=spec_name(spec), idx=s.idx,
                       yaw_true=s.yaw, yaw_est=res.yaw_deg, err_deg=err, abs_err_deg=abs(err),
                       compass_err_deg=float(ce) if spec is not None else float("nan"),
                       truth_in_window=(bool(prior.inside(s.yaw)) if prior is not None else True),
                       prior_edge=res.prior_edge, coarse_ratio=res.coarse_ratio,
                       global_coarse_err_deg=float(angle_diff(res.global_coarse_yaw, s.yaw)),
                       cost_est=res.cost, occ_frac=float(occ.mean()) if level == "L3" else 0.0,
                       hfov_true=s.hfov, match_sec=dt)
            rows.append(row)
    extra = None
    if keep:
        extra = dict(idx=s.idx, level=level, y=y, valid=valid, occ=occ, coarse_best=co.best, meas=(hf, pt, rl))
    return rows, extra


def run_all(samples, levels, moved, cerrs, specs, ref_az, ref_el, sc, mc, with_none=True, keep_levels=(),
            workers=None):
    jobs = []
    for lv in levels:
        for s, el_m in zip(samples, moved):
            cerr = {m: cerrs[m][s.idx] for m in cerrs}
            if with_none:
                cerr = {"-": 0.0, **cerr}
            jobs.append((s, lv, el_m, cerr, specs, ref_az, ref_el, sc, mc, lv in keep_levels))
    rows, extras = [], []
    workers = workers or max(1, (os.cpu_count() or 2) - 2)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for r, e in ex.map(_work, jobs, chunksize=2):
            rows.extend(r)
            if e is not None:
                extras.append(e)
    return rows, extras


def summarize(rows):
    e = np.array([r["abs_err_deg"] for r in rows])
    c = np.array([abs(r["compass_err_deg"]) for r in rows])
    out = dict(n=len(rows), median_err_deg=float(np.median(e)), p90_err_deg=float(np.percentile(e, 90)),
               success_5deg=float(np.mean(e <= SUCCESS_DEG)), n_over_30deg=int(np.sum(e > BIG_ERR_DEG)),
               sec_per_photo_mean=float(np.mean([r["match_sec"] for r in rows])))
    if np.all(np.isfinite(c)):
        out["n_worse_than_compass"] = int(np.sum(e > c + WORSE_MARGIN_DEG))
        out["n_compass_ok_but_match_fail"] = int(np.sum((c <= SUCCESS_DEG) & (e > SUCCESS_DEG)))
        tin = np.array([r["truth_in_window"] for r in rows])
        out["n_truth_outside_window"] = int(np.sum(~tin))
        out["n_truth_outside_and_fail"] = int(np.sum(~tin & (e > SUCCESS_DEG)))
        edge = np.array([r["prior_edge"] for r in rows])
        out["n_prior_edge"] = int(edge.sum())
        out["n_prior_edge_when_truth_outside"] = int(np.sum(edge & ~tin))
    return out


def compass_only(cerr):
    c = np.abs(cerr)
    return dict(n=int(c.size), median_err_deg=float(np.median(c)), p90_err_deg=float(np.percentile(c, 90)),
                success_5deg=float(np.mean(c <= SUCCESS_DEG)), n_over_30deg=int(np.sum(c > BIG_ERR_DEG)))


def group(rows, **kw):
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


# ---------------------------------------------------------------------------
def stage_val(T, obs, ref_az, ref_el, sc, mc):
    samples = make_samples(VAL_SEED, N_VAL, sc)
    moved, render_sec = render_moved(T, obs, samples)
    cerrs = compass_errors(VAL_SEED, N_VAL)
    t0 = time.perf_counter()
    rows, _ = run_all(samples, ("L1", "L2", "L3"), moved, cerrs, VAL_GRID, ref_az, ref_el, sc, mc)
    wall = time.perf_counter() - t0
    results = []
    for spec in [None] + VAL_GRID:
        name = spec_name(spec)
        per = {}
        for lv in ("L1", "L2", "L3"):
            if spec is None:
                per[lv] = {"-": summarize(group(rows, level=lv, method="none"))}
            else:
                per[lv] = {m: summarize(group(rows, level=lv, method=name, compass_model=m))
                           for m, *_ in COMPASS_MODELS}
        cells = [v for lv in per for v in per[lv].values()]
        score = float(np.mean([c["success_5deg"] for c in cells]))
        big = int(np.sum([c["n_over_30deg"] for c in cells])) * (1 if spec is not None else len(COMPASS_MODELS))
        results.append(dict(name=name, spec=spec, score_mean_success5=score, n_over_30_total=big,
                            per_level={lv: {m: {k: v[k] for k in ("median_err_deg", "p90_err_deg", "success_5deg",
                                                                  "n_over_30deg", "n_truth_outside_window",
                                                                  "n_worse_than_compass") if k in v}
                                            for m, v in per[lv].items()} for lv in per}))
        print(f"[val] {name:16s} 5°성공 평균 {score:.3f}  >30° 합 {big}  L3: "
              + " ".join(f"{m}:{v['success_5deg']:.2f}" for m, v in per['L3'].items()), flush=True)

    def pick(cands):
        top = max(r["score_mean_success5"] for r in cands)
        near = [r for r in cands if r["score_mean_success5"] >= top - 0.005]
        return sorted(near, key=lambda r: (r["n_over_30_total"], -r["score_mean_success5"]))[0]

    cand = [r for r in results if r["spec"] is not None]
    best_a = pick([r for r in cand if r["spec"]["mode"] == "window"])
    best_b = pick([r for r in cand if r["spec"]["mode"] == "penalty"])
    best = pick([best_a, best_b])
    out = dict(val_seed=VAL_SEED, n_val=N_VAL, levels=["L1", "L2", "L3"],
               compass_models=[dict(name=n, sigma_deg=s, p_outlier=p, outlier_deg=list(r))
                               for n, s, p, r in COMPASS_MODELS],
               rule=VAL_RULE, history=VAL_HISTORY, render_sec_per_moved_pano=render_sec, wall_sec=wall, results=results,
               best_window=best_a["spec"], best_penalty=best_b["spec"], chosen=best["spec"],
               chosen_name=best["name"])
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "val_selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("[val] A 최선:", best_a["name"], " B 최선:", best_b["name"], " 고른 것:", best["name"],
          f" ({wall:.0f}초)")


# ---------------------------------------------------------------------------
def check_e001_repro(rows):
    """나침반 없는 결과가 E001 match_results.csv 와 표본마다 같은지. 반환 (ok, 설명)."""
    ref = {}
    with open(os.path.join(E001_DIR, "match_results.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref[(r["level"], int(r["idx"]))] = float(r["yaw_est"])
    worst = 0.0
    n = 0
    for r in rows:
        if r["method"] != "none":
            continue
        d = abs(float(angle_diff(round(r["yaw_est"], 4), ref[(r["level"], r["idx"])])))
        worst = max(worst, d)
        n += 1
    ok = n == 4 * N_REPORT and worst <= 2e-4
    return ok, dict(n_compared=n, max_abs_yaw_diff_deg=worst, tolerance_deg=2e-4)


def fail_figure(path, title, row, extra, prior, sc, ref_az, ref_el, mc):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties

    from geo.make_panorama import ATTRIBUTION, FONT
    fp = FontProperties(fname=FONT)
    y, v, occ = extra["y"], extra["valid"], extra["occ"]
    best = extra["coarse_best"]
    fig = plt.figure(figsize=(16, 9.5))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.1], hspace=0.38, wspace=0.12)
    ax0 = fig.add_subplot(gs[0, :])
    ax0.plot(ref_az, best, color="0.3", lw=0.8, label="1단계 비용 (나침반 없음, 낮을수록 잘 맞음)")
    if prior.mode == "penalty":
        ax0.plot(ref_az, best + prior.penalty(ref_az, mc.tau_deg), color="tab:purple", lw=0.8, ls="--",
                 label="벌점을 더한 비용 (B)")
    else:
        c, w = prior.compass_deg, prior.window_deg
        for a0, a1 in ([(c - w, c + w)] if 0 <= c - w and c + w <= 360 else
                       [((c - w) % 360, 360), (0, (c + w) % 360)]):
            ax0.axvspan(a0, a1, color="tab:orange", alpha=0.12)
        ax0.plot([], [], color="tab:orange", alpha=0.3, lw=6, label=f"나침반 창 ±{w:g}° (A)")
    ax0.axvline(row["yaw_true"], color="tab:green", ls="--", lw=1.2, label="정답 방위")
    ax0.axvline(prior.compass_deg % 360, color="tab:orange", lw=1.2, label="나침반 값")
    ax0.axvline(row["yaw_est"], color="tab:red", lw=1.2, ls=":", label="찾은 방위")
    ax0.set_xlim(0, 360)
    ax0.set_xticks(range(0, 361, 30))
    ax0.set_xlabel("방위 (도, 0=북)", fontproperties=fp)
    ax0.set_ylabel("비용", fontproperties=fp)
    ax0.legend(prop=fp, fontsize=8, loc="upper right")

    xs = np.arange(sc.width) + 0.5
    hf, pt, rl = extra["meas"]
    for j, (cen, ttl, col) in enumerate([(row["yaw_est"], "찾은 방위에 댄 사진 하늘선", "tab:red"),
                                        (row["yaw_true"], "정답 방위에 댄 사진 하늘선", "tab:green")]):
        ax = fig.add_subplot(gs[1, j])
        az_p, el_p = pixels_to_dirs(xs[v], y[v], sc.width, sc.height, hf, cen, pt, rl)
        az_p, el_p = az_p[0], el_p[0]
        el_p = el_p - np.median(el_p - periodic_interp(az_p, ref_az, ref_el))  # 비용처럼 중앙값 맞춤
        half = row["hfov_true"] * 0.7
        q = cen + np.linspace(-half, half, 800)
        ax.plot(q, periodic_interp(q, ref_az, ref_el), color="0.35", lw=1, label="기준 하늘선")
        azu = cen + angle_diff(az_p, cen)
        o = occ[v]
        ax.scatter(azu[~o], el_p[~o], s=2, color=col, label="사진 하늘선 (측정 화각, 기울기)")
        if o.any():
            ax.scatter(azu[o], el_p[o], s=2, color="tab:olive", label="사진 하늘선 (나무 가림)")
        ax.set_title(f"{ttl} ({cen % 360:.1f}°)", fontproperties=fp, fontsize=10)
        ax.set_xlabel("방위 (도)", fontproperties=fp)
        ax.set_ylabel("올려본 각 (도)", fontproperties=fp)
        ax.legend(prop=fp, fontsize=7, loc="lower right", markerscale=3)
    fig.suptitle(title, fontproperties=fp, fontsize=12)
    fig.text(0.01, 0.005, ATTRIBUTION, fontsize=6.5, va="bottom", ha="left", color=(0.25, 0.25, 0.25),
             fontproperties=fp)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def stage_report(T, obs, ref_az, ref_el, sc, mc, pano_sec):
    with open(os.path.join(OUT, "val_selection.json"), encoding="utf-8") as f:
        vs = json.load(f)
    specs = [vs["chosen"]]
    other = vs["best_penalty"] if vs["chosen"]["mode"] == "window" else vs["best_window"]
    specs.append(other)
    main_name = spec_name(vs["chosen"])
    samples = make_samples(REPORT_SEED, N_REPORT, sc)
    moved, render_sec = render_moved(T, obs, samples)
    cerrs = compass_errors(REPORT_SEED, N_REPORT)
    t0 = time.perf_counter()
    rows, extras = run_all(samples, LEVELS, moved, cerrs, specs, ref_az, ref_el, sc, mc, keep_levels=("L3",))
    wall = time.perf_counter() - t0

    ok, repro = check_e001_repro(rows)
    print("[report] E001 재현:", "같음" if ok else "다름", repro, flush=True)
    head, dirty = git_head()
    metrics = dict(experiment="E002", note="합성 하늘선 + 가정한 나침반 오차. 실제 사진, 실제 나침반 정확도가 아님",
                   n=N_REPORT, report_seed=REPORT_SEED, success_threshold_deg=SUCCESS_DEG,
                   big_error_deg=BIG_ERR_DEG, worse_margin_deg=WORSE_MARGIN_DEG,
                   compass_models=vs["compass_models"], main_method=main_name,
                   other_method=spec_name(other), specs={spec_name(s): s for s in specs},
                   match_config=mc.as_dict(), e001_reproduction=dict(ok=ok, **repro),
                   git_commit=head, git_worktree_dirty_ml_geo=dirty)
    if not ok:
        metrics["status"] = "failed: E001 재현 안 됨"
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, ensure_ascii=False, indent=2)
        raise SystemExit("E001 결과가 재현되지 않아 멈춥니다")

    table = {}
    for lv in LEVELS:
        t = {"no_compass": summarize(group(rows, level=lv, method="none"))}
        for m, *_ in COMPASS_MODELS:
            t[f"compass_only/{m}"] = compass_only(cerrs[m])
            for s in specs:
                t[f"{spec_name(s)}/{m}"] = summarize(group(rows, level=lv, method=spec_name(s), compass_model=m))
        table[lv] = t
        print(f"[report] {lv}: 나침반 없음 5° {t['no_compass']['success_5deg']:.2f} | "
              + " | ".join(f"{m} 나침반만 {t[f'compass_only/{m}']['success_5deg']:.2f} "
                           f"{main_name} {t[f'{main_name}/{m}']['success_5deg']:.2f} "
                           f">30° {t[f'{main_name}/{m}']['n_over_30deg']}" for m, *_ in COMPASS_MODELS), flush=True)
    metrics["levels"] = table

    # 창 밖 사례와 1단계 비용 비 (앱에서 '나침반과 하늘선이 어긋남' 신호로 쓸 수 있는지 미리 봄, 문턱은 정하지 않음)
    diag = {}
    for s in specs:
        nm = spec_name(s)
        r3 = group(rows, level="L3", method=nm)
        tin = np.array([r["truth_in_window"] for r in r3])
        cr = np.array([r["coarse_ratio"] for r in r3])
        ok5 = np.array([r["abs_err_deg"] <= SUCCESS_DEG for r in r3])
        diag[nm] = dict(
            L3_all_models_n=len(r3),
            coarse_ratio_median_success=float(np.median(cr[ok5])) if ok5.any() else None,
            coarse_ratio_median_fail=float(np.median(cr[~ok5])) if (~ok5).any() else None,
            coarse_ratio_median_truth_outside=float(np.median(cr[~tin])) if (~tin).any() else None,
            coarse_ratio_median_truth_inside=float(np.median(cr[tin])) if tin.any() else None)
    metrics["L3_coarse_ratio_diag"] = diag
    metrics["timing_sec"] = dict(reference_pano=pano_sec, moved_pano_per_sample=render_sec,
                                 matching_wall_total_parallel=wall,
                                 note="match_sec 는 병렬 실행(여러 프로세스) 중 잰 값이라 E001 단일 실행보다 클 수 있음")

    # 그림: 주 방법, L3. (1) 가장 크게 틀린 것 (O15 모형) (2) 나침반이 45° 넘게 틀린 사진 중 가장 크게 틀린 것 (O15)
    #   (1)은 나침반이 맞는데도 하늘선이 반대 방향을 고른 경우, (2)는 나침반이 크게 틀려 답을 끌고 간 경우 (앱의 위험)
    ex = {e["idx"]: e for e in extras}
    figs = []
    r3o = sorted(group(rows, level="L3", method=main_name, compass_model="O15"), key=lambda r: -r["abs_err_deg"])
    picks = [("O15", r3o[0], "가장 크게 틀림")]
    bad_c = [r for r in r3o if abs(r["compass_err_deg"]) > 45.0]
    if bad_c:
        picks.append(("O15", bad_c[0], "나침반이 45° 넘게 틀린 사진 중 가장 크게 틀림"))
    for k, (m, r, why) in enumerate(picks, 1):
        prior = CompassPrior(compass_deg=float((r["yaw_true"] + r["compass_err_deg"]) % 360.0), **vs["chosen"])
        title = (f"E002 L3 {m} 모형 {why}, {main_name}: 매칭 오차 {r['err_deg']:+.1f}°, 나침반 오차 {r['compass_err_deg']:+.1f}°, "
                 + (f"정답 {'창 안' if r['truth_in_window'] else '창 밖'}, " if prior.mode == "window" else "")
                 + f"화각 {r['hfov_true']:.0f}°, "
                 f"가림 {r['occ_frac'] * 100:.0f}%\n나침반 없이 찾은 방위의 오차 "
                 f"{group(rows, level='L3', method='none', idx=r['idx'])[0]['err_deg']:+.1f}°")
        fail_figure(os.path.join(OUT, f"fail_{k}.png"), title, r, ex[r["idx"]], prior, sc, ref_az, ref_el, mc)
        figs.append(dict(figure=f"fail_{k}.png", compass_model=m, idx=r["idx"], err_deg=r["err_deg"],
                         compass_err_deg=r["compass_err_deg"], truth_in_window=r["truth_in_window"],
                         occ_frac=r["occ_frac"], hfov_true=r["hfov_true"]))
    metrics["worst_L3_figures"] = figs
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    cols = ["level", "compass_model", "method", "idx", "yaw_true", "yaw_est", "err_deg", "abs_err_deg",
            "compass_err_deg", "truth_in_window", "prior_edge", "coarse_ratio", "global_coarse_err_deg",
            "cost_est", "occ_frac", "hfov_true", "match_sec"]
    with open(os.path.join(OUT, "match_results.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([round(r[c], 4) if isinstance(r[c], float) else r[c] for c in cols])
    write_config(os.path.join(OUT, "config.yaml"), sc, mc, vs, specs, head, dirty,
                 dict(reference_pano=pano_sec, moved_pano_per_sample=render_sec, matching_wall_parallel=wall))
    print(f"[report] 끝 ({wall:.0f}초). metrics.json, config.yaml, match_results.csv, fail_1~2.png")


def write_config(path, sc, mc, vs, specs, head, dirty, times):
    lines = [
        "# E002 나침반 사전정보 설정 (ml/proto0/run_e002.py 가 씀)",
        "experiment: E002",
        "compare_to: E001",
        "changed: 나침반 사전정보 추가 (그 밖의 가짜 사진, 섭동, 매칭 설정은 E001 과 같음)",
        f"git_commit: {head}",
        f"git_worktree_dirty_ml_geo: {str(dirty).lower()}  # true 면 ml/ 코드가 아직 커밋 전 (메인 세션이 커밋)",
        "command:",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e002 --stage val",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e002 --stage report",
        f"observer: \"{OBSERVER}\"  # OSM 파일에서 이름으로 읽음 (좌표는 적지 않음)",
        f"report_seed: {REPORT_SEED}",
        f"n_report: {N_REPORT}",
        f"val_seed: {VAL_SEED}",
        f"n_val: {N_VAL}",
        f"compass_seed: [<표본 시드>, {COMPASS_STREAM}]  # numpy default_rng, 모든 모형이 같은 기본 난수를 나눠 씀",
        "compass_models:  # 가정 (실제 폰 나침반 측정 아님)",
    ]
    for n, s, p, (a, b) in COMPASS_MODELS:
        lines.append(f"  {n}: {{sigma_deg: {s}, p_outlier: {p}, outlier_deg: [{a}, {b}]}}")
    lines += [
        f"success_threshold_deg: {SUCCESS_DEG}",
        f"big_error_deg: {BIG_ERR_DEG}",
        f"worse_than_compass_margin_deg: {WORSE_MARGIN_DEG}",
        f"val_grid: {json.dumps(VAL_GRID)}",
        f"val_rule: \"{VAL_RULE}\"",
        f"chosen_on_val: {json.dumps(vs['chosen'])}  # 주 결과",
        f"also_reported: {json.dumps([s for s in specs if s != vs['chosen']])}  # 다른 방법의 검증 최선 (참고)",
        "penalty_formula: cost + lam * tau^2 * (1 - exp(-d^2 / (2 s^2))), d = 나침반과의 방위 차",
        "synth:",
    ]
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
    sc = SynthConfig()
    with open(os.path.join(E001_DIR, "val_selection.json"), encoding="utf-8") as f:
        mc = MatchConfig(**json.load(f)["chosen"])  # E001 과 같은 매칭 설정
    obs = observer()
    T = Terrain.from_dir(DEM)
    t0 = time.perf_counter()
    ref = render_panorama(T, obs.lat, obs.lon, ground_m=obs.ele)
    pano_sec = time.perf_counter() - t0
    ref_az, ref_el = ref.azimuth_deg, ref.skyline_elev_deg
    if a.stage == "val":
        stage_val(T, obs, ref_az, ref_el, sc, mc)
    else:
        stage_report(T, obs, ref_az, ref_el, sc, mc, pano_sec)


if __name__ == "__main__":
    sys.exit(main())
