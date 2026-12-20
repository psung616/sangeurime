"""승인된 실험 하나를 분리 실행합니다. launch.ps1이 부릅니다 (M0-9).

    python experiments/tools/launch.py start <ID>       # 안전장치 검사 후 감시 프로세스를 띄우고 바로 끝남
    python experiments/tools/launch.py supervise <ID>   # (내부용) 학습을 돌리고 제한 시간을 지킴

실행 명세: experiments/runs/<ID>/launch.json (실험을 제안할 때 nadia가 씀)
    {
      "module": "ml.some_train",                # python -m 으로 부를 모듈. ml. 로 시작해야 함
      "args": ["--config", "ml/configs/e005.json"],
      "train_list": "experiments/runs/E005/train_files.txt",   # 학습에 읽는 파일 목록 (없으면 빈 파일)
      "groups": "experiments/runs/E005/train_groups.txt",      # (선택) 학습 산 묶음 목록
      "timeout_sec": 18000                       # (선택) 기본 5시간, 최대 12시간
    }

안전장치 (모두 통과해야 시작, 하나라도 거부면 아무것도 바꾸지 않음):
    1. 승인     : queue.md에서 그 ID의 상태가 정확히 "승인"
    2. 첫 실행  : runs/<ID>/status.json이 아직 없음 (같은 실험을 두 번 돌리지 않음)
    3. 동시 실행: 다른 runs/*/status.json이 running이고 프로세스가 살아 있으면 거부.
                  nvidia-smi에 GPU 계산 프로세스가 있거나 nvidia-smi를 못 부르면 거부
    4. 평가셋   : eval.overlap(theo 담당)을 불러 종료 코드 0이 아니면 거부
    5. 전원     : 배터리로 동작 중이거나 전원 상태를 모르면 거부
    + 제한 시간: 감시 프로세스가 넘기면 학습 프로세스 트리를 끝내고 timeout / "시간 초과"로 기록
종료 코드 (start): 0 시작함, 3 거부, 1 도구 오류
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtools as rt  # noqa: E402

EXIT_STARTED, EXIT_REFUSED, EXIT_ERROR = 0, 3, 1
MODULE_RE = re.compile(r"^ml(\.[A-Za-z_][A-Za-z0-9_]*)+$")
LOCK_STALE_SEC = 600

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000


class Refused(Exception):
    pass


# ---------------------------------------------------------------- 명세
def load_spec(r: Path, exp_id: str) -> dict:
    p = rt.runs_dir(r) / exp_id / "launch.json"
    if not p.exists():
        raise Refused(f"실행 명세가 없음: experiments/runs/{exp_id}/launch.json")
    try:
        spec = json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise Refused(f"launch.json 형식 오류: {e}")
    mod = spec.get("module")
    if not isinstance(mod, str) or not MODULE_RE.match(mod):
        raise Refused(f"module은 ml. 로 시작하는 모듈 이름이어야 함: {mod!r}")
    args = spec.get("args", [])
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise Refused("args는 문자열 목록이어야 함")
    tl = spec.get("train_list")
    if not isinstance(tl, str) or not (r / tl).is_file():
        raise Refused(f"train_list 파일이 없음: {tl!r} (학습 파일이 없으면 빈 파일을 둠)")
    g = spec.get("groups")
    if g is not None and (not isinstance(g, str) or not (r / g).is_file()):
        raise Refused(f"groups 파일이 없음: {g!r}")
    t = spec.get("timeout_sec", rt.DEFAULT_TIMEOUT_SEC)
    if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 < t <= rt.MAX_TIMEOUT_SEC:
        raise Refused(f"timeout_sec는 0보다 크고 {rt.MAX_TIMEOUT_SEC}초 이하여야 함: {t!r}")
    return {"module": mod, "args": args, "train_list": tl, "groups": g, "timeout_sec": float(t)}


# ---------------------------------------------------------------- 검사
def check_approved(r: Path, exp_id: str) -> str:
    st = rt.queue_state(exp_id, rt.queue_path(r))
    if st is None:
        raise Refused(f"queue.md에 {exp_id}가 없음")
    if st != "승인":
        raise Refused(f"queue.md 상태가 '{st}' (대표님 '승인'이 아니면 시작하지 않음)")
    return "queue.md 상태 '승인'"


def check_first_run(r: Path, exp_id: str) -> str:
    st = rt.read_status(rt.runs_dir(r) / exp_id)
    if st is not None:
        raise Refused(f"이미 시작한 적 있음 (status.json state={st.get('state')}). "
                      "다시 돌리려면 새 ID로 제안")
    return "status.json 없음"


def check_nothing_running(r: Path, exp_id: str) -> str:
    act = [i for i in rt.active_runs(r) if i != exp_id]
    if act:
        raise Refused(f"다른 실험이 돌고 있음: {', '.join(act)}")
    g = rt.gpu_probe()
    if not g["available"]:
        raise Refused(f"GPU 상태를 확인할 수 없음 ({g['error']})")
    if g["apps"]:
        raise Refused(f"GPU를 쓰는 프로세스가 있음 {len(g['apps'])}개: " + "; ".join(g["apps"][:3]))
    return f"돌고 있는 실험 없음, GPU 계산 프로세스 없음 ({g['gpu']})"


def check_eval_overlap(r: Path, spec: dict) -> str:
    """eval.overlap 명령줄을 그대로 부릅니다 (다시 구현하지 않음). 0이 아니면 거부."""
    cmd = [sys.executable, "-m", "eval.overlap", "--train-list", str(r / spec["train_list"]),
           "--hashes", str(r / "eval" / "hashes"),
           "--split-table", str(r / "eval" / "mountain_split.csv")]
    if spec["groups"]:
        cmd += ["--groups", str(r / spec["groups"])]
    env = dict(os.environ, PYTHONPATH=str(rt.REPO), PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run(cmd, cwd=r, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused(f"평가셋 겹침 검사를 못 함: {e}")
    out = p.stdout.strip() or p.stderr.strip()
    msg = out.splitlines()[-1] if out else ""
    if p.returncode != 0:
        raise Refused(f"평가셋 겹침 검사 종료 코드 {p.returncode}: {msg}")
    return msg


def check_power() -> str:
    s = rt.power_state()
    if s == "battery":
        raise Refused("배터리로 동작 중 (전원을 연결해야 시작)")
    if s != "ac":
        raise Refused(f"전원 상태를 알 수 없음 ({s})")
    return "전원 연결됨"


# ---------------------------------------------------------------- 잠금
def acquire_lock(r: Path) -> Path:
    d = rt.runs_dir(r)
    d.mkdir(parents=True, exist_ok=True)
    lock = d / ".launch.lock"
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return lock
        except FileExistsError:
            if time.time() - lock.stat().st_mtime > LOCK_STALE_SEC:
                lock.unlink(missing_ok=True)
                continue
            raise Refused("다른 launch가 지금 검사 중 (experiments/runs/.launch.lock)")
    raise Refused("잠금 파일을 만들 수 없음")


# ---------------------------------------------------------------- start
def start(exp_id: str, wait_sec: float = 20.0) -> int:
    r = rt.root()
    if not rt.ID_RE.match(exp_id or ""):
        print(f"거부: 실험 ID 형식이 아님 ({exp_id!r}, 예: E005)")
        return EXIT_REFUSED
    try:
        lock = acquire_lock(r)
    except Refused as e:
        print(f"거부: {e}")
        return EXIT_REFUSED
    try:
        return _start_locked(r, exp_id, wait_sec)
    finally:
        lock.unlink(missing_ok=True)


def _start_locked(r: Path, exp_id: str, wait_sec: float) -> int:
    results: list[tuple[str, bool, str]] = []
    spec = None

    def run(name, fn, *a):
        try:
            results.append((name, True, fn(*a)))
        except Refused as e:
            results.append((name, False, str(e)))

    run("1 승인", check_approved, r, exp_id)
    run("2 첫 실행", check_first_run, r, exp_id)
    try:
        spec = load_spec(r, exp_id)
        results.append(("명세", True, f"python -m {spec['module']}, 제한 {spec['timeout_sec']:.0f}초"))
    except Refused as e:
        results.append(("명세", False, str(e)))
    run("3 동시 실행", check_nothing_running, r, exp_id)
    if spec:
        run("4 평가셋 겹침", check_eval_overlap, r, spec)
    else:
        results.append(("4 평가셋 겹침", False, "명세가 없어 검사 못 함"))
    run("5 전원", check_power)

    for name, ok, msg in results:
        print(f"[{'통과' if ok else '거부'}] {name}: {msg}")
    bad = [n for n, ok, _ in results if not ok]
    if bad:
        print(f"거부: {exp_id}를 시작하지 않았습니다 (실패한 검사: {', '.join(bad)})")
        return EXIT_REFUSED

    run_dir = rt.runs_dir(r) / exp_id
    started = _dt.datetime.now()
    deadline = started + _dt.timedelta(seconds=spec["timeout_sec"])
    rt.write_status(run_dir, {
        "state": "running", "started": started.strftime("%Y-%m-%d %H:%M:%S"),
        "ended": None, "pid": None, "train_pid": None,
        "timeout_sec": spec["timeout_sec"], "deadline": deadline.strftime("%Y-%m-%d %H:%M:%S"),
        "command": ["python", "-m", spec["module"], *spec["args"]],
        "git_commit": rt.git_commit(r),
        "checks": [{"check": n, "ok": ok, "detail": m} for n, ok, m in results],
        "launched_by": "experiments/tools/launch.ps1",
    })
    rt.set_queue_state(exp_id, "실행 중", ("승인",), rt.queue_path(r))

    breakaway = _spawn_supervisor(r, exp_id, run_dir)
    t_end = time.time() + wait_sec
    st = rt.read_status(run_dir) or {}
    while time.time() < t_end and not st.get("train_pid") and st.get("state") == "running":
        time.sleep(0.2)
        st = rt.read_status(run_dir) or {}
    if st.get("train_pid"):
        print(f"시작함: {exp_id} (감시 pid {st.get('pid')}, 학습 pid {st.get('train_pid')}, "
              f"제한 {spec['timeout_sec'] / 3600:.2f}시간, 끝 예정 {st.get('deadline')})")
        if not breakaway:
            print("주의: 작업 묶음(job)에서 분리하지 못함. 부른 쪽이 끝나면 같이 끝날 수 있음")
        print(f"기록: experiments/runs/{exp_id}/status.json, train.log")
        return EXIT_STARTED
    print(f"오류: 감시 프로세스가 {wait_sec:.0f}초 안에 학습을 시작하지 못함 "
          f"(state={st.get('state')}, experiments/runs/{exp_id}/launch.log 확인)")
    return EXIT_ERROR


def _spawn_supervisor(r: Path, exp_id: str, run_dir: Path) -> bool:
    cmd = [sys.executable, str(Path(__file__).resolve()), "supervise", exp_id]
    env = dict(os.environ, SANGEURIME_ROOT=str(r), PYTHONIOENCODING="utf-8")
    log = open(run_dir / "launch.log", "ab")
    kw = dict(cwd=r, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
              close_fds=True)
    try:
        if os.name != "nt":
            subprocess.Popen(cmd, start_new_session=True, **kw)
            return True
        base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, creationflags=base | CREATE_BREAKAWAY_FROM_JOB, **kw)
            return True
        except OSError:
            subprocess.Popen(cmd, creationflags=base, **kw)
            return False
    finally:
        log.close()


# ---------------------------------------------------------------- supervise
def supervise(exp_id: str, poll_sec: float = 1.0) -> int:
    r = rt.root()
    run_dir = rt.runs_dir(r) / exp_id
    st = rt.read_status(run_dir) or {}
    t0 = time.time()
    try:
        spec = load_spec(r, exp_id)
    except Refused as e:
        st.update(state="failed", ended=rt.now_str(), pid=os.getpid(), reason=f"명세 오류: {e}")
        rt.write_status(run_dir, st)
        rt.set_queue_state(exp_id, "실패", ("실행 중",), rt.queue_path(r))
        return 1
    deadline = t0 + spec["timeout_sec"]
    env = dict(os.environ, SANGEURIME_RUN_DIR=str(run_dir), SANGEURIME_EXPERIMENT_ID=exp_id,
               PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    flags = CREATE_NO_WINDOW if os.name == "nt" else 0
    _keep_awake()
    state, code, reason = "failed", None, None
    with open(run_dir / "train.log", "ab") as log:
        try:
            p = subprocess.Popen([sys.executable, "-m", spec["module"], *spec["args"]], cwd=r,
                                 env=env, stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, creationflags=flags)
        except OSError as e:
            p, reason = None, f"학습 프로세스를 시작하지 못함: {e}"
        if p is not None:
            st.update(pid=os.getpid(), train_pid=p.pid)
            _safe_write(run_dir, st)                     # 실패해도 시간 감시는 계속
            while True:
                code = p.poll()
                if code is not None:
                    state = "done" if code == 0 else "failed"
                    if code != 0:
                        reason = f"종료 코드 {code}"
                    break
                if time.time() >= deadline:
                    rt.kill_tree(p.pid)
                    try:
                        code = p.wait(timeout=60)
                    except subprocess.TimeoutExpired:
                        code = None
                    state = "timeout"
                    reason = f"제한 시간 {spec['timeout_sec']:.0f}초 초과로 종료함"
                    break
                time.sleep(poll_sec)
    st.update(state=state, ended=rt.now_str(), exit_code=code,
              elapsed_sec=round(time.time() - t0, 1), reason=reason)
    _safe_write(run_dir, st)
    try:
        rt.set_queue_state(exp_id, rt.STATE_TO_QUEUE[state], ("실행 중",), rt.queue_path(r))
    except OSError as e:
        print(f"{rt.now_str()} queue.md 상태를 못 바꿈: {e}")
    print(f"{rt.now_str()} {exp_id} 끝: {state} ({reason or '정상'})")
    return 0


def _keep_awake() -> None:
    """감시 프로세스가 사는 동안 Windows가 절전으로 들어가지 않게 (화면은 꺼져도 됨)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # CONTINUOUS|SYSTEM_REQUIRED
    except (AttributeError, OSError):
        pass


def _safe_write(run_dir: Path, st: dict) -> None:
    try:
        rt.write_status(run_dir, st)
    except OSError as e:
        print(f"{rt.now_str()} status.json을 못 씀: {e}", flush=True)


def main(argv: list[str] | None = None) -> int:
    rt.use_utf8_stdout()
    a = sys.argv[1:] if argv is None else argv
    if len(a) != 2 or a[0] not in ("start", "supervise"):
        print("사용법: launch.py start <ID>")
        return EXIT_ERROR
    try:
        if a[0] == "start":
            return start(a[1])
        return supervise(a[1])
    except Exception as e:  # 도구 오류도 숨기지 않고 알림
        print(f"오류: {type(e).__name__}: {e}")
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
