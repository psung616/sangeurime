# 사진 저장소 비교 (M0-7)

> 작성: hana, 2026-12-18. 조사만 했습니다 (가입, 설치, 내려받기 없음). 공개 문서만 읽었습니다.
> henry가 약관을 검토한 뒤 대표님이 고릅니다. 검토할 조항은 7절.
> **결정 (D-026, 2026-12-18): (가) Cloudflare R2 + Workers.** B(Vercel Hobby)는 henry 판정 "불가" (약관 4조 비상업 전용, 약관 3조 AI 학습 기본 켜짐, DPA 없음).
> 표시: **확인 못 함** = 공개 문서에서 답을 찾지 못한 것. 가격은 미국 달러, 세금 별도.

## 1. 우리 규모 (가정)
- 올리는 사람: 대표님 + 동료 약 5명
- 사진: 1년에 약 2,000장, 원본 평균 약 5MB → **1년에 약 10GB** (안드로이드 고화소 원본은 장당 10~20MB일 수 있어 실제로는 더 클 수 있음)
- 사진 1장마다 저장 2번 (사진 원본 + 작은 메타데이터 파일)
- 노트북이 밤마다 새 사진을 내려받음 → 내려받는 양도 1년에 약 10GB
- 몰리는 날: 산행 하루에 1인 100~300장 → 하루 0.5~1.5GB가 한꺼번에 올라올 수 있음

## 2. 비교한 묶음
사진 저장소만 고르는 것이 아니라 **웹페이지를 올릴 곳 + 접속 키를 확인하고 업로드 허가를 내주는 작은 서버**까지 한 묶음으로 봤습니다.

| 묶음 | 사진 저장소 | 웹페이지(PWA) + 작은 서버 |
|---|---|---|
| A. Cloudflare | R2 | Workers (정적 파일 제공 + API 한 곳에서). Pages도 가능하며 Pages Functions는 Workers와 같은 요금 |
| B. Vercel 무료 | Vercel Blob (Hobby) | Vercel Hobby + Functions |
| C. Vercel 유료 | Vercel Blob (Pro) | Vercel Pro + Functions |

## 3. Cloudflare R2 + Workers

### 무료 한도 (매달)
- R2 저장: 10GB-월 (Standard만)
- R2 쓰기류(Class A, 올리기, 목록): 100만 번
- R2 읽기류(Class B, 내려받기): 1,000만 번
- R2 내보내기(egress, 내려받는 데이터 양): **무료, 한도 없음** (유료에서도 무료)
- Workers 무료: 하루 10만 요청, 요청당 CPU 10ms, 메모리 128MB, 요청 본문 최대 100MB
- 정적 파일(웹페이지 자체) 요청: 무료, 한도 없음

### 넘으면 드는 돈
- 저장 $0.0185/GB-월, 쓰기류 $4.50/100만, 읽기류 $0.36/100만, 내보내기 무료
- Workers 유료는 계정당 최소 $5/월 (우리 규모에서는 필요 없음)

### 우리 규모 추정
| 기간 | 평균 저장량 | 저장 비용 | 작업 횟수 | 합계 |
|---|---|---|---|---|
| 1년차 | 약 5GB | 무료 (10GB 안) | 1년 약 5천 번, 무료 한도의 1% 미만 | **$0** |
| 2년차 | 약 15GB | (15−10) × 0.0185 ≈ $0.09/월 | 무료 | 약 $1/년 |
| 3년차 | 약 25GB | ≈ $0.28/월 | 무료 | 약 $3.4/년 |
- 노트북이 내려받고 백업을 확인한 뒤 클라우드 사본을 지우면 계속 $0 (삭제는 대표님 승인 사항)
- 몰리는 날(1.5GB)도 한도와 무관 (월 평균으로 계산)

### 결제 수단
- R2를 쓰려면 대시보드에서 "R2 구독" 결제 절차(checkout)를 거쳐야 한다고 문서에 적혀 있음. "R2는 무료로 시작"한다고도 적혀 있음
- 결제 정책 문서: "구독을 켜기 전에 유효한 결제 수단을 쓰고 있는지 확인하라", "사용량 기반 서비스는 신용카드를 사전 승인할 수 있다"
- → **카드나 PayPal 등록이 필요할 가능성이 높음. 무료 한도 안이면 청구는 $0. 정확히 필요한지는 확인 못 함** (대시보드 화면을 봐야 알 수 있음)
- Workers 무료 플랜만 쓰는 것은 결제 수단 없이 가능한 것으로 알려져 있으나 문서에서 확인 못 함

### 상업 이용
- Self-Serve Subscription Agreement(약관)에 **무료 플랜의 상업 이용을 금지하는 조항은 없음**
- 다만 무료 서비스는 Cloudflare가 "재량으로" 끝낼 수 있고, 무료 서비스로 생긴 피해에 책임지지 않음(2.6조). 이유 없이 정지 가능(8조)
- 약관 새 판이 **2027-01-15**부터 적용된다고 공지됨 → henry가 새 판도 확인

### 데이터 위치와 개인정보
- 버킷을 만들 때 "위치 힌트" apac(아시아태평양)를 고를 수 있음. 하지만 **"최선의 노력이지 보장이 아님"**
- 저장 위치를 보장하는 "관할 제한"은 EU, 미국, FedRAMP뿐. **한국 지정은 없음**
- 개인정보 처리는 DPA(데이터 처리 부속서)를 따름 (약관 6.1조가 DPA를 포함). DPA: EEA 밖에서 처리할 수 있음(6.1), 권한 있는 직원만 접근(3.1(d)), 마케팅에 쓰지 않음(3.1(b)), 디스크 암호화(부속서 2), 하위 처리자 목록 공개(4.4)
- 약관 6.1조의 문구는 유럽, 캘리포니아(CCPA) 개인정보를 기준으로 쓰여 있음. **한국 개인정보보호법 기준 적용 여부는 확인 못 함**

### 비공개 접근
- 버킷을 공개로 설정하지 않으면 인증 없이는 읽을 수 없음 (공개 버킷은 따로 켜는 기능). 기본값이 비공개라는 문장은 문서에서 직접 찾지 못함 → **확인 못 함** (만들 때 공개 설정을 켜지 않으면 됨)
- 올리기: Worker가 접속 키를 확인한 뒤 **서명된 주소(presigned URL)**를 줌. 1초~7일 유효, PUT 지원. 브라우저에서 바로 올리려면 버킷에 CORS 설정 필요
- 또는 Worker가 사진을 받아 R2에 바로 씀 (요청 본문 100MB 한도)
- 노트북 내려받기: Worker의 관리자 전용 주소(관리자 키 확인) 또는 읽기 전용 R2 토큰

### 묶임(lock-in)과 내보내기
- R2는 **S3 호환 API** → rclone, aws cli 같은 흔한 도구로 전부 내보낼 수 있음. 다른 S3 호환 저장소로 옮기기 쉬움
- Worker 코드 중 R2 연결 부분만 Cloudflare 전용 (작은 부분)

## 4. Vercel Blob + Vercel Hobby (무료)

### 무료 한도 (Hobby, 매달)
- Blob 저장 **1GB**, 단순 작업(읽기) 1만 번, 고급 작업(올리기, 복사, 목록) **2,000번**, Blob 내보내기 10GB
- Functions 호출 100만 번, Active CPU 4시간, Fast Data Transfer 100GB
- **한도를 넘으면 돈은 안 내지만 Blob을 쓸 수 없고, 30일을 기다려야 다시 쓸 수 있음.** 정지된 Hobby 팀은 30일 뒤 저절로 풀리지 않는다는 문장도 있음
- 고급 작업에는 대시보드에서 파일 목록을 보는 것도 포함됨
- Functions 요청 본문 4.5MB 한도 → 사진은 브라우저에서 Blob으로 바로 올리는 "client upload" 방식이 필요

### 우리 규모 추정
- 1년 10GB인데 저장 한도가 1GB → **밤마다 내려받고 바로 지워야만** 버틸 수 있음
- 산행 하루 300장 × 5MB = 1.5GB → 그날 밤 내려받기 전에 **1GB를 넘어 최대 30일 동안 업로드가 막힐 수 있음**
- 사진 1장당 고급 작업 2번(사진 + 메타데이터) → 한 달 1,000장이면 한도 2,000번에 닿음. 목록 조회까지 합치면 더 빨리 닿음
- 비용 $0, 대신 위 한도 때문에 실제 수집이 멈출 위험이 큼

### 결제 수단
- Hobby 문서에는 카드 입력이 Pro로 올릴 때만 나옴 → **카드 없이 시작 가능한 것으로 보임** (가입 화면 자체는 확인 못 함)

### 상업 이용 (중요)
- 이용약관 4조: **"Hobby 플랜의 서비스는 개인적 또는 비상업적 용도로만 사용해야 합니다"** ("You shall only use the Services under a Hobby plan for your personal or non-commercial use.")
- 약관 안에 "상업적"의 정의는 없음. Fair Use Guidelines 페이지에 예시 칸("Examples of fair use", "Never fair use")이 있으나 내용이 읽히지 않음 → **예시 내용은 확인 못 함**
- 나중에 돈을 벌 앱의 학습 데이터를 모으는 사이트가 "비상업"인지 애매함 → henry 판단 필요. 애매하면 쓰지 않는 쪽이 안전

### 데이터 위치와 개인정보
- Blob 저장소를 만들 때 지역을 고름: **서울(icn1) 선택 가능**, 만든 뒤 못 바꿈. 지역이 정해진다는 점은 R2보다 명확함
- 내부적으로 Amazon S3 위에 저장됨 (Vercel 문서)
- DPA 1조: DPA는 **"Enterprise와 Pro 플랜 고객"**에게 적용된다고 적힘 → **Hobby에는 DPA가 적용되지 않는 것으로 보임**. DPA 13.1조: 주 처리 시설은 미국, 하위 처리자가 있는 어디서든 처리 가능

### 비공개 접근
- Blob 저장소를 "Private"로 만들면 모든 읽기와 쓰기에 인증이 필요. 공개/비공개는 만든 뒤 못 바꿈
- 올리기: 서버 함수가 접속 키를 확인한 뒤 짧은 업로드 토큰을 발급(`onBeforeGenerateToken`). 크기와 파일 종류 제한 가능
- 업로드 완료 알림(`onUploadCompleted`)은 Vercel이 우리 서버를 불러야 해서 **노트북 로컬 개발 중에는 동작하지 않음** (터널 필요)
- 노트북 내려받기: 읽기·쓰기 토큰(`BLOB_READ_WRITE_TOKEN`)으로 직접 받음. 이 토큰은 강력하므로 `.env`에만 두어야 함 (읽기 전용 토큰은 문서에서 못 찾음)

### 묶임과 내보내기
- Vercel 전용 API(SDK). 목록 + 내려받기로 전부 꺼낼 수는 있음. 밑의 S3에 직접 접근은 불가
- 비공개 파일 전달은 Vercel Functions를 거쳐야 함

## 5. Vercel Blob + Vercel Pro (유료)
- Pro: **월 $20**(사용료 $20 크레딧 포함), 카드 필수
- 서울(icn1) 단가: 저장 $0.025/GB, 고급 작업 $4.50/100만, 단순 작업 $0.35/100만, Blob 내보내기 $0.117/GB, Fast Data Transfer $0.35/GB
- 우리 규모 사용료는 월 $1 미만 → 크레딧 안에서 해결. 실제 비용은 **월 $20 = 연 $240**
- 상업 이용 제한 없음, DPA 적용, 서울 지역 고정, 사용량 상한(Spend Management) 설정 가능
- 단점: 우리 규모에 비해 비쌈

## 6. 비교표

| 항목 | A. Cloudflare R2 + Workers | B. Vercel Blob + Hobby | C. Vercel Blob + Pro |
|---|---|---|---|
| 무료 저장 | 10GB-월 | 1GB | (유료) |
| 무료 작업 | 쓰기 100만, 읽기 1,000만/월 | 고급 2,000, 단순 1만/월 | (유료) |
| 내려받기 비용 | 무료, 무제한 | 10GB/월까지 | $0.117/GB (크레딧 안) |
| 우리 규모 비용 | 1년차 $0, 이후 연 $1~4 | $0 | 연 $240 |
| 한도 넘으면 | 소액 청구 | **최대 30일 사용 중지** | 청구 (상한 설정 가능) |
| 결제 수단 | 필요할 가능성 높음 (확인 못 함) | 필요 없어 보임 | 필수 |
| 상업 이용 | 금지 조항 없음 | **개인·비상업만 (약관 4조)** | 가능 |
| AI 학습에 쓰임 | 해당 조항 없음 | **기본 켜짐 (약관 3조 Model Training, 제3자 공유 포함. 팀 설정에서 끌 수 있음)** | 유료 Pro는 기본 꺼짐 (체험판은 켜짐) |
| 저장 위치 | 아시아태평양 힌트(보장 아님), 한국 지정 불가 | 서울 선택 가능 | 서울 선택 가능 |
| DPA | 약관에 포함 (적용 범위 문구는 EU/CCPA 기준) | **적용 안 되는 것으로 보임** | 적용 |
| 비공개 | 비공개 버킷 + 서명 주소 | Private 저장소 + 업로드 토큰 | 같음 |
| 내보내기 | S3 호환, 쉬움 | 전용 API | 전용 API |
| 로컬 개발 | wrangler가 R2를 노트북에서 흉내 냄 (계정 없이) | 업로드 완료 알림은 터널 필요 | 같음 |
| 무료 서비스 위험 | Cloudflare가 무료 서비스를 재량으로 끝낼 수 있음 | 한도 초과 시 정지 | 낮음 |

## 7. henry가 검토할 조항
1. **Vercel 이용약관 4조 (Hobby)**: "개인적 또는 비상업적 용도로만". 앞으로 수익화할 앱의 학습 데이터 수집이 비상업에 해당하는지. https://vercel.com/legal/terms
2. **Vercel Fair Use Guidelines의 "Never fair use" 예시**: 상업 이용 예시가 있는지 (내가 내용을 못 읽음). https://vercel.com/docs/limits/fair-use-guidelines
3. **Vercel DPA 1조, 13.1조**: Hobby에 DPA가 없는지, 처리 장소. https://vercel.com/legal/dpa
4. **Cloudflare Self-Serve Subscription Agreement**: 2.5조(콘텐츠 권리), 2.6조(무료 서비스 종료, 면책), 2.7조(허용 사용), 4.1조(유료 서비스는 사용 시작일부터 청구), 4.3조(환불 없음), 6.1조(DPA 포함, 적용 범위가 EU/CCPA 문구), 8조(정지). **2027-01-15 시행 새 판**도 확인. https://www.cloudflare.com/terms/
5. **Cloudflare DPA**: 3.1조, 4.4조(하위 처리자), 6.1조(EEA 밖 처리), 부속서 2(암호화). 무료 계정에 자동 적용되는지. https://www.cloudflare.com/cloudflare-customer-dpa/
6. **Cloudflare 서비스별 약관(Service-Specific Terms)에 R2, Workers 조항이 있는지**: 나는 확인 못 함
7. **한국 개인정보보호법**: 동료의 사진(위치 포함)을 해외 클라우드에 두는 것이 처리 위탁(26조)인지 국외 이전(28조의8)인지, 동의 문구에 넣을 내용(회사 이름, 나라, 항목, 보관 기간, 철회 방법)
8. **위치정보법**: 웹페이지가 업로드 순간의 폰 위치를 받는 것이 개인위치정보 수집(15조 동의 등)에 해당하는지, 신고 대상인지
9. 동의 화면 문구 초안(`web/collect/PLAN.md` 6절) 검토

## 8. 선택지 (원칙 8)

**(가) Cloudflare R2 + Workers (추천)**
- 장점: 1년차 $0, 이후 연 몇 달러. 내려받기 무료. 상업 이용 금지 조항 없음. S3 호환이라 옮기기 쉬움. 노트북에서 계정 없이 전체를 흉내 내 개발·시험 가능. 한도가 넉넉해 산행 하루 몰림에도 멈추지 않음
- 단점: R2를 켤 때 결제 수단 등록이 필요할 가능성이 높음 (대표님 승인). 저장 위치를 한국으로 보장할 수 없음(아시아태평양 힌트만). 무료 서비스는 Cloudflare가 재량으로 끝낼 수 있음

**(나) Vercel Blob + Hobby (무료)**
- 장점: 카드 없이 시작 가능해 보임. 서울 지역 고정. 설정이 쉬움
- 단점: **약관상 개인·비상업 전용**이라 우리 목적과 맞지 않을 수 있음. **약관 3조: 올린 내용을 Vercel AI 학습에 쓰고 제3자와 공유하는 것이 기본 켜짐**(henry 확인, 끌 수 있으나 기본값이 켜짐). 저장 1GB, 고급 작업 2,000번이라 산행 하루에도 넘을 수 있고, 넘으면 최대 30일 업로드가 막힘. DPA 적용 안 되는 것으로 보임

**(다) Vercel Blob + Pro**
- 장점: 상업 이용 가능, 서울 지역, DPA 적용, 한도 걱정 적음
- 단점: 월 $20(연 $240), 카드 필수. 우리 규모에는 과함

**추천: (가)**. 이유: (1) 비용이 사실상 0이고 한도가 넉넉해 수집이 멈출 위험이 가장 작음 (2) 상업 이용 제한이 없어 나중에 다시 옮길 필요가 적음 (3) S3 호환이라 언제든 내보낼 수 있음 (4) 실기기 시험 전까지 노트북에서 전부 흉내 내 개발할 수 있어 배포 승인을 늦출 수 있음.
조건: henry가 7절 4~8번을 "사용 가능" 또는 "조건부"로 판정한 뒤, 대표님이 결제 수단 등록과 배포를 승인. 저장 위치가 한국으로 보장되지 않는 점은 동의 문구에 적음.

## 9. 출처 (확인일 모두 2026-12-18)
- R2 요금: https://developers.cloudflare.com/r2/pricing/
- R2 시작하기 (R2 구독 checkout): https://developers.cloudflare.com/r2/get-started/
- Cloudflare 결제 정책 (결제 수단, 사전 승인): https://developers.cloudflare.com/billing/understand/billing-policy/
- R2 서명 주소: https://developers.cloudflare.com/r2/api/s3/presigned-urls/
- R2 데이터 위치: https://developers.cloudflare.com/r2/reference/data-location/
- Workers 요금: https://developers.cloudflare.com/workers/platform/pricing/
- Workers 한도: https://developers.cloudflare.com/workers/platform/limits/
- Workers 정적 파일 요금: https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/
- Pages 한도: https://developers.cloudflare.com/pages/platform/limits/
- Cloudflare 약관: https://www.cloudflare.com/terms/
- Cloudflare DPA: https://www.cloudflare.com/cloudflare-customer-dpa/
- Vercel Blob 요금: https://vercel.com/docs/vercel-blob/usage-and-pricing
- Vercel Blob 개요 (지역, 비공개, S3 기반): https://vercel.com/docs/vercel-blob
- Vercel Blob 비공개 저장: https://vercel.com/docs/vercel-blob/private-storage
- Vercel Blob client upload: https://vercel.com/docs/vercel-blob/client-upload
- Vercel Hobby: https://vercel.com/docs/plans/hobby
- Vercel Fair Use: https://vercel.com/docs/limits/fair-use-guidelines
- Vercel 지역: https://vercel.com/docs/regions
- Vercel 서울 단가: https://vercel.com/docs/pricing/regional-pricing/icn1
- Vercel 요금표 (Pro $20): https://vercel.com/pricing
- Vercel 약관: https://vercel.com/legal/terms
- Vercel DPA: https://vercel.com/legal/dpa
