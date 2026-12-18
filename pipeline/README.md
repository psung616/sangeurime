# 사진 파이프라인 규칙 (`pipeline/`)

> 담당: theo. 기준: `docs/DESIGN.md` 4.7절, `docs/LICENSES.md` 인터넷 사진 공통 조건 1~7, D-012, D-016, D-017, D-019.
> 인터넷 사진 수집 계획: `pipeline/COLLECTION-PLAN.md` (2026-12-17, 계획만. 수집 스크립트는 승인 후)
> 만든 날: 2026-12-17 (M0-10). 지금 있는 것은 **규칙과 형식 검사 도구**뿐입니다. 사진 수집 스크립트와 자동 검사는 승인을 받은 다음 단계에서 만듭니다.
> 평가셋 쪽 규칙(산 묶음, 해시 목록, 정답 등급)은 `eval/README.md`에 있습니다.

## 1. 흐름 한눈에
```
사진 들어옴 ─► 1 수집함 ─► 2 검사 ─► 3 라벨 초안 ─► 4 대표님 확인 ─► 5 나누기
(3가지 출처)   data/inbox   위치, 중복,   우리 모델이   맞음/틀림/     산 묶음 기준
               photo_id 부여 흐림, 얼굴,   자동 정렬해   손으로 고침    학습/검증/평가
               출처 목록 1줄  산이 보이나   이름표 초안                  (평가는 eval/)
```
각 단계는 출처 목록(manifest)의 그 사진 줄을 갱신합니다. 단계마다 처리한 장수, 걸린 시간, 용량을 `data/pipeline/log.csv`에 남깁니다.

## 2. 사진이 들어오는 세 가지 길 (D-017)

| | 대표님 사진 | 수집 웹페이지 (M0-6, hana) | 인터넷 공개 사진 |
|---|---|---|---|
| `source` 값 | `own` | `collect_web` | `wikimedia`, `mapillary` (`flickr`는 확인 중이라 아직 거부) |
| `license` 값 | `OWN` | `CONSENT` (업로드 화면에서 동의 확인) | 파일마다 확인: `CC0-1.0`, `PDM-1.0`, `PD`, `CC-BY-x.x`, `CC-BY-SA-x.x`. NC, ND, 불명은 받지 않음 |
| 용도 `use` | 학습 가능 (`train_ok`) | 학습 가능 (`train_ok`) | BY-SA면 **평가 전용** (`eval_only`), 나머지는 `train_ok` (D-016). Mapillary는 전부 BY-SA |
| `author` | `owner` | 올린 사람의 키 ID (예: `u01`). 실제 이름은 `data/private/uploaders.csv`에만 | 찍은 사람 이름 (올린 사람이 아니라 촬영자) |
| `source_url`, `license_url` | 비움 | 비움 | **필수**. 좌표 없는 정규 주소(5.1절). 위키미디어 `https://commons.wikimedia.org/wiki/File:<이름>`, Mapillary `https://www.mapillary.com/app/?pKey=<ID>`. 지도 주소, API 주소는 거부 |
| 위치 정보 | 사진 EXIF | 사진 EXIF + 업로드 순간의 폰 위치(예비) | 위키미디어: 파일의 카메라 위치 틀이나 EXIF(올린 사람이 넣은 값, 보증 없음). Mapillary: API의 보정 위치 |
| 방향 정보 | 대부분 없음 (EXIF에 있으면 씀) | 폰 나침반, 기울기 (정답 등급 C) | 위키미디어: 있으면 올린 사람이 적은 방향(C). Mapillary: 보정 방향(B) |
| 얼굴, 번호판 | 검사 필요 | 검사 필요 | 검사 필요. Mapillary는 이미 흐림 처리되어 있어도 검사하고, **흐림을 되돌리는 처리는 하지 않음** |
| 주의 | 카카오톡으로 받은 사진은 위치가 지워져 있어 나눌 수 없음 | 동료 사진은 홍보에 쓰지 않음 (따로 허락 전까지) | 공식 API로만 받음, 사이트별 예절(LICENSES.md 공통 조건 4). 수집 스크립트는 승인 후 만듦 |

## 3. 단계별 규칙

### 3.1 수집함 (`data/inbox/<source>/`)
- 받은 파일은 **바이트 그대로** 둡니다. 파일 바이트의 SHA-256이 그 사진의 `photo_id`입니다 (`eval/README.md` 3.1)
- 파일 이름은 `<photo_id>.<원래 확장자>`로 바꿉니다
- 출처 목록에 한 줄 추가: `split=inbox`, `face_check=unchecked`, `use`는 라이선스로 자동 결정 (`pipeline.manifest.decide_use`)
- 위치는 출처 목록이 아니라 `data/private/locations.csv`에 따로 적습니다 (5절)

### 3.2 검사
| 검사 | 하는 일 | 걸리면 |
|---|---|---|
| 위치 | 위치 정보가 있는지, 정확도(`accuracy_m`) | 없으면 `excluded` (산 묶음을 정할 수 없음) |
| 중복 | 같은 photo_id(완전히 같은 파일), 비슷한 사진(작게 줄여 비교하는 지각 해시). 다른 사이트에서 같은 사진을 받은 경우를 잡음 | 나중 것을 `excluded`, note에 원본 photo_id |
| 흐림 | 선명도 점수 | 너무 흐리면 `excluded` |
| 얼굴, 번호판 | 알아볼 수 있는 얼굴, 차량 번호판 | `face_check=face` 또는 `plate`, `split=excluded` (학습, 평가, 시연 모두 제외) |
| 산이 보이나 | 하늘선과 능선이 보이는지 (하늘 분할 모델 또는 렌더 하늘선과 비교) | 안 보이면 `excluded` |

- 검사 결과(점수)는 `data/pipeline/checks.jsonl`에 photo_id별로 남깁니다
- 얼굴 검사를 하기 전(`unchecked`)인 사진은 학습, 검증, 평가 어디에도 넣을 수 없습니다 (검사 도구가 거부)

### 3.3 라벨 초안
- 그 시점의 최신 모델로 사진의 방향을 맞추고, 렌더러가 보이는 봉우리의 화면 위치를 계산해 라벨 파일을 만듭니다 (`status=draft`, `made_by=model:E###`)
- 폰 나침반이나 Mapillary 방향이 있으면 시작값으로 씁니다
- 초안은 `data/labels/draft/<photo_id>.json`

### 3.4 대표님 확인
- 확인 화면(M1, hana의 뷰어)에서 사진과 렌더를 겹쳐 보고 "맞음 / 틀림 / 손으로 고침"
- 맞음 → `status=confirmed`, `truth_source=model_confirmed`, 등급 A. 손으로 고침 → `truth_source=hand_aligned`, `made_by=ceo_hand`, 등급 A. 틀림 → `status=rejected`
- Claude 직원이 숫자를 직접 적어 라벨을 만들지 않습니다. 라벨 값은 우리 코드나 대표님 손에서만 나옵니다 (원칙 2, D-008)

### 3.5 나누기
- 사진의 산 묶음을 정하고(`eval/README.md` 2.2), 나누기 표(`eval/mountain_split.csv`)에 따라 `split`을 적습니다
- 학습, 검증 사진은 위치 정보(EXIF GPS)를 지운 사본을 `data/photos/{train,val}/<photo_id>_<설명>.jpg`로 만듭니다. 학습 코드는 이 사본만 읽습니다
- 평가 사진과 정답은 `data/eval_private/`로 옮기고, 다음 평가셋 판에 해시를 넣습니다 (theo만)
- BY-SA 사진이 학습, 검증 묶음에 걸리면 `excluded`입니다 (D-016)

## 4. 라벨 파일 형식
사진 1장에 JSON 파일 1개: `data/labels/<status 폴더>/<photo_id>.json`, 평가 사진은 `data/eval_private/labels/<photo_id>.json`. 검사 도구: `pipeline/labels.py`의 `validate_label`.

```json
{
  "schema": "sangeurime.label.v1",
  "photo_id": "<SHA-256 64자>",
  "image_size": [4000, 3000],
  "status": "confirmed",
  "truth_grade": "A",
  "truth_source": "hand_aligned",
  "made_by": "ceo_hand",
  "reviewed_by": "ceo",
  "reviewed_at": "2027-01-05",
  "alignment": {"heading_deg": 352.4, "pitch_deg": 1.8, "roll_deg": -0.6, "hfov_deg": 66.0},
  "peaks": [
    {"peak_id": "osm:node/<번호>", "name": "<봉우리 이름>", "x": 1834.5, "y": 702.0}
  ]
}
```

| 칸 | 뜻 |
|---|---|
| `image_size` | [가로, 세로] 픽셀. 사진을 바로 세운 뒤(EXIF 회전 반영)의 크기 |
| `alignment.heading_deg` | 방위. 사진 **가운데**가 향한 방향. 정북 0°, 시계 방향, 0 이상 360 미만 |
| `alignment.pitch_deg` | 피치. 위를 보면 +, 아래를 보면 −. 수평선 0° |
| `alignment.roll_deg` | 롤. 사진이 기울어진 정도. 시계 방향으로 돌아가 있으면 + |
| `alignment.hfov_deg` | 가로 화각(도). 광각 0.5x면 대략 100° 이상, 기본 1x면 대략 65~75° |
| `peaks[].peak_id` | 봉우리 지명 DB의 ID (지금은 OSM ID). 이름이 같은 봉우리를 구분 |
| `peaks[].name` | 이름표에 쓸 이름 |
| `peaks[].x`, `y` | 봉우리 꼭대기의 **화면 좌표**(픽셀). 왼쪽 위가 (0, 0), 오른쪽이 x+, 아래가 y+. 사진 안에 있어야 함 |
| `status` | `draft` 초안 / `confirmed` 대표님 확인 / `rejected` 틀림 |
| `truth_grade`, `truth_source` | 정답 신뢰도 (`eval/README.md` 5절). A~C는 `alignment` 필수 |
| `made_by` | `renderer`, `model:E###`, `ceo_hand`, `mapillary`, `phone_sensor`, `exif` 중 하나 |

- 라벨에는 **촬영 위치를 넣지 않습니다**. 위치는 photo_id로 `data/private/locations.csv`에서 찾습니다
- 봉우리 화면 좌표는 촬영 위치, 정렬 값, 지형으로 렌더러가 다시 계산할 수 있습니다. 라벨에 함께 적는 것은 확인한 그 순간의 값을 고정해 두기 위해서입니다

## 5. 출처 목록(manifest) 양식
- 위치: `data/manifest/photos.csv` (git 제외. 이유는 6절). UTF-8(BOM 허용), 엑셀로 열 수 있는 CSV
- 검사 도구: `.venv/Scripts/python -m pipeline.manifest data/manifest/photos.csv` (0 통과, 2 오류 있음)

| 칸 | 필수 | 내용 | henry 요청 |
|---|---|---|---|
| `photo_id` | 예 | 원본 바이트 SHA-256 | |
| `source` | 예 | `own` / `collect_web` / `wikimedia` / `mapillary` | |
| `source_url` | 인터넷 사진 | 좌표 없는 정규 주소 (5.1절). `sanitize_source_url` 결과와 다르면 거부 | 출처 URL |
| `author` | 예 | 찍은 사람 (2절 표) | 저작자 |
| `license` | 예 | 2절 표의 값 | 라이선스(판 포함) |
| `license_url` | 인터넷 사진 | 라이선스 원문 링크. 라이선스와 맞아야 함 (예: `CC-BY-4.0` → `https://creativecommons.org/licenses/by/4.0/`) | 라이선스 링크 |
| `retrieved` | 예 | 받은 날짜 `YYYY-MM-DD` | 받은 날짜 |
| `modified` | 예 | 원본을 고쳤는지 `yes`/`no` (잘라내기, 보정. 크기 줄인 학습 사본은 고친 것으로 보지 않음) | 고친 여부 |
| `use` | 예 | `eval_only` / `train_ok`. **라이선스로 자동 결정**, 손으로 다르게 적으면 거부 | 용도 (D-016) |
| `face_check` | 예 | `unchecked` / `clear` / `face` / `plate` | 얼굴 검사 결과 |
| `mountain_group` | 나눌 때 | 산 묶음 ID (`eval/mountain_groups.csv`) | |
| `split` | 예 | `inbox` / `train` / `val` / `eval` / `excluded` | |
| `note` | | 메모. 좌표 금지 | |

검사 도구가 거부하는 것:
- 필수 칸이 비어 있음, 칸 이름이 다르거나 더 있음, photo_id 중복
- CC BY-SA(=`eval_only`)인데 `split`이 `train` 또는 `val` (D-016)
- `use`가 라이선스와 맞지 않음
- NC, ND, GFDL만, 불명 라이선스. Flickr(확인 중), Unsplash, Pexels(불가). Mapillary인데 CC-BY-SA-4.0이 아님
- 얼굴 검사 전(`unchecked`)이거나 얼굴, 번호판이 있는데 학습, 검증, 평가에 넣음
- 학습, 검증, 평가에 넣었는데 산 묶음이 없음
- 좌표 칸(`lat`, `lon`, `gps` 등)이 있거나, 값에 좌표처럼 보이는 숫자 쌍이 있음
- 인터넷 사진의 `source_url`이 정규 주소가 아니거나(5.1절), `license_url`이 라이선스와 맞지 않음

### 5.1 출처 표시 파일 (git에 올림, D-019)
- 위치: `pipeline/attribution/web_photos.csv` (**git에 올림**). 인터넷 사진(`wikimedia`, `mapillary`)만 들어갑니다. 대표님 사진과 수집 웹페이지 사진은 넣지 않습니다 (동료 키 ID 보호)
- 칸은 이 8개뿐이고 순서도 고정: `photo_id, source, source_url, author, license, license_url, retrieved, modified`
  - 요청받은 6칸(photo_id, 출처 URL, 저작자, 라이선스, 라이선스 링크, 받은 날짜)에 `source`(Mapillary는 로고 표시가 따로 필요해 구분)와 `modified`(CC 출처 표시에 "고쳤음" 표시가 필요, `docs/LICENSES.md` 공통 조건 3)를 더했습니다
  - 넣지 않는 칸: 좌표, `mountain_group`, `split`, `use`, `face_check`, `note`. 어느 사진이 어느 산 묶음, 어느 쪽인지 이 파일로는 알 수 없습니다
- 만드는 법: 전체 목록에서 뽑습니다. 손으로 고치지 않습니다
```
.venv/Scripts/python -m pipeline.manifest attribution data/manifest/photos.csv
.venv/Scripts/python -m pipeline.manifest check-attribution
```
  전체 목록에 오류가 하나라도 있으면 만들지 않고, 만든 파일이 검사를 통과하지 못하면 기존 파일을 바꾸지 않습니다
- 주소 정리 규칙 (`sanitize_source_url`)
  - 위키미디어: 파일 페이지만. `?uselang=`, `#조각`, `http`, 모바일 주소, `index.php?title=File:`은 정규 주소로 바꿈. 지도(`Special:Map`), geohack, wikimap, OSM 지도, `upload.wikimedia.org` 파일 주소, 분류 페이지, **이름에 좌표가 든 파일**은 거부
  - Mapillary: `lat`, `lng`, `z`, `focus` 같은 지도 매개변수를 버리고 `?pKey=<ID>`만 남김. 이미지 ID가 없거나 Graph API 주소면 거부
  - 모든 칸: 좌표 숫자 쌍, 도분초, 접속 키나 토큰(`access_token`, `MLY|`), 이메일이 보이면 거부
- 남는 위험: 정규 주소라도 파일 페이지나 Mapillary 화면을 열면 촬영 위치가 보입니다. D-019에서 대표님이 감수하기로 했습니다(비공개 저장소). 저장소를 공개하기 전에 다시 봅니다
- 테스트 `pipeline/tests/test_attribution.py`가 저장소의 이 파일 자체도 검사합니다

## 6. 위치(좌표)를 따로 두는 방법
- **좌표는 `data/private/` 아래 두 파일에만** 둡니다. `data/`는 `.gitignore`의 `data/*`로 git에서 빠집니다
  - `data/private/locations.csv`: `photo_id, lat, lon, alt_m, accuracy_m, loc_source(exif/upload/mapillary_computed/wikimedia_template), captured_at`
  - `data/private/uploaders.csv`: 수집 웹페이지 키 ID와 실제 이름, 동의 날짜
- 출처 목록, 라벨, 해시 목록, 나누기 표에는 좌표가 없습니다. 이들은 photo_id와 산 묶음 ID로만 연결됩니다
- 학습용 사본은 EXIF 위치를 지워서 만듭니다. 원본(위치 포함)은 수집함에만 남습니다
- 보고서와 화면에는 좌표를 쓰지 않고 산 묶음 이름만 씁니다
- 전체 출처 목록은 `data/` 안(git 제외)에 둡니다. 산 묶음, 나누기, 수집 웹페이지 동료의 키 ID가 들어 있기 때문입니다
- 인터넷 사진의 출처 칸만 `pipeline/attribution/web_photos.csv`로 뽑아 git에 올립니다 (D-019, 5.1절). 앱의 "학습 데이터 출처" 화면은 출시 전에 이 파일에서 `use=train_ok`인 사진만 골라 만듭니다(용도는 전체 목록에서 photo_id로 찾음)

## 7. 지금 있는 도구
| 파일 | 하는 일 |
|---|---|
| `pipeline/manifest.py` | 출처 목록 한 줄 검사(`validate_row`), 파일 전체 검사(`validate_manifest`), 라이선스→용도(`decide_use`). 출처 표시 파일: 주소 정리(`sanitize_source_url`), 뽑기(`attribution_rows`, `write_attribution`), 검사(`validate_attribution_row`, `validate_attribution_file`) |
| `pipeline/attribution/web_photos.csv` | 출처 표시 파일 (git에 올림, 지금은 머리줄만) |
| `pipeline/COLLECTION-PLAN.md` | 인터넷 사진 수집 계획 |
| `pipeline/candidates.py` | 인터넷 사진 **후보 목록**(메타데이터만, 사진 0장, D-020 (4)). 위키미디어 공용, Mapillary, 지형 범위 밖 개수. 산 묶음 정의(`GROUPS`), 지형 범위 표시(`dem_flag`), 라이선스 정리(`normalize_license`), 방향(`parse_heading`). 결과는 `data/inbox/_candidates/`(좌표 포함, git 제외), 진행 기록 `data/pipeline/candidates_progress.log`. 실행: `.venv/Scripts/python -m pipeline.candidates --plan` / `--run all` |
| `pipeline/split_plan.py` | 묶음 배정(`eval/mountain_split.csv`)으로 후보를 나누고 10 km 규칙 최대치 세기, 첫 내려받기 계획안(선택지 A/B/C, 사진은 받지 않음). 선택 목록은 `data/inbox/_candidates/download_plan_*.jsonl` |
| `pipeline/download.py` | 승인된 계획안대로 썸네일 받기 (동시 2개, 1초에 2장 이하, 약 10 Mbps 이하, Retry-After, 연속 3번 실패 시 멈춤, 장수·크기 상한, 이어받기). 학습·검증은 `data/inbox/<source>/`, 평가는 `data/eval_private/inbox/<source>/` |
| `pipeline/after_download.py` | 받은 뒤 정리: 출처 목록, 위치 파일, 출처 표시 파일, 평가 해시 목록(`eval/hashes/eval_v1.txt`), 얼굴 선별(YuNet, D-021), 확인용 접촉 시트(`data/review/`) |
| `pipeline/photo_checks.py` | 받은 사진 검사(표시만, 지우지 않음): 산이 보이나(렌더 하늘선, 500 m 밖 지형이 수평선 위 1°), 흐림(라플라시안 분산), 중복(64비트 pHash, 해밍 6 이하, 쪽을 넘으면 학습 쪽을 빼기 후보로). 결과 `data/manifest/photo_checks.csv`, `data/pipeline/checks.jsonl`, 접촉 시트 `data/review/` |
| `pipeline/fetch_headings.py` | 받은 위키미디어 사진의 위치 틀 방향 값 조회 (D-025, 상한 20회, 5 MB). 결과 `data/pipeline/wiki_headings.jsonl` |
| `pipeline/labels.py` | 라벨 파일 형식 검사(`validate_label`) |
| `pipeline/tests/` | 위 도구의 테스트 (`test_manifest.py`, `test_attribution.py`, `test_candidates.py`, `test_split_plan.py`, `test_download.py`, `test_after_download.py`, `test_photo_checks.py`, 네트워크 안 씀). `.venv/Scripts/python -m pytest -q pipeline eval` |

아직 없는 것: 위치 지운 학습 사본(`data/photos/`, 방법은 COLLECTION-PLAN 12절), 사진 내용으로 산 확인(하늘 분할 모델 뒤), 수집함 등록, 자동 검사 5종, 라벨 초안 생성, 확인 화면(hana, M1).
