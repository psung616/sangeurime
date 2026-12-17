"""평가셋 해시 목록 읽기와 학습 목록 겹침 검사.

학습 스크립트(그리고 experiments/tools/launch.ps1)는 시작할 때 이 검사를 부르고,
겹치면 멈춥니다 (CLAUDE.md 원칙 1). 형식은 eval/README.md 3절.

    eval_ids = load_eval_hashes("eval/hashes")       # 모든 판의 목록을 합침
    assert_no_overlap(train_files, eval_ids)          # 겹치면 OverlapError

명령줄:
    python -m eval.overlap --train-list <학습 파일 목록.txt> [--hashes eval/hashes]
        [--groups <학습 산 묶음 목록.txt>] [--split-table eval/mountain_split.csv]
    종료 코드: 0 통과, 2 겹침, 1 목록 형식 오류

표준 라이브러리만 씁니다. 출력에는 겹친 개수와 photo_id 앞 12자만 보입니다.
"""

from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path
from typing import Iterable

HASH_LIST_GLOB = "eval_v*.txt"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_LEAD_ID = re.compile(r"^([0-9a-f]{64})(?:$|[_.\-])")


class OverlapError(RuntimeError):
    """학습 쪽에 평가셋 사진이나 평가 산 묶음이 섞여 있음."""


class HashListError(ValueError):
    """해시 목록 형식이 잘못됨. 겹침 검사를 못 하므로 학습을 멈춰야 함."""


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def read_hash_list(path: str | Path) -> tuple[dict[str, str], set[str]]:
    """해시 목록 한 판을 읽습니다. (머리 정보, 해시 집합).

    형식이 조금이라도 틀리면 HashListError (조용히 넘어가지 않음).
    """
    header: dict[str, str] = {}
    hashes: set[str] = set()
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line[1:].strip()
                if ":" in body:
                    k, v = body.split(":", 1)
                    header[k.strip()] = v.strip()
                continue
            if not _HEX64.match(line):
                raise HashListError(f"{Path(path).name} {n}번째 줄: SHA-256 소문자 64자가 아님")
            if line in hashes:
                raise HashListError(f"{Path(path).name} {n}번째 줄: 같은 해시가 두 번 있음")
            hashes.add(line)
    for key in ("version", "count"):
        if key not in header:
            raise HashListError(f"{Path(path).name}: 머리줄 '# {key}:'가 없음")
    if header["count"] != str(len(hashes)):
        raise HashListError(
            f"{Path(path).name}: count {header['count']}와 실제 줄 수 {len(hashes)}가 다름")
    return header, hashes


def load_eval_hashes(hashes_dir: str | Path) -> set[str]:
    """폴더의 모든 판(eval_v1.txt, eval_v2.txt, ...)을 합칩니다.

    예전 판에 있던 사진도 학습에 쓰지 않습니다. 목록이 없으면 빈 집합(평가셋 없음).
    """
    d = Path(hashes_dir)
    all_ids: set[str] = set()
    if not d.exists():
        return all_ids
    for p in sorted(d.glob(HASH_LIST_GLOB)):
        all_ids |= read_hash_list(p)[1]
    return all_ids


def ids_for_file(path: str | Path) -> set[str]:
    """학습 파일 하나가 가리키는 photo_id들.

    - 파일 바이트의 SHA-256 (원본을 그대로 쓴 경우)
    - 파일 이름 앞 64자 photo_id (줄이거나 잘라 만든 파일: `<photo_id>_512.jpg`)
    """
    p = Path(path)
    ids = {sha256_file(p)}
    m = _LEAD_ID.match(p.name.lower())
    if m:
        ids.add(m.group(1))
    return ids


def find_overlap(train_ids: Iterable[str], eval_ids: set[str]) -> list[str]:
    return sorted({i.strip().lower() for i in train_ids} & eval_ids)


def assert_no_overlap(train_files: Iterable[str | Path], eval_ids: set[str]) -> int:
    """학습 파일들을 검사. 통과하면 검사한 파일 수를 돌려주고, 겹치면 OverlapError."""
    hits: set[str] = set()
    n = 0
    for f in train_files:
        n += 1
        hits |= ids_for_file(f) & eval_ids
    if hits:
        shown = ", ".join(h[:12] for h in sorted(hits)[:5])
        raise OverlapError(f"학습 파일 중 평가셋 사진 {len(hits)}장이 겹침 (예: {shown})")
    return n


def read_split_table(path: str | Path) -> dict[str, str]:
    """eval/mountain_split.csv → {산 묶음 ID: train/val/eval}."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        table = {}
        for row in csv.DictReader(f):
            g, s = (row.get("group_id") or "").strip(), (row.get("split") or "").strip()
            if s not in ("train", "val", "eval"):
                raise HashListError(f"산 묶음 {g!r}의 split 값이 잘못됨: {s!r}")
            if g in table:
                raise HashListError(f"산 묶음 {g!r}가 두 번 있음")
            table[g] = s
        return table


def assert_groups_ok(train_groups: Iterable[str], split_table: dict[str, str],
                     allowed: tuple[str, ...] = ("train",)) -> None:
    """학습에 쓰는 산 묶음이 모두 allowed 쪽에 배정됐는지 검사.

    배정되지 않은 산 묶음도 거부합니다 (먼저 theo가 배정해야 함).
    """
    bad = sorted({g for g in train_groups if split_table.get(g) not in allowed})
    if bad:
        raise OverlapError(f"학습 쪽이 아닌(또는 배정 안 된) 산 묶음: {bad}")


def _read_lines(path: str | Path) -> list[str]:
    with open(path, encoding="utf-8-sig") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="평가셋 겹침 검사")
    ap.add_argument("--train-list", required=True, help="학습 파일 경로를 한 줄에 하나씩 적은 파일")
    ap.add_argument("--hashes", default=str(Path(__file__).parent / "hashes"))
    ap.add_argument("--groups", help="학습에 쓰는 산 묶음 ID 목록 파일 (선택)")
    ap.add_argument("--split-table", default=str(Path(__file__).parent / "mountain_split.csv"))
    a = ap.parse_args(argv)
    try:
        eval_ids = load_eval_hashes(a.hashes)
        n = assert_no_overlap(_read_lines(a.train_list), eval_ids)
        if a.groups:
            assert_groups_ok(_read_lines(a.groups), read_split_table(a.split_table))
    except OverlapError as e:
        print(f"거부: {e}")
        return 2
    except (HashListError, OSError) as e:
        print(f"검사 실패(학습 멈춤): {e}")
        return 1
    print(f"통과: 학습 파일 {n}개, 평가셋 해시 {len(eval_ids)}개와 겹침 없음")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
