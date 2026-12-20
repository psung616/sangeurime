# 실험 규칙과 밤샘 실험 루프

> 담당: nadia (단, `queue.md`의 승인은 대표님만). 실행 도구는 M0-9에서 만들었습니다 (2026-12-20, 아래 "구현").

## 파일
```
experiments/
├── queue.md            # 실험 대기열 (제안 → 승인 → 실행 중 → 완료/실패/취소)
├── registry.md         # 끝난 실험 결과 누적 표
├── reports/            # 아침 보고서 (날짜별)
├── tools/              # night_status.py, launch.ps1(+launch.py, runtools.py), tests/ (M0-9, 2026-12-20)
└── runs/<ID>/          # 실험 하나의 기록
    ├── launch.json     # 실행 명세 (launch.ps1이 읽음, 제안할 때 nadia가 씀. 아래 "실행 명세")
    ├── train_files.txt # 학습에 읽는 파일 목록 (평가셋 겹침 검사 대상, 없으면 빈 파일)
    ├── config.yaml     # 설정 (git 커밋 해시 포함)
    ├── status.json     # running / done / failed / timeout, 시작, 끝, 감시·학습 프로세스 ID, 검사 결과
    ├── launch.log      # 감시 프로세스 기록
    ├── train.log       # 학습 로그
    ├── metrics.json    # 검증셋 지표, 최대 VRAM, 시간 (벤치마크 수치는 eval이 따로 씀)
    └── summary.md      # 사람이 읽는 요약 (가설, 결과, 해석, 다음)
```
체크포인트와 샘플 이미지는 git에 올리지 않습니다 (`.gitignore`).

## 실험 하나의 규칙
- 실험 ID: `E` + 세 자리 번호 (E001, E002 ...)
- 시작 전에 적는 것: 가설, 바꾸는 것 **하나**, 비교 대상 실험, 성공 기준, 예상 시간, 예상 최대 VRAM
- 시드 고정, 설정 파일과 커밋 해시 기록
- 하이퍼파라미터는 **검증셋**으로 고릅니다. 평가셋(벤치마크)은 마일스톤 보고나 대표님이 요청할 때만 돌립니다
- 실패도 기록합니다 (`registry.md`에 실패 사유와 함께)

## 상태와 승인
| 상태 | 누가 바꾸나 |
|---|---|
| 제안 | nadia 또는 밤샘 작업 |
| 승인 | **대표님만** (아침 보고서에서 "진행 부탁"을 누르면 낮에 메인 세션이 대표님 지시로 기록) |
| 실행 중, 완료, 실패, 시간 초과 | 실행 도구 (`launch.ps1`이 "실행 중"으로, 그 감시 프로세스가 끝날 때 완료/실패/시간 초과로). `night_status.py`는 읽기만 함 |
| 취소 | 대표님 또는 메인 세션 (대표님 지시) |

## 밤샘 실험 루프 (한 번에 하는 일)
1. `python experiments/tools/night_status.py`로 GPU가 쓰이는지, 지난 실험 상태를 확인합니다
2. 지난 실험이 끝났으면 `runs/<ID>/summary.md`를 쓰고 `registry.md`에 한 줄 추가합니다
3. GPU가 비어 있고 "승인" 상태 실험이 있으면 **맨 위 하나만** `powershell -File experiments/tools/launch.ps1 <ID>`로 시작합니다. 실행은 분리되어 Claude 작업이 끝나도 계속 돌아갑니다. 거부(종료 코드 3)되면 다시 시도하지 않고 그 이유를 아침 보고서의 "막힌 것"에 적습니다
4. 다음 실험 제안을 최대 2개 "제안" 상태로 추가합니다
5. `reports/<날짜>.md`에 아침 보고서를 씁니다 (5줄 이내 + "승인 필요:")
6. 커밋하고 `git push origin main`으로 올립니다 (D-015). 강제 push는 하지 않습니다

## 실행 도구의 안전장치 (`launch.ps1`이 스스로 검사)
Claude의 판단에만 기대지 않도록, 도구가 직접 거부합니다.
- 대기열에서 그 ID가 "승인" 상태가 아니면 거부
- 다른 학습이 이미 돌고 있으면 거부 (`status.json`과 `nvidia-smi`로 확인)
- 학습 파일 목록과 평가셋 해시 목록이 겹치면 거부
- 실험마다 최대 시간(기본 5시간)이 지나면 종료하고 `timeout`으로 기록
- 노트북이 배터리로 동작 중이면 거부 (전원 연결 필요)

### 구현 (M0-9, 2026-12-20)
- `powershell -File experiments/tools/launch.ps1 <ID>` → `.venv` python으로 `launch.py start <ID>`. 종료 코드 0 시작함, 3 거부, 1 도구 오류. 검사마다 `[통과]`/`[거부]`와 이유를 한 줄씩 출력하고, 하나라도 거부면 아무 파일도 바꾸지 않습니다 (status.json을 만들지 않고 대기열도 그대로)
- 검사 순서와 구체 규칙
  1. 승인: `queue.md`의 그 ID "상태" 칸이 정확히 `승인`
  2. 첫 실행: `runs/<ID>/status.json`이 아직 없음 (같은 ID를 두 번 돌리지 않음. 다시 하려면 새 ID)
  3. 동시 실행: 다른 `runs/*/status.json`이 `running`이고 그 프로세스가 살아 있으면 거부. `nvidia-smi --query-compute-apps`에 GPU 계산 프로세스가 하나라도 있으면 거부. **nvidia-smi를 못 부르면 거부** (GPU가 비었는지 모르므로)
  4. 평가셋: theo의 `eval.overlap` 명령줄을 그대로 부릅니다 (`--train-list runs/<ID>/train_files.txt`, 명세에 `groups`가 있으면 `--groups`). 종료 코드가 0이 아니면(2 겹침, 1 목록 형식 오류) 거부
  5. 전원: Windows `GetSystemPowerStatus`가 배터리면 거부. **전원 상태를 모르면 거부**
  - 그 밖에: 실행 명세(`launch.json`)가 없거나 틀리면 거부, 다른 launch가 검사 중이면(`runs/.launch.lock`) 거부
- 통과하면 `status.json`(running, 검사 결과, 커밋 해시, 끝 예정 시각)을 쓰고 대기열 상태를 `실행 중`으로 바꾼 뒤, 분리된 **감시 프로세스**(`launch.py supervise`)를 띄우고 바로 끝납니다. 감시 프로세스가 `python -m <module>`로 학습을 돌리고 출력은 `train.log`에 씁니다
- 절전 방지: 감시 프로세스가 사는 동안 Windows 절전을 막습니다 (`SetThreadExecutionState`, 화면은 꺼져도 됨)
- 제한 시간: 감시 프로세스가 1초마다 확인하고, 넘기면 학습 프로세스 트리를 `taskkill /T /F`로 끝낸 뒤 `timeout`, 대기열 `시간 초과`로 기록합니다. 정상 종료는 `done`/`완료`, 0이 아닌 종료 코드는 `failed`/`실패`
- 도구는 대기열 "상태" 칸만 `승인 → 실행 중 → 완료/실패/시간 초과`로 바꿉니다. `승인`은 절대 쓰지 않고(코드에서 막음) "승인 기록" 칸은 건드리지 않습니다

### 실행 명세 `runs/<ID>/launch.json`
```json
{
  "module": "ml.some_train",
  "args": ["--config", "ml/configs/e005.json"],
  "train_list": "experiments/runs/E005/train_files.txt",
  "groups": "experiments/runs/E005/train_groups.txt",
  "timeout_sec": 18000
}
```
- `module`은 `ml.`로 시작하는 모듈만 (아무 명령이나 돌리지 못하게). `groups`는 선택, `timeout_sec`는 선택(기본 5시간, 최대 12시간)
- 실험을 "제안"으로 올릴 때 nadia가 이 파일과 `train_files.txt`를 함께 씁니다. 대표님 승인 대상에 이 명세도 포함됩니다

### `night_status.py` (읽기만 함)
- GPU(비어 있음/사용 중/확인 못 함), 전원, 대기열 상태별 개수와 승인 실험 목록, 최근 실행 5개, "다음:" 한 줄(시작 가능 ID, 기다림, 시작 안 함)을 보여 줍니다
- `running` 기록인데 프로세스가 없으면 "비정상 종료 의심"으로 알립니다. 이런 기록은 launch를 막지 않습니다(재부팅 뒤 영원히 막히지 않게). 실제 GPU 사용은 3번의 nvidia-smi 검사가 따로 막습니다
- 표준 라이브러리만 써서 `.venv`가 아닌 `python`으로도 돕니다 (허용 목록 명령 형태 그대로)

### 처음 설명과 달라진 점
- "실행 폴더가 이미 있으면 거부" 대신 "`status.json`이 이미 있으면 거부"로 했습니다. `runs/<ID>/`에는 실행 전에 `plan.md`, `launch.json`이 먼저 들어가기 때문입니다
- 위 표에서 `night_status.py`가 상태를 바꾼다고 했던 것을 읽기 전용으로 바꾸고, 끝난 상태는 감시 프로세스가 씁니다
- nvidia-smi나 전원 상태를 확인할 수 없을 때도 거부합니다 (처음 설명에는 없던 규칙)
- 겹침 검사는 `train_files.txt`에 적은 파일만 봅니다. 학습 스크립트가 목록에 없는 파일을 읽으면 이 검사로는 못 잡으므로, 학습 스크립트도 시작할 때 스스로 같은 검사를 합니다 (CLAUDE.md 원칙 1, 두 겹)

### 시험 (`experiments/tools/tests/`, pytest)
- 임시 폴더에 가짜 저장소(queue.md, runs/, eval/hashes)와 가짜 학습 스크립트(`fake_train.py`), 가짜 nvidia-smi를 만들어 시험합니다. 실제 대기열, 실제 runs/, GPU는 쓰지 않고, 시험 전후 실제 `queue.md`와 `status.json`이 그대로인지도 확인합니다
- 경로와 GPU, 전원은 환경 변수(`SANGEURIME_ROOT`, `SANGEURIME_NVIDIA_SMI`, `SANGEURIME_POWER`)로만 바꿉니다. 명령줄 인자로 받지 않는 이유: 밤샘 허용 목록 형태(`launch.ps1 <ID>`) 안에서는 다른 대기열이나 가짜 GPU 상태를 가리킬 수 없게 하려는 것입니다
- 실행: `.venv\Scripts\python.exe -m pytest experiments/tools/tests -q`

## 아침 보고서 형식
```
## 산그리메 밤샘 보고 (YYYY-MM-DD)
- 끝난 실험: E00n (완료/실패) 검증 지표 ..., 최대 VRAM ...GB, 시간 ...
- 해석: ...
- 시작한 실험: E00m (예상 종료 ...시)
- 데이터: 수집함 새 사진 n장 (M1 이후)
- 막힌 것: ...
승인 필요:
- E00k 실험 승인 (가설: ..., 예상 3시간)
```
