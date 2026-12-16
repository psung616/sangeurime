"""E004 능선 신뢰도 문턱 실험 (E003 위에 '신뢰도 문턱' 하나만 바꿈). 설계: experiments/runs/E004/plan.md

실행 (저장소 루트에서):
    .venv\\Scripts\\python.exe -m ml.proto0.run_e004 --stage val      # 검증 묶음(시드 7)으로 문턱 고르기
    .venv\\Scripts\\python.exe -m ml.proto0.run_e004 --stage report   # 보고 묶음(시드 20261216) 100장

방법
- 사진마다 하늘선만(E001, 나침반이 있으면 E002 B) 결과와 하늘선 + 능선(E003, 설정 그대로) 결과를 둘 다 구하고,
  E003 결과의 자세에서 능선 일치 비율(ridge_inlier_ratio, 0.3° 안 비율)을 잼.
- 비율 >= 문턱이면 E003 결과, 아니면 하늘선만 결과. 문턱은 나중에 표에서 바꿔 봄 (사진마다 계산은 한 번).
- 참고 신호 (가) 사진 능선 점 수, (다) 1, 2위 후보 비용 차 도 기록하지만 고르는 데 쓰지 않음.
- 높이 보정 제한은 넣지 않음 (바꾸는 것 하나).
규칙: 문턱은 검증 묶음에서만 고름. 합격 규칙과 성공 기준은 plan.md 그대로. 좌표 숫자는 어디에도 쓰지 않음.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

import numpy as np

from ml.proto0 import ridges as RG
from ml.proto0 import run_e003 as E3
from ml.proto0.run_e001 import N_REPORT, N_VAL, OBSERVER, REPORT_SEED, SUCCESS_DEG, VAL_SEED, git_head, observer
from ml.proto0.run_e002 import COMPASS_MODELS, compass_errors
from ml.proto0.skyline_match import (Camera, CompassPrior, MatchConfig, RidgeInput, angle_diff, coarse_stage,
                                     cost_at, match_skyline, ridge_inlier_ratio)
from ml.proto0.synth import LEVELS, SynthConfig, make_samples, measured, photo_for_level

OUT = "experiments/runs/E004"
E003_DIR = "experiments/runs/E003"
BIG_ERR_DEG = 30.0
HAZES = E3.HAZES
MAIN_HAZE = "mid"
THRESHOLDS = [round(0.05 * k, 2) for k in range(1, 13)]      # 0.05 ~ 0.60, 12개
STRONG_BROKEN_MAX_VAL = 2       # 검증 합격 규칙
TIE_PHOTOS = 1                  # 연무 보통 성공 사진 수 1장 차 이내면 같다고 봄
WORKERS = None
PROGRESS_LOG = os.path.join(OUT, "progress.log")
VAL_RULE = ("문턱 12개(0.05~0.60) 중 연무 강에서 하늘선만 대비 새로 망가지는 사진(5° 안 -> 5° 밖) 2장 이하인 것. "
            "그 안에서 연무 보통 5° 이내 성공률 최고, 1장 차 이내면 연무 보통 30° 넘게 틀린 수가 적은 것, "
            "그래도 같으면 작은 문턱(능선을 더 많이 씀). 나침반 없이 고름. 합격 문턱이 없으면 멈춤")


def progress(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(PROGRESS_LOG) or ".", exist_ok=True)
    with open(PROGRESS_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _work(args):
    """표본 하나 x 단계 하나: 하늘선만 / 하늘선 + 능선(연무별) 결과, 나침반 모형별, 신뢰도 신호."""
    (s, level, el_moved, moved_cands, sp, cerr, b_spec, keep_haze) = args
    G = E3._G
    ref_az, ref_el, sc, mc, rn = G["ref_az"], G["ref_el"], G["sc"], G["mc"], G["rn"]
    y, valid, occ = photo_for_level(s, level, sc, ref_az, ref_el, el_moved)
    hf, pt, rl = measured(s, level)
    cam = Camera(sc.width, sc.height, s.hfov, s.yaw, s.pitch, s.roll)
    models = [("-", None)] + [(m, cerr[m]) for m in cerr]

    def prior_of(ce):
        return None if ce is None else CompassPrior(compass_deg=float((s.yaw + ce) % 360.0), **b_spec)

    t0 = time.perf_counter()
    co0 = coarse_stage(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
    t_co0 = time.perf_counter() - t0
    sky = {}
    for model, ce in models:
        t1 = time.perf_counter()
        r = match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, prior=prior_of(ce), coarse=co0)
        sky[model] = (r, time.perf_counter() - t1 + t_co0)

    src = G["ref_cands"] if level in ("L0", "L1") else moved_cands
    sel = src.select(sp["ratio_min"], sp["dmin_m"], E3.K_LAYERS)
    x0, y0, d0 = RG.project_to_photo(sel, cam)
    rmap = E3._rmap(sp["ratio_min"], sp["dmin_m"])
    rows, extras = [], []
    for haze in (HAZES if level == "L3" else ("-",)):
        if level == "L3":
            xr, yr, n_r, n_f = RG.corrupt_ridges(x0, y0, d0, occ, y, valid, s.noise_seed, RG.HAZE_LEVELS[haze], rn,
                                                 sc.width, sc.height)
        else:
            xr, yr, n_r, n_f = x0, y0, int(x0.size), 0
        ridge = RidgeInput(xr, yr, rmap, weight=sp["weight"], tau_deg=sp["tau_deg"], in_refine=sp["in_refine"])
        t0 = time.perf_counter()
        co = coarse_stage(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, ridge=ridge)
        t_co = time.perf_counter() - t0
        for model, ce in models:
            t1 = time.perf_counter()
            r = match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, prior=prior_of(ce),
                              coarse=co, ridge=ridge)
            t_r = time.perf_counter() - t1 + t_co
            t2 = time.perf_counter()
            ratio = ridge_inlier_ratio(y, valid, sc.width, sc.height, r.yaw_deg, r.hfov_deg, r.pitch_deg, r.roll_deg,
                                       ref_az, ref_el, mc, ridge)
            t_ratio = time.perf_counter() - t2
            c = [cc for _, cc in r.candidates]
            margin = float((c[1] - c[0]) / max(c[0], 1e-12)) if len(c) >= 2 else float("inf")
            rs, t_s = sky[model]
            e_s = float(angle_diff(rs.yaw_deg, s.yaw))
            e_r = float(angle_diff(r.yaw_deg, s.yaw))
            row = dict(level=level, haze=haze, compass_model=model, method="none" if ce is None else "B", idx=s.idx,
                       yaw_true=s.yaw, yaw_sky=rs.yaw_deg, err_sky=e_s, yaw_ridge=r.yaw_deg, err_ridge=e_r,
                       ratio=ratio, margin_rel=margin, n_pts_photo=int(xr.size), n_ridge_true=n_r, n_false_pts=n_f,
                       compass_err_deg=float(ce) if ce is not None else float("nan"),
                       occ_frac=float(occ.mean()) if level == "L3" else 0.0, hfov_true=s.hfov,
                       pitch_true=s.pitch, roll_true=s.roll,
                       est_ridge=(r.hfov_deg, r.pitch_deg, r.roll_deg), est_sky=(rs.hfov_deg, rs.pitch_deg, rs.roll_deg),
                       sec_sky=t_s, sec_ridge=t_r, sec_ratio=t_ratio)
            if ce is None:
                row["cost_true_ridge"] = cost_at(y, valid, sc.width, sc.height, s.yaw, s.hfov, s.pitch, s.roll,
                                                 ref_az, ref_el, mc, ridge=ridge)
                row["cost_est_ridge"] = r.cost
            rows.append(row)
        if keep_haze is not None and haze == keep_haze:
            extras.append(dict(idx=s.idx, level=level, haze=haze, y=y, valid=valid, occ=occ, xr=xr, yr=yr,
                               meas=(hf, pt, rl), co_sky=co0.best, co_ridge=co.best))
    return rows, extras


def run_all(samples, levels, moved, mcands, sp, cerrs, b_spec, ref_az, ref_el, ref_cands, sc, mc, rn, label,
            keep_level=None, keep_haze=None):
    jobs = []
    for lv in levels:
        for s, el_m, mc_ in zip(samples, moved, mcands):
            cerr = {m: cerrs[m][s.idx] for m in cerrs} if cerrs is not None else {}
            jobs.append((s, lv, el_m, mc_, sp, cerr, b_spec, keep_haze if lv == keep_level else None))
    workers = WORKERS or max(1, (os.cpu_count() or 2) - 2)
    results = [None] * len(jobs)
    t0 = time.time()
    progress(f"{label} 시작: 작업 {len(jobs)}개 (사진 {len(samples)}장 x 단계 {len(levels)}), 작업자 {workers}")
    with ProcessPoolExecutor(max_workers=workers, initializer=E3._init,
                             initargs=(ref_az, ref_el, ref_cands, sc, mc, rn)) as ex:
        futs = {ex.submit(_work, j): i for i, j in enumerate(jobs)}
        pending = set(futs)
        done = 0
        last = time.time()
        while pending:
            fin, pending = wait(pending, timeout=60, return_when=FIRST_COMPLETED)
            for fu in fin:
                results[futs[fu]] = fu.result()
                done += 1
            if time.time() - last >= 60 or not pending:   # 1분마다 (작업이 안 끝나도) 한 줄
                last = time.time()
                el = last - t0
                eta = el / done * (len(jobs) - done) if done else float("nan")
                progress(f"{label}: 작업 {done}/{len(jobs)} 끝, 경과 {el / 60:.1f}분, 남은 예상 {eta / 60:.1f}분")
    rows, extras = [], []
    for r, e in results:
        rows.extend(r)
        extras.extend(e)
    return rows, extras


# ---------------------------------------------------------------------------
def gated_err(r, thr):
    """문턱 thr 로 고른 결과의 오차. thr=None 이면 항상 능선(E003), thr=inf 면 항상 끔(E001/E002)."""
    use = thr is None or r["ratio"] >= thr
    return r["err_ridge"] if use else r["err_sky"], use


def stats(rows, thr):
    e = np.array([abs(gated_err(r, thr)[0]) for r in rows])
    es = np.array([abs(r["err_sky"]) for r in rows])
    on = np.array([gated_err(r, thr)[1] for r in rows])
    return dict(n=len(rows), median_err_deg=float(np.median(e)), p90_err_deg=float(np.percentile(e, 90)),
                success_5deg=float(np.mean(e <= SUCCESS_DEG)), n_success=int(np.sum(e <= SUCCESS_DEG)),
                n_over_30deg=int(np.sum(e > BIG_ERR_DEG)),
                n_broken_vs_sky=int(np.sum((es <= SUCCESS_DEG) & (e > SUCCESS_DEG))),
                n_fixed_vs_sky=int(np.sum((es > SUCCESS_DEG) & (e <= SUCCESS_DEG))),
                ridge_on_frac=float(on.mean()))


def compare_rows(rows, thr_new, thr_base):
    """같은 표본: 기준(thr_base) 대비 망가짐/고쳐짐."""
    b = 0
    f = 0
    for r in rows:
        e0 = abs(gated_err(r, thr_base)[0])
        e1 = abs(gated_err(r, thr_new)[0])
        b += int(e0 <= SUCCESS_DEG < e1)
        f += int(e1 <= SUCCESS_DEG < e0)
    return dict(n_broken=b, n_fixed=f)


def group(rows, **kw):
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def cell_rows(rows, lv, hz, model="-"):
    return group(rows, level=lv, haze=hz, compass_model=model)


def signal_diag(rows):
    """참고 신호 (가) 점 수, (나) 일치 비율, (다) 1,2위 차 의 L3 분포: 능선 결과가 맞은 사진 vs 틀린 사진."""
    out = {}
    for hz in HAZES:
        rr = cell_rows(rows, "L3", hz)
        ok = np.array([abs(r["err_ridge"]) <= SUCCESS_DEG for r in rr])
        d = {}
        for k in ("n_pts_photo", "ratio", "margin_rel"):
            v = np.array([r[k] for r in rr], dtype=float)
            v = np.where(np.isfinite(v), v, np.nan)
            d[k] = dict(median_when_ridge_ok=float(np.nanmedian(v[ok])) if ok.any() else None,
                        median_when_ridge_fail=float(np.nanmedian(v[~ok])) if (~ok).any() else None)
        out[hz] = d
    return out


def stage_val(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, sp):
    samples = make_samples(VAL_SEED, N_VAL, sc)
    moved, mcands, render_sec = E3.render_moved_grid(T, obs, samples)
    progress(f"검증: 섭동 위치 렌더 끝 ({len(samples)}장)")
    t0 = time.perf_counter()
    rows, _ = run_all(samples, ("L1", "L2", "L3"), moved, mcands, sp, None, None, ref_az, ref_el, ref_cands, sc, mc,
                      rn, label="검증")
    wall = time.perf_counter() - t0
    table = []
    for name, thr in [("always_off(E001)", float("inf")), ("always_on(E003)", None)] + [(f"thr{t:g}", t)
                                                                                           for t in THRESHOLDS]:
        per = {f"{lv}{'_' + hz if hz != '-' else ''}": stats(cell_rows(rows, lv, hz), thr)
               for lv, hz in E3.cells(("L1", "L2", "L3"))}
        table.append(dict(name=name, threshold=thr if thr is None or np.isfinite(thr) else "inf", per_cell=per))
        progress(f"[검증] {name:18s} 강 망가짐 {per['L3_strong']['n_broken_vs_sky']} | 보통 5° "
                 f"{per['L3_mid']['success_5deg']:.3f} >30 {per['L3_mid']['n_over_30deg']} | 약 "
                 f"{per['L3_weak']['success_5deg']:.3f} | 강 {per['L3_strong']['success_5deg']:.3f} | 능선 켬 비율 "
                 f"강 {per['L3_strong']['ridge_on_frac']:.2f} 보통 {per['L3_mid']['ridge_on_frac']:.2f}")
    cands = [t for t in table if t["name"].startswith("thr")
             and t["per_cell"]["L3_strong"]["n_broken_vs_sky"] <= STRONG_BROKEN_MAX_VAL]
    out = dict(val_seed=VAL_SEED, n_val=N_VAL, rule=VAL_RULE, thresholds=THRESHOLDS, ridge_spec=sp,
               history="1차(이 파일). 검증 묶음(시드 7)만 씀", render_sec_per_moved_pano=render_sec, wall_sec=wall,
               table=table, signal_diag=signal_diag(rows))
    if not cands:
        out["chosen"] = None
        out["status"] = "합격 문턱 없음: 멈춤"
    else:
        top = max(t["per_cell"]["L3_mid"]["n_success"] for t in cands)
        near = [t for t in cands if t["per_cell"]["L3_mid"]["n_success"] >= top - TIE_PHOTOS]
        best = sorted(near, key=lambda t: (t["per_cell"]["L3_mid"]["n_over_30deg"],
                                           -t["per_cell"]["L3_mid"]["n_success"], t["threshold"]))[0]
        out["chosen"] = best["threshold"]
        out["chosen_name"] = best["name"]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "val_selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    if out["chosen"] is None:
        progress("검증 끝: 합격하는 문턱이 없어 멈춥니다 (plan.md 규칙)")
        raise SystemExit(2)
    progress(f"검증 끝: 고른 문턱 {out['chosen']} ({wall / 60:.1f}분)")


# ---------------------------------------------------------------------------
def check_repro(rows, sp_name):
    """항상 켬 = E003 (나침반 없음, B 4모형, 연무별), 항상 끔 = E001/E002 B (E003 csv 의 sky 행)."""
    on, off = {}, {}
    with open(os.path.join(E003_DIR, "match_results.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["level"], r["compass_model"], int(r["idx"]))
            if r["ridge"] == sp_name:
                on[key + (r["haze"],)] = float(r["yaw_est"])
            elif r["ridge"] == "sky":
                off[key] = float(r["yaw_est"])
    w_on = w_off = 0.0
    n_on = n_off = 0
    seen_off = set()
    for r in rows:
        k = (r["level"], r["compass_model"], r["idx"])
        w_on = max(w_on, abs(float(angle_diff(round(r["yaw_ridge"], 4), on[k + (r["haze"],)]))))
        n_on += 1
        if k not in seen_off:
            seen_off.add(k)
            w_off = max(w_off, abs(float(angle_diff(round(r["yaw_sky"], 4), off[k]))))
            n_off += 1
    ok = n_on == len(on) and n_off == len(off) and w_on <= 2e-4 and w_off <= 2e-4
    return ok, dict(e003_on_n=n_on, e003_on_expected=len(on), e003_on_max_abs_yaw_diff_deg=w_on,
                    e001_e002_off_n=n_off, e001_e002_off_expected=len(off), e001_e002_off_max_abs_yaw_diff_deg=w_off,
                    tolerance_deg=2e-4)


def timing_single(samples, moved, mcands, sp, ref_az, ref_el, ref_cands, sc, mc, rn, n=20):
    """1 프로세스, L3 보통, 나침반 없음: 하늘선만 + 하늘선과 능선 + 일치 비율 (= E004 앱 1장 계산)."""
    E3._init(ref_az, ref_el, ref_cands, sc, mc, rn)
    rmap = E3._rmap(sp["ratio_min"], sp["dmin_m"])
    tt = []
    for s, el_m, mc_ in list(zip(samples, moved, mcands))[:n]:
        y, valid, occ = photo_for_level(s, "L3", sc, ref_az, ref_el, el_m)
        hf, pt, rl = measured(s, "L3")
        cam = Camera(sc.width, sc.height, s.hfov, s.yaw, s.pitch, s.roll)
        x0, y0, d0 = RG.project_to_photo(mc_.select(sp["ratio_min"], sp["dmin_m"], E3.K_LAYERS), cam)
        xr, yr, _, _ = RG.corrupt_ridges(x0, y0, d0, occ, y, valid, s.noise_seed, RG.HAZE_LEVELS[MAIN_HAZE], rn,
                                         sc.width, sc.height)
        ridge = RidgeInput(xr, yr, rmap, weight=sp["weight"], tau_deg=sp["tau_deg"], in_refine=sp["in_refine"])
        t = time.perf_counter()
        match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc)
        t_s = time.perf_counter() - t
        t = time.perf_counter()
        r = match_skyline(y, valid, sc.width, sc.height, hf, pt, rl, ref_az, ref_el, mc, ridge=ridge)
        t_r = time.perf_counter() - t
        t = time.perf_counter()
        ridge_inlier_ratio(y, valid, sc.width, sc.height, r.yaw_deg, r.hfov_deg, r.pitch_deg, r.roll_deg, ref_az,
                           ref_el, mc, ridge)
        t_q = time.perf_counter() - t
        tt.append((t_s, t_r, t_q))
    a = np.array(tt)
    tot = a.sum(axis=1)
    return dict(n=len(tt), sky_only_sec_mean=float(a[:, 0].mean()), sky_ridge_sec_mean=float(a[:, 1].mean()),
                ratio_sec_mean=float(a[:, 2].mean()), e004_total_sec_mean=float(tot.mean()),
                e004_total_sec_p90=float(np.percentile(tot, 90)),
                note="노트북 CPU, 1 프로세스. E004 1장 = 하늘선만 + 하늘선과 능선 + 일치 비율 (둘 다 계산 후 고름). "
                     "능선 검출 모델 시간은 빠짐")


def stage_report(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, sp, pano_sec):
    with open(os.path.join(OUT, "val_selection.json"), encoding="utf-8") as f:
        vs = json.load(f)
    thr = vs["chosen"]
    if thr is None:
        raise SystemExit("검증에서 합격 문턱이 없었습니다")
    with open(os.path.join(E3.E002_DIR, "val_selection.json"), encoding="utf-8") as f:
        b_spec = json.load(f)["chosen"]
    samples = make_samples(REPORT_SEED, N_REPORT, sc)
    moved, mcands, render_sec = E3.render_moved_grid(T, obs, samples)
    progress(f"보고: 섭동 위치 렌더 끝 ({len(samples)}장)")
    cerrs = compass_errors(REPORT_SEED, N_REPORT)
    t0 = time.perf_counter()
    rows, extras = run_all(samples, LEVELS, moved, mcands, sp, cerrs, b_spec, ref_az, ref_el, ref_cands, sc, mc, rn,
                           label="보고", keep_level="L3", keep_haze=MAIN_HAZE)
    wall = time.perf_counter() - t0
    sp_name = E3.rspec_name(sp)
    ok, repro = check_repro(rows, sp_name)
    progress(f"재현 확인(항상 켬=E003, 항상 끔=E001/E002 B): {'같음' if ok else '다름'} {repro}")
    head, dirty = git_head()
    metrics = dict(experiment="E004",
                   note="합성 하늘선 + 렌더 능선 + 가정한 능선 검출 잡음. 실제 사진 정확도가 아니고, 문턱은 가정한 잡음 모형에 맞춰짐",
                   n=N_REPORT, report_seed=REPORT_SEED, threshold=thr, signal="ridge_inlier_ratio (tol=tau=0.3°)",
                   ridge_spec=sp, ridge_spec_name=sp_name, compass_B_spec=b_spec, match_config=mc.as_dict(),
                   reproduction=dict(ok=ok, **repro), git_commit=head, git_worktree_dirty_ml_geo=dirty)
    os.makedirs(OUT, exist_ok=True)
    if not ok:
        metrics["status"] = "failed: E003/E001 재현 안 됨"
        with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
            json.dump(metrics, f, ensure_ascii=False, indent=2)
        raise SystemExit("E003/E001 결과가 재현되지 않아 멈춥니다")

    INF = float("inf")
    main_tab, ref_tab = {}, {}
    for lv, hz in E3.cells(LEVELS):
        key = f"{lv}{'_' + hz if hz != '-' else ''}"
        rr = cell_rows(rows, lv, hz)
        main_tab[key] = dict(E001_sky=stats(rr, INF), E003_ridge=stats(rr, None), E004_gate=stats(rr, thr),
                             E004_vs_E003=compare_rows(rr, thr, None))
        ref_tab[key] = {}
        for m, *_ in COMPASS_MODELS:
            rm = cell_rows(rows, lv, hz, m)
            ref_tab[key][m] = dict(E002_B=stats(rm, INF), E003_B_ridge=stats(rm, None), E004_B_gate=stats(rm, thr),
                                   E004_vs_E003=compare_rows(rm, thr, None))
        t = main_tab[key]
        g = ref_tab[key]["G15"]
        progress(f"[보고] {key:10s} 5°: E001 {t['E001_sky']['success_5deg']:.2f} E003 {t['E003_ridge']['success_5deg']:.2f} "
                 f"E004 {t['E004_gate']['success_5deg']:.2f} | 망가짐(하늘선만 대비) E003 {t['E003_ridge']['n_broken_vs_sky']} "
                 f"E004 {t['E004_gate']['n_broken_vs_sky']} | >30 E004 {t['E004_gate']['n_over_30deg']} | 능선 켬 "
                 f"{t['E004_gate']['ridge_on_frac']:.2f} | G15 >30 E002 {g['E002_B']['n_over_30deg']} "
                 f"E003 {g['E003_B_ridge']['n_over_30deg']} E004 {g['E004_B_gate']['n_over_30deg']}")
    metrics["main_no_compass"] = main_tab
    metrics["reference_compass_B"] = ref_tab
    metrics["signal_diag"] = signal_diag(rows)

    # 성공 기준 (plan.md 그대로)
    m_ = main_tab
    crit = dict(
        strong_broken_le3=dict(value=m_["L3_strong"]["E004_gate"]["n_broken_vs_sky"], limit=3,
                               ok=m_["L3_strong"]["E004_gate"]["n_broken_vs_sky"] <= 3),
        mid_success_ge80=dict(value=m_["L3_mid"]["E004_gate"]["success_5deg"], limit=0.80,
                              ok=m_["L3_mid"]["E004_gate"]["success_5deg"] >= 0.80),
        L0_L2_ge99=dict(value=[m_[k]["E004_gate"]["success_5deg"] for k in ("L0", "L1", "L2")], limit=0.99,
                        ok=all(m_[k]["E004_gate"]["success_5deg"] >= 0.99 for k in ("L0", "L1", "L2"))))
    ref_crit = dict(
        G15_strong_over30_le7=dict(value=ref_tab["L3_strong"]["G15"]["E004_B_gate"]["n_over_30deg"], limit=7,
                                   ok=ref_tab["L3_strong"]["G15"]["E004_B_gate"]["n_over_30deg"] <= 7),
        G15_mid_success_ge85=dict(value=ref_tab["L3_mid"]["G15"]["E004_B_gate"]["success_5deg"], limit=0.85,
                                  ok=ref_tab["L3_mid"]["G15"]["E004_B_gate"]["success_5deg"] >= 0.85))
    verdict = "성공" if all(c["ok"] for c in crit.values()) else "실패"
    metrics["criteria_main"] = crit
    metrics["criteria_reference_not_in_verdict"] = ref_crit
    metrics["verdict"] = verdict
    progress(f"판정: {verdict} {json.dumps({k: v['ok'] for k, v in crit.items()})} 참고 "
             f"{json.dumps({k: v['ok'] for k, v in ref_crit.items()})}")

    metrics["timing_sec"] = dict(reference_pano_keep_grid=pano_sec, moved_pano_keep_grid_per_sample=render_sec,
                                 matching_wall_total_parallel=wall,
                                 single_process=timing_single(samples, moved, mcands, sp, ref_az, ref_el, ref_cands,
                                                              sc, mc, rn))
    progress(f"1장 시간: {metrics['timing_sec']['single_process']}")

    # 그림: L3 보통, 나침반 없음, E004 결과가 가장 크게 틀린 2장
    ex = {e["idx"]: e for e in extras}
    ref_sel = ref_cands.select(sp["ratio_min"], sp["dmin_m"], E3.K_LAYERS)
    rr = cell_rows(rows, "L3", MAIN_HAZE)
    worst = sorted(rr, key=lambda r: -abs(gated_err(r, thr)[0]))[:2]
    figs = []
    for k, r in enumerate(worst, 1):
        err, use = gated_err(r, thr)
        hf, pt, rl = r["est_ridge"] if use else r["est_sky"]
        frow = dict(yaw_true=r["yaw_true"], yaw_est=(r["yaw_ridge"] if use else r["yaw_sky"]), hfov_est=hf,
                    pitch_est=pt, roll_est=rl, hfov_true=r["hfov_true"], pitch_true=r["pitch_true"],
                    roll_true=r["roll_true"])
        title = (f"E004 L3 연무 보통, 나침반 없음: 가장 크게 틀린 {k}번째. 방위 오차 {err:+.1f}° "
                 f"(능선 {'켬' if use else '끔'}, 일치 비율 {r['ratio']:.2f} / 문턱 {thr:g})\n"
                 f"E001 하늘선만 {r['err_sky']:+.1f}°, E003 하늘선+능선 {r['err_ridge']:+.1f}°, 화각 {r['hfov_true']:.0f}°, "
                 f"나무 가림 {r['occ_frac'] * 100:.0f}%, 사진 능선 점 진짜 {r['n_ridge_true']} + 가짜 {r['n_false_pts']}")
        E3.fail_figure(os.path.join(OUT, f"fail_{k}.png"), title, frow, ex[r["idx"]], ref_az, ref_el, ref_sel, sc,
                       found_label=f"찾은 방위 (E004, 능선 {'켬' if use else '끔'})")
        figs.append(dict(figure=f"fail_{k}.png", idx=r["idx"], err_deg=err, ridge_on=use, ratio=r["ratio"],
                         err_sky=r["err_sky"], err_ridge=r["err_ridge"], hfov_true=r["hfov_true"],
                         occ_frac=r["occ_frac"], n_ridge_true=r["n_ridge_true"], n_false_pts=r["n_false_pts"],
                         cost_true_ridge=r["cost_true_ridge"], cost_est_ridge=r["cost_est_ridge"]))
    metrics["worst_L3_mid_figures"] = figs
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    cols = ["level", "haze", "compass_model", "method", "idx", "yaw_true", "yaw_sky", "err_sky", "yaw_ridge",
            "err_ridge", "ratio", "margin_rel", "n_pts_photo", "n_ridge_true", "n_false_pts", "compass_err_deg",
            "occ_frac", "hfov_true", "sec_sky", "sec_ridge", "sec_ratio"]
    with open(os.path.join(OUT, "match_results.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols + ["ridge_on", "err_e004"])
        for r in rows:
            e, use = gated_err(r, thr)
            w.writerow([round(r[c], 4) if isinstance(r[c], float) else r[c] for c in cols] + [use, round(e, 4)])
    write_config(os.path.join(OUT, "config.yaml"), sc, mc, sp, vs, b_spec, head, dirty,
                 dict(reference_pano_keep_grid=pano_sec, moved_pano_keep_grid_per_sample=render_sec,
                      matching_wall_parallel=wall))
    progress(f"보고 끝 ({wall / 60:.1f}분)")


def write_config(path, sc, mc, sp, vs, b_spec, head, dirty, times):
    lines = [
        "# E004 능선 신뢰도 문턱 설정 (ml/proto0/run_e004.py 가 씀). 설계: plan.md",
        "experiment: E004",
        "compare_to: E003 (주 결과 나침반 없음, 참고 나침반 G15 + 능선)",
        "changed: 능선 신뢰도 문턱 하나 (일치 비율 >= 문턱이면 E003 결과, 아니면 하늘선만 결과). 높이 보정 제한 없음",
        f"git_commit: {head}",
        f"git_worktree_dirty_ml_geo: {str(dirty).lower()}  # true 면 ml/ 코드가 아직 커밋 전 (메인 세션이 커밋)",
        "command:",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e004 --stage val",
        "  - .venv\\Scripts\\python.exe -m ml.proto0.run_e004 --stage report",
        f"observer: \"{OBSERVER}\"  # OSM 파일에서 이름으로 읽음 (좌표는 적지 않음)",
        f"report_seed: {REPORT_SEED}",
        f"n_report: {N_REPORT}",
        f"val_seed: {VAL_SEED}",
        f"n_val: {N_VAL}",
        "signal: ridge_inlier_ratio  # 찾은 자세에서 사진 능선 점 중 기준 능선과 0.3°(tau) 안인 비율",
        f"thresholds_tried: {THRESHOLDS}",
        f"val_rule: \"{VAL_RULE}\"",
        f"chosen_threshold_on_val: {vs['chosen']}",
        f"ridge_spec_from_E003: {json.dumps(sp)}",
        f"compass_B_from_E002: {json.dumps(b_spec)}",
        f"main_haze: {MAIN_HAZE}",
        "success_criteria_main: 연무 강 망가짐(하늘선만 대비) <= 3, 연무 보통 5° 이내 >= 80%, L0~L2 >= 99%",
        "reference_criteria: G15 연무 강 30° 넘게 틀림 <= 7, G15 연무 보통 >= 85% (판정에 안 넣음)",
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
    progress(f"--stage {a.stage} 시작")
    sc = SynthConfig()
    rn = RG.RidgeNoise()
    with open(os.path.join(E3.E001_DIR, "val_selection.json"), encoding="utf-8") as f:
        mc = MatchConfig(**json.load(f)["chosen"])
    with open(os.path.join(E003_DIR, "val_selection.json"), encoding="utf-8") as f:
        sp = json.load(f)["chosen"]                  # E003 능선 설정 그대로
    obs = observer()
    T = Terrain.from_dir(E3.DEM)
    t0 = time.perf_counter()
    ref = render_panorama(T, obs.lat, obs.lon, ground_m=obs.ele, keep_grid=True)
    pano_sec = time.perf_counter() - t0
    ref_az, ref_el = ref.azimuth_deg, ref.skyline_elev_deg
    ref_cands = RG.ridge_candidates(ref)
    del ref
    if a.stage == "val":
        stage_val(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, sp)
    else:
        stage_report(T, obs, ref_az, ref_el, ref_cands, sc, mc, rn, sp, pano_sec)


if __name__ == "__main__":
    sys.exit(main())
