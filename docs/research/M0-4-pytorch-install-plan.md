# M0-4 GPU용 PyTorch 설치 계획 (승인 전, 설치 안 함)

> 작성: nadia, 2026-12-17. 상태: **계획만**. 대표님 설치 승인 후 실행합니다.
> 크기는 download.pytorch.org에 HEAD 요청과 zip 목차 범위 읽기로 확인한 값입니다 (휠 본체는 내려받지 않음).

## 1. 노트북 현황 (읽기만 함)
- GPU: RTX 4050 Laptop, VRAM 6,141MiB, 연산 능력 8.9 (Ada)
- 드라이버 **566.14**, 지원 CUDA **12.7** (`nvidia-smi`, 2026-12-17). 드라이버는 바꾸지 않습니다
- `.venv`: Python 3.12.10, numpy 2.5.5, pillow 13.0.0 등 (`requirements.txt`). C: 여유 198GB

## 2. 고른 판: CUDA 12.6 휠 (cu126)
| 휠 종류 | 최신 torch | 드라이버 566.14에서 | 판단 |
|---|---|---|---|
| **cu126** | **2.14.1** | 됨 (12.6 ≤ 12.7) | **선택** |
| cu128 | 2.11.0 (더 새 판 없음) | 드라이버 570대 이상 필요 | 드라이버 업데이트 필요, 제외 |
| cu130 | 2.14.1 | 드라이버 580대 이상 필요 | 제외 |

- torch **2.14.1+cu126**, torchvision **0.29.1+cu126** (torch 2.14와 짝). 그 밖의 패키지는 torch가 요구하는 것만 자동으로 따라옵니다. 설정 파일용 pyyaml 같은 추가 패키지는 넣지 않습니다 (기존 실험처럼 설정은 스크립트가 직접 씀)
- Windows용 cu126 휠은 CUDA 런타임과 cuDNN을 휠 안에 담고 있어 **CUDA Toolkit을 따로 설치하지 않습니다**

## 3. 설치 명령 (저장소 루트에서, PowerShell)
```powershell
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -c requirements.txt `
  --index-url https://download.pytorch.org/whl/cu126 `
  torch==2.14.1+cu126 torchvision==0.29.1+cu126
.\.venv\Scripts\python.exe -m pip check
```
- `--index-url`: 공식 출처 하나만 씀 (PyPI와 섞지 않아 이름 가로채기 위험 없음)
- `-c requirements.txt`: 이미 있는 numpy 2.5.5, pillow 13.0.0 등이 **바뀌지 않게** 고정
- `--no-cache-dir`: 2.6GB 휠이 pip 캐시에 한 벌 더 남지 않게 함
- 되돌리기: `pip uninstall torch torchvision sympy mpmath networkx jinja2 markupsafe fsspec filelock typing-extensions setuptools` (기존 패키지는 건드리지 않음)

## 4. 크기와 라이선스
| 패키지 | 내려받기 | 설치 후 | 라이선스 (패키지 정보 기준) |
|---|---|---|---|
| torch 2.14.1+cu126 | 2,603MB | 4,192MB (파일 12,245개) | BSD-3-Clause (PyTorch 본체). 안에 든 서드파티는 Apache-2.0, MIT, BSL-1.0, BSD-2 등. CUDA·cuDNN DLL은 NVIDIA 재배포 라이선스 |
| torchvision 0.29.1+cu126 | 6.1MB | 17MB | BSD-3-Clause |
| 따라오는 9개: sympy 1.14.0, networkx 3.7, setuptools 78.1.0, mpmath 1.4.1, filelock 4.6.1, fsspec 2026.9.0, jinja2 3.1.6, typing-extensions 4.16.0, markupsafe 3.0.3 | 10.9MB | 약 50MB (추정, sympy 27MB 포함) | BSD-3 (sympy, mpmath, networkx, jinja2, markupsafe, fsspec), MIT (setuptools), PSF (typing-extensions), filelock는 henry 확인 |
| **합계** | **약 2.62GB** | **약 4.26GB** | |

- 설치 중에는 임시 풀기 공간까지 최대 약 7GB가 잠깐 필요합니다 (여유 198GB라 문제없음)
- **`docs/LICENSES.md`에서 PyTorch는 아직 "확인 중"**, torchvision은 목록에 없습니다. 설치 전에 henry 판정이 필요합니다. 학습용 도구라 앱에 넣지 않고(앱 추론은 ONNX Runtime 예정), NVIDIA DLL도 배포하지 않습니다

## 5. 충돌 검토
- torch 2.14는 numpy를 필수로 요구하지 않고 numpy 2.x로 빌드돼 있어 numpy 2.5.5와 함께 쓸 수 있습니다. torchvision은 numpy, pillow ≥ 5.3만 요구해 기존 판으로 충족됩니다
- 새로 들어오는 9개는 기존 `.venv`에 없는 패키지라 기존 판을 바꾸지 않습니다
- 확인 못 한 것: numpy 2.5와의 실제 동작은 설치 후 6절 검사로 확인합니다

## 6. 설치 후 확인 (모두 몇 초 안에 끝남)
1. `torch.__version__ == "2.14.1+cu126"`, `torch.version.cuda == "12.6"`, `torch.cuda.is_available()`가 True, 장치 이름 "RTX 4050", 연산 능력 (8, 9), `torch.backends.cudnn.version()` 값 있음
2. 행렬곱: 4096×4096 fp32를 GPU와 CPU에서 계산해 상대 오차 1e-4 이하
3. fp16: 같은 행렬을 `float16`으로 곱해 fp32 결과와 상대 오차 1e-2 이하, `torch.autocast("cuda", dtype=torch.float16)` 안에서 결과가 float16, `GradScaler`로 역전파 한 번 NaN 없음
4. numpy 연동: `torch.from_numpy(np.arange(3.)).cuda().cpu().numpy()`가 원래 값과 같음
5. torchvision GPU 연산: `torchvision.ops.nms`를 cuda 텐서로 한 번 실행
6. `pip check` 오류 없음, 기존 `pytest` 전부 통과 (렌더러, proto0)
7. 통과하면 메인 세션이 `requirements.txt`(또는 별도 GPU 목록)에 고정 판을 추가 (루트 파일이라 nadia 담당 아님)

## 7. 다음: E000 시험 학습 초안 (M0-5, 실행 안 함)
- 가설: 노트북 GPU에서 fp16 작은 학습이 끝까지 돈다. 바꾸는 것: 없음(환경 확인 기준선). 비교 대상: 없음
- 데이터: 스크립트 안에서 난수로 만든 256×256 그림과 "곡선 위는 하늘, 아래는 지형" 마스크. 파일을 읽지 않으므로 평가셋과 겹칠 수 없지만, 겹침 검사 함수는 그대로 호출하고 결과를 기록 (평가셋 목록이 아직 없으면 "목록 없음"으로 기록). Claude 출력, 외부 데이터, 사전학습 가중치 없음. 학습한 가중치는 저장하지 않음
- 모델: 작은 U-Net (4단, 시작 채널 16, 약 0.5M 파라미터)
- 학습: 배치 8, AdamW lr 1e-3, 300 단계, `torch.autocast` fp16 + `GradScaler`, 시드 0, `cudnn.benchmark=False`
- 기록: `experiments/runs/E000/`에 config.yaml(커밋 해시, torch·CUDA·드라이버 판), train.log, metrics.json(최대 VRAM `max_memory_allocated`와 `max_memory_reserved`, 전체 시간, 100단계당 시간, 처음과 끝 손실), summary.md, `registry.md` 한 줄
- 성공 기준: 끝까지 돎, NaN 없음, 끝 손실 ≤ 처음의 50%, 최대 VRAM ≤ 2GB, 시간 ≤ 10분. 10분이 넘으면 스스로 멈추고 "시간 초과"로 기록
- 예상: VRAM 1GB 미만, 3분 이내. 스크립트 경로(예정): `ml/smoke/run_e000.py`

## 8. 위험 요소
- **라이선스**: 2026-12-17 henry 판정 완료(torch 조건부, torchvision과 의존 패키지 사용 가능, NVIDIA DLL은 학습용이면 조건부). `docs/LICENSES.md` 참고. torchvision 사전학습 가중치는 따로 판정 필요
- **드라이버 고정**: 드라이버가 566대에 머무는 한 cu126만 됩니다. 앞으로 PyTorch가 cu126 휠을 끊으면 더 새 판은 드라이버 업데이트가 필요합니다. 지금은 판을 고정해서 피합니다
- 휠이 2.6GB라 내려받기가 느리거나 끊길 수 있음 (끊기면 같은 명령 다시 실행)
- Windows 백신이 DLL 수천 개를 검사해 설치가 수 분 걸릴 수 있음
- 노트북 GPU는 Office와 화면 출력도 함께 써서 실제 쓸 수 있는 VRAM은 6GB보다 조금 적음
