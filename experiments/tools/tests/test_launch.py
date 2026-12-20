"""launch.ps1 / launch.py 시험: 시작, 거부, 시간 초과 (M0-9 완료 조건). GPU를 쓰지 않습니다."""

from __future__ import annotations

import hashlib
import json
import os
import time

import pytest

import runtools as rt

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows 노트북용 도구")


def _approval_cells(sb):
    return [r["승인 기록"] for r in rt.read_queue(sb.queue_path)]


# ---------------------------------------------------------------- 시작
def test_start_runs_detached_and_records_done(sandbox):
    sandbox.queue(("E005", "승인"))
    sandbox.spec("E005", seconds=1.5)
    before_approval = _approval_cells(sandbox)
    p = sandbox.launch("E005")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "시작함: E005" in p.stdout
    st = sandbox.status("E005")
    assert st["state"] == "running" and st["train_pid"] and st["pid"]
    assert rt.queue_state("E005", sandbox.queue_path) == "실행 중"
    st = sandbox.wait_state("E005")
    assert st["state"] == "done" and st["exit_code"] == 0 and st["ended"]
    assert all(c["ok"] for c in st["checks"]) and len(st["checks"]) == 6
    assert rt.queue_state("E005", sandbox.queue_path) == "완료"
    assert _approval_cells(sandbox) == before_approval          # 승인 기록 칸은 그대로
    log = (sandbox.run_dir("E005") / "train.log").read_text(encoding="utf-8")
    assert "fake train start E005" in log and "fake train end" in log
    assert (sandbox.run_dir("E005") / "metrics.json").exists()


def test_start_via_powershell_wrapper(sandbox):
    sandbox.queue(("E006", "승인"))
    sandbox.spec("E006", seconds=0.5)
    p = sandbox.launch("E006", via_ps1=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "시작함: E006" in p.stdout                     # 한글이 깨지지 않음
    assert sandbox.wait_state("E006")["state"] == "done"


def test_nonzero_exit_recorded_as_failed(sandbox):
    sandbox.queue(("E007", "승인"))
    sandbox.spec("E007", seconds=0.2, exit_code=4)
    assert sandbox.launch("E007").returncode == 0
    st = sandbox.wait_state("E007")
    assert st["state"] == "failed" and st["exit_code"] == 4
    assert rt.queue_state("E007", sandbox.queue_path) == "실패"


# ---------------------------------------------------------------- 시간 초과
def test_timeout_kills_training_and_records(sandbox):
    sandbox.queue(("E008", "승인"))
    sandbox.spec("E008", seconds=120, timeout_sec=2)
    assert sandbox.launch("E008").returncode == 0
    st = sandbox.wait_state("E008", limit=40)
    assert st["state"] == "timeout"
    assert "제한 시간" in st["reason"]
    assert 2 <= st["elapsed_sec"] < 30
    assert rt.queue_state("E008", sandbox.queue_path) == "시간 초과"
    fake_pid = int((sandbox.run_dir("E008") / "fake_pid.txt").read_text())
    assert not rt.pid_alive(fake_pid)                      # 학습 프로세스가 실제로 끝남
    assert not rt.pid_alive(st["train_pid"])
    hb = sandbox.run_dir("E008") / "heartbeat.txt"
    t1 = hb.read_text()
    time.sleep(0.6)
    assert hb.read_text() == t1                            # 더는 쓰지 않음
    assert not (sandbox.run_dir("E008") / "metrics.json").exists()


# ---------------------------------------------------------------- 거부
def _assert_refused(sb, p, exp_id, word):
    assert p.returncode == 3, p.stdout + p.stderr
    assert "거부:" in p.stdout and word in p.stdout, p.stdout
    assert sb.status(exp_id) is None                       # 아무것도 시작하지 않음


@pytest.mark.parametrize("state", ["제안", "실행 중", "완료", "취소"])
def test_refuse_not_approved(sandbox, state):
    sandbox.queue(("E010", state))
    sandbox.spec("E010")
    before = sandbox.queue_path.read_bytes()
    _assert_refused(sandbox, sandbox.launch("E010"), "E010", "1 승인")
    assert sandbox.queue_path.read_bytes() == before


def test_refuse_unknown_id_and_bad_format(sandbox):
    sandbox.queue(("E010", "승인"))
    p = sandbox.launch("E099")
    assert p.returncode == 3 and "queue.md에 E099가 없음" in p.stdout
    p = sandbox.launch("E10; rm")
    assert p.returncode == 3 and "형식" in p.stdout


def test_refuse_not_approved_via_powershell(sandbox):
    sandbox.queue(("E011", "제안"))
    sandbox.spec("E011")
    p = sandbox.launch("E011", via_ps1=True)
    _assert_refused(sandbox, p, "E011", "1 승인")


def test_refuse_eval_overlap(sandbox, tmp_path):
    f = tmp_path / "photo.jpg"
    f.write_bytes(b"pretend this is an eval photo")
    sandbox.eval_hashes([hashlib.sha256(f.read_bytes()).hexdigest()])
    sandbox.queue(("E012", "승인"))
    sandbox.spec("E012", train_files=[f])
    p = sandbox.launch("E012")
    _assert_refused(sandbox, p, "E012", "4 평가셋 겹침")
    assert "종료 코드 2" in p.stdout and "겹침" in p.stdout
    assert rt.queue_state("E012", sandbox.queue_path) == "승인"


def test_refuse_eval_overlap_by_photo_id_prefix(sandbox, tmp_path):
    pid = hashlib.sha256(b"original").hexdigest()
    f = tmp_path / f"{pid}_512.jpg"                        # 줄인 사진
    f.write_bytes(b"resized bytes differ")
    sandbox.eval_hashes([pid])
    sandbox.queue(("E013", "승인"))
    sandbox.spec("E013", train_files=[f])
    _assert_refused(sandbox, sandbox.launch("E013"), "E013", "4 평가셋 겹침")


def test_refuse_broken_eval_hash_list(sandbox):
    sandbox.eval_hashes(["a" * 64], count=5)               # count 불일치 = 형식 오류
    sandbox.queue(("E014", "승인"))
    sandbox.spec("E014")
    p = sandbox.launch("E014")
    _assert_refused(sandbox, p, "E014", "4 평가셋 겹침")
    assert "종료 코드 1" in p.stdout


def test_overlap_passes_with_clean_train_files(sandbox, tmp_path):
    f = tmp_path / "train_ok.jpg"
    f.write_bytes(b"training photo")
    sandbox.eval_hashes([hashlib.sha256(b"something else").hexdigest()])
    sandbox.queue(("E015", "승인"))
    sandbox.spec("E015", seconds=0.2, train_files=[f])
    p = sandbox.launch("E015")
    assert p.returncode == 0, p.stdout
    assert "[통과] 4 평가셋 겹침: 통과: 학습 파일 1개" in p.stdout
    sandbox.wait_state("E015")


def test_refuse_when_another_run_active(sandbox):
    sandbox.queue(("E016", "승인"), ("E017", "승인"))
    sandbox.spec("E016", seconds=60)
    sandbox.spec("E017")
    assert sandbox.launch("E016").returncode == 0
    p = sandbox.launch("E017")
    _assert_refused(sandbox, p, "E017", "다른 실험이 돌고 있음: E016")
    assert rt.queue_state("E017", sandbox.queue_path) == "승인"


def test_stale_running_record_does_not_block(sandbox):
    """running 기록인데 프로세스가 없으면(재부팅 등) 막지 않음. night_status가 따로 알림."""
    sandbox.queue(("E018", "승인"))
    d = sandbox.run_dir("E000")
    d.mkdir(parents=True)
    rt.write_status(d, {"state": "running", "started": "2026-01-01 00:00:00", "pid": 999999,
                        "train_pid": 999998})
    sandbox.spec("E018", seconds=0.2)
    assert sandbox.launch("E018").returncode == 0
    sandbox.wait_state("E018")


def test_refuse_when_gpu_busy(sandbox):
    sandbox.set_gpu(busy=True)
    sandbox.queue(("E019", "승인"))
    sandbox.spec("E019")
    p = sandbox.launch("E019")
    _assert_refused(sandbox, p, "E019", "GPU를 쓰는 프로세스가 있음")


def test_refuse_when_gpu_unknown(sandbox):
    sandbox.set_gpu(missing=True)
    sandbox.queue(("E020", "승인"))
    sandbox.spec("E020")
    _assert_refused(sandbox, sandbox.launch("E020"), "E020", "GPU 상태를 확인할 수 없음")


@pytest.mark.parametrize("power,word", [("battery", "배터리"), ("unknown", "알 수 없음")])
def test_refuse_on_battery(sandbox, monkeypatch, power, word):
    monkeypatch.setenv("SANGEURIME_POWER", power)
    sandbox.queue(("E021", "승인"))
    sandbox.spec("E021")
    _assert_refused(sandbox, sandbox.launch("E021"), "E021", word)


def test_refuse_already_started(sandbox):
    sandbox.queue(("E022", "승인"))
    sandbox.spec("E022")
    rt.write_status(sandbox.run_dir("E022"), {"state": "failed"})
    p = sandbox.launch("E022")
    assert p.returncode == 3 and "이미 시작한 적 있음" in p.stdout
    assert sandbox.status("E022") == {"state": "failed"}


@pytest.mark.parametrize("bad", [
    {"module": "os.system"},                    # ml. 밖 모듈
    {"module": "ml.fake_train; del"},
    {"timeout_sec": 0},
    {"timeout_sec": 13 * 3600},
    {"train_list": "nope.txt"},
])
def test_refuse_bad_spec(sandbox, bad):
    sandbox.queue(("E023", "승인"))
    sandbox.spec("E023", **bad)
    _assert_refused(sandbox, sandbox.launch("E023"), "E023", "[거부] 명세")


def test_refuse_missing_spec(sandbox):
    sandbox.queue(("E024", "승인"))
    _assert_refused(sandbox, sandbox.launch("E024"), "E024", "launch.json")


def test_refuse_while_lock_held(sandbox):
    sandbox.queue(("E025", "승인"))
    sandbox.spec("E025")
    (sandbox.root / "experiments" / "runs" / ".launch.lock").write_text("1")
    p = sandbox.launch("E025")
    assert p.returncode == 3 and "다른 launch" in p.stdout
    assert sandbox.status("E025") is None


# ---------------------------------------------------------------- 대기열 쓰기
def test_tool_never_writes_approval(sandbox):
    sandbox.queue(("E030", "제안"))
    with pytest.raises(ValueError):
        rt.set_queue_state("E030", "승인", ("제안",), sandbox.queue_path)
    assert not rt.set_queue_state("E030", "실행 중", ("승인",), sandbox.queue_path)
    assert rt.queue_state("E030", sandbox.queue_path) == "제안"


def test_queue_update_keeps_other_rows(sandbox):
    sandbox.queue(("E031", "승인"), ("E032", "제안"))
    assert rt.set_queue_state("E031", "실행 중", ("승인",), sandbox.queue_path)
    rows = rt.read_queue(sandbox.queue_path)
    assert [(r["ID"], r["상태"], r["승인 기록"]) for r in rows] == [
        ("E031", "실행 중", "시험 기록 E031"), ("E032", "제안", "시험 기록 E032")]


def test_real_queue_parses():
    rows = rt.read_queue(rt.REPO / "experiments" / "queue.md")
    assert rows and all(r["ID"].startswith("E") for r in rows)
    json.dumps(rows, ensure_ascii=False)
