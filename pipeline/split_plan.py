"""산 묶음 배정(eval/mountain_split.csv)으로 후보를 나누고, 첫 내려받기 계획안을 만듭니다 (사진은 받지 않음).

    .venv/Scripts/python -m pipeline.split_plan            # 묶음별 수와 선택지별 장수, 크기 (좌표 출력 없음)

- 10 km 규칙(eval/README.md 2.2 3번): 사진에 보이는 10 km 안 봉우리는 모두 같은 쪽이어야 함.
  지금은 사진도 이름표도 없으므로 "촬영 위치에서 10 km 안에 다른 쪽 묶음 봉우리가 있음"으로 셉니다.
  방향을 따지지 않으므로 **최대치**입니다 (실제로는 이름표를 붙인 뒤 그쪽을 본 사진만 빠짐)
- 선택 결과(pageid, Mapillary id, 묶음, 용도)는 data/inbox/_candidates/ 에만 씁니다
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from pipeline import candidates as C

SPLIT_FILE = C.ROOT / "eval" / "mountain_split.csv"
WIKI_FILE = C.OUT_DIR / "wikimedia_2026-12-18.jsonl"
MLY_FILE = C.OUT_DIR / "mapillary_c01_c03_c10_c11_2026-12-18.jsonl"
NEAR_KM = 10.0
MLY_THUMB_MB = 0.5  # 2048 px 썸네일 1장 짐작 (재 보지 않음)


def load_split(path: Path = SPLIT_FILE) -> dict[str, str]:
    with open(path, encoding="utf-8", newline="") as f:
        return {r["group_id"]: r["split"] for r in csv.DictReader(f)}


def conflicts(rec: dict, groups: list[dict], split: dict[str, str], km: float = NEAR_KM) -> list[str]:
    """이 사진의 쪽과 다른 쪽 묶음 중, 봉우리가 촬영 위치에서 km 안에 있는 묶음 ID."""
    mine = split.get(rec["group"])
    out = []
    for g in groups:
        if split.get(g["id"]) == mine:
            continue
        if any(C.haversine_km(rec["lat"], rec["lon"], m["lat"], m["lon"]) <= km for m in g["members"]):
            out.append(g["id"])
    return out


def _stable(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def annotate(rows: list[dict], groups: list[dict], split: dict[str, str]) -> list[dict]:
    """split, conflict, usable(쪽에서 쓸 수 있는지)를 붙입니다."""
    out = []
    for r in rows:
        r = dict(r)
        r["split"] = split.get(r["group"], "train")
        r["conflict"] = conflicts(r, groups, split)
        if r["split"] == "eval":
            r["usable"] = True                       # 평가는 BY-SA도 씀
        else:
            r["usable"] = r.get("use") == "train_ok"  # 학습, 검증은 BY-SA 못 씀 (D-016)
        out.append(r)
    return out


def select(rows: list[dict], n: int | None, per_group: int | None, per_uploader: int | None,
           prefer_heading: bool = True, key_uploader: str = "uploader") -> list[dict]:
    """묶음을 돌아가며 고릅니다. 방향 표시가 있는 사진 먼저, 그다음은 정해진 해시 순서(무작위처럼, 늘 같음)."""
    by_group: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_group[r["group"]].append(r)
    for g in by_group:
        by_group[g].sort(key=lambda r: (not (prefer_heading and (r.get("heading_tag") or r.get("compass") is not None)),
                                        _stable(str(r.get("pageid") or r.get("id")))))
    picked: list[dict] = []
    taken_g: Counter = Counter()
    taken_u: Counter = Counter()
    idx = {g: 0 for g in by_group}
    while n is None or len(picked) < n:
        progressed = False
        for g in sorted(by_group):
            if n is not None and len(picked) >= n:
                break
            if per_group is not None and taken_g[g] >= per_group:
                continue
            lst = by_group[g]
            while idx[g] < len(lst):
                r = lst[idx[g]]
                idx[g] += 1
                u = (g, r.get(key_uploader))
                if per_uploader is not None and taken_u[u] >= per_uploader:
                    continue
                picked.append(r)
                taken_g[g] += 1
                taken_u[u] += 1
                progressed = True
                break
        if not progressed:
            break
    return picked


def select_mly(rows: list[dict], per_sequence: int, n: int | None = None) -> list[dict]:
    """한 줄(sequence)에서 고르게 떨어진 per_sequence장. 이어 찍은 거의 같은 사진을 피함."""
    by_seq: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_seq[r.get("sequence") or r["id"]].append(r)
    picked = []
    for seq in sorted(by_seq, key=_stable):
        lst = sorted(by_seq[seq], key=lambda r: r["id"])
        k = min(per_sequence, len(lst))
        step = len(lst) / k
        picked += [lst[int(i * step)] for i in range(k)]
    if n is not None:
        picked = sorted(picked, key=lambda r: _stable(r["id"]))[:n]
    return picked


OPTIONS = {
    # 이름: (학습 장수, 학습 묶음당 상한, 학습 올린 사람당 상한, 검증 장수, 평가 올린 사람당 상한, 평가 장수, Mapillary 줄당, Mapillary 장수)
    "A_basic": dict(n_train=300, train_per_group=90, train_per_uploader=15, n_val=None,
                    eval_per_uploader=25, n_eval=None, mly_per_seq=5, n_mly=None),
    "B_small": dict(n_train=150, train_per_group=40, train_per_uploader=10, n_val=30,
                    eval_per_uploader=15, n_eval=120, mly_per_seq=3, n_mly=None),
    "C_all": dict(n_train=None, train_per_group=None, train_per_uploader=None, n_val=None,
                  eval_per_uploader=None, n_eval=None, mly_per_seq=10_000, n_mly=None),
}


def plan(wiki: list[dict], mly: list[dict], groups: list[dict], split: dict[str, str], opt: dict) -> dict:
    scene = [r for r in wiki if not r.get("nonscene_flag")]
    ann = annotate(scene, groups, split)
    ok = [r for r in ann if r["usable"] and not r["conflict"]]
    train = select([r for r in ok if r["split"] == "train"], opt["n_train"], opt["train_per_group"],
                   opt["train_per_uploader"])
    val = select([r for r in ok if r["split"] == "val"], opt["n_val"], None, None)
    ev = select([r for r in ok if r["split"] == "eval"], opt["n_eval"], None, opt["eval_per_uploader"])
    mann = annotate(mly, groups, split)
    mok = [r for r in mann if r["split"] == "eval" and not r["conflict"]]
    mpick = select_mly(mok, opt["mly_per_seq"], opt["n_mly"])
    wbytes = lambda rs: sum(r.get("est_thumb_bytes") or 0 for r in rs)  # noqa: E731
    return {
        "train": train, "val": val, "eval": ev, "mly": mpick,
        "count": {"train": len(train), "val": len(val), "eval": len(ev), "mly": len(mpick)},
        "mb": {"train": wbytes(train) / 1e6, "val": wbytes(val) / 1e6, "eval": wbytes(ev) / 1e6,
               "mly": len(mpick) * MLY_THUMB_MB},
    }


def conflict_table(wiki: list[dict], mly: list[dict], groups: list[dict], split: dict[str, str]) -> dict:
    """묶음별: 쓸 수 있는 장수, 10 km 규칙으로 빠질 수 있는 장수(최대), BY-SA라 못 쓰는 장수."""
    out: dict[str, Counter] = defaultdict(Counter)
    for r in annotate([r for r in wiki if not r.get("nonscene_flag")], groups, split):
        c = out[r["group"]]
        if not r["usable"]:
            c["wiki_bysa_unused"] += 1
        elif r["conflict"]:
            c["wiki_10km_risk"] += 1
        else:
            c["wiki_ok"] += 1
    for r in annotate(mly, groups, split):
        out[r["group"]]["mly_10km_risk" if r["conflict"] else "mly_ok"] += 1
    return {g: dict(v) for g, v in sorted(out.items())}


def main(argv: list[str] | None = None) -> int:
    wiki = [json.loads(l) for l in WIKI_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    mly = [json.loads(l) for l in MLY_FILE.read_text(encoding="utf-8").splitlines() if l.strip()] \
        if MLY_FILE.exists() else []
    groups, _ = C.resolve_groups(C._load_peaks())
    split = load_split()
    names = {g["id"]: g["name"] for g in groups}
    print("묶음별 (쪽, 위키 쓸 수 있음 / 10 km 규칙 최대 / BY-SA 못 씀, Mapillary 쓸 수 있음 / 10 km)")
    for g, v in conflict_table(wiki, mly, groups, split).items():
        print(g, names[g], split.get(g), v)
    result = {}
    for name, opt in OPTIONS.items():
        p = plan(wiki, mly, groups, split, opt)
        result[name] = {"count": p["count"], "mb": {k: round(v) for k, v in p["mb"].items()},
                        "train_by_group": dict(Counter(r["group"] for r in p["train"])),
                        "eval_by_group": dict(Counter(r["group"] for r in p["eval"])),
                        "mly_by_group": dict(Counter(r["group"] for r in p["mly"])),
                        "train_license": dict(Counter(r["license"] for r in p["train"])),
                        "eval_license": dict(Counter(r["license"] for r in p["eval"])),
                        "train_heading": sum(1 for r in p["train"] if r.get("heading_tag")),
                        "eval_heading": sum(1 for r in p["eval"] if r.get("heading_tag")),
                        "train_winter": sum(1 for r in p["train"] if r.get("month") in (12, 1, 2)),
                        "eval_winter": sum(1 for r in p["eval"] if r.get("month") in (12, 1, 2))}
        print(name, json.dumps(result[name], ensure_ascii=False))
        sel = [{"source": "wikimedia", "pageid": r["pageid"], "group": r["group"], "split": r["split"]}
               for part in ("train", "val", "eval") for r in p[part]]
        sel += [{"source": "mapillary", "id": r["id"], "group": r["group"], "split": "eval"} for r in p["mly"]]
        C._write_jsonl(C.OUT_DIR / f"download_plan_{name}.jsonl", sel)
    (C.OUT_DIR / "download_plan_summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
