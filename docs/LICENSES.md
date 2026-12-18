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
| 국토지리정보원 지명 | 국토지리정보원. 공공데이터포털의 "영상지도, 배경지도 API"(15059358) 안의 검색 API(지명, POI), 국토정보플랫폼 OpenAPI | 봉우리 이름 | 확인 중 | 지금까지 확인: 공공데이터포털 등록 정보의 이용허락범위가 "제3자 권리 포함: 저작권 표시, 공공저작물: 출처표시(공공누리 제1유형)". 제1유형은 출처만 밝히면 상업 이용과 변경 허용. 더 볼 것: (1) "제3자 권리 포함" 부분이 지명 데이터에 해당하는지, (2) 국토정보플랫폼 OpenAPI 이용약관(회원 인증키, 결과 저장과 앱 내 재배포 허용 여부, 호출 제한), (3) API가 아닌 내려받기용 지명 파일(국토정보플랫폼 "국가지명" 등)이 있는지와 그 이용조건, (4) OSM과 같은 봉우리 DB에서 합칠 경우 공공누리 제1유형 자료를 ODbL로 재배포해도 되는지(제1유형은 변경과 재배포를 허용하므로 가능성은 높지만 출처 표시를 ODbL DB 안에 유지하는 방법 확인 필요) | 공공데이터포털 15059358 상세(이용허락범위 표기, 수정일 2025-06-24): https://www.data.go.kr/data/15059358/openapi.do . 공공누리 제1유형: https://www.kogl.or.kr/info/licenseType1.do . 확인일 2026-12-17 |
| OpenStreetMap 봉우리 (`natural=peak`) | OSM (ODbL 1.0). 시험판 0은 Overpass API 공개 서버로 1~2회 조회 | 봉우리 이름, 위치, 높이 | 조건부 | 상업 이용 가능. 조건: (1) 출처 표시: "OpenStreetMap"을 밝히고 ODbL임을 알리며 https://www.openstreetmap.org/copyright 로 연결. "© OpenStreetMap contributors"도 허용. 화면에 OSM 데이터를 보여주면 그 화면에서 상호작용 없이 보여야 함(모서리 또는 시작 화면). 접거나 5초 뒤 사라지게 해도 되지만 "(i)" 버튼이나 메뉴의 "데이터 라이선스"에서 쉽게 찾을 수 있어야 함. (2) 구분: 이름표를 그린 사진, 렌더 이미지 같은 결과물은 Produced Work(ODbL 4.3: 출처 고지만 필요, 공유 의무 없음). 하지만 앱에 봉우리 DB 파일을 넣어 배포하면 데이터를 꺼낼 수 있으므로 Produced Work가 아니라 데이터베이스 배포로 봄(Produced Work 지침). (3) 공유 조건(share-alike): OSM 봉우리를 가공하거나 다른 출처와 같은 지형지물 종류(봉우리) 안에서 합치면(이름 교정, 중복 제거, 좌표 맞추기, 다른 출처로 OSM에 없는 봉우리 채우기) 그 봉우리 DB는 Derivative Database가 되어 공개 사용 시 ODbL(또는 호환 라이선스)로 내야 하고(4.4), 받는 사람에게 그 DB 전체나 변경분 파일을 기계가 읽을 수 있는 형태로 제공해야 함(4.6). 봉우리는 전부 OSM, 다른 종류(예: 산림청 중요도)는 전부 비OSM처럼 종류나 속성 단위로 "전부 OSM / 전부 비OSM"이면 Collective Database로 보아 비OSM 부분에는 공유 의무가 없음(4.5, Collective Database 지침, Horizontal Layers 지침). 앱 코드와 모델에는 ODbL이 걸리지 않음. (4) Overpass 공개 서버 `overpass-api.de`: "OSM 커뮤니티용", 일회성 수동 조회는 허용, 상업 앱이나 웹사이트에서 쓰는 것은 "거의 모든 경우" 정책 위반, 응답이 느려 사용자 직접 호출 불가. 시험판 0의 1~2회 수동 조회는 허용 범위. 앱이나 서버가 이 서버를 호출하면 안 됨 | ODbL 1.0 원문(정의: Collective Database, Derivative Database, Produced Work; 4.2~4.6): https://opendatacommons.org/licenses/odbl/1-0/ . 출처 표시: https://www.openstreetmap.org/copyright , https://osmfoundation.org/wiki/Licence/Attribution_Guidelines . OSMF 이사회 승인 지침: Produced Work(2014-06-06) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Produced_Work_-_Guideline , Horizontal Map Layers(2014-06-06) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Horizontal_Map_Layers_-_Guideline , Collective Database(2016-06-17) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Collective_Database_Guideline_Guideline , Substantial(2014-06-06, 100개 미만 일회 추출은 비실질, 반복 추출은 합산) https://osmfoundation.org/wiki/Licence/Community_Guidelines/Substantial_-_Guideline . Overpass 이용 정책: https://wiki.openstreetmap.org/wiki/Overpass_API . 확인일 2026-12-15 |
| 산림청 100대 명산 목록 | 산림청 | 중요도 | 확인 중 | | |
| 하늘 분할 공개 데이터셋 후보 | (nadia가 후보 목록 작성) | 모델 1 보조 | 확인 중 | | |
| 인터넷 산 사진: 위키미디어 공용(Wikimedia Commons) | commons.wikimedia.org. 파일마다 라이선스가 다름. 받는 길: MediaWiki API로 목록과 메타데이터, upload.wikimedia.org에서 파일 | (a) 평가셋, (b) 학습 | 조건부 | **파일 단위로 판정**. 허용: CC0, 퍼블릭 도메인 표시, CC BY(2.0~4.0). CC BY-SA는 평가셋에만(아래 공통 조건 2). 제외: NC, ND, GFDL만 걸린 파일, 라이선스 틀이 없거나 "삭제 검토 중"인 파일, 저작자 불명. 여러 라이선스가 걸리면 가장 느슨한 것을 골라 기록. 출처 표시: 원 저작자(올린 사람이 아니라 찍은 사람), 라이선스 이름과 링크, 파일 페이지 링크, 고쳤으면 고쳤다고 표시. 공개 배포하지 않는 내부 평가와 학습은 출처 표시 의무가 생기지 않지만, 목록에 기록해 두고 앱의 "데이터 라이선스" 화면에 "학습 데이터 출처" 링크로 남김. 자동 수집: 이용약관 4조(남용, 과부하 금지), 12조(API 정책 준수). Robot policy: 의미 있는 User-Agent(도구 이름, 판, 연락처) 필수, upload.wikimedia.org 동시 요청 2개 이하, 다운로드 속도 25Mbps 이하, 원본 또는 표준 썸네일 크기만(가능하면 썸네일). 상업적 대량 이용자는 Wikimedia Enterprise를 쓰라고 권함(수천 장 규모면 일반 API로 충분하다고 판단, 수만 장 넘으면 재검토). AI 학습 금지 조항 없음. 얼굴, 초상권: 저작권과 별개로 "인물 사진의 상업적 이용은 본인 동의가 필요할 수 있음"이라고 명시 → 알아볼 수 있는 얼굴이 있는 파일은 제외(우리 원칙 5와 같음). 촬영 위치와 방향: 파일 페이지의 카메라 위치 틀(heading 포함)과 EXIF가 있지만 올린 사람이 입력한 값이라 정확도 보증 없음 → 평가 정답으로 쓰기 전에 theo가 지형 렌더와 맞춰 검증 | 이용약관 4조, 7조, 12조, 15조(2023-06-07 시행): https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use . 재사용 안내(파일별 라이선스, 저작자 표시, 인격권 경고, 보증 없음): https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia . Robot policy(2026-03-16 수정판, 동시 2개, 25Mbps, Enterprise 권장): https://wikitech.wikimedia.org/wiki/Robot_policy . API 접근 정책(User-Agent 필수): https://www.mediawiki.org/wiki/Wikimedia_APIs/Access_policy . 확인일 2026-12-17 |
| 인터넷 산 사진: Flickr (CC 라이선스 사진만) | flickr.com, Flickr API (SmugMug) | (a) 평가셋, (b) 학습 | 확인 중 | 사진별 CC 라이선스 자체는 위키미디어와 같은 기준으로 쓸 수 있음(CC0, PDM, CC BY 허용, CC BY-SA는 평가셋만, NC/ND 제외). 막히는 곳은 **Flickr 약관**: (1) 웹 약관 1.4가 스크래핑, 로봇, 데이터 수집을 금지 → 웹 페이지 긁기 불가, API로만. (2) API 약관 2조: "주 목적이 수익인 앱은 상업용 앱"이며 상업용 API 키가 따로 필요하고 요금이 붙을 수 있음(6조). 우리 수집 스크립트 자체는 수익을 내지 않지만 상업 앱 개발용이라 비상업 키로 써도 되는지 불분명. (3) API 약관 1조: 사진을 "합리적인 기간" 이상 캐시하거나 저장하지 말 것 → 평가셋처럼 오래 보관하는 용도와 부딪칠 수 있음. (4) 앱에 "This product uses the Flickr API but is not endorsed or certified by SmugMug, Inc." 표시. (5) 주인이 비공개로 바꾼 사진은 빨리 반영. AI 학습 금지 조항은 없음. 더 볼 것: Flickr에 상업용 키와 장기 보관 가능 여부를 서면으로 문의한 답 | API 약관(2018-05-09 개정) 1조, 2조, 6조: https://www.flickr.com/help/terms/api . 이용약관 1.4, 10조(2025-07-24 개정): https://www.flickr.com/help/terms . 확인일 2026-12-17 |
| 인터넷 산 사진: Mapillary | mapillary.com (Meta), Graph API(`graph.mapillary.com`) | (a) 평가셋, (b) 학습 | 조건부 | 이미지 라이선스는 CC BY-SA 4.0(약관 3(b), "따로 표시한 경우 제외" → 다른 조건이 붙은 데이터셋은 제외). 약관 12조가 상업 이용자의 "제품, 서비스, 지도의 개선, **학습**, 개발" 목적을 허용 → AI 학습 금지 없음. 조건: (1) 등록한 client_id로 공개 API만 사용, 스크래핑과 robots.txt 무시 금지. API 한도: 엔터티 분당 6만, 검색 분당 1만, 타일 하루 5만. (2) 흐림 처리된 얼굴, 번호판을 되살리거나 다시 식별하려 하지 않음(5조, 12조). (3) 받은 이미지를 우리 서버에서 보여주면 Mapillary 로고와 링크로 출처 표시(11조). (4) 자율 주행이나 기기 자동 제어용 시스템에 쓰지 않음(5조, 우리 용도와 무관). (5) 모든 이미지가 BY-SA라 **학습에 쓰면 아래 공통 조건 2의 동일 조건 문제가 그대로 걸림** → 지금은 평가셋 전용. 장점: API가 보정된 위치(`computed_geometry`), 방위(`computed_compass_angle`), 카메라 초점거리를 줘서 평가 정답 후보로 가장 좋음. 단점: 대부분 도로 사진이라 산 능선 사진은 적음 | 약관(2024-02-15 시행) 3(b), 5, 6, 11, 12조: https://www.mapillary.com/terms . API 문서(필드, 한도): https://www.mapillary.com/developer/api-documentation . 라이선스 안내 페이지 help.mapillary.com은 403으로 못 열어 약관 원문으로 판정. 확인일 2026-12-17 |
| 인터넷 산 사진: Unsplash | unsplash.com, Unsplash API, Unsplash Dataset | (a) 평가셋, (b) 학습 | 불가 | 이용약관 8조가 이미지를 "머신러닝, AI 데이터셋에 쓰거나 모델 학습에 쓰는 것"을 금지하고 unsplash.com/data로 안내. API 약관 12조도 ML, AI 목적이면 따로 연락하라고 함. 웹 자동 수집도 8조로 금지. Unsplash Dataset Lite는 상업 "내부 업무용" 학습만 허용(2.A)하고 데이터 공개, 재배포 금지(3조), 학습한 모델로 생긴 청구에 대해 우리가 Unsplash를 면책해야 함(9.C). 앱에 넣어 파는 모델이 "내부 업무용"인지 불분명하고, Full은 비상업 전용(2.B) → 불가. 서면 계약을 따로 맺으면 다시 판정 | 이용약관 5조, 8조: https://unsplash.com/terms . 라이선스: https://unsplash.com/license . API 약관 3, 6, 9, 12조: https://unsplash.com/api-terms . 데이터셋 약관 2.A, 2.B, 3, 9.C: https://github.com/unsplash/datasets/blob/master/TERMS.md . 확인일 2026-12-17 |
| 인터넷 산 사진: Pexels | pexels.com, Pexels API | (a) 평가셋, (b) 학습 | 불가 | 라이선스 자체는 무료, 상업 이용, 수정 허용, 출처 표시 불필요이고 AI 학습을 따로 금지하지 않음. 하지만 이용약관(2026-10-20 개정) 8조가 "로봇을 이용한 자동 데이터 수집, 스크래핑"과 "대량, 대규모, 체계적인 복사"를 금지 → 학습 데이터 수집이나 평가셋 구축에 필요한 체계적 수집이 불가. API도 시간당 200회, 월 2만 회, Pexels 핵심 기능 복제 금지. 5조: 알아볼 수 있는 사람이 나온 사진의 허락 여부는 이용자 책임, Pexels는 동의를 보증하지 않음(14조). 게다가 촬영 위치와 방향 정보가 없어 평가셋 가치도 낮음 | 라이선스: https://www.pexels.com/license/ . 이용약관 5, 7A, 8, 14조: https://www.pexels.com/terms-of-service/ . API 문서(한도, 출처 표시): https://www.pexels.com/api/documentation/ . 확인일 2026-12-17 |

### 시험판 0(M0-13, 내부 시험)에서 지킬 조건 (2026-12-15, henry)
- Copernicus GLO-30, OSM 봉우리 모두 "조건부"이므로 시험판 0에 쓸 수 있습니다
- 파노라마 그림(`experiments/runs/E001/panorama.png` 등)과 보고서에 두 출처를 적습니다. 예: "Terrain: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. Peaks: © OpenStreetMap contributors, ODbL (openstreetmap.org/copyright)"
- 받은 원본(`data/dem/`, `data/peaks/`)은 git에 올리지 않습니다(이미 규칙). OSM 결과 파일 옆에 조회 날짜와 출처를 남깁니다
- Overpass 공개 서버는 손으로 1~2회만 조회합니다. 반복 스크립트, 자동 재시도 반복, 앱이나 웹페이지에서 호출하기는 하지 않습니다
- OSM 봉우리 데이터를 다른 출처와 섞어 새 파일을 만들지 않습니다(시험판 0은 OSM만 씀)

### 인터넷 공개 산 사진에서 지킬 공통 조건 (2026-12-17, henry)
1. **쓸 수 있는 출처와 라이선스**: 위키미디어 공용(조건부), Mapillary(조건부, 평가셋 전용). Flickr는 확인 중, Unsplash와 Pexels는 불가. 사진 하나마다 라이선스를 확인하고, 허용 라이선스는 CC0, 퍼블릭 도메인 표시, CC BY, CC BY-SA(평가셋만). NC(비상업), ND(변경 금지), 라이선스 불명은 쓰지 않음
2. **CC BY-SA(동일 조건)와 학습**: BY-SA 조건은 원본이나 2차 저작물을 "공개 공유"할 때만 걸림. 평가셋은 내부에서만 쓰고 공개하지 않으므로 BY-SA도 문제없음. 학습은 다름: Creative Commons의 공식 안내는 "보수적으로 보면, 학습 데이터가 ShareAlike면 모델과 출력을 공개할 때 같은 CC 라이선스로 내야 한다"고 적고 있음(필수라고 단정하지는 않음, 소송 진행 중). 모델이 사진의 2차 저작물인지는 아직 법적으로 정해지지 않음. 앱에 넣어 배포할 모델을 BY-SA 사진으로 학습하면 모델을 CC BY-SA로 공개하라는 요구를 받을 위험이 있음 → **학습에는 CC0, PD, CC BY만 씀**(대표님 결정 전 기본값)
3. **출처 기록**: 받은 사진마다 출처 URL, 저작자, 라이선스(판 포함), 받은 날짜, 고친 여부를 목록 파일에 남김(목록에는 좌표를 넣지 않음, 원칙 5). 앱의 "데이터 라이선스" 화면에 "학습 데이터 출처" 링크를 둠(CC가 권하는 수준). 사진 자체를 앱, 웹, 보고서에 보여주면 그 자리에 CC 출처 표시(저작자, 라이선스, 링크, 변경 표시)
4. **자동 수집 예절**: 공식 API만 씀(웹 페이지 긁기 금지). 위키미디어는 의미 있는 User-Agent(도구 이름/판 + 연락처), 동시 2개, 25Mbps 이하, 썸네일 우선. Mapillary는 등록한 client_id와 API 한도 안. 연락처로 개인 이메일을 쓰지 않고 프로젝트용 주소를 씀
5. **얼굴, 초상권, 개인정보**: 위키미디어, Pexels 모두 "인물 사진은 저작권과 별개로 본인 동의가 필요할 수 있음, 보증하지 않음"이라고 명시. 알아볼 수 있는 얼굴, 차량 번호판이 있는 사진은 평가와 학습 모두에서 제외(원칙 5와 같음). Mapillary의 흐림 처리를 되돌리는 처리 금지. 남의 사진의 촬영 좌표도 개인정보로 다룸(화면, 보고서에 좌표를 그대로 쓰지 않음)
6. **저장 위치**: 사진 원본과 메타데이터(촬영 위치, 방향)는 로컬 `data/` 아래에만 두고 git에 올리지 않음(`.gitignore`의 `data/*`가 막음). 공개 라이선스라도 저장소에 올리면 "공유"가 되어 BY-SA 조건과 출처 표시 의무가 생기므로 이 규칙이 라이선스 면에서도 맞음. Flickr는 API 약관상 장기 보관 자체가 문제될 수 있음(위 표)
7. **평가셋과 학습셋 분리**: 같은 사진, 같은 촬영자, 같은 장소 연속 사진이 양쪽에 들어가지 않게 theo가 나눔(원칙 1). 라이선스 기준이 달라(BY-SA는 평가셋만) 출처 목록에 용도 칸을 둠

### 인터넷 사진 얼굴 선별기 후보 (D-020 3번, 2026-12-18, henry)
- (가) opencv-python-headless + YuNet: 둘 다 상업 이용 가능 라이선스(Apache-2.0, MIT). 받는 양 약 48MB + 0.23MB. 작은 얼굴(약 10픽셀)까지 잡아 산 사진에 맞음. 위험: YuNet 학습 데이터 WIDER FACE가 CC BY-NC-ND → **내부 선별 전용, 앱에 넣지 않음** 조건으로 "조건부"
- (나) mediapipe + BlazeFace full-range: Apache-2.0, 동의받은 자체 데이터로 학습해 출처 위험이 가장 낮음. 받는 양 약 105MB 이상(opencv-contrib, matplotlib 등이 따라옴, 일부 하위 패키지 미판정). 멀리 있는 작은 얼굴을 놓칠 가능성이 큼(모델 카드: 5m 이내, 얼굴이 이미지 변의 5% 이상)
- henry 의견: 내부 선별 용도로는 (가)가 라이선스상 허용 범위이고 선별 성능도 맞음. 나중에 얼굴 검출을 **앱 안에 넣어야 하면** YuNet은 쓰지 않고 BlazeFace 등 학습 데이터가 깨끗한 모델로 다시 판정
- 두 후보 모두 **번호판은 검출하지 못함**. 번호판은 사람 확인 또는 별도 모델(따로 판정 필요)로 처리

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
| YuNet 얼굴 검출 가중치 (OpenCV Zoo `face_detection_yunet_2023mar.onnx` 232,589바이트, `face_detection_yunet_2026may.onnx` 229,738바이트) | OpenCV Zoo `models/face_detection_yunet/` (Git LFS). 받는 곳: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet (파일은 LFS라 raw 주소는 131바이트 포인터, 실제 파일은 "Download" 버튼 또는 `media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/<파일>`). 판 선택: OpenCV 4.x면 2023mar(고정 입력), OpenCV 5.x면 2026may(같은 가중치를 동적 입력으로 다시 내보낸 것) | 인터넷 사진 얼굴 선별(학습, 시연 제외용, D-020 3번) | 조건부 | **가중치 라이선스**: MIT(폴더의 LICENSE, "Copyright (c) 2020 Shiqi Yu"). 상업 이용, 수정, 재배포 허용. 배포 시 저작권 고지와 MIT 문구 유지. 학습 코드 저장소(libfacedetection.train)는 BSD-3. **학습 데이터 위험**: 학습 데이터 WIDER FACE의 공식 홈페이지가 라이선스를 "Creative Common License (cc by-nc-nd)"(비상업, 변경 금지)로 적음. 원 이미지는 검색 엔진(Google, Bing)으로 모은 인터넷 사진이라 사진 저작권도 제3자에게 있음. 비상업 데이터로 학습한 가중치에 NC 조건이 넘어가는지는 법적으로 정해지지 않음(CC 라이선스는 가중치를 직접 다루지 않고, 가중치 배포자는 MIT로 냄). 우리는 WIDER FACE를 받거나 쓰지 않으므로 우리가 NC 조건의 직접 당사자는 아님. 쉽게 말하면: **"가중치는 MIT로 받았지만, 원재료가 비상업 데이터라 나중에 문제 삼을 여지가 조금 있다"**. 그래서 조건: (1) **내부 선별 도구로만** 씀: 인터넷 사진에서 얼굴이 있는 사진을 골라 빼는 용도. (2) 앱, 웹페이지, 서버 이미지에 넣어 배포하지 않음(배포하면 다시 판정). (3) 검출 결과(박스, 점수)를 학습 데이터나 정답으로 쓰지 않고 제외 판단에만 씀. (4) 모델을 고치거나 추가 학습하지 않음. (5) 놓친 얼굴이 있을 수 있으므로 사람 확인 단계 유지(원칙 5). 번호판은 검출하지 못함(별도 방법 필요). 기술 참고: 약 10x10~300x300픽셀 얼굴을 검출(README)해 산 사진 속 작은 사람에 유리 | 가중치 라이선스: https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE , README(라이선스, 학습 안내, 판 설명): https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/README.md . 파일 크기: 각 LFS 포인터의 `size` 값. 학습 저장소(WIDER Face로 학습 명시, BSD-3): https://github.com/ShiqiYu/libfacedetection.train . WIDER FACE 공식 페이지 맨 아래 "License: Creative Common License (cc by-nc-nd)": http://shuoyang1213.me/WIDERFACE/ (HTTPS 인증서 오류로 HTTP로 열람). 같은 기관 이름(CUHK-CSE)의 Hugging Face 카드도 CC BY-NC-ND 4.0, 이미지는 Google, Bing 검색으로 수집: https://huggingface.co/datasets/CUHK-CSE/wider_face . 확인일 2026-12-18 |
| MediaPipe BlazeFace 얼굴 검출 가중치 (short-range `blaze_face_short_range.tflite` 229,746바이트, full-range `blaze_face_full_range.tflite` 1,083,786바이트) | Google. 받는 곳(공식 문서가 링크하는 곳): https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Full-Range/resolve/main/blaze_face_full_range.tflite , https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Short-Range/resolve/main/blaze_face_short_range.tflite | 얼굴 선별 대안 | 사용 가능 | Apache-2.0(Google 공식 모델 카드 "LICENSED UNDER Apache License, Version 2.0", Hugging Face 태그도 apache-2.0). 상업 이용, 수정, 재배포 허용. 배포 시 라이선스 사본과 고지 유지, 수정했으면 표시. **학습 데이터**: 모델 카드에 "모바일 AR 앱 사용자의 동의를 받은 이미지(consented images)", 10만 장 이상, 스마트폰 카메라로 촬영이라고 적힘. 데이터는 공개되지 않았고 별도 데이터 라이선스 조건도 없음 → 학습 데이터 쪽 위험은 YuNet보다 낮음. 모델 카드의 사용 범위 밖: 감시, 신원 인식(우리 용도와 무관). 기술 참고: full-range도 "5m 넘게 떨어진 사람", 얼굴 박스가 이미지 변의 5% 미만이면 범위 밖 → 산 사진 속 작은 사람은 놓칠 가능성이 큼. short-range는 2m 안 셀카용이라 우리 용도에 맞지 않음. 번호판은 검출하지 못함 | Google 모델 카드(Full Range, 2021-01-19) 1쪽 라이선스, 2쪽 용도와 개인정보, 3쪽 데이터: https://storage.googleapis.com/mediapipe-assets/MediaPipe%20BlazeFace%20Model%20Card%20(Full%20Range).pdf . 모델 목록과 받는 곳: https://developers.google.com/edge/mediapipe/solutions/vision/face_detector/index . 파일 크기: https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Full-Range , https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Short-Range . Short Range 모델 카드 PDF 원문은 직접 열지 않음(HF 카드 요약으로 Apache-2.0 확인). 확인일 2026-12-18 |

## 라이브러리, 서비스

| 자산 | 쓰임 | 판정 | 조건 | 근거, 확인일 |
|---|---|---|---|---|
| PyTorch (torch 2.14.1+cu126, download.pytorch.org cu126 휠) | 학습 (노트북 `.venv`) | 조건부 | 상업 이용 제한 없음. PyTorch 본체는 BSD-3-Clause: 학습에 쓰는 것만으로는 의무 없음. 배포할 때만 저작권 고지, 조건 목록, 면책 문구를 함께 넣고, Facebook, DeepMind, NYU, NEC 등의 이름을 홍보에 쓰지 않음. 휠 안의 서드파티(Apache-2.0, Apache-2.0 WITH LLVM-exception, BSD-2, BSL-1.0, MIT)도 모두 허용형이며 배포 시 고지만 필요. GPL 계열은 메타데이터에 없음. 휠 안 NVIDIA DLL은 아래 "NVIDIA CUDA 런타임, cuDNN" 행의 조건을 따름. 학습한 모델 가중치에는 PyTorch 라이선스가 걸리지 않음 | PyTorch LICENSE(BSD-3 조항 1~3): https://github.com/pytorch/pytorch/blob/main/LICENSE . 휠 라이선스 표기(PyPI 메타데이터 `license_expression` = "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT"): https://pypi.org/pypi/torch/2.14.1/json . 확인일 2026-12-17 |
| torchvision 0.29.1+cu126 | 학습 (데이터 변환, `ops.nms` 등) | 사용 가능 | BSD-3-Clause. 배포할 때만 고지 유지. 주의: torchvision의 **사전학습 가중치**(`weights=...`로 내려받는 것)는 코드 라이선스와 별개이며 이 판정에 포함되지 않음. 쓰기 전에 가중치마다 따로 판정 받음(위 "모델 가중치" 표) | https://github.com/pytorch/vision/blob/main/LICENSE , PyPI 메타데이터 license "BSD": https://pypi.org/pypi/torchvision/0.29.1/json . 확인일 2026-12-17 |
| torch 의존 패키지 9개: sympy 1.14.0, mpmath 1.4.1, networkx 3.7, jinja2 3.1.6, markupsafe 3.0.3, fsspec 2026.9.0, filelock 4.6.1, setuptools 78.1.0, typing-extensions 4.16.0 | 학습 (torch가 자동 설치) | 사용 가능 | 모두 허용형, 상업 이용 제한 없음. BSD-3: sympy(BSD), mpmath, networkx, jinja2(BSD), markupsafe, fsspec. MIT: filelock(이 판부터 MIT, 예전 판은 Unlicense), setuptools. PSF-2.0: typing-extensions. 앱에 넣어 배포하면 각 고지 유지 | PyPI 메타데이터(`license`, `license_expression`, 분류자): https://pypi.org/pypi/<패키지>/<판>/json 9건 조회. 확인일 2026-12-17 |
| NVIDIA CUDA 런타임 DLL (cudart, cublas, cublasLt, cufft, curand, cusparse, cusolver, nvrtc, nvJitLink 등, torch 휠에 포함) | 학습 (GPU 연산) | 조건부 | **학습에만 쓸 때(지금)**: 상업 이용 금지 조항 없음. 조건: NVIDIA GPU가 있는 시스템용 개발에만 씀(2.1), DLL을 고치거나 역설계하지 않음, 오픈소스 라이선스에 묶이게 쓰지 않음(1.2). `.venv/`는 git 제외라 저장소에 DLL이 올라가지 않음(유지). **앱이나 서버 이미지에 넣어 배포할 때**: Attachment A(2.6)에 "재배포 가능"으로 적힌 파일만, 우리 앱 안에 목적 코드로 넣고, 앱이 SDK 이상의 실질 기능을 가져야 하며, 우리 앱만 그 DLL을 부르고, 우리 배포 약관이 NVIDIA EULA와 어긋나지 않아야 함(1.1.2). 현재 계획(앱 추론은 ONNX Runtime, 휴대폰에는 NVIDIA GPU 없음)이면 앱 배포에는 해당 없음. torch가 든 Docker 이미지나 설치 묶음을 공개 배포하면 그때 다시 판정 | CUDA Toolkit EULA 1.1.1~1.1.2, 1.2, 2.1, 2.6(Attachment A, Windows 재배포 목록): https://docs.nvidia.com/cuda/eula/index.html . 확인일 2026-12-17 |
| NVIDIA cuDNN DLL (torch 휠에 포함) | 학습 (합성곱 가속) | 조건부 | **학습에만 쓸 때**: 상업 이용 제한 없음. NVIDIA GPU 시스템용으로만 씀(부록 4.1), 오픈소스 라이선스에 묶이게 쓰지 않음(2.5). **배포할 때**: `.dll`/`.so` 실행 파일만 재배포 가능(부록 2), 위 CUDA와 같은 배포 조건(목적 코드, 실질 기능, 우리 앱만 접근, 약관 일치). cuDNN은 NVIDIA GPU 전용이라 휴대폰 앱에는 넣을 일이 없음 | cuDNN Software License Agreement(Grant, Distribution Requirements 1~5, Limitations 2.5, Supplement 2, 4.1): https://docs.nvidia.com/deeplearning/cudnn/latest/reference/eula.html . 확인일 2026-12-17 |
| opencv-python-headless 5.1.0.95 (PyPI, 2026-11-17 업로드). Windows x64 휠 `opencv_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl` 47,789,463바이트(약 48MB). abi3 휠 하나가 cp311, cp312 모두에 맞음. 받는 곳: https://pypi.org/project/opencv-python-headless/5.1.0.95/ (파일: https://files.pythonhosted.org/packages/26/d1/a52c8d8e1cecf86725930170dfba1c7c1f59674ac8f131e96583aa41433d/opencv_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl ). 4.x를 원하면 4.14.0.94 휠 41,028,030바이트 | 인터넷 사진 얼굴 선별(YuNet 실행), 이미지 처리 | 조건부 | OpenCV 본체 Apache-2.0, 패키징 스크립트 MIT. 상업 이용 제한 없음. **휠 안의 서드파티(Windows x64 headless 기준)**: FFmpeg(LGPL-2.1, 모든 휠에 동적 라이브러리로 포함), Intel IPP ICV(Intel Simplified Software License: 바이너리 그대로 재배포 가능, 고지 유지, Intel 이름으로 홍보 금지, **역설계와 수정 금지**), CLapack(Windows 휠, BSD형), MLAS(MIT), libwebp, libjpeg-turbo, libspng, OpenJPEG, TIFF, OpenEXR, libavif, aom, protobuf, flatbuffers, Vulkan 헤더, QUIRC, KAZE/AKAZE(모두 BSD, MIT, Apache, ISC 계열 허용형). Qt(LGPL-3)는 non-headless Linux/macOS 휠에만 있고 headless와 Windows 휠에는 없음. GPL(비 LGPL) 구성 요소는 목록에 없음. 조건: (1) **내부 도구로 쓸 때(지금)**: 의무 없음. `.venv/`는 git 제외 유지. (2) 휠이나 cv2 DLL을 앱, 설치 묶음, Docker 이미지에 넣어 **배포할 때**: Apache-2.0 고지와 `LICENSE-3RD-PARTY.txt` 전체를 함께 넣고, FFmpeg(LGPL-2.1)은 동적 라이브러리 그대로 두어 사용자가 바꿔 끼울 수 있게 하고 소스 입수 방법을 알림(LGPL 6조), IPP 고지 포함. 휴대폰 앱에는 ONNX Runtime 계획이라 해당 없을 가능성이 높음. **numpy 호환**: 메타데이터 `numpy>=2; python_version >= "3.9"`(상한 없음) → `.venv`의 Python 3.12.10, numpy 2.5.5와 메타데이터상 충돌 없음(실제 설치 시험은 안 함). 주의: mediapipe를 같이 깔면 mediapipe가 `opencv-contrib-python`을 요구해 같은 `cv2`를 두 패키지가 덮어씀 → 둘 중 하나만 설치. OpenCV 5.x에서는 YuNet 2026may 파일을 씀 | 패키지 라이선스와 의존성(`license` "Apache 2.0", `requires_dist`, 휠 크기): https://pypi.org/pypi/opencv-python-headless/5.1.0.95/json . README(Licensing, FFmpeg LGPLv2.1, Qt는 non-headless만): https://github.com/opencv/opencv-python/blob/4.x/README.md . 서드파티 목록(구성 요소별 "redistributed within ... packages" 문구, IPP 조항, Windows CLapack): https://github.com/opencv/opencv-python/blob/5.x/LICENSE-3RD-PARTY.txt . OpenCV 본체: https://github.com/opencv/opencv/blob/4.x/LICENSE . 확인일 2026-12-18 |
| mediapipe 1.4.0 (PyPI, 2026-12-11 업로드). Windows x64 휠 `mediapipe-1.4.0-py3-none-win_amd64.whl` 34,730,902바이트(약 35MB). 받는 곳: https://pypi.org/project/mediapipe/1.4.0/ (파일: https://files.pythonhosted.org/packages/e2/d7/39833dd73c62f82802000b98c579a7e0beabb0b0a67b26c2536ccb0f1582/mediapipe-1.4.0-py3-none-win_amd64.whl ) | 얼굴 선별 대안(BlazeFace 실행) | 조건부 | mediapipe 본체 Apache-2.0(저장소 LICENSE, 일부 UTF 유틸은 Lucent 허용형 고지). 상업 이용 제한 없음, 배포 시 고지 유지. **같이 깔리는 것(1.4.0 `requires_dist`)**: opencv-contrib-python(5.1.0.95 기준 Windows 휠 59,258,619바이트, Apache-2.0, 서드파티 구성은 위 opencv 행과 같은 목록), matplotlib(3.11.2, Windows cp312 휠 9,349,409바이트, matplotlib 라이선스(PSF형)), sounddevice(0.5.x, MIT, Windows 휠 1,009,630바이트), absl-py(Apache-2.0), flatbuffers(~=25.9, Apache-2.0), certifi(MPL-2.0: 파일 그대로 쓰면 의무는 고지 정도), numpy(상한 없음). 합계 약 105MB 이상이며 matplotlib의 하위 의존 패키지(pillow, fonttools, contourpy, kiwisolver 등)는 판정하지 않음 → 설치하려면 그 목록을 먼저 판정 받음. 조건: 내부 도구 사용은 의무 없음, 배포 시 각 고지 유지. opencv-python-headless와 동시 설치 금지(같은 `cv2`) | PyPI 메타데이터(1.4.0 휠 목록, 크기, 분류자 Python 3.9~3.14): https://pypi.org/pypi/mediapipe/1.4.0/json , 최신 판 `requires_dist`: https://pypi.org/pypi/mediapipe/json . 저장소 LICENSE: https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE . 의존 패키지: https://pypi.org/pypi/<패키지>/json (opencv-contrib-python, matplotlib, sounddevice, absl-py, flatbuffers, certifi). 확인일 2026-12-18 |
| ONNX Runtime | 기기 안 추론 | 확인 중 | | |
| three.js | 3D 뷰어 | 확인 중 | | |
| 사진 저장소 A: Cloudflare R2 + Workers (무료 한도, Self-Serve 계정) | 수집 웹페이지 | 조건부 | **상업 이용**: Self-Serve Subscription Agreement에 무료 플랜의 상업 이용을 막는 조항 없음(2027-01-15 시행 새 판도 같음). 금지는 남의 계정 대리 가입, 접근 판매(2.2.1(a)), 무료 서비스에서 카드 정보 수집(2.2.1(h)), 불법 행위(2.7) 등이며 우리와 무관. **콘텐츠 권리**: 사진의 권리는 우리와 올린 사람에게 남고 Cloudflare는 서비스 제공에 필요한 만큼만 씀(2.5.1). 개발자 플랫폼(R2, Workers 포함) 서비스별 약관 5조: "서비스 제공에 필요한 경우 외에는 고객 콘텐츠를 참조하거나 쓰지 않음". AI 학습에 쓴다는 조항 없음(학습 문구는 Workers AI, AI Gateway에만 있음, 우리는 안 씀). **개인정보**: 약관 6.1이 DPA를 "참조로 포함"한다고 적어 Self-Serve(무료 포함) 계정에도 DPA가 걸리는 구조. DPA: 서비스 제공 목적 외 처리 금지(3.1(a)), 마케팅 금지(3.1(b)), 권한자만 접근(3.1(d)), 하위 처리자 30일 전 공지(4.4), EEA 밖 처리 예정(6.1), 암호화(부속서 2). 한국법은 DPA에 이름이 없음(적용 법률 정의 1.1(c)는 "주 계약에 따른 처리에 적용되는 모든 법"이라 포괄). **위험과 조건**: (1) 무료 서비스는 Cloudflare 재량으로 끝낼 수 있고 손해 책임 없음(2.6), 이유 없이 정지 가능(8) → 클라우드를 유일한 사본으로 두지 않음(노트북이 밤마다 가져가는 설계 유지). (2) 버킷은 비공개 유지: 공식 문서 "기본적으로 버킷은 절대 공개되지 않으며 공개하려면 명시적 허락이 필요". r2.dev 공개 주소와 사용자 도메인 연결을 켜지 않음. (3) 저장 국가는 보장 안 됨: 위치 힌트 apac는 "최선의 노력, 보장 아님", 관할 지정은 eu, us, fedramp만 → 동의문에 그대로 적음(아래 동의문). (4) R2를 켜려면 "R2 구독 checkout"을 거쳐야 하고(시작하기 문서), 결제 정책은 "구독을 켜기 전에 유효한 결제 수단"을 요구, 사용량 서비스는 카드 사전 승인 가능 → 결제 수단 등록이 필요할 가능성이 높음(공식 문서에 "카드 필수"라는 문장은 없음). 대표님 결제 승인 사항. 결제가 실패하면 R2 접근이 막힘(결제 정책). (5) 유료 전환 시 환불 없음(4.3), 사용 시작일부터 청구(4.1). (6) 가입은 대표님 본인 명의로(2.2.1(a)). (7) Worker 로그에 좌표, 키를 쓰지 않음(PLAN 3절과 같음) | Self-Serve Subscription Agreement 2.2.1, 2.5, 2.6, 2.7, 4.1, 4.3, 6.1, 8: https://www.cloudflare.com/terms/ . 2027-01-15 시행 새 판(같은 조항 번호, 준거법 캘리포니아 13조, 중재 17조): https://www.cloudflare.com/terms-update/ (현행판과 줄 단위 비교는 못 함). DPA v6.4(2026-04-03 시행) 전문, 1.1(c), 3.1, 4.4, 6.1, 부속서 2: https://www.cloudflare.com/cloudflare-customer-dpa/ . 개발자 플랫폼 서비스별 약관 1, 2, 4, 5, 8, 9조(2026-12-14 수정): https://www.cloudflare.com/service-specific-terms-developer-platform/ . 비공개 기본값: https://developers.cloudflare.com/r2/buckets/public-buckets/ . 구독 checkout: https://developers.cloudflare.com/r2/get-started/ . 결제 수단, 사전 승인: https://developers.cloudflare.com/billing/understand/billing-policy/ . 위치 힌트(2026-12-08 수정): https://developers.cloudflare.com/r2/reference/data-location/ . 확인일 2026-12-18 |
| 사진 저장소 B: Vercel Blob + Vercel Hobby(무료) | 수집 웹페이지 | 불가 | 이유 두 가지. (1) 약관 4조: "Hobby 플랜의 서비스는 개인적 또는 비상업적 용도로만". 약관에 "상업"의 정의가 없고 Fair Use Guidelines의 예시 칸("Examples of fair use", "Never fair use")은 공식 페이지에서도 내용이 비어 있음. 나중에 수익을 낼 앱의 학습 데이터를 모으는 것은 사업 준비 활동이라 "비상업"이라고 보기 어려움. 애매한 상태에서 Vercel이 프로젝트를 예고 없이 내릴 수 있음(4조). (2) **약관 3조(Model Training)**: Hobby와 Pro 체험판 사용자는 Vercel이 "Your Content"(올린 모든 것)를 자체 AI 학습에 쓰고, 제3자의 제품 개발 목적으로 **제3자와 공유**하는 데 동의한 것으로 봄. 팀 설정에서 끌 수 있다고 적혀 있으나 기본값이 켜짐. 동료의 위치 포함 사진을 이렇게 넘기는 것은 우리가 동의받는 목적을 벗어나 개인정보 보호법 15조, 17조 문제가 생김. (3) DPA 1조: DPA는 "Enterprise와 Pro 플랜 고객"에게만 적용 → Hobby에는 처리 위탁 문서(개인정보 보호법 26조 1항)가 없음 | 이용약관 3조, 4조, 8조, 11.1조(2026-10-19 수정): https://vercel.com/legal/terms . Fair Use Guidelines(2026-12-15 수정, 예시 칸 비어 있음): https://vercel.com/docs/limits/fair-use-guidelines . Hobby 문서: https://vercel.com/docs/plans/hobby . DPA 1조, 13.1조(2026-03-17 수정, 2026-03-31 시행): https://vercel.com/legal/dpa . 확인일 2026-12-18 |
| 사진 저장소 C: Vercel Blob + Vercel Pro(월 $20) | 수집 웹페이지 | 조건부 | 상업 이용 제한 없음. DPA 적용(1조, Pro 고객). 유료 Pro는 AI 학습(Model Training)이 기본 꺼짐(약관 3조), **켜지 않음**을 조건으로 함. 체험판(trial) Pro는 Hobby와 같이 학습이 기본 켜짐 → 체험판 기간에는 사진을 올리지 않거나 팀 설정에서 끔. Blob 저장 지역을 서울(icn1)로 고를 수 있으나 DPA 13.1: "주 처리 시설은 미국", 하위 처리자가 있는 곳에서도 처리 가능 → 저장이 서울이어도 국외 이전 동의는 똑같이 받음. 결제(월 $20) 대표님 승인 사항 | 위 B행의 약관 3조, DPA 1조, 13.1조. 서울 지역: https://vercel.com/docs/vercel-blob . 확인일 2026-12-18 |

## 수집 웹페이지: 개인정보, 위치정보, 동의 (M0-6, M0-7, 2026-12-18, henry)

> 법률 자문이 아니라 법령 원문과 약관을 읽고 정리한 확인 결과입니다. 출시 전에는 전문가 검토를 받는 것이 좋습니다.
> 근거 법령(국가법령정보센터 원문, 확인일 2026-12-18): 개인정보 보호법(법률 제21445호, 2026-09-11 시행) 2조, 15조, 17조, 21조, 22조, 22조의2, 26조, 28조의8, 58조 https://www.law.go.kr/법령/개인정보보호법 . 위치정보의 보호 및 이용 등에 관한 법률(2025-10-01 시행) 2조, 5조, 9조, 9조의2, 15조, 39조, 40조 https://www.law.go.kr/법령/위치정보의보호및이용등에관한법률

### 1. 개인정보 보호법이 적용되는가
- 적용된다고 보고 준비합니다. "개인정보처리자"는 "업무를 목적으로 개인정보파일을 운용하기 위하여 개인정보를 처리하는 ... 개인 등"(2조 5호)입니다. 나중에 팔 앱의 학습 데이터를 체계적으로 모으는 것은 업무 목적으로 볼 가능성이 높습니다
- 동호회 예외(58조 3항: 친목 단체 운영을 위한 처리는 15조, 30조 등 일부 제외)는 쓰지 않습니다. 우리 목적은 친목이 아니라 앱 개발입니다
- 개인정보에 해당하는 것: 올린 사람 키 ID(이름과 연결됨), 사진 속 위치(EXIF), 업로드 순간 위치와 방향, 시각, 기기 정보, 사진에 찍힌 사람
- 수집 근거는 동의(15조 1항 1호). 알릴 것 4가지(15조 2항): 목적, 항목, 보유 기간, 거부할 권리와 거부 시 불이익
- 동의는 항목별로 나눠 받습니다(22조 1항)

### 2. 해외 클라우드 저장: 처리위탁(26조)인가 국외 이전(28조의8)인가
- **둘 다에 해당한다고 보고 두 조항을 다 지킵니다**
- Cloudflare(또는 Vercel)는 우리 지시에 따라 저장만 하는 수탁자(처리자)입니다. 26조 1항은 위탁 내용을 담은 "문서"를 요구하는데, 각 회사의 DPA(목적 외 처리 금지, 보호 조치)가 그 문서 역할을 합니다. Vercel Hobby는 DPA가 없어 이 점에서도 맞지 않습니다
- 26조 2항: 위탁하는 일과 수탁자를 정보주체가 언제든 쉽게 확인할 수 있게 공개 → 동의 화면과 웹페이지의 "개인정보 안내" 링크에 적습니다
- 28조의8 1항은 국외로 "제공·처리위탁·보관"하는 것을 모두 "이전"으로 봅니다. 해외 회사의 해외 데이터센터에 사진을 두는 것은 국외 보관이라 국외 이전입니다
- 허용 근거 중 우리에게 맞는 것은 **1호 "국외 이전에 관한 별도의 동의"**뿐입니다. 3호(계약 이행에 필요한 위탁·보관, 처리방침 공개로 갈음)는 동료와 계약 관계가 아니라 맞지 않고, 4호(보호위원회 고시 인증), 5호(동등성 인정)에 Cloudflare나 미국이 해당하는지는 확인하지 못했습니다
- 별도 동의 전에 미리 알릴 것(28조의8 2항): 이전 항목, 이전 국가와 시기와 방법, 받는 자의 이름과 연락처, 받는 자의 이용 목적과 보유 기간, 거부 방법과 절차와 거부 효과
- **약점**: R2는 저장 국가를 보장하지 않습니다(아시아·태평양 힌트만). 법은 "국가"를 알리라고 하므로 "아시아·태평양 지역 데이터센터(국가는 Cloudflare가 정함, 보장되지 않음), 운영 회사는 미국 법인"처럼 아는 만큼 정확히 적습니다. 국가를 하나로 특정해야 한다고 보면 Vercel Pro(서울 저장)가 이 점은 낫지만 Vercel도 주 처리 시설이 미국이라고 적고 있어 완전히 해결되지는 않습니다

### 3. 위치정보법
- **업로드 순간의 폰 위치는 개인위치정보로 보고 동의를 받습니다.** 위치정보는 "전기통신설비 및 전기통신회선설비를 이용하여 측위된" 장소 정보(2조 1호)이고, 특정 개인과 쉽게 결합되면 개인위치정보(2조 2호)입니다. 폰 브라우저의 위치(GPS, 와이파이, 기지국 보정)를 키 ID와 함께 받으므로 해당한다고 봅니다
- 15조 1항은 "누구든지" 동의 없이 개인위치정보를 수집, 이용, 제공하지 못하게 합니다. 사업자 신고 여부와 상관없이 적용되고, 어기면 3년 이하 징역 또는 3천만원 이하 벌금(40조 4호)입니다 → 동의 없이는 절대 받지 않습니다
- 사진 EXIF의 GPS 값이 이 법의 "위치정보"인지는 공식 해석을 찾지 못했습니다(확인 중). 안전하게 같은 동의로 덮습니다
- **신고·등록은 지금은 필요 없다고 봅니다.** 위치기반서비스사업 신고(9조)는 위치정보를 이용한 서비스를 "사업으로 영위"할 때, 위치정보사업 등록(5조)은 위치정보를 모아 다른 사업자에게 제공하는 것을 사업으로 할 때입니다. 지인 6명에게서 학습용 사진을 받는 비공개 페이지는 둘 다 아닌 것으로 봅니다
- **앱 출시 때는 다시 봅니다.** 앱이 폰 위치를 써서 봉우리 이름을 보여주면 위치기반서비스가 되어 9조 신고 대상이 될 가능성이 높습니다. 소상공인이나 1인 창조기업이면 신고 없이 시작하고 1개월 안에 신고할 수 있습니다(9조의2). 위치를 서버로 보내지 않고 기기 안에서만 쓰는 경우도 신고 대상인지는 확인하지 못했습니다(방송미디어통신위원회 해설서, 위반사례집 확인 필요)

### 4. 수집 웹페이지 설계에 주는 영향 (hana, 메인 세션 반영 요청)
1. 저장소는 Vercel Hobby를 쓰지 않습니다(불가). Cloudflare R2(조건부) 또는 Vercel Pro(조건부)
2. 동의 체크박스를 **세 개**로 나눕니다: (1) 사진과 정보의 수집·이용(필수), (2) 위치정보 수집·이용(필수, 위치 없는 사진은 쓸모가 작기 때문. 단 아래 3번 참고), (3) 해외 클라우드 저장(국외 이전, 필수). 하나라도 안 하면 올리기를 잠그고 그 이유를 화면에 적습니다(거부 시 불이익 고지)
3. **업로드 순간 위치와 방향은 따로 켜는 선택 항목으로 바꾸기를 권합니다**(기본 꺼짐). 이유: 사진 방향과 다를 수 있어 가치가 등급 C 참고값 정도이고(PLAN 3절), 지금 위치를 실시간으로 받는 것이 위치정보법상 가장 민감합니다. 켜지 않은 사람은 사진에 들어 있는 EXIF만 씁니다. 사진에서 위치를 빼고 싶은 사람은 폰 설정에서 지우고 올리면 되므로 동의문에 그 방법을 적습니다
4. 동의 문구 판 번호, 시각, 체크한 항목을 메타데이터에 저장(PLAN 6절 유지). 문구를 바꾸면 다시 받음(15조 2항, 28조의8 3항)
5. 사진 속 다른 사람(동료, 지나가는 사람)은 동의할 수 없으므로 "알아볼 수 있는 사람이 나온 사진은 올리지 말아 주세요"를 화면에 적고, 들어오면 얼굴 검사 후 학습과 시연에서 빼고 클라우드 사본은 지웁니다(원칙 5)
6. 클라우드 사본은 노트북이 받아 백업을 확인한 뒤 지우는 운영을 권합니다(보관 기간 최소화, 21조 파기). 삭제 실행은 대표님 승인 사항
7. 14세 미만에게는 키를 주지 않습니다(14세 미만은 법정대리인 동의 필요, 22조의2)
8. 웹페이지에 "개인정보 안내" 링크를 두고 아래 동의문 전문과 수탁자(회사 이름, 연락처)를 언제든 볼 수 있게 합니다(26조 2항)
9. 철회 처리 방법: 대표님이 해시 목록에서 키를 빼고(PLAN 5절), 원본과 메타데이터를 지우고, `data/manifest/photos.csv`에서 그 키 ID의 사진을 학습 제외로 표시. 이미 학습된 모델은 다시 학습하지 않는다는 점을 동의문에 미리 밝힙니다

### 5. 동의문 제안 (판 v1, hana가 그대로 옮김)

> `[ ]` 안은 대표님이 정할 값입니다. Cloudflare 기준이며, Vercel Pro로 정하면 "저장 위치" 줄을 바꿉니다.

**산 사진 수집 동의 (판 v1)**

이 페이지는 [운영자 이름]이 초대한 분만 쓰는 비공개 페이지입니다. 아래를 읽고 동의하시면 사진을 올릴 수 있습니다.

1. 무엇에 쓰나요
   - 사진 속 산봉우리를 자동으로 알아보는 프로그램(인공지능 모델)을 학습시키고 성능을 평가하는 데 씁니다
   - 이 모델은 앞으로 **유료 판매나 광고 등으로 수익을 낼 수 있는 앱**에 들어갈 수 있습니다
   - 사진 자체를 앱, 홍보물, 인터넷에 공개하거나 다른 사람에게 팔거나 넘기지 않습니다. 공개가 필요하면 그 사진마다 따로 여쭙니다

2. 무엇을 받나요
   - 사진 원본(사진 파일에 든 정보 포함: 촬영 위치, 고도, 촬영 시각, 카메라 종류와 설정)
   - 올린 시각, 휴대폰 운영체제와 브라우저 종류
   - 올린 사람을 구분하는 번호(이름은 운영자 컴퓨터에만 따로 보관)
   - 적어 주신 산 이름과 메모
   - (선택한 분만) 올리는 순간의 휴대폰 위치, 위치 정확도, 휴대폰 방향(나침반)과 기울기
   - 휴대폰 고유번호, 연락처, 다른 앱 정보는 받지 않습니다

3. 어디에 두나요 (해외 저장)
   - 받는 곳: Cloudflare, Inc.(미국 법인, 연락처 https://www.cloudflare.com/privacypolicy/ 의 개인정보 문의처)의 저장 서비스 R2
   - 저장 위치: 아시아·태평양 지역 데이터센터를 우선 쓰도록 설정하지만 **어느 나라에 저장될지는 Cloudflare가 정하며 보장되지 않습니다.** Cloudflare와 그 하위 처리자가 있는 다른 나라(미국 등)에서 처리될 수 있습니다
   - 시기와 방법: 사진을 올릴 때 암호화된 인터넷 연결로 보냅니다
   - Cloudflare는 저장 서비스를 제공하는 일에만 이 정보를 쓰고 다른 목적으로 쓰지 않기로 약속하고 있습니다
   - 운영자 컴퓨터가 매일 밤 사진을 내려받고, 백업이 확인되면 Cloudflare의 사본은 [30]일 안에 지웁니다

4. 얼마나 보관하나요
   - 운영자 컴퓨터의 사진과 정보: 모델 개발이 끝나거나 동의를 철회하실 때까지, 길어도 [수집일로부터 5년]까지 보관하고 그 뒤 지웁니다

5. 얼굴과 다른 사람
   - 알아볼 수 있는 사람(본인, 동료, 지나가는 사람)이 나온 사진은 올리지 말아 주세요
   - 들어온 경우 학습과 시연에서 빼고 해외 저장소의 사본도 지웁니다

6. 동의하지 않거나 철회하려면
   - 동의하지 않으셔도 됩니다. 다만 아래 필수 항목에 동의하지 않으시면 이 페이지로 사진을 올릴 수 없습니다. 선택 항목은 동의하지 않아도 올릴 수 있습니다
   - 언제든 [운영자 연락처]로 말씀하시면 동의를 철회할 수 있습니다. 그러면 접속 키를 끊고, 올리신 사진과 정보를 [7]일 안에 지우고, 앞으로 학습과 평가에서 뺍니다
   - 이미 학습이 끝난 모델에서 특정 사진의 영향만 골라 지우는 것은 기술적으로 어렵습니다. 그래서 철회 전에 학습된 모델은 그대로 쓰일 수 있고, 새로 학습할 때부터 빠집니다
   - 사진에서 위치를 빼고 올리고 싶으시면 휴대폰 사진 공유 설정에서 위치 정보를 끄고 올리시면 됩니다(위치가 없으면 쓸모가 줄 수 있습니다)

**동의 항목** (따로 체크)
- [ ] (필수) 위 1, 2, 4, 5, 6의 내용으로 사진과 정보를 수집·이용하는 데 동의합니다
- [ ] (필수) 사진에 들어 있는 촬영 위치 정보를 위 목적으로 수집·이용하는 데 동의합니다
- [ ] (필수) 위 3의 내용으로 사진과 정보를 해외(Cloudflare)에 보관하는 것(개인정보 국외 이전)에 동의합니다
- [ ] (선택) 올리는 순간의 휴대폰 위치와 방향을 함께 보내는 데 동의합니다
- [ ] 저는 만 14세 이상입니다

동의 문구 판: v1 / 동의 시각은 올리는 사진마다 함께 저장됩니다.

### 6. 확인하지 못한 것
- 사진 EXIF의 GPS 값이 위치정보법상 "위치정보"인지에 대한 공식 해석(방송미디어통신위원회, KISA 해설서와 위반사례집)
- 앱 출시 후 기기 안에서만 위치를 쓰는 기능이 9조 신고 대상인지
- Cloudflare나 미국이 28조의8 1항 4호(고시 인증) 또는 5호(동등성 인정)에 해당하는지. 해당하면 별도 동의 대신 쓸 수 있으나, 지금은 동의로 갑니다
- Cloudflare DPA가 Self-Serve 계정에 "서명 없이" 적용되는 시점: DPA 머리말은 "서명했거나 달리 합의한 날"부터라고 적고, Self-Serve 약관 6.1이 DPA를 참조로 포함하므로 가입 동의로 합의된 것으로 봤습니다
- R2를 켤 때 카드 등록이 꼭 필요한지(대시보드 화면을 봐야 함, 가입 안 함)
- Cloudflare 약관 현행판과 2027-01-15 새 판의 줄 단위 차이(검토한 조항에서 우리에게 불리한 변경은 찾지 못함)
- Vercel Fair Use Guidelines의 예시 내용(공식 페이지에서 칸이 비어 있음)
