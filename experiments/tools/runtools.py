"""실험 실행 도구가 함께 쓰는 함수 (night_status.py, launch.py).

표준 라이브러리만 씁니다. 밤샘 루프의 `python experiments/tools/night_status.py`는
.venv가 아닌 python으로 불릴 수 있기 때문입니다.

경로와 검사 대상은 기본값이 실제 저장소이고, 시험(pytest)에서만 환경 변수로 바꿉니다.
명령줄 인자로 받지 않는 이유: 밤샘 허용 목록(`launch.ps1:*`)에 맞는 명령 형태 안에서
다른 대기열이나 가짜 GPU 상태를 가리킬 수 없게 하려는 것입니다.

    SANGEURIME_ROOT          대기열, runs, eval/hashes를 찾을 저장소 루트 (시험용 임시 폴더)
    SANGEURIME_NVIDIA_SMI    nvidia-smi 대신 부를 실행 파일 (시험용 가짜). "none"이면 없는 것으로 봄
    SANGEURIME_POWER         전원 상태 강제: ac / battery / unknown (시험용)
"""

from __future__ import annotations

import ctypes
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]          # 코드가 있는 실제 저장소
TOOL_STATES = ("실행 중", "완료", "실패", "시간 초과")  # 도구가 쓰는 상태. "승인"은 절대 쓰지 않음
STATE_TO_QUEUE = {"done": "완료", "failed": "실패", "timeout": "시간 초과"}
ID_RE = re.compile(r"^E\d{3}$")
DEFAULT_TIMEOUT_SEC = 5 * 3600
MAX_TIMEOUT_SEC = 12 * 3600
STARTING_GRACE_SEC = 120     # status.json에 pid가 아직 없을 때 "시작 중"으로 보는 시간


def root() -> Path:
    r = os.environ.get("SANGEURIME_ROOT")
    return Path(r).resolve() if r else REPO


def queue_path(r: Path | None = None) -> Path:
    return (r or root()) / "experiments" / "queue.md"


def runs_dir(r: Path | None = None) -> Path:
    return (r or root()) / "experiments" / "runs"


def now_str() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse_time(s: str | None) -> _dt.datetime | None:
    if not s:
        return None
    try:
        return _dt.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def use_utf8_stdout() -> None:
    """파이프로 읽힐 때도 한글이 깨지지 않게 (Claude 도구 출력)."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ---------------------------------------------------------------- 대기열
def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def read_queue(path: Path | None = None) -> list[dict]:
    """queue.md 표를 읽어 [{ID, 상태, 설정 파일, ...}] 로 돌려줍니다."""
    p = path or queue_path()
    lines = p.read_text(encoding="utf-8-sig").splitlines()
    header: list[str] | None = None
    rows = []
    for ln in lines:
        if not ln.strip().startswith("|"):
            continue
        cells = _cells(ln)
        if header is None:
            if "ID" in cells and "상태" in cells:
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def queue_state(exp_id: str, path: Path | None = None) -> str | None:
    for row in read_queue(path):
        if row.get("ID") == exp_id:
            return row.get("상태")
    return None


def set_queue_state(exp_id: str, new_state: str, expect: tuple[str, ...],
                    path: Path | None = None) -> bool:
    """그 ID 줄의 "상태" 칸만 바꿉니다. 지금 상태가 expect 중 하나일 때만.

    도구는 "승인"을 쓰지 않습니다 (대표님만). 승인 기록 칸은 건드리지 않습니다.
    """
    if new_state not in TOOL_STATES:
        raise ValueError(f"도구가 쓸 수 없는 상태: {new_state}")
    p = path or queue_path()
    raw = p.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    header = None
    changed = False
    for i, ln in enumerate(lines):
        if not ln.strip().startswith("|"):
            continue
        cells = _cells(ln)
        if header is None:
            if "ID" in cells and "상태" in cells:
                header = cells
            continue
        if len(cells) != len(header) or cells[header.index("ID")] != exp_id:
            continue
        k = header.index("상태")
        if cells[k] not in expect:
            return False
        cells[k] = new_state
        lines[i] = "| " + " | ".join(cells) + " |"
        changed = True
        break
    if not changed:
        return False
    out = nl.join(lines).encode("utf-8")
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + out)
    replace_retry(tmp, p)
    return True


# ---------------------------------------------------------------- status.json
def read_status(run_dir: Path) -> dict | None:
    p = run_dir / "status.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"state": "unreadable"}


def write_status(run_dir: Path, data: dict) -> None:
    """원자적으로 씁니다. Windows에서는 다른 프로세스(night_status, launch start)가
    그 순간 읽고 있으면 바꾸기가 거부되므로 잠깐 기다렸다 다시 합니다."""
    p = run_dir / "status.json"
    tmp = run_dir / f"status.json.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    replace_retry(tmp, p)


def replace_retry(src: Path, dst: Path, tries: int = 100) -> None:
    """os.replace를 최대 약 10초 다시 시도 (Windows에서 읽는 중인 파일은 바꾸기 거부)."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


def pid_alive(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.GetLastError() == 5            # 접근 거부 = 살아 있음
        try:
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok) and code.value == 259        # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, timeout=30)
    else:
        try:
            os.killpg(pid, 9)
        except OSError:
            pass


def run_activity(st: dict | None) -> str:
    """status.json 하나를 보고: active(돌고 있음) / stale(running인데 프로세스 없음) / ended."""
    if not st or st.get("state") != "running":
        return "ended"
    if pid_alive(st.get("pid")) or pid_alive(st.get("train_pid")):
        return "active"
    if st.get("pid") is None:
        t = parse_time(st.get("started"))
        if t and (_dt.datetime.now() - t).total_seconds() < STARTING_GRACE_SEC:
            return "active"                               # 막 시작하는 중
    return "stale"


def all_runs(r: Path | None = None) -> list[tuple[str, dict | None]]:
    d = runs_dir(r)
    if not d.exists():
        return []
    return [(p.name, read_status(p)) for p in sorted(d.iterdir())
            if p.is_dir() and ID_RE.match(p.name)]


def active_runs(r: Path | None = None) -> list[str]:
    return [i for i, st in all_runs(r) if run_activity(st) == "active"]


# ---------------------------------------------------------------- GPU, 전원
def nvidia_smi_cmd() -> str | None:
    v = os.environ.get("SANGEURIME_NVIDIA_SMI")
    if v:
        return None if v.lower() == "none" else v
    return shutil.which("nvidia-smi")


def gpu_probe() -> dict:
    """{"available": bool, "gpu": "이름, 사용/전체 MiB, 사용률", "apps": [...], "error": str|None}."""
    exe = nvidia_smi_cmd()
    if not exe:
        return {"available": False, "gpu": None, "apps": [], "error": "nvidia-smi 없음"}
    out = {"available": True, "gpu": None, "apps": [], "error": None}
    try:
        g = subprocess.run([exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                            "--format=csv,noheader"], capture_output=True, text=True,
                           timeout=30, errors="replace")
        a = subprocess.run([exe, "--query-compute-apps=pid,process_name,used_memory",
                            "--format=csv,noheader"], capture_output=True, text=True,
                           timeout=30, errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"available": False, "gpu": None, "apps": [], "error": f"nvidia-smi 실행 실패: {e}"}
    if g.returncode != 0 or a.returncode != 0:
        out["available"] = False
        out["error"] = f"nvidia-smi 종료 코드 {g.returncode}/{a.returncode}"
        return out
    out["gpu"] = g.stdout.strip().splitlines()[0] if g.stdout.strip() else None
    out["apps"] = [ln.strip() for ln in a.stdout.splitlines()
                   if ln.strip() and "no running" not in ln.lower()]
    return out


def power_state() -> str:
    """ac / battery / unknown."""
    v = os.environ.get("SANGEURIME_POWER")
    if v:
        return v.lower()
    if os.name != "nt":
        return "unknown"

    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    s = SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return "unknown"
    return {0: "battery", 1: "ac"}.get(s.ACLineStatus, "unknown")


def git_commit(r: Path) -> str | None:
    try:
        p = subprocess.run(["git", "rev-parse", "HEAD"], cwd=r, capture_output=True,
                           text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None
