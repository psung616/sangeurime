# M0 할 일 (준비, 1~2주 추정)

> 완료 조건은 `docs/ROADMAP.md`의 M0. 👤는 대표님이 직접 하거나 승인해야 하는 일입니다.
> 순서: 1~3은 바로, 4~5는 설치 승인 후, 6~8은 병렬, 9~11은 그 뒤.

| # | 할 일 | 담당 | 완료 조건 | 승인 |
|---|---|---|---|---|
| M0-1 | 이 저장소를 노트북에 clone하고 Claude Code로 열어 `CLAUDE.md`가 읽히는지 확인 | 👤 대표님 | `/agents`에 nadia, theo, hana, henry가 보임 | |
| M0-2 | 라이선스 1차 확인: DEM 3종, 지명 3종, 사진 저장소 2종 | henry | `docs/LICENSES.md`에 판정, 조건, 근거 링크, 날짜 | |
| M0-3 | 모델 후보 조사: 분할 백본 3개, 매칭 방식 3개, 공개 하늘 분할 데이터셋 후보. 각 라이선스 표시 | nadia → henry | `docs/research/candidates.md`, henry 판정 | |
| M0-4 | Python 3.11과 GPU용 PyTorch를 저장소 안 `.venv`에 설치 계획 (필요한 설치 목록과 크기) | nadia | 설치 명령 목록과 크기를 보고 | 👤 설치 승인 |
| M0-5 | 시험 학습 E000: 작은 모델로 GPU 인식, fp16, 최대 VRAM, 시간 기록 | nadia | `experiments/runs/E000/` 기록, `registry.md` 한 줄 | 👤 E000 승인 |
| M0-6 | 수집 웹페이지 v0: PWA, 오프라인 대기와 재전송, EXIF와 업로드 순간 위치·방향 기록, 사람별 접속 키, 동료 동의 확인, 위치 정보 없음 경고 | hana | 아이폰과 안드로이드 실기기에서 사진 1장 이상이 위치와 함께 저장됨 | 👤 저장소 선택, 배포 승인 |
| M0-7 | 사진 저장소 비교: Vercel Blob과 Cloudflare R2의 무료 한도, 비용, 약관 | hana → henry | 비교표와 추천 1개 | 👤 선택 |
| M0-8 | 예전 산행 사진 중 원본 위치 정보가 있는 것 모으기 (구글 포토, iCloud, 원본 백업) | 👤 대표님 | `data/inbox/`에 30장 이상 | |
| M0-9 | 실험 도구 초안: `night_status.py`, `launch.ps1` (안전장치 5개 포함), 평가셋 겹침 검사 함수 | nadia (도구), theo (겹침 검사) | 가짜 학습 스크립트로 시작, 거부, 시간 초과가 시험됨 (`pytest`) | |
| M0-10 | 데이터 규칙 확정: 산 단위 분리 방법, 평가셋 해시 목록 형식, 라벨 파일 형식(봉우리 이름, 화면 좌표, 정렬 값) | theo | `eval/README.md`, `pipeline/README.md` | |
| M0-11 | DEM 샘플 계획: 시험할 산 1곳(대표님이 고름), 필요한 타일 범위와 크기, 렌더러 방식 비교(CPU numba / GPU) | theo | 계획서와 예상 크기 | 👤 산 선택, 내려받기 승인 |
| M0-12 | Office 연결 준비: Office의 Rachel에게 작업 폴더 변경 지시 (`docs/OFFICE-INTEGRATION.md` 1번 지시문) | 👤 대표님 → Office | Office PR 생성 | 👤 PR 확인 후 합치기 |

## 대표님이 이번 주에 하실 일 요약
1. 저장소 clone, Claude Code로 열기 (M0-1)
2. 예전 산 사진 30장 이상 모으기 (M0-8)
3. 시험할 산 1곳 고르기 (M0-11). 사진이 많은 산이면 좋습니다
4. 승인할 것: 설치(M0-4), E000(M0-5), 사진 저장소 선택과 수집 웹페이지 배포(M0-6, 7), DEM 내려받기(M0-11)
5. Office에 작업 폴더 변경 지시 (M0-12)

## M0가 끝나면
- `docs/CURRENT-STATE.md` 갱신
- 마일스톤 보고 (CLAUDE.md 보고 형식)
- M1 할 일 목록 작성
