# 라이선스 확인표

> 담당: henry. 판정은 "사용 가능 / 조건부(조건 적기) / 불가 / 확인 중" 중 하나입니다.
> 앱 출시와 수익화를 전제로 판정합니다. 연구 전용, 비상업 라이선스는 "불가"입니다.
> 판정마다 확인한 날짜와 근거(약관 링크, 조항)를 적습니다.

## 데이터

| 자산 | 출처 | 쓰임 | 판정 | 조건 | 근거, 확인일 |
|---|---|---|---|---|---|
| 국토지리정보원 DEM | 공공데이터포털, 국토정보플랫폼 | 지형 렌더 | 확인 중 | | |
| Copernicus DEM GLO-30 | Copernicus (ESA). 받는 곳: AWS Open Data `s3://copernicus-dem-30m` (관리 Sinergise, 2021 릴리스 "GLO-30 Public") | 지형 렌더 | 조건부 | 상업 이용 제한 없음. 무료, 전 세계, 기간 무제한, 복제, 배포, 대중 제공, 가공과 다른 데이터와의 결합 허용(4조, 5조, 3조). 조건: (1) 배포하거나 대중에 보여줄 때 출처 문구 "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved." (6조 a). 가공한 데이터(타일 변환, 하늘선, 렌더 이미지)는 "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved" (6조 b). (2) 앱 약관이나 법적 고지에 면책 문구 "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30" 또는 그 번역을 넣음 (6조 c). (3) 공식 후원이나 보증처럼 보이게 하지 않음. Copernicus, WorldDEM 로고 사용 안 함 (6조 d, 9조). (4) 앱 사용자에게 재배포 권한을 주면 같은 의무를 지움 (6조 e). (5) "있는 그대로" 제공, 정확도 책임은 우리 몫 (7조). 위반 시 권리 즉시 종료 가능 (9조 Termination). AWS 배포처는 별도 라이선스 없이 위 라이선스를 가리킴. 인용 예시 "Copernicus DEM was accessed on DATE from https://registry.opendata.aws/copernicus-dem." | 라이선스 원문 "Licence for Copernicus DEM instance COP-DEM-GLO-30-F Global 30m Full, Free & Open" 3조~9조: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf . 컬렉션 설명("available worldwide with a free license", 출처 문구): https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM . AWS 등록 정보(라이선스는 위 CDSE 페이지를 가리킴, 일부 국가 타일 미공개, 바다 타일 없음): https://registry.opendata.aws/copernicus-dem/ , https://copernicus-dem-30m.s3.amazonaws.com/readme.html . 확인일 2026-12-15 |
| SRTM | NASA/USGS | 지형 렌더 | 확인 중 | | |
| 국토지리정보원 지명 | 국토지리정보원 | 봉우리 이름 | 확인 중 | | |
| OpenStreetMap 봉우리 (`natural=peak`) | OSM (ODbL 1.0). 시험판 0은 Overpass API 공개 서버로 1~2회 조회 | 봉우리 이름, 위치, 높이 | 조건부 | 상업 이용 가능. 조건: (1) 출처 표시: "OpenStreetMap"을 밝히고 ODbL임을 알리며 https://www.openstreetmap.org/copyright 로 연결. "© OpenStreetMap contributors"도 허용. 화면에 OSM 데이터를 보여주면 그 화면에서 상호작용 없이 보여야 함(모서리 또는 시작 화면). 접거나 5초 뒤 사라지게 해도 되지만 "(i)" 버튼이나 메뉴의 "데이터 라이선스"에서 쉽게 찾을 수 있어야 함. (2) 구분: 이름표를 그린 사진, 렌더 이미지 같은 결과물은 Produced Work(ODbL 4.3: 출처 고지만 필요, 공유 의무 없음). 하지만 앱에 봉우리 DB 파일을 넣어 배포하면 데이터를 꺼낼 수 있으므로 Produced Work가 아니라 데이터베이스 배포로 봄(Produced Work 지침). (3) 공유 조건(share-alike): OSM 봉우리를 가공하거나 다른 출처와 같은 지형지물 종류(봉우리) 안에서 합치면(이름 교정, 중복 제거, 좌표 맞추기, 다른 출처로 OSM에 없는 봉우리 채우기) 그 봉우리 DB는 Derivative Database가 되어 공개 사용 시 ODbL(또는 호환 라이선스)로 내야 하고(4.4), 받는 사람에게 그 DB 전체나 변경분 파일을 기계가 읽을 수 있는 형태로 제공해야 함(4.6). 봉우리는 전부 OSM, 다른 종류(예: 산림청 중요도)는 전부 비OSM처럼 종류나 속성 단위로 "전부 OSM / 전부 비OSM"이면 Collective Database로 보아 비OSM 부분에는 공유 의무가 없음(4.5, Collective Database 지침, Horizontal Layers 지침). 앱 코드와 모델에는 ODbL이 걸리지 않음. (4) Overpass 공개 서버 `overpass-api.de`: "OSM 커뮤니티용", 일회성 수동 조회는 허용, 상업 앱이나 웹사이트에서 쓰는 것은 "거의 모든 경우" 정책 위반, 응답이 느려 사용자 직접 호출 불가. 시험판 0의 1~2회 수동 조회는 허용 범위. 앱이나 서버가 이 서버를 호출하면 안 됨 | ODbL 1.0 원문(정의: Collective Database, Derivative Database, Produced Work; 4.2~4.6): https://opendatacommons.org/licenses/odbl/1-0/ . 출처 표시: https://www.openstreetmap.org/copyright , https://osmfoundation.org/wiki/Licence/Attribution_Guidelines . OSMF 이사회 승인 지침: Produced Work(2014-06-06) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Produced_Work_-_Guideline , Horizontal Map Layers(2014-06-06) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Horizontal_Map_Layers_-_Guideline , Collective Database(2016-06-17) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Collective_Database_Guideline_Guideline , Substantial(2014-06-06, 100개 미만 일회 추출은 비실질, 반복 추출은 합산) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Substantial_-_Guideline . Overpass 이용 정책: https://wiki.openstreetmap.org/wiki/Overpass_API . 확인일 2026-12-15 |
| 산림청 100대 명산 목록 | 산림청 | 중요도 | 확인 중 | | |
| 하늘 분할 공개 데이터셋 후보 | (nadia가 후보 목록 작성) | 모델 1 보조 | 확인 중 | | |

### 시험판 0(M0-13, 내부 시험)에서 지킬 조건 (2026-12-15, henry)
- Copernicus GLO-30, OSM 봉우리 모두 "조건부"이므로 시험판 0에 쓸 수 있습니다
- 파노라마 그림(`experiments/runs/E001/panorama.png` 등)과 보고서에 두 출처를 적습니다. 예: "Terrain: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. Peaks: © OpenStreetMap contributors, ODbL (openstreetmap.org/copyright)"
- 받은 원본(`data/dem/`, `data/peaks/`)은 git에 올리지 않습니다(이미 규칙). OSM 결과 파일 옆에 조회 날짜와 출처를 남깁니다
- Overpass 공개 서버는 손으로 1~2회만 조회합니다. 반복 스크립트, 자동 재시도 반복, 앱이나 웹페이지에서 호출하기는 하지 않습니다
- OSM 봉우리 데이터를 다른 출처와 섞어 새 파일을 만들지 않습니다(시험판 0은 OSM만 씀)

### 출시 전에 다시 볼 것
- **봉우리 DB 설계와 ODbL 공유 조건(가장 중요)**: 앱에 봉우리 DB를 넣어 배포하면 데이터베이스 배포입니다. OSM 봉우리와 국토지리정보원 지명 등을 같은 "봉우리" 안에서 합치면(이름 교정, 중복 제거, 빈 곳 채우기) 합친 DB 전체를 ODbL로 공개하고 요청자에게 제공해야 합니다. 선택지: (가) 봉우리 위치와 이름은 한 출처로만 채우고 OSM과 비OSM을 종류나 속성 단위로 분리해 Collective Database로 만들기, (나) 합친 봉우리 DB를 ODbL로 공개하기로 받아들이기, (다) OSM 없이 다른 출처만 쓰기. 이 결정은 theo의 봉우리 DB 스키마에 영향을 주므로 M1 전에 정해야 합니다. 또 (나)라면 합치는 다른 출처(국토지리정보원 등)의 약관이 ODbL 재배포를 허용하는지 확인해야 합니다
- **앱 화면의 출처 표시**: OSM 이름표가 보이는 화면에서 OSM 출처가 보여야 하고, 앱 메뉴에 "데이터 라이선스" 화면을 둡니다. Copernicus 출처 문구(가공 데이터용 6조 b)와 면책 문구(6조 c)는 앱 이용약관 또는 법적 고지에 넣습니다. hana의 앱 설계와 약관 문안에 반영이 필요합니다
- **출시 후 OSM 데이터 갱신**: Overpass 공개 서버는 상업 앱에 쓸 수 없습니다. 출시용 데이터는 OSM 전체 덤프나 지역 추출 파일(예: Geofabrik 같은 배포처, 그 배포처 조건 별도 확인)이나 유료 Overpass 서비스로 받습니다
- **Copernicus 라이선스 문서 재확인**: CDSE 컬렉션 페이지가 가리키는 "ESA User License"(v2 PDF)와 "Mission Specific Annex"는 이번에 직접 열지 못했습니다(링크 404). 이번 판정은 같은 CDSE 문서 사이트의 GLO-30 라이선스 원문(COP-DEM-GLO-30-F)에 근거합니다. 출시 전에 CDSE 페이지에서 최신 문서를 받아 조항이 같은지 대조합니다. 또 2026-07-28부터 CDSE의 GLO-30 "view service"가 승인된 사용자 범주로 제한되었습니다(다운로드나 라이선스 조건 변경은 언급 없음). 우리가 받는 AWS 버킷에는 영향이 없어 보이지만 출시 전에 다시 봅니다
- **AWS 버킷의 범위**: AWS의 GLO-30은 2021 릴리스 "Public" 판으로 일부 국가 타일이 빠져 있습니다. 한국 타일이 있는지는 theo가 받을 때 확인합니다

## 모델 가중치

| 자산 | 출처 | 쓰임 | 판정 | 조건 | 근거, 확인일 |
|---|---|---|---|---|---|
| 분할 백본 후보 | (nadia가 후보 목록 작성) | 모델 1 | 확인 중 | | |
| 매칭 백본 후보 | (nadia가 후보 목록 작성) | 모델 2, 3 | 확인 중 | | |

## 라이브러리, 서비스

| 자산 | 쓰임 | 판정 | 조건 | 근거, 확인일 |
|---|---|---|---|---|
| PyTorch | 학습 | 확인 중 | | |
| ONNX Runtime | 기기 안 추론 | 확인 중 | | |
| three.js | 3D 뷰어 | 확인 중 | | |
| 사진 저장소 (Vercel Blob / Cloudflare R2) | 수집 웹페이지 | 확인 중 | 약관, 개인정보 처리 | |
