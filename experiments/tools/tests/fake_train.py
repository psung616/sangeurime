"""launch 시험용 가짜 학습 스크립트. GPU, torch, 데이터를 쓰지 않습니다.

시험(conftest.py)이 임시 저장소의 ml/fake_train.py 로 복사해 `python -m ml.fake_train` 으로 부릅니다.
    --seconds N     N초 동안 0.1초마다 심장 박동 파일을 씀
    --exit-code K   끝날 때 종료 코드
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=1.0)
    ap.add_argument("--exit-code", type=int, default=0)
    a = ap.parse_args()
    run_dir = Path(os.environ["SANGEURIME_RUN_DIR"])
    (run_dir / "fake_pid.txt").write_text(str(os.getpid()), encoding="utf-8")
    print(f"fake train start {os.environ.get('SANGEURIME_EXPERIMENT_ID')}", flush=True)
    t0 = time.time()
    while time.time() - t0 < a.seconds:
        (run_dir / "heartbeat.txt").write_text(f"{time.time():.2f}", encoding="utf-8")
        time.sleep(0.1)
    (run_dir / "metrics.json").write_text(json.dumps({"fake": True}), encoding="utf-8")
    print("fake train end", flush=True)
    return a.exit_code


if __name__ == "__main__":
    sys.exit(main())
