"""받은 사진 검사: 산이 보이나(렌더), 흐림, 중복(지각 해시). 표시만 하고 지우지 않습니다 (D-024).

    .venv/Scripts/python -m pipeline.photo_checks

결과
- data/pipeline/checks.jsonl 에 photo_id별 줄 추가 (check=terrain_render / blur / phash)
- data/manifest/photo_checks.csv : photo_id별 검사 결과 표 (좌표 없음). 출처 목록(photos.csv)은 칸이 고정이라
  검사 칸을 따로 둡니다. photo_id로 잇습니다
- data/pipeline/terrain_review.csv, duplicates.csv, data/review/terrain_2026-12-18/, data/review/duplicates_2026-12-18/

산이 보이나 (계획 5.3, 받기 전 기준을 받은 뒤 사진에 그대로)
- 촬영 위치(위키미디어 위치 틀, Mapillary 보정 위치)에서 geo/renderer.py로 360° 하늘선을 0.5° 간격으로 렌더
- 관측점 500 m 안 지형은 뺌(사람이 선 비탈면이 하늘선을 만드는 것을 막음)
- 방향을 아는 사진(Mapillary 방향, 사진 EXIF 방향)은 그 방향 ±35°만, 모르면 360°
- yes: 500 m 밖 지형이 수평선 위 1° 이상 / maybe: 0.3~1°, 또는 높은 곳(관측점이 5 km 안 지형 중앙값보다 150 m 이상
  높음, 능선이 수평선 아래로 겹쳐 보일 수 있음) / no: 그 밖
- 지형 범위: 보는 방향 광선이 30 km 안에서 DEM 밖으로 나가는 비율(dem_out_frac)을 함께 적음
"""

from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

from pipeline import after_download as A
from pipeline import candidates as C

DATA = C.DATA
STATE_FILE = DATA / "pipeline" / "download_state.jsonl"
CHECKS = DATA / "pipeline" / "checks.jsonl"
CHECK_TABLE = DATA / "manifest" / "photo_checks.csv"
LOCATIONS = DATA / "private" / "locations.csv"
TERRAIN_REVIEW = DATA / "review" / "terrain_2026-12-18"
DUP_REVIEW = DATA / "review" / "duplicates_2026-12-18"

NEAR_M = 500.0
YES_DEG = 1.0
MAYBE_DEG = 0.3
HIGH_VIEW_M = 150.0
SECTOR_HALF = 35.0
AZ_STEP = 0.5
BLUR_WIDTH = 1024
BLUR_LOW = 30.0          # 라플라시안 분산이 이보다 낮으면 흐림 의심 (연무 낀 풍경도 낮게 나옴)
PHASH_NEAR = 6           # 64비트 pHash 해밍 거리 이하면 거의 같은 사진
SPLIT_RANK = {"eval": 0, "val": 1, "train": 2}   # 중복이면 앞쪽(평가)을 남기고 학습 쪽을 뺌


# ---------------------------------------------------------------------------
# 산이 보이나
# ---------------------------------------------------------------------------
def sector_mask(az: np.ndarray, heading: float | None, half: float = SECTOR_HALF) -> np.ndarray:
    if heading is None:
        return np.ones(az.shape, bool)
    d = (az - heading + 180.0) % 360.0 - 180.0
    return np.abs(d) <= half


def terrain_verdict(pano, heading: float | None, terrain, near_m: float = NEAR_M) -> dict:
    """렌더 결과로 yes/maybe/no. pano는 keep_grid=True."""
    mask = sector_mask(pano.azimuth_deg, heading)
    far = pano.ranges_m >= near_m
    g = pano.elev_grid_deg[mask][:, far]
    max_far = float(np.max(g)) if g.size else -90.0
    near_g = pano.elev_grid_deg[mask][:, ~far]
    max_near = float(np.max(near_g)) if near_g.size else -90.0
    # 5 km 안 지형 중앙값보다 얼마나 높은 곳인가
    from geo.renderer import destination
    az = pano.azimuth_deg[mask][::4]
    rr = np.linspace(500, 5000, 10)
    la, lo = destination(pano.lat, pano.lon, az[:, None], rr[None, :])
    h = terrain.sample(la, lo)
    med = float(np.nanmedian(h)) if np.isfinite(h).any() else float("nan")
    above = pano.eye_m - med if np.isfinite(med) else float("nan")
    la30, lo30 = destination(pano.lat, pano.lon, pano.azimuth_deg[mask], 30_000.0)
    out_frac = float(np.mean(~np.isfinite(terrain.sample(la30, lo30))))
    if max_far >= YES_DEG:
        v, why = "yes", "far_terrain_above_1deg"
    elif max_far >= MAYBE_DEG:
        v, why = "maybe", "low_terrain_0.3_1deg"
    elif np.isfinite(above) and above >= HIGH_VIEW_M:
        v, why = "maybe", "high_viewpoint"
    else:
        v, why = "no", "flat_or_blocked"
    return {"terrain_visible": v, "reason": why, "max_elev_far_deg": round(max_far, 2),
            "max_elev_near_deg": round(max_near, 2), "above_local_m": None if not np.isfinite(above) else round(above),
            "dem_out_frac": round(out_frac, 2), "sector": "360" if heading is None else f"±{SECTOR_HALF:g}"}


# ---------------------------------------------------------------------------
# 흐림, 지각 해시
# ---------------------------------------------------------------------------
def _gray(path: Path):
    import cv2
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    return img


def blur_score(gray) -> float:
    """폭 BLUR_WIDTH로 맞춘 뒤 라플라시안 분산 (클수록 선명)."""
    import cv2
    h, w = gray.shape
    if w != BLUR_WIDTH:
        gray = cv2.resize(gray, (BLUR_WIDTH, max(1, int(h * BLUR_WIDTH / w))), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def phash(gray) -> int:
    """64비트 pHash: 32x32 DCT 왼쪽 위 8x8, 중앙값 기준."""
    import cv2
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(small)[:8, :8].flatten()
    med = np.median(d[1:])
    bits = d > med
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def quality_key(item: dict) -> tuple:
    """같은 쪽 중복에서 남길 사진 고르는 규칙 (D-025): 화소 수가 큰 쪽, 같으면 흐림 점수가 높은(선명한) 쪽,
    그래도 같으면 photo_id가 작은 쪽. 값이 클수록 남김."""
    return (item.get("pixels") or 0, item.get("blur") or 0.0, [-ord(c) for c in item["photo_id"]])


def find_duplicates(items: list[dict], near: int = PHASH_NEAR) -> list[dict]:
    """items: [{'photo_id', 'phash', 'split', ('pixels', 'blur')}]. 거리 near 이하 쌍. 쪽이 다르면 cross=True,
    빼야 할 쪽(drop)은 학습 쪽(SPLIT_RANK가 큰 쪽). 같은 쪽이면 quality_key가 낮은 쪽."""
    out = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            d = hamming(a["phash"], b["phash"])
            if d > near:
                continue
            cross = a["split"] != b["split"]
            if cross:
                drop = a if SPLIT_RANK[a["split"]] > SPLIT_RANK[b["split"]] else b
            else:
                drop = a if quality_key(a) < quality_key(b) else b
            keep = b if drop is a else a
            out.append({"keep": keep["photo_id"], "drop": drop["photo_id"], "distance": d, "cross_split": cross,
                        "keep_split": keep["split"], "drop_split": drop["split"]})
    return out


# ---------------------------------------------------------------------------
WIKI_HEADINGS = DATA / "pipeline" / "wiki_headings.jsonl"


def _headings(state: list[dict]) -> dict[str, tuple[float, str]]:
    """사진별 방향: Mapillary 방향, 위키미디어 위치 틀 heading(D-025), 없으면 사진 EXIF 방향."""
    from PIL import Image
    mly = {json.loads(l)["id"]: json.loads(l) for l in A.MLY_FILE.read_text(encoding="utf-8").splitlines()}
    wh = {}
    if WIKI_HEADINGS.exists():
        for line in WIKI_HEADINGS.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("heading") is not None:
                wh[r["photo_id"]] = float(r["heading"]) % 360
    out = {}
    for s in state:
        if s["source"] == "mapillary":
            c = mly[s["key"].split(":", 1)[1]].get("compass")
            if c is not None:
                out[s["photo_id"]] = (float(c) % 360, "mapillary")
            continue
        if s["photo_id"] in wh:
            out[s["photo_id"]] = (wh[s["photo_id"]], "wikimedia_template")
            continue
        try:
            g = Image.open(s["path"]).getexif().get_ifd(0x8825)
            if g and 17 in g:
                out[s["photo_id"]] = (float(g[17]) % 360, "exif")
        except Exception:
            pass
    return out


def apply_exclusions(manifest_rows: list[dict], table: list[dict], today: str) -> tuple[list[dict], Counter]:
    """D-025: 같은 쪽 중복의 빼기 쪽, 흐림 의심을 split=excluded로 표시 (파일은 지우지 않음).
    산이 보이나 maybe는 그대로 둠. 이미 excluded면 그대로."""
    by = {t["photo_id"]: t for t in table}
    n = Counter()
    out = []
    for r in manifest_rows:
        r = dict(r)
        t = by.get(r["photo_id"])
        why = []
        if t and t.get("dup_of"):
            why.append(f"중복(남긴 사진 {t['dup_of'][:12]})")
        if t and t.get("blur_low") == "yes":
            why.append("흐림 의심")
        if why and r["split"] != "excluded":
            prev = r["split"]
            r["split"] = "excluded"
            r["note"] = (r["note"] + "; " if r["note"] else "") + f"{today} D-025 제외: {', '.join(why)} (이전 {prev})"
            for w in why:
                n[w.split("(")[0]] += 1
            n[f"from_{prev}"] += 1
        out.append(r)
    return out, n


def main(argv: list[str] | None = None) -> int:
    from geo.renderer import Terrain, render_panorama

    today = datetime.now().strftime("%Y-%m-%d")
    prog = C.Progress()
    state = [json.loads(l) for l in STATE_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    seen, uniq = set(), []
    for s in state:
        if s["photo_id"] not in seen:
            seen.add(s["photo_id"])
            uniq.append(s)
    locs = {r["photo_id"]: r for r in csv.DictReader(open(LOCATIONS, encoding="utf-8", newline=""))}
    manifest = {r["photo_id"]: r for r in csv.DictReader(open(A.MANIFEST, encoding="utf-8", newline=""))}
    heads = _headings(uniq)
    tiles = C.dem_tiles()
    prog.write(f"[checks] 시작: 사진 {len(uniq)}장, 방향 아는 사진 {len(heads)}장")

    terrain = Terrain.from_dir(str(C.DEM_DIR))
    results: dict[str, dict] = {}
    t0 = time.time()
    last = t0
    with open(CHECKS, "a", encoding="utf-8") as fck:
        for i, s in enumerate(uniq, 1):
            pid = s["photo_id"]
            loc = locs[pid]
            lat, lon = float(loc["lat"]), float(loc["lon"])
            h = heads.get(pid)
            r = {"photo_id": pid, "heading_source": h[1] if h else "", "dem": C.dem_flag(lat, lon, tiles)}
            try:
                pano = render_panorama(terrain, lat, lon, az_step_deg=AZ_STEP, keep_grid=True)
                r.update(terrain_verdict(pano, h[0] if h else None, terrain))
            except ValueError:
                r.update({"terrain_visible": "no", "reason": "outside_dem", "max_elev_far_deg": None,
                          "max_elev_near_deg": None, "above_local_m": None, "dem_out_frac": 1.0, "sector": ""})
            g = _gray(Path(s["path"]))
            r["blur"] = round(blur_score(g), 1)
            r["pixels"] = int(g.shape[0] * g.shape[1])
            r["phash"] = f"{phash(g):016x}"
            results[pid] = r
            fck.write(json.dumps({"photo_id": pid, "check": "terrain_render", "date": today,
                                  **{k: r[k] for k in ("terrain_visible", "reason", "max_elev_far_deg",
                                                       "max_elev_near_deg", "above_local_m", "dem_out_frac",
                                                       "sector", "heading_source", "dem")}}) + "\n")
            fck.write(json.dumps({"photo_id": pid, "check": "blur", "date": today, "laplacian_var": r["blur"]}) + "\n")
            fck.write(json.dumps({"photo_id": pid, "check": "phash", "date": today, "phash": r["phash"]}) + "\n")
            if time.time() - last >= 60:
                last = time.time()
                prog.write(f"[checks] {i}/{len(uniq)}장, {time.time() - t0:.0f}s, "
                           f"보임 {sum(1 for v in results.values() if v['terrain_visible'] == 'yes')}")

    # 중복
    items = [{"photo_id": s["photo_id"], "phash": int(results[s["photo_id"]]["phash"], 16), "split": s["split"],
              "pixels": results[s["photo_id"]]["pixels"], "blur": results[s["photo_id"]]["blur"]} for s in uniq]
    dups = find_duplicates(items)
    drop_ids = {d["drop"]: d for d in dups}

    # 표
    cols = ["photo_id", "planned_split", "current_split", "mountain_group", "source", "terrain_visible", "reason",
            "max_elev_far_deg", "max_elev_near_deg", "above_local_m", "dem", "dem_out_frac", "sector",
            "heading_source", "blur", "blur_low", "phash", "dup_of", "dup_cross_split", "suggest"]
    table = []
    for s in uniq:
        pid = s["photo_id"]
        r = results[pid]
        d = drop_ids.get(pid)
        sug = []
        if r["terrain_visible"] == "no":
            sug.append("산 안 보일 수 있음")
        elif r["terrain_visible"] == "maybe":
            sug.append("산 확인 필요")
        if r["blur"] < BLUR_LOW:
            sug.append("흐림 의심")
        if d:
            sug.append("중복(평가 쪽과 겹침, 학습 쪽 빼기)" if d["cross_split"] else "중복(같은 쪽)")
        if r["dem"] != "dem_ok" or (r.get("dem_out_frac") or 0) > 0:
            sug.append("지형 경계 근처")
        table.append({"photo_id": pid, "planned_split": s["split"], "current_split": manifest[pid]["split"],
                      "mountain_group": s["group"], "source": s["source"], **{k: r.get(k) for k in cols if k in r},
                      "blur_low": "yes" if r["blur"] < BLUR_LOW else "", "dup_of": d["keep"] if d else "",
                      "dup_cross_split": "yes" if d and d["cross_split"] else "", "suggest": "; ".join(sug)})
    A.write_csv(CHECK_TABLE, table, cols)
    A.write_csv(DATA / "pipeline" / "duplicates.csv", dups,
                ["keep", "drop", "distance", "cross_split", "keep_split", "drop_split"])

    # 확인용 목록과 접촉 시트
    paths = {s["photo_id"]: s["path"] for s in uniq}
    review = [{"photo_id": t["photo_id"], "path": paths[t["photo_id"]],
               "reasons": [f"{t['terrain_visible']} {t['max_elev_far_deg']}°", t["reason"]],
               "faces": [], "planned_split": t["planned_split"], "group": t["mountain_group"]}
              for t in table if t["terrain_visible"] in ("no", "maybe")]
    review.sort(key=lambda r: (r["reasons"][0][:2] != "no", r["photo_id"]))
    A.write_csv(DATA / "pipeline" / "terrain_review.csv",
                [{"photo_id": r["photo_id"], "verdict": r["reasons"][0], "reason": r["reasons"][1],
                  "planned_split": r["planned_split"], "group": r["group"]} for r in review],
                ["photo_id", "verdict", "reason", "planned_split", "group"])
    for old in list(TERRAIN_REVIEW.glob("sheet_*.jpg")) + list(DUP_REVIEW.glob("sheet_*.jpg")):
        old.unlink()
    t_sheets = A.contact_sheets(review, TERRAIN_REVIEW)
    dup_review = []
    for d in dups:  # 짝을 나란히: 남길 것, 뺄 것
        for role, pid in (("남김", d["keep"]), ("빼기 후보", d["drop"])):
            split = d["keep_split"] if role == "남김" else d["drop_split"]
            dup_review.append({"photo_id": pid, "path": paths[pid], "faces": [], "planned_split": split,
                               "group": results[pid].get("dem", ""),
                               "reasons": [f"{role} {split} d={d['distance']}" + (" 쪽 넘김" if d["cross_split"] else "")]})
    d_sheets = A.contact_sheets(dup_review, DUP_REVIEW, cols=2, rows_n=4)

    mrows = list(csv.DictReader(open(A.MANIFEST, encoding="utf-8", newline="")))
    new_rows, excl = apply_exclusions(mrows, table, today)
    tmp = A.MANIFEST.with_suffix(".tmp.csv")
    A.write_csv(tmp, new_rows, A.M.COLUMNS)
    problems = A.M.validate_manifest(tmp)
    if problems:
        tmp.unlink()
        raise SystemExit(f"출처 목록 검사 실패 {len(problems)}줄: 바꾸지 않음")
    tmp.replace(A.MANIFEST)

    summary = {
        "photos": len(uniq), "seconds": round(time.time() - t0),
        "excluded_now": dict(excl),
        "manifest_split": dict(Counter(r["split"] for r in new_rows)),
        "ready_by_split": dict(Counter(r["split"] for r in new_rows if r["split"] in ("train", "val", "eval"))),
        "terrain": dict(Counter(t["terrain_visible"] for t in table)),
        "terrain_reason": dict(Counter(t["reason"] for t in table)),
        "terrain_by_planned_split": {sp: dict(Counter(t["terrain_visible"] for t in table if t["planned_split"] == sp))
                                     for sp in ("train", "val", "eval")},
        "terrain_no_by_group": dict(sorted(Counter(t["mountain_group"] for t in table
                                                   if t["terrain_visible"] == "no").items())),
        "sector_known": sum(1 for t in table if t["sector"] and t["sector"] != "360"),
        "heading_sources": dict(Counter(t["heading_source"] for t in table)),
        "terrain_sector_known": dict(Counter(t["terrain_visible"] for t in table if t["sector"] not in ("360", ""))),
        "dem": dict(Counter(t["dem"] for t in table)),
        "dem_out_any": sum(1 for t in table if (t["dem_out_frac"] or 0) > 0),
        "blur_low": sum(1 for t in table if t["blur_low"]),
        "blur_quantiles": [round(float(q), 1) for q in np.quantile([t["blur"] for t in table], [0.05, 0.25, 0.5, 0.75])],
        "duplicates": len(dups), "duplicates_cross_split": sum(1 for d in dups if d["cross_split"]),
        "dup_pairs_by_splits": dict(Counter(f"{d['keep_split']}-{d['drop_split']}" for d in dups)),
        "terrain_sheets": len(t_sheets), "dup_sheets": len(d_sheets),
    }
    (DATA / "pipeline" / "photo_checks_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                                 encoding="utf-8")
    prog.write(f"[checks] 끝: {summary['terrain']}, 흐림 의심 {summary['blur_low']}, 중복 {summary['duplicates']}쌍 "
               f"(쪽 넘김 {summary['duplicates_cross_split']}), {summary['seconds']}s")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
