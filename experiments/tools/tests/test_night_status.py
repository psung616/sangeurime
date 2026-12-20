"""night_status.py 시험: 읽기만 하는지, GPU/대기열/지난 실행을 맞게 보여 주는지."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys

import pytest

import night_status
import runtools as rt
from conftest import REPO, TOOLS

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows 노트북용 도구")


def _tree_digest(root):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_reports_free_gpu_and_next_approved(sandbox):
    sandbox.queue(("E001", "완료"), ("E002", "승인"), ("E003", "승인"), ("E004", "제안"))
    sandbox.run_dir("E001").mkdir(parents=True)
    rt.write_status(sandbox.run_dir("E001"), {"state": "done", "started": "2026-12-01 01:00:00",
                                              "ended": "2026-12-01 02:00:00"})
    before = _tree_digest(sandbox.root)
    lines, info = night_status.report()
    text = "\n".join(lines)
    assert "GPU: 비어 있음 (Fake GPU" in text
    assert "전원: 연결됨" in text
    assert "승인(시작 대기): E002, E003" in text
    assert "E001: done" in text
    assert info["next"].startswith("시작 가능: E002")      # 맨 위 하나만
    assert _tree_digest(sandbox.root) == before             # 아무 파일도 안 바꿈


def test_reports_busy_gpu(sandbox):
    sandbox.set_gpu(busy=True)
    sandbox.queue(("E002", "승인"))
    lines, info = night_status.report()
    assert info["gpu_free"] is False
    assert "GPU: 사용 중" in "\n".join(lines)
    assert info["next"].startswith("시작 안 함")


def test_reports_active_and_stale_runs(sandbox):
    sandbox.queue(("E002", "실행 중"), ("E003", "승인"))
    d2, d1 = sandbox.run_dir("E002"), sandbox.run_dir("E001")
    d2.mkdir(parents=True)
    d1.mkdir(parents=True)
    rt.write_status(d2, {"state": "running", "started": "2026-12-20 01:00:00",
                         "pid": os.getpid(), "deadline": "2026-12-20 06:00:00"})
    rt.write_status(d1, {"state": "running", "started": "2026-12-19 01:00:00",
                         "pid": 999999, "train_pid": 999998})
    lines, info = night_status.report()
    text = "\n".join(lines)
    assert info["active"] == ["E002"] and info["stale"] == ["E001"]
    assert "비정상 종료 의심" in text
    assert info["next"].startswith("기다림: E002")


def test_cli_runs_with_plain_command_shape(sandbox):
    """밤샘 허용 목록의 명령 형태 그대로 (python experiments/tools/night_status.py)."""
    sandbox.queue(("E002", "승인"))
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "experiments/tools/night_status.py"], cwd=REPO, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    assert "다음: 시작 가능: E002" in p.stdout
    assert (TOOLS / "night_status.py").exists()
