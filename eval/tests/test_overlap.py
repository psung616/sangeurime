"""평가셋 해시 목록 형식과 겹침 검사 (가짜 파일만 씀)."""

import hashlib

import pytest

from eval.overlap import (HashListError, OverlapError, assert_groups_ok, assert_no_overlap,
                          load_eval_hashes, main, read_hash_list, read_split_table)


def h(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_list(path, hashes, version="1", count=None):
    lines = ["# sangeurime eval hash list", f"# version: {version}",
             "# frozen: 2026-12-17", "# approved_by: ceo",
             f"# count: {len(hashes) if count is None else count}", *hashes]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def setup(tmp_path):
    hd = tmp_path / "hashes"
    hd.mkdir()
    ev = tmp_path / "eval_photo.jpg"
    ev.write_bytes(b"eval-photo-bytes")
    tr = tmp_path / "train_photo.jpg"
    tr.write_bytes(b"train-photo-bytes")
    write_list(hd / "eval_v1.txt", [h(b"eval-photo-bytes")])
    return tmp_path, hd, ev, tr


def test_read_hash_list(setup):
    _, hd, _, _ = setup
    header, ids = read_hash_list(hd / "eval_v1.txt")
    assert header["version"] == "1" and len(ids) == 1


def test_no_overlap_passes(setup):
    _, hd, _, tr = setup
    assert assert_no_overlap([tr], load_eval_hashes(hd)) == 1


def test_same_bytes_overlap(setup):
    tmp, hd, ev, tr = setup
    copy = tmp / "renamed_copy.jpg"
    copy.write_bytes(ev.read_bytes())          # 이름만 바꾼 복사본
    with pytest.raises(OverlapError):
        assert_no_overlap([tr, copy], load_eval_hashes(hd))


def test_derived_file_name_overlap(setup):
    tmp, hd, _, _ = setup
    small = tmp / f"{h(b'eval-photo-bytes')}_512.jpg"   # 줄인 파일: 바이트는 다르지만 이름에 photo_id
    small.write_bytes(b"resized")
    with pytest.raises(OverlapError):
        assert_no_overlap([small], load_eval_hashes(hd))


def test_old_versions_still_block(setup):
    tmp, hd, _, _ = setup
    old = tmp / "old.jpg"
    old.write_bytes(b"was-in-v1-only")
    write_list(hd / "eval_v1.txt", [h(b"was-in-v1-only")])
    write_list(hd / "eval_v2.txt", [h(b"eval-photo-bytes")], version="2")
    with pytest.raises(OverlapError):
        assert_no_overlap([old], load_eval_hashes(hd))


def test_empty_dir_means_no_eval_set(tmp_path):
    assert load_eval_hashes(tmp_path / "none") == set()


@pytest.mark.parametrize("bad", [
    ["NOT-A-HASH"],
    ["A" * 64],                 # 대문자
    ["a" * 64, "a" * 64],       # 중복
])
def test_bad_hash_list_fails_closed(tmp_path, bad):
    p = tmp_path / "eval_v1.txt"
    write_list(p, bad)
    with pytest.raises(HashListError):
        read_hash_list(p)


def test_count_mismatch_and_missing_header(tmp_path):
    p = tmp_path / "eval_v1.txt"
    write_list(p, ["a" * 64], count=2)
    with pytest.raises(HashListError):
        read_hash_list(p)
    p.write_text("a" * 64 + "\n", encoding="utf-8")
    with pytest.raises(HashListError):
        read_hash_list(p)


def test_groups(tmp_path):
    t = tmp_path / "mountain_split.csv"
    t.write_text("group_id,split,assigned,note\ng01,train,2026-12-17,\n"
                 "g02,eval,2026-12-17,\ng03,val,2026-12-17,\n", encoding="utf-8")
    table = read_split_table(t)
    assert_groups_ok(["g01"], table)
    assert_groups_ok(["g03"], table, allowed=("val",))
    for bad in (["g02"], ["g01", "g03"], ["g99"]):
        with pytest.raises(OverlapError):
            assert_groups_ok(bad, table)
    t.write_text("group_id,split\ng01,train\ng01,eval\n", encoding="utf-8")
    with pytest.raises(HashListError):
        read_split_table(t)


def test_cli_exit_codes(setup, capsys):
    tmp, hd, ev, tr = setup
    ok = tmp / "ok.txt"
    ok.write_text(f"{tr}\n", encoding="utf-8")
    bad = tmp / "bad.txt"
    bad.write_text(f"{tr}\n{ev}\n", encoding="utf-8")
    assert main(["--train-list", str(ok), "--hashes", str(hd)]) == 0
    assert main(["--train-list", str(bad), "--hashes", str(hd)]) == 2
    (hd / "eval_v3.txt").write_text("garbage\n", encoding="utf-8")
    assert main(["--train-list", str(ok), "--hashes", str(hd)]) == 1
