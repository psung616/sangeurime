"""밤샘 루프 첫 단계: GPU, 전원, 실험 대기열, 지난 실행 상태를 보여 줍니다 (읽기만 함).

    python experiments/tools/night_status.py

아무 파일도 고치지 않습니다. 표준 라이브러리만 씁니다 (.venv가 아닌 python으로도 돌게).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtools as rt  # noqa: E402

N_LAST = 5


def report() -> tuple[list[str], dict]:
    r = rt.root()
    out: list[str] = []
    info: dict = {}

    # GPU
    g = rt.gpu_probe()
    if not g["available"]:
        out.append(f"GPU: 확인 못 함 ({g['error']})")
        info["gpu_free"] = None
    elif g["apps"]:
        out.append(f"GPU: 사용 중 ({g['gpu']}), 계산 프로세스 {len(g['apps'])}개")
        for a in g["apps"][:5]:
            out.append(f"  - {a}")
        info["gpu_free"] = False
    else:
        out.append(f"GPU: 비어 있음 ({g['gpu']})")
        info["gpu_free"] = True
    out.append(f"전원: {dict(ac='연결됨', battery='배터리', unknown='모름').get(rt.power_state(), '모름')}")

    # 대기열
    try:
        rows = rt.read_queue(rt.queue_path(r))
    except OSError as e:
        rows = []
        out.append(f"대기열: 읽지 못함 ({e})")
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.get("상태", "")] = counts.get(row.get("상태", ""), 0) + 1
    approved = [row["ID"] for row in rows if row.get("상태") == "승인"]
    running_q = [row["ID"] for row in rows if row.get("상태") == "실행 중"]
    info["approved"] = approved
    if rows:
        out.append("대기열: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        out.append(f"  승인(시작 대기): {', '.join(approved) if approved else '없음'}")
        if running_q:
            out.append(f"  실행 중: {', '.join(running_q)}")

    # 지난 실행
    runs = [(i, st) for i, st in rt.all_runs(r) if st]
    runs.sort(key=lambda x: (x[1].get("started") or ""), reverse=True)
    active, stale = [], []
    out.append(f"지난 실행 (최근 {min(N_LAST, len(runs))}개):" if runs else "지난 실행: 기록 없음")
    for i, st in runs:
        act = rt.run_activity(st)
        if act == "active":
            active.append(i)
        elif act == "stale":
            stale.append(i)
    for i, st in runs[:N_LAST]:
        act = rt.run_activity(st)
        state = st.get("state")
        if act == "stale":
            state = "running 기록인데 프로세스 없음 (비정상 종료 의심)"
        line = f"  {i}: {state}, 시작 {st.get('started')}"
        if st.get("ended"):
            line += f", 끝 {st.get('ended')}"
        elif act == "active" and st.get("deadline"):
            line += f", 제한 {st.get('deadline')}"
        if st.get("reason"):
            line += f" ({st.get('reason')})"
        out.append(line)
    info["active"], info["stale"] = active, stale

    # 다음 행동
    if active:
        nxt = f"기다림: {', '.join(active)} 실행 중"
    elif info["gpu_free"] is not True:
        nxt = "시작 안 함: GPU가 비어 있지 않거나 확인 못 함"
    elif approved:
        nxt = f"시작 가능: {approved[0]} (powershell -File experiments/tools/launch.ps1 {approved[0]})"
    else:
        nxt = "시작할 승인 실험 없음"
    if stale:
        nxt += f" / 확인 필요: {', '.join(stale)} 비정상 종료 의심"
    out.append(f"다음: {nxt}")
    info["next"] = nxt
    return out, info


def main() -> int:
    rt.use_utf8_stdout()
    lines, _ = report()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
