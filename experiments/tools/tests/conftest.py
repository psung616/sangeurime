"""launch / night_status 시험 준비: 임시 저장소를 만들고 환경 변수로 가리킵니다.

실제 queue.md, 실제 runs/, GPU는 건드리지 않습니다.
- SANGEURIME_ROOT: 임시 저장소 (queue.md, runs/, eval/hashes, ml/fake_train.py)
- SANGEURIME_NVIDIA_SMI: 가짜 nvidia-smi (.bat). 비어 있음/사용 중을 고름
- SANGEURIME_POWER: ac / battery
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))

import runtools as rt  # noqa: E402

QUEUE_HEAD = """# 실험 대기열 (시험용)

| ID | 가설 (바꾸는 것 하나) | 설정 파일 | 예상 시간 | 예상 VRAM | 상태 | 승인 기록 |
|---|---|---|---|---|---|---|
"""

FAKE_SMI = r"""@echo off
echo %* | findstr /C:"compute-apps" >nul
if errorlevel 1 goto gpu
{apps}
exit /b 0
:gpu
echo Fake GPU, 10 MiB, 6141 MiB, 0 %%
exit /b 0
"""


def _real_guard_files():
    return [REPO / "experiments" / "queue.md"] + sorted((REPO / "experiments" / "runs").rglob("status.json"))


def _digest(paths):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.exists()}


@pytest.fixture(scope="session", autouse=True)
def real_repo_untouched():
    """시험 전후로 실제 queue.md와 실제 status.json이 그대로인지 확인."""
    before = _digest(_real_guard_files())
    yield
    assert _digest(_real_guard_files()) == before, "시험이 실제 queue.md 또는 runs/를 바꿈"
    assert not (REPO / "experiments" / "runs" / ".launch.lock").exists()


class Sandbox:
    def __init__(self, root: Path, monkeypatch):
        self.root = root
        self.mp = monkeypatch
        (root / "experiments" / "runs").mkdir(parents=True)
        (root / "eval" / "hashes").mkdir(parents=True)
        (root / "eval" / "mountain_split.csv").write_text("group_id,split,assigned,note\n", encoding="utf-8")
        (root / "ml").mkdir()
        (root / "ml" / "__init__.py").write_text("", encoding="utf-8")
        shutil.copy(TOOLS / "tests" / "fake_train.py", root / "ml" / "fake_train.py")
        self.rows: list[tuple[str, str]] = []
        self.set_gpu(busy=False)
        monkeypatch.setenv("SANGEURIME_ROOT", str(root))
        monkeypatch.setenv("SANGEURIME_POWER", "ac")

    # 대기열
    def queue(self, *rows: tuple[str, str]):
        self.rows = list(rows)
        body = "".join(f"| {i} | 시험 | - | 1분 | 0 | {s} | 시험 기록 {i} |\n" for i, s in rows)
        self.queue_path.write_text(QUEUE_HEAD + body, encoding="utf-8")

    @property
    def queue_path(self) -> Path:
        return self.root / "experiments" / "queue.md"

    def run_dir(self, exp_id: str) -> Path:
        return self.root / "experiments" / "runs" / exp_id

    def spec(self, exp_id: str, seconds: float = 1.0, exit_code: int = 0, timeout_sec=60,
             train_files: list[Path] | None = None, **extra):
        d = self.run_dir(exp_id)
        d.mkdir(parents=True, exist_ok=True)
        tl = d / "train_files.txt"
        tl.write_text("".join(f"{p}\n" for p in (train_files or [])), encoding="utf-8")
        spec = {"module": "ml.fake_train",
                "args": ["--seconds", str(seconds), "--exit-code", str(exit_code)],
                "train_list": f"experiments/runs/{exp_id}/train_files.txt",
                "timeout_sec": timeout_sec}
        spec.update(extra)
        (d / "launch.json").write_text(json.dumps(spec), encoding="utf-8")

    def set_gpu(self, busy: bool = False, missing: bool = False):
        if missing:
            self.mp.setenv("SANGEURIME_NVIDIA_SMI", "none")
            return
        bat = self.root / ("smi_busy.bat" if busy else "smi_free.bat")
        apps = "echo 4321, python.exe, 900 MiB" if busy else "rem (계산 프로세스 없음)"
        bat.write_text(FAKE_SMI.format(apps=apps), encoding="ascii", errors="replace")
        self.mp.setenv("SANGEURIME_NVIDIA_SMI", str(bat))

    def eval_hashes(self, hashes: list[str], count: int | None = None):
        n = len(hashes) if count is None else count
        txt = f"# version: 1\n# count: {n}\n" + "".join(h + "\n" for h in hashes)
        (self.root / "eval" / "hashes" / "eval_v1.txt").write_text(txt, encoding="utf-8")

    # 실행
    def launch(self, exp_id: str, via_ps1: bool = False) -> subprocess.CompletedProcess:
        if via_ps1:
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(TOOLS / "launch.ps1"), exp_id]
        else:
            cmd = [sys.executable, str(TOOLS / "launch.py"), "start", exp_id]
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        log = self.run_dir(exp_id) / "launch.log"
        if p.returncode == 1 and log.exists():          # 실패 원인을 시험 출력에 보이게
            p.stdout += "\n--- launch.log ---\n" + log.read_text(encoding="utf-8", errors="replace")
        return p

    def status(self, exp_id: str) -> dict | None:
        return rt.read_status(self.run_dir(exp_id))

    def wait_state(self, exp_id: str, states=("done", "failed", "timeout"), limit=60.0) -> dict:
        t_end = time.time() + limit
        while time.time() < t_end:
            st = self.status(exp_id) or {}
            if st.get("state") in states:
                return st
            time.sleep(0.2)
        raise AssertionError(f"{exp_id}가 {limit}초 안에 {states}가 되지 않음: {self.status(exp_id)}")

    def cleanup(self):
        """실패한 시험이 남긴 프로세스 정리."""
        for d in (self.root / "experiments" / "runs").iterdir():
            if not d.is_dir():
                continue
            st = rt.read_status(d) or {}
            pids = [st.get("pid"), st.get("train_pid")]
            fp = d / "fake_pid.txt"
            if fp.exists():
                pids.append(int(fp.read_text()))
            for pid in pids:
                if rt.pid_alive(pid) and pid != os.getpid():
                    rt.kill_tree(pid)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    sb = Sandbox(tmp_path, monkeypatch)
    yield sb
    sb.cleanup()
