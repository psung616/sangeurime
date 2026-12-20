# 현재 상태

> 이 문서는 "지금 이 순간 유효한 사실"입니다. 다른 문서와 다르면 이 문서가 우선합니다.
> 마지막 갱신: 2026-12-16 (E001~E003 완료, E004 실패)

## 1. 진행 상태

| 단계 | 상태 |
|---|---|
| M0 준비 | 진행 중. 할 일은 `docs/M0-TASKS.md`. **M0-13 시험판 0 (E001) 완료 2026-12-16**: 백운대 360° 이름표 파노라마(보이는 봉우리 965개), 렌더러 `geo/renderer.py`(1장 약 1초), 합성 방향 추정 `ml/proto0/` 5° 이내 성공률 L0 100%, L1 99%, L2 99%, L3 57% (실제 사진 정확도 아님). 결과 `experiments/runs/E001/summary.md`. E002(나침반 사전정보) 완료: L3 5° 이내 57% → 73~80% (`experiments/runs/E002/summary.md`). E003(겹친 능선, 능선 검출은 가정한 잡음 모형) 완료: 나침반 없이 L3 5° 이내 57% → 연무 보통 83%(강 61%), 나침반 G15 + 능선 88%. 연무가 강하면 일부 사진이 나빠지는 약점 있음 (`experiments/runs/E003/summary.md`). E004(능선 신뢰도 문턱) 실패: 연무 강 약점을 미리 정한 기준만큼 줄이지 못함, E003 방식 유지 (`experiments/runs/E004/summary.md`). **시험판 0은 2026-12-16 대표님 결정으로 마무리**, M0의 남은 일로 넘어감 |
| M1~M6 | 시작 전 |

## 2. 환경
- 저장소: GitHub `psung616/sangeurime` (비공개)
- 학습 기기: 노트북 RTX 4050 Laptop(VRAM 6GB), RAM 32GB, Windows. Claude Office도 이 노트북에서 동작
- 예비 기기: 집 PC RTX 5070 Ti(16GB), RAM 32GB. 대표님 승인 후에만 사용
- Python 가상환경: 저장소 안 `.venv` (Python 3.12.10). 시험판 0용 CPU 패키지만 설치(numpy, scipy, rasterio(GDAL 3.12.2 포함), matplotlib, pillow, requests, pytest). 목록은 `requirements.txt`. GPU용 PyTorch 2.14.1+cu126, torchvision 0.29.1 설치 (2026-12-17 대표님 승인, `requirements-gpu.txt`). GPU 인식, fp16, 자동 혼합 정밀도 확인. 드라이버 566.14 그대로. 시험 학습 E000 성공(2026-12-17): 300단계 13.5초, 최대 VRAM 0.46GB, NaN 없음 (`experiments/runs/E000/summary.md`). 같은 시드로도 GPU 연산 차이로 결과가 아주 조금 달라짐(판정은 같음) 얼굴 선별용 opencv-python-headless 5.1.0.95와 YuNet 모델 `data/models/yunet/face_detection_yunet_2026may.onnx`(229,738바이트, opencv_zoo, MIT, SHA-256 ebafce4e…22f0f0) 설치 (2026-12-18 대표님 승인 (가)). 내부 사진 선별 전용, 앱에 넣지 않음 (`docs/LICENSES.md`). `.env` 틀 만듦(값은 비어 있음)
- 수집 웹페이지: **v0 노트북 판 완료 (2026-12-18)** `web/collect/`. TypeScript PWA + Cloudflare Worker, 로컬 R2 흉내로 업로드→노트북 가져오기 시험 통과(웹 테스트 43개, 도구 pytest 10개). 대표님 노트북 브라우저 시험 통과(2026-12-18, 가짜 사진 12장 원본과 같음): 필수 항목 전체 동의 추가(D-027), 두 번 보내기와 옛 화면 코드 문제 고침. 저장소 Cloudflare R2 + Workers (D-026), 동의문 v1. 실기기 시험과 배포는 아직 (Cloudflare 가입, 배포 승인, 운영자 이름 필요)
- Claude 플랜: Pro
- 노트북 저장소 위치: `C:\Users\psung\Documents\sangeurime\sangeurime` (바깥 폴더 안에 한 번 더 clone됨. 작업은 안쪽 폴더에서)
- 작업 방식: **2026-12-15부터 노트북의 Claude Code Remote Control 세션에서만 진행.** 폰이나 노트북에서 지시. Claude Office 연결(M0-12)은 그 뒤

## 3. 데이터
- 실제 사진: 인터넷 766장 (2026-12-18, 590MB, `data/` 안). 학습 268 / 검증 63 / 평가 435 (D-023), 얼굴·도로로 사람 확인 대기 274장(학습·평가에 안 씀). 평가 해시 `eval/hashes/eval_v1.txt` 435개, 학습·검증과 겹침 없음. 검사(2026-12-18, 표시만): 렌더로 산이 보일 수 있음 728, 애매 38, 아님 0 (방향 아는 사진이 66장뿐이라 걸러 내는 힘이 약함). 흐림 의심 8장, 중복 21쌍(모두 평가 안, 학습↔평가 0). 결과 `data/manifest/photo_checks.csv`. D-025 반영: 방향 값 271장 받아 재검사(애매 42), 중복·흐림 22장 제외 표시. **지금 바로 쓸 수 있음: 학습 172, 검증 54, 평가 257**, 얼굴·도로 확인 대기 261. 인터넷 사진 수집 계획 `pipeline/COLLECTION-PLAN.md`(위키미디어 공용 약 300장 + Mapillary 약 150장 목표, D-020). **후보 목록 완료 2026-12-18 (사진 0장, 메타데이터만 `data/` 안)**: 위키미디어 2,462장(학습 가능 1,453, 평가 전용 BY-SA 1,009, 산 경치 추정 2,227), Mapillary는 개수만(전부 평가 전용). 요청 416회, 약 19MB (승인 범위 100~300회, 10MB를 넘었지만 2배 안). 산이 실제로 보이는지는 아직 확인 안 함. 평가 묶음 4곳 확정 (D-022, `eval/mountain_split.csv`). 10 km 규칙 때문에 충돌 없는 평가 사진이 약 167~195장으로 예상(346장)보다 적음. 인왕산·북악산 평가 추가 여부와 첫 내려받기 승인 대기. git에 올리는 출처 표시 파일 형식 확정 `pipeline/attribution/web_photos.csv` (D-019)
- 평가셋: 없음. 규칙은 확정(M0-10, 2026-12-17): `eval/README.md`, `pipeline/README.md`. 첫 판은 `eval_v1`
- DEM: Copernicus GLO-30 타일 4장(위도 37~39, 경도 126~128) `data/dem/` (git 제외). 라이선스 조건부(`docs/LICENSES.md`)
- 지명 DB: OSM 봉우리 원본 `data/peaks/osm_peaks_raw.json` (3,019개, 2026-12-15 조회, git 제외). (중복 조회분은 2026-12-16 대표님 승인으로 삭제)

## 4. Claude Office 연결
- 연결 전. 조건은 `docs/OFFICE-INTEGRATION.md`
- 현재 Office의 Rachel과 밤샘 작업은 Office 저장소 폴더에서만 실행됨. 이 저장소에서 일하려면 Office 쪽에 작업 폴더 지정 기능이 필요함
- 신규 직원(nadia, theo, hana)은 Office 명단과 그림이 없어서 Office 화면에 인턴으로 보임

## 5. 아직 정하지 않은 것
- 앱 이름 (보류)
- 봉우리 DB와 ODbL 공유 조건: henry 선택지 (가) OSM만 원천(추천) / (나) 합친 DB를 ODbL로 공개 / (다) 공공 자료만. 대표님 결정 대기 (`docs/LICENSES.md` "출시 전에 다시 볼 것"). 국토지리정보원 정밀 DEM과 국가지명 API는 불가 판정(2026-12-20)
- 모바일 앱 프레임워크 (M3 말)
- 수익 모델 (M6)
