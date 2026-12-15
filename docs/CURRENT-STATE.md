# 현재 상태

> 이 문서는 "지금 이 순간 유효한 사실"입니다. 다른 문서와 다르면 이 문서가 우선합니다.
> 마지막 갱신: 2026-12-16 (시험판 0 진행 중: 4.1~4.3 완료, 다음 4.4 nadia)

## 1. 진행 상태

| 단계 | 상태 |
|---|---|
| M0 준비 | 진행 중. 할 일은 `docs/M0-TASKS.md`. **M0-13 시험판 0 (E001, 2026-12-15 대표님 승인)** 진행 중, 명세 `docs/specs/M0-13-PROTO0.md` (D-014). 4.1 라이선스(GLO-30, OSM 모두 조건부) 완료, 4.2 환경 완료, 4.3 렌더러(`geo/renderer.py`)와 테스트 4개 완료, DEM 4장(174.8MB) 받음. OSM 봉우리는 대표님 추가 승인 재조회로 받음(2,948개). 백운대 파노라마 `experiments/runs/E001/panorama.png` 완료(보이는 봉우리 965개). 발견: 30m DEM이 꼭대기를 41m 낮게 잡아 관측 높이를 OSM 높이로 보정함(`ground_m`). 다음 4.4 nadia |
| M1~M6 | 시작 전 |

## 2. 환경
- 저장소: GitHub `psung616/sangeurime` (비공개)
- 학습 기기: 노트북 RTX 4050 Laptop(VRAM 6GB), RAM 32GB, Windows. Claude Office도 이 노트북에서 동작
- 예비 기기: 집 PC RTX 5070 Ti(16GB), RAM 32GB. 대표님 승인 후에만 사용
- Python 가상환경: 저장소 안 `.venv` (Python 3.12.10). 시험판 0용 CPU 패키지만 설치(numpy, scipy, rasterio(GDAL 3.12.2 포함), matplotlib, pillow, requests, pytest). 목록은 `requirements.txt`. PyTorch는 아직 (M0-4)
- 수집 웹페이지: 아직 없음 (M0-6)
- Claude 플랜: Pro
- 노트북 저장소 위치: `C:\Users\psung\Documents\sangeurime\sangeurime` (바깥 폴더 안에 한 번 더 clone됨. 작업은 안쪽 폴더에서)
- 작업 방식: **2026-12-15부터 노트북의 Claude Code Remote Control 세션에서만 진행.** 폰이나 노트북에서 지시. Claude Office 연결(M0-12)은 그 뒤

## 3. 데이터
- 실제 사진: 0장 (수집 시작 전)
- 평가셋: 없음
- DEM: Copernicus GLO-30 타일 4장(위도 37~39, 경도 126~128) `data/dem/` (git 제외). 라이선스 조건부(`docs/LICENSES.md`)
- 지명 DB: OSM 봉우리 원본 `data/peaks/osm_peaks_raw.json` (3,019개, 2026-12-15 조회, git 제외). 중복 조회분 1개 파일이 같은 폴더에 있음 (삭제는 대표님 승인 후)

## 4. Claude Office 연결
- 연결 전. 조건은 `docs/OFFICE-INTEGRATION.md`
- 현재 Office의 Rachel과 밤샘 작업은 Office 저장소 폴더에서만 실행됨. 이 저장소에서 일하려면 Office 쪽에 작업 폴더 지정 기능이 필요함
- 신규 직원(nadia, theo, hana)은 Office 명단과 그림이 없어서 Office 화면에 인턴으로 보임

## 5. 아직 정하지 않은 것
- 앱 이름 (보류)
- 수집 웹페이지 사진 저장소 (Vercel Blob / Cloudflare R2)
- 모바일 앱 프레임워크 (M3 말)
- 수익 모델 (M6)
