"""받은 뒤 정리: 출처 목록, 위치 파일, 출처 표시 파일, 평가 해시 목록, 얼굴 선별, 확인용 접촉 시트.

    .venv/Scripts/python -m pipeline.after_download

- 출처 목록 data/manifest/photos.csv (좌표 없음, git 제외), 위치 data/private/locations.csv (좌표, git 제외)
- 출처 표시 pipeline/attribution/web_photos.csv (D-019, 출처 칸만, git에 올림)
- 평가 해시 eval/hashes/eval_v1.txt: 평가 묶음에서 받은 사진 전부 (확인 대기 사진 포함. 학습에 새지 않게 하는 목록이므로)
- 얼굴 선별(D-021): OpenCV YuNet. 얼굴이 걸린 사진, 도로·사람이 찍혔을 법한 사진은 face_check=unchecked,
  split=inbox(보류)로 두고 대표님 확인용 접촉 시트를 data/review/ 에 만듭니다
- 화면에는 묶음 이름과 개수만 씁니다
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from pipeline import candidates as C
from pipeline import manifest as M

DATA = C.DATA
STATE_FILE = DATA / "pipeline" / "download_state.jsonl"
PLAN_FILE = C.OUT_DIR / "download_plan_A_basic.jsonl"
WIKI_FILE = C.OUT_DIR / "wikimedia_2026-12-18.jsonl"
MLY_FILE = C.OUT_DIR / "mapillary_c01_c03_c10_c11_2026-12-18.jsonl"
MANIFEST = DATA / "manifest" / "photos.csv"
LOCATIONS = DATA / "private" / "locations.csv"
CHECKS = DATA / "pipeline" / "checks.jsonl"
REVIEW_DIR = DATA / "review" / "face_road_2026-12-18"
HASH_DIR = C.ROOT / "eval" / "hashes"
YUNET = DATA / "models" / "yunet" / "face_detection_yunet_2026may.onnx"
FACE_SCORE = 0.6          # 놓치지 않게 낮게 (사람이 확인함)

# 도로, 차, 사람이 찍혔을 법한 분류 (번호판, 얼굴 확인용)
_ROAD_PEOPLE = re.compile(
    r"\broad|street|highway|car\b|cars\b|vehicle|bus\b|buses|truck|parking|traffic|motorcycle|taxi|"
    r"people|person|hiker|tourist|crowd|festival|portrait|men\b|women|child|soldier|police|protest|"
    r"도로|거리|자동차|사람|등산객", re.IGNORECASE)


def detect_faces(path: Path, detector=None) -> list[dict]:
    """YuNet 얼굴 검출. [{'score', 'box': [x, y, w, h]}] (사진 화소 기준)."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return [{"score": -1.0, "box": [0, 0, 0, 0], "error": "read"}]
    h, w = img.shape[:2]
    if detector is None:
        detector = cv2.FaceDetectorYN.create(str(YUNET), "", (w, h), FACE_SCORE, 0.3, 5000)
    detector.setInputSize((w, h))
    _, faces = detector.detect(img)
    out = []
    if faces is not None:
        for f in faces:
            out.append({"score": round(float(f[-1]), 3), "box": [int(v) for v in f[:4]]})
    return out


def road_people_flag(rec: dict) -> bool:
    if rec.get("source") == "mapillary":
        return True                       # 도로 사진: 번호판은 사람이 봄 (D-021)
    return any(_ROAD_PEOPLE.search(c) for c in rec.get("categories") or [])


def wiki_source_url(title: str) -> str:
    return M.sanitize_source_url("wikimedia", "https://commons.wikimedia.org/wiki/" + title.replace(" ", "_"))


def license_url(lic: str) -> str:
    return M._LICENSE_URL_PREFIX[lic][0]


def _check(row: dict) -> list[str]:
    """출처 목록 검사 + 출처 표시 칸 검사(저작자에 이메일, 좌표 등)."""
    return M.validate_row(row) + M.validate_attribution_row({k: row[k] for k in M.ATTRIBUTION_COLUMNS})


def build_rows(state: list[dict], wiki: dict[int, dict], mly: dict[str, dict], faces: dict[str, list],
               ) -> tuple[list[dict], list[dict], list[dict], list[str]]:
    """(출처 목록 줄, 위치 줄, 확인할 사진, 건너뛴 이유)."""
    rows, locs, review, skipped = [], [], [], []
    seen: set[str] = set()
    for s in state:
        pid = s["photo_id"]
        if pid in seen:
            skipped.append(f"{s['key']}: 같은 사진(photo_id 중복)")
            continue
        seen.add(pid)
        if s["source"] == "wikimedia":
            rec = wiki[int(s["key"].split(":", 1)[1])]
            src_url = wiki_source_url(rec["title"])
            author = rec.get("artist") or rec.get("uploader") or ""
            loc_source, captured = "wikimedia_template", rec.get("date_original") or ""
        else:
            rec = mly[s["key"].split(":", 1)[1]]
            src_url = M.sanitize_source_url("mapillary", f"https://www.mapillary.com/app/?pKey={rec['id']}")
            author = rec.get("creator") or ""
            loc_source, captured = "mapillary_computed", ""
        lic = rec["license"]
        f = faces.get(pid) or []
        flagged = road_people_flag(rec)
        reasons = []
        if f:
            reasons.append(f"얼굴 검출 {len(f)}개")
        if flagged:
            reasons.append("도로/사람 가능")
        row = {
            "photo_id": pid, "source": s["source"], "source_url": src_url, "author": author,
            "license": lic, "license_url": license_url(lic), "retrieved": s["retrieved"], "modified": "no",
            "use": M.decide_use(lic),
            "face_check": "unchecked" if reasons else "clear",
            "mountain_group": s["group"],
            "split": "inbox" if reasons else s["split"],
            "note": (f"계획 {s['split']}; " + ", ".join(reasons) + ", 대표님 확인 대기") if reasons else "",
        }
        errs = _check(row)
        if errs and row["author"] != (rec.get("uploader") or row["author"]):
            row["author"] = rec.get("uploader") or ""      # 저작자 칸이 검사에 걸리면 올린 사람 이름으로
            errs = _check(row)
        if errs:
            skipped.append(f"{s['key']}: {errs}")
            continue
        rows.append(row)
        locs.append({"photo_id": pid, "lat": rec["lat"], "lon": rec["lon"], "alt_m": "", "accuracy_m": "",
                     "loc_source": loc_source, "captured_at": captured})
        if reasons:
            review.append({"photo_id": pid, "path": s["path"], "reasons": reasons, "faces": f,
                           "planned_split": s["split"], "group": s["group"]})
    return rows, locs, review, skipped


def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_hash_list(path: Path, ids: list[str], groups: list[str], today: str) -> None:
    ids = sorted(set(ids))
    lines = ["# sangeurime eval hash list", "# version: 1", f"# frozen: {today}",
             "# approved_by: ceo (묶음 D-022, D-023). 얼굴·도로 확인 대기 사진 포함",
             f"# groups: {', '.join(sorted(groups))}", f"# count: {len(ids)}"] + ids
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def contact_sheets(review: list[dict], out_dir: Path, cols: int = 4, rows_n: int = 4, tile: int = 360) -> list[Path]:
    """확인할 사진을 한 장에 16개씩. 얼굴 상자는 빨간 네모. 번호는 index.csv와 맞음."""
    from PIL import Image, ImageDraw
    out_dir.mkdir(parents=True, exist_ok=True)
    per = cols * rows_n
    paths, index = [], []
    for s in range(0, len(review), per):
        sheet = Image.new("RGB", (cols * tile, rows_n * (tile + 24)), "white")
        draw = ImageDraw.Draw(sheet)
        for i, item in enumerate(review[s:s + per]):
            n = s + i + 1
            with Image.open(item["path"]) as im:
                im = im.convert("RGB")
                sc = tile / max(im.size)
                small = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))))
                d = ImageDraw.Draw(small)
                for f in item["faces"]:
                    x, y, w, h = [v * sc for v in f["box"]]
                    d.rectangle([x, y, x + w, y + h], outline=(255, 0, 0), width=2)
            cx, cy = (i % cols) * tile, (i // cols) * (tile + 24)
            sheet.paste(small, (cx, cy))
            draw.text((cx + 4, cy + tile + 4), f"#{n} {', '.join(item['reasons'])}", fill=(0, 0, 0))
            index.append({"no": n, "sheet": f"sheet_{s // per + 1:02d}.jpg", "photo_id": item["photo_id"],
                          "reasons": "; ".join(item["reasons"]), "planned_split": item["planned_split"],
                          "group": item["group"], "decision": ""})
        p = out_dir / f"sheet_{s // per + 1:02d}.jpg"
        sheet.save(p, quality=85)
        paths.append(p)
    write_csv(out_dir / "index.csv", index, ["no", "sheet", "photo_id", "reasons", "planned_split", "group",
                                             "decision"])
    return paths


def main(argv: list[str] | None = None) -> int:
    import cv2

    today = datetime.now().strftime("%Y-%m-%d")
    if MANIFEST.exists() and "--force" not in (argv if argv is not None else sys.argv[1:]):
        # 출처 목록에는 그 뒤의 결정(D-025 제외 등)이 들어 있으므로 덮어쓰지 않음
        print("data/manifest/photos.csv가 이미 있어 멈춤 (다시 만들려면 --force, 그 뒤 결정은 다시 반영해야 함)")
        return 1
    state = [json.loads(l) for l in STATE_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    wiki = {r["pageid"]: r for r in map(json.loads, WIKI_FILE.read_text(encoding="utf-8").splitlines())}
    mly = {r["id"]: r for r in map(json.loads, MLY_FILE.read_text(encoding="utf-8").splitlines())}

    # 얼굴 선별
    det = cv2.FaceDetectorYN.create(str(YUNET), "", (320, 320), FACE_SCORE, 0.3, 5000)
    faces: dict[str, list] = {}
    if CHECKS.exists():  # 이미 검사한 사진은 다시 하지 않음
        for line in CHECKS.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("check") == "face_yunet" and r.get("threshold") == FACE_SCORE:
                faces[r["photo_id"]] = r["faces"]
    import time
    t0 = time.time()
    with open(CHECKS, "a", encoding="utf-8") as fck:
        for i, s in enumerate(state):
            if s["photo_id"] in faces:
                continue
            f = detect_faces(Path(s["path"]), det)
            faces[s["photo_id"]] = f
            fck.write(json.dumps({"photo_id": s["photo_id"], "check": "face_yunet", "date": today,
                                  "threshold": FACE_SCORE, "faces": f}) + "\n")
    face_sec = time.time() - t0

    rows, locs, review, skipped = build_rows(state, wiki, mly, faces)
    write_csv(MANIFEST, rows, M.COLUMNS)
    problems = M.validate_manifest(MANIFEST)
    write_csv(LOCATIONS, locs, ["photo_id", "lat", "lon", "alt_m", "accuracy_m", "loc_source", "captured_at"])
    n_attr = M.write_attribution(MANIFEST) if not problems else 0

    # 평가 해시: 평가 묶음에서 받은 사진 전부 (보류 포함)
    split_tab = {r["group_id"]: r["split"] for r in csv.DictReader(open(C.ROOT / "eval" / "mountain_split.csv",
                                                                         encoding="utf-8", newline=""))}
    eval_groups = sorted(g for g, s in split_tab.items() if s == "eval")
    eval_ids = [r["photo_id"] for r in rows if r["mountain_group"] in eval_groups]
    write_hash_list(HASH_DIR / "eval_v1.txt", eval_ids, eval_groups, today)

    # 학습, 검증 쪽 파일 목록 (보류 포함) → 겹침 검사
    train_files = [s["path"] for s in state if s["split"] in ("train", "val")]
    tl = DATA / "pipeline" / "train_val_files_2026-12-18.txt"
    tl.write_text("\n".join(train_files) + "\n", encoding="utf-8")

    # 얼굴 점수가 높은 사진부터 (대표님이 앞쪽을 먼저 보도록), 그다음 도로/사람
    review.sort(key=lambda r: -max([f["score"] for f in r["faces"]] or [0]))
    for old_sheet in REVIEW_DIR.glob("sheet_*.jpg"):
        old_sheet.unlink()
    sheets = contact_sheets(review, REVIEW_DIR)
    write_csv(DATA / "pipeline" / "review_face_road.csv",
              [{"photo_id": r["photo_id"], "reasons": "; ".join(r["reasons"]), "planned_split": r["planned_split"],
                "group": r["group"], "faces": len(r["faces"]),
                "max_score": max([f["score"] for f in r["faces"]] or [0])} for r in review],
              ["photo_id", "reasons", "planned_split", "group", "faces", "max_score"])

    summary = {
        "photos": len(rows), "skipped": skipped, "manifest_problems": len(problems),
        "attribution_rows": n_attr, "eval_hashes": len(set(eval_ids)), "train_val_files": len(train_files),
        "face_seconds": round(face_sec, 1),
        "by_source": dict(Counter(r["source"] for r in rows)),
        "by_split": dict(Counter(r["split"] for r in rows)),
        "planned_split": dict(Counter(s["split"] for s in state)),
        "by_license": dict(Counter(r["license"] for r in rows)),
        "by_use": dict(Counter(r["use"] for r in rows)),
        "by_group": dict(sorted(Counter(r["mountain_group"] for r in rows).items())),
        "face_hits": sum(1 for v in faces.values() if v),
        "face_hits_score_0_9": sum(1 for v in faces.values() if any(f["score"] >= 0.9 for f in v)),
        "review_total": len(review),
        "review_reasons": dict(Counter("; ".join(r["reasons"]) for r in review)),
        "review_by_planned_split": dict(Counter(r["planned_split"] for r in review)),
        "sheets": len(sheets),
        "bytes": sum(s["bytes"] for s in state),
    }
    (DATA / "pipeline" / "after_download_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                                                   encoding="utf-8")
    C.Progress().write(f"[after] 정리 끝: 사진 {len(rows)}장, 확인 대기 {len(review)}장, 얼굴 검출 {summary['face_hits']}장, "
                       f"평가 해시 {summary['eval_hashes']}개, 출처 표시 {n_attr}줄")
    print(json.dumps({k: v for k, v in summary.items() if k != "skipped"}, ensure_ascii=False, indent=1))
    print("건너뛴 것:", len(skipped))
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main())
