# M0-3 모델 후보 조사 (분할 백본, 매칭 방식, 공개 데이터셋)

> 작성: nadia, 2026-12-20. 상태: **조사만**. 아무것도 내려받거나 설치하지 않았습니다.
> 라이선스 판정은 henry가 합니다. 이 문서의 라이선스 내용은 판정이 아니라 **henry가 볼 근거 모음**입니다.
> 모든 라이선스 근거의 확인일은 **2026-12-20**입니다. 근거를 못 찾은 것은 "확인 필요"로 적었습니다.
> 속도, VRAM 숫자 중 "추정"은 제가 계산한 값이고 측정값이 아닙니다.

## 0. 한 줄 요약
- **거의 모든 사전학습 가중치가 ImageNet(비상업 연구 전용 약관)이나 비상업 데이터셋에서 나옵니다.** 코드가 Apache나 BSD여도 가중치는 따로 봐야 합니다. 이것이 henry가 먼저 판단할 가장 큰 문제입니다.
- 하늘/지형 분할은 어려운 문제가 아니라서 **사전학습 없이 처음부터 학습**도 현실적인 선택지입니다. M1 첫 실험은 이것으로 라이선스 문제 없이 시작할 수 있습니다.
- 매칭은 시험판 0의 고전 방식(하늘선 상관 + 나침반 벌점 + 겹친 능선)을 M2 기준선으로 그대로 이어 갑니다. 학습 기반은 M3.

---

## 1. 하늘/지형 분할 백본 후보 (모델 1)

### 1.1 후보 표

| # | 후보 | 파라미터 | 학습 VRAM (추정) | 폰 속도 (알려진 값) | 가중치 출처 | 코드 라이선스 | 가중치 라이선스 | 가중치를 만든 데이터 |
|---|---|---|---|---|---|---|---|---|
| A | **MobileNetV3-Large + LR-ASPP** (torchvision `lraspp_mobilenet_v3_large`) | 3.2M (분할 모델 전체) [1] | 512x512, 배치 8, fp16에서 2GB 안쪽 (추정) | 논문: Cityscapes에서 MobileNetV2 R-ASPP보다 30% 빠름 [2]. 절대값은 확인 필요. MobileNet-V3L-0.5x 분류(224px)는 Pixel 6 CPU 2.4ms [3] | torchvision 내장 (`weights=` 로 받음). 우리 `.venv`에 이미 torchvision 있음 | BSD-3 (기존 판정 "사용 가능", `docs/LICENSES.md`) | **따로 명시 없음.** torchvision 문서: "사전학습 모델은 학습 데이터에서 온 자체 라이선스나 조건이 있을 수 있고, 쓸 수 있는지 판단은 사용자 책임" [1] | 분할 가중치 `COCO_WITH_VOC_LABELS_V1`: COCO 부분집합(VOC 20종). 백본 `IMAGENET1K`: ImageNet. 둘 다 아래 데이터 문제 있음 |
| B | **MobileNetV4-Conv-S / -M** (timm) + 가벼운 분할 머리(우리 코드) | Conv-S 3.8M, Conv-M 9.2M (백본) [3][4] | Conv-S는 A와 비슷, Conv-M은 2~3GB (추정) | 분류 224px 기준 Conv-S: Pixel 6 CPU 2.4ms, iPhone 13 CoreML 0.6ms. Conv-M: 11.4ms / 1.1ms [3]. 분할 해상도에서는 더 느림 | Hugging Face `timm/mobilenetv4_conv_small.e2400_r224_in1k` [4] | Apache-2.0 [5] | HF 카드 태그는 apache-2.0 [4]. 그러나 timm 저장소 스스로 "가중치는 모두 ImageNet으로 학습, ImageNet은 비상업 연구용으로 공개, 원 데이터 라이선스가 가중치에도 적용된다고 보는 게 맞다, 상업 제품이면 법률 자문을 받으라"고 적음 [5] | ImageNet-1k |
| C | **DINOv2 ViT-S/14** (고정 특징 또는 선생 모델로만) | 21M [6] | 고정 백본 + 머리만 학습이면 518px, fp16에서 3~4GB (추정) | 폰에서 직접 돌리기엔 무거움 (ViT, 확인 필요). **앱에는 넣지 않고** 작은 모델을 가르치는 선생(증류)이나 라벨 초안용 후보 | GitHub `facebookresearch/dinov2`, torch.hub | Apache-2.0 [6] | Apache-2.0 ("code and model weights are released under the Apache License 2.0") [6]. 단 XRay-DINO, Cell-DINO는 비상업 (우리와 무관) | LVD-142M (공개 안 됨). 논문 표 15: **ImageNet-22k 1,420만 장을 그대로("as is") 포함**, ImageNet-1k로 검색한 이미지 4,100만 장 [7] → ImageNet 문제가 여기에도 있음 |
| D | **처음부터 학습하는 작은 분할 모델** (A의 구조를 `weights=None`으로, 또는 작은 U-Net 직접 작성) | 1~3M (설계에 따라) | 1~2GB (추정) | A와 같은 구조면 A와 같음 | 없음 (사전학습 안 씀) | torchvision BSD-3 또는 우리 코드 | **해당 없음** | 우리 사진(라벨 확인), 허용된 공개 데이터, 우리 렌더러 합성만 |

참고 (이 표의 모든 가중치 후보에 공통인 데이터 약관):
- **ImageNet**: 접근 약관이 "비상업 연구와 교육 목적으로만" 사용을 허용하고, 영리 회사 소속이면 회사도 약관에 묶임 [8]. 사전학습 가중치에 이 조건이 넘어오는지는 법적으로 정해지지 않았다는 것이 timm 저자의 설명 [5]. 우리 YuNet 판정(WIDER FACE NC)과 같은 종류의 문제입니다.
- **COCO 이미지**: "Flickr Terms of use"를 따름(사진마다 CC 라이선스가 다름) [9]. 사진별 라이선스에 NC가 섞여 있는지와 비율은 **확인 필요**.

### 1.2 쓸 수 없는 것 (지금 확인된 이유)

| 후보 | 이유 | 근거 (2026-12-20) |
|---|---|---|
| SegFormer (NVIDIA 원본 코드와 가중치) | NVIDIA Source Code License 3.3: "비상업적으로만 사용" | [10] |
| Ultralytics YOLO-seg 계열 | 코드 AGPL-3.0 (앱에 넣으면 앱 소스 공개 의무), 상업 이용은 유료 Enterprise License | [11] |
| ADE20K, Cityscapes로 학습한 분할 가중치 전반 (EfficientViT-Seg, PP-LiteSeg, DeepLab 공개 가중치 등) | 데이터셋이 비상업 전용 (아래 3절). EfficientViT 코드 자체는 Apache-2.0 [12] 이지만 가중치는 이 데이터에서 나옴. Cityscapes는 "데이터를 복원할 수 없는 추상 표현(학습한 모델)"의 배포는 허용하지만 상업 목적 사용은 금지 [13]. 판단은 henry | [12][13][14] |
| DINOv3 | 코드와 가중치가 Meta의 자체 "DINO Materials License". 상업 이용을 금지하는 문구는 없지만 명시적으로 허용하는 문구도 없음, 사본 동봉 의무, 소송 시 해지, 면책 의무 등 [15]. **확인 필요**. DINOv2로 충분하면 굳이 볼 필요 없음 | [15] |

### 1.3 우리 설정에서의 장단점
- **A (MobileNetV3 LR-ASPP)**: torchvision에 있어 새 패키지가 필요 없고 ONNX 변환 경로가 잘 알려짐. 가장 작음(3.2M). 정확도는 C보다 낮겠지만 하늘/지형 2~3종 분류에는 충분할 가능성이 큼(확인 필요, M1 실험으로)
- **B (MobileNetV4)**: 같은 크기에서 더 최신, 폰 속도 수치가 공개됨. **timm 설치가 필요**(새 패키지, 대표님 승인). 분할 머리는 직접 붙여야 함
- **C (DINOv2)**: 연무, 역광 같은 어려운 장면에 강한 특징으로 알려짐(확인 필요). 앱용이 아니라 **선생 모델/라벨 초안용**. 라이선스는 가장 깔끔(Apache-2.0)하지만 학습 데이터에 ImageNet이 그대로 있음
- **D (처음부터)**: 라이선스 위험 0. 대신 학습 데이터가 적으면(지금 학습 가능 사진 172장) 일반화가 약할 수 있음. 합성 렌더는 사진처럼 보이지 않아 분할 학습에 바로 쓰기 어려움 → 사진 라벨이 관건

---

## 2. 하늘선/능선 ↔ DEM 매칭 방식 (모델 2, 3)

우리 조건: **위치(GPS)는 대략 앎**, 방향은 모름, 폰 나침반이 대략적인 힌트(보정 안 함). 그래서 "어디서 찍었나"(위치 찾기) 문제가 아니라 "어느 쪽을 보고 찍었나"(방향과 화각 찾기) 문제입니다. 위치 찾기용 논문은 우리에게 과한 부분이 많습니다.

| # | 방식 | 대표 자료 | 장점 (우리 설정) | 단점 (우리 설정) | 코드/자료 라이선스 |
|---|---|---|---|---|---|
| 1 | **고전 하늘선 상관 매칭 + 나침반 벌점 + 겹친 능선 거리변환** (시험판 0, 우리 코드) | `ml/proto0/`, E001~E004 | 이미 있음. 학습 불필요, CPU 1장 약 0.65~1.1초. 합성에서 L3 5° 이내 57% → 나침반 73~80% → 나침반+능선 88% | 실제 사진 수치 없음. 하늘선이 평평하면 모호, 연무 강하면 능선이 해가 되기도 함(E004 실패). 사진 쪽 하늘선/능선은 모델 1, 3 품질에 달림 | 우리 코드 |
| 2 | **하늘선 기술자로 넓은 지역 검색** (Baatz 외 ECCV 2012, Saurer 외 IJCV 2016) | [16][17] | 하늘선 곡선 조각을 기술자로 만들어 큰 지역(스위스 4만 km²)에서 위치를 찾음. 아이디어 일부(곡선 조각 기술자, 투표)는 GPS 오차가 클 때 주변 위치 탐색에 참고 가능 | 우리는 위치를 이미 알아 과함. 방향 정밀도는 1번과 비슷하거나 낮을 것(확인 필요) | 논문만 참고. 공개 코드는 못 찾음(확인 필요) |
| 3 | **학습한 사진↔렌더 교차 기술자** (LandscapeAR, Brejcha 외 ECCV 2020 / CrossLocate, Tomešek 외 WACV 2022) | [18][19][20] | 하늘선만이 아니라 사진 안의 지형 무늬 전체를 렌더와 맞춤 → 하늘선이 가려지거나 평평해도 정보가 많음. 렌더로 학습 데이터를 만드는 방식이 우리 렌더러와 같은 방향 | 학습 비용 큼(6GB에서 가능할지 확인 필요), 폰 속도 불명. **LandscapeAR 코드는 "비상업 연구 협력과 시연 목적으로만" 재배포 조건이 붙은 BSD 변형** [21] → 코드 사용 불가, 논문 아이디어만 다시 구현. 학습에 쓴 Flickr 사진도 "비상업 연구" 용도로 썼다고 적힘 [20] | 코드: 비상업 조건 [21]. CrossLocate 코드/데이터 라이선스: 확인 필요 (대학 등록 정보에 "다른 기관이 쓰려면 라이선스 필요, 무료" 문구만 있음 [22]) |
| 4 | **CNN 하늘선 검출 + 나침반 + 하늘선 매칭 (폰 앱)** (PeakLens, Fedorov·Frajberg·Fraternali, Politecnico di Milano) | [23][24] | 우리 앱과 거의 같은 문제를 실제 앱으로 푼 사례. 하늘선 CNN을 Nexus 6에서 장당 273ms로 돌림 [24]. 폰 나침반 방향 오차가 큰 문제라고 명시 | 단일 하늘선 위주라 겹친 능선(우리 차별점)은 없음. 앱 코드는 공개 아님(확인 필요) | 논문만 참고 |
| 5 | **하늘선 대조학습 임베딩** (DESIGN 4.4 2단계, M3) | DESIGN.md 4.4 | 사진 하늘선과 렌더 하늘선을 같은 공간에 놓고 합성으로 대량 학습. 1번과 결합 가능(후보 고르기만 학습으로) | 합성↔실제 차이, 평가셋이 생긴 뒤에야 이득 확인 가능 | 우리 코드 |

---

## 3. 공개 하늘 분할 / 산 데이터셋 후보

**표시: 불가 = 비상업/연구 전용이라 원칙 3으로 못 씀. 확인 필요 = 근거 부족.**

| 데이터셋 | 내용 | 라이선스 (원문 근거) | 우리 판단 (henry 판정 전) | 근거 |
|---|---|---|---|---|
| **SkyFinder** (Mihail, Workman, Bessinger, Jacobs, WACV 2016) | 고정 웹캠 53대의 야외 사진(약 9만 장이라고 알려짐), 카메라마다 하늘/땅 마스크 1장. 날씨, 조명 다양. 10.5GB | Zenodo 기록의 Rights: **CC BY 4.0** | 쓸 수 있을 가능성 있음. 단 **사진은 AMOS 웹캠에서 모은 것**이라 업로더가 원 사진의 권리를 가졌는지 확인 필요. 웹캠 53곳 고정 장면이라 산 정상 시점과 다름, 마스크가 카메라당 1장(구름 움직임 무시) | [25][26] |
| **COCO-Stuff** | COCO 이미지에 sky-other, clouds, fog, mountain, hill, tree, rock 등 픽셀 라벨 | 라벨과 코드: **CC BY 4.0**. 이미지: "Flickr Terms of use" (사진마다 다른 CC) | 라벨은 가능. 이미지는 **사진별 라이선스로 걸러야 함**(CC BY, 퍼블릭 도메인만 학습. BY-SA는 D-016대로 평가 전용이면 학습 불가). NC 섞인 비율 확인 필요. 산 사진 비중 낮음 | [9][27] |
| **GeoPose3K** (Brejcha, Čadík, 2017) | 알프스 산 사진 3,000여 장 + 정확한 위치·방향, 합성 깊이, OSM 의미 라벨. 38GB | 데이터 페이지에 **라이선스 표시 없음**. 저자 원고 PDF는 CC BY-NC-ND 4.0(원고에만 해당) | **확인 필요** (저자 문의 필요). 사진 원출처 권리도 확인 필요. 우리와 가장 비슷한 데이터라 가치는 큼 | [28][29] |
| **CH1 / CH2** (Baatz 외 2012, Saurer 외 2016) | 스위스 산 사진 CH1 203장(방향 포함), CH2 949장(위치만) | 라이선스 근거 **못 찾음** | **확인 필요**. 공개 다운로드처도 확인 못 함 | [16][17][19] |
| **CrossLocate** (Tomešek 외 2022) | 알프스 렌더(의미 분할, 실루엣, 깊이) 수백만 장 + 질의 사진 | 대학 등록 정보에 "다른 기관이 쓰려면 라이선스 필요(무료)" | **확인 필요**. 렌더는 우리 렌더러로 만들 수 있어 필요성 낮음 | [19][22] |
| **ADE20K** | sky 클래스 포함 장면 분할 | "비상업 연구와 교육 목적으로만", 이미지 저작권 MIT CSAIL 소유 아님 | **불가** | [14] |
| **Cityscapes** | 도시 도로 장면(sky 포함) | "데이터셋이나 파생물을 상업 목적으로 쓸 수 없음" | **불가** | [13] |
| **ImageNet** | 분류 (가중치 사전학습에 쓰임) | "비상업 연구와 교육 목적으로만" | 데이터 직접 사용 **불가**. 가중치는 1절 문제 | [8] |
| **Mapillary Vistas** | 거리 장면 분할(sky 포함) | 출처마다 말이 다름: 논문은 CC BY-SA, 다른 정리 사이트는 CC BY-NC-SA, "연구판은 무료, 상업 제품에 넣으려면 상업 라이선스 구매" | **불가로 보는 게 안전**, 확인 필요. 도로 시점이라 산 정상 사진과 다름 | [30] |

---

## 4. 추천 (M1)

### 4.1 분할 백본
1. **1순위: MobileNetV3-Large + LR-ASPP (torchvision), 먼저 처음부터 학습(D 방식)으로 시작.** 새 패키지 없음, 가장 작고 ONNX 경로가 단순함. 라이선스 판정을 기다리지 않고 첫 실험을 할 수 있음
   - henry가 ImageNet 사전학습 가중치를 "조건부"로 허용하면, **바꾸는 것 하나 = 사전학습 유무**로 비교 실험. 차이가 작으면 처음부터 학습한 모델을 씀(위험 0)
2. **2순위: MobileNetV4-Conv-S (timm).** 1순위가 정확도나 폰 속도에서 모자랄 때. timm 설치 승인과 가중치 판정이 필요
- DINOv2 ViT-S/14는 앱용이 아니라 나중에 **라벨 초안/선생 모델** 후보로 남겨 둠 (M1에서는 쓰지 않음)
- 학습 데이터: 우리 사진 학습 172장 / 검증 54장의 하늘 마스크가 필요. 방향을 아는 사진은 렌더 하늘선으로 마스크 초안을 만들고 사람이 확인하는 방법을 제안 (theo의 렌더러, 검증셋으로만 맞춤). SkyFinder는 henry가 허용하면 보조로

### 4.2 매칭
- **고전 방식(2절 1번)을 그대로 M2 기준선으로.** 이미 합성으로 검증했고 학습이 필요 없음. 실제 사진으로 처음 재 보는 것이 가장 큰 미지수
- 학습 기반(3번 아이디어, 5번 대조학습)은 M3에서, **논문을 보고 우리가 다시 구현**. LandscapeAR 코드는 쓰지 않음

### 4.3 henry가 판단해야 할 것 (이 목록만 보면 됩니다)

> **henry 판정 완료 (2026-12-20), `docs/LICENSES.md` 참조.** 요약: ImageNet·COCO 사전학습 가중치와 DINOv2는 조건부(내부 전용), COCO-Stuff는 조건부(CC BY·PD 사진만, 사람 사진 제외), SkyFinder 확인 중, GeoPose3K·CH1/CH2·CrossLocate 불가(허락 없으면), 논문 재구현은 저작권상 조건부·특허 확인 중. 처음부터 학습(D)은 바로 시작 가능.
1. **ImageNet으로 사전학습한 가중치를 상업 앱에 쓸 수 있는가**: torchvision `MobileNet_V3_Large_Weights.IMAGENET1K_V1/V2`(백본), timm `mobilenetv4_conv_small.e2400_r224_in1k`. 가중치 자체 표기는 BSD-3/Apache-2.0이지만 ImageNet 약관은 비상업 연구 전용 [5][8]. 조건부라면 조건(예: 내부 실험만, 출시 전 재판정)
2. **torchvision 분할 가중치 `LRASPP_MobileNet_V3_Large_Weights.COCO_WITH_VOC_LABELS_V1`**: COCO 이미지(Flickr 사진별 라이선스, NC 섞임 여부 확인 필요) + ImageNet 백본 [1][9]
3. **DINOv2 ViT-S/14 가중치**: Apache-2.0이지만 학습 데이터에 ImageNet-22k가 그대로 들어 있음 [6][7]. 앱에 넣지 않고 내부 선생/라벨 초안으로만 쓸 때 가능한지
4. **SkyFinder**: Zenodo CC BY 4.0 표시가 AMOS 웹캠 원 사진까지 덮는지, 출처 표시 문구 [25][26]
5. **COCO-Stuff**: 라벨 CC BY 4.0 + 이미지는 사진별 Flickr 라이선스. CC BY/퍼블릭 도메인 사진만 골라 학습에 쓰는 것이 가능한지, 사진별 출처 표시 방법 [9][27]
6. **GeoPose3K, CH1/CH2, CrossLocate**: 라이선스 표시가 없음. 저자에게 상업 이용 문의할지 여부 [22][28][29]
7. **논문 아이디어 재구현**: LandscapeAR(코드 비상업 조건 [21]), PeakLens, Baatz/Saurer 방식을 코드 없이 논문만 보고 다시 구현하는 것이 문제없는지 (특허 여부 확인 필요)
8. (참고, 급하지 않음) DINOv3 License의 상업 이용 가능 여부 [15], Mapillary Vistas 상업 조건 [30]. 지금은 쓸 계획 없음

---

## 5. 확인 못 한 것
- LR-ASPP와 MobileNetV4를 분할 해상도(예: 512px)로 돌렸을 때의 **폰 속도**: 공개 수치는 분류 224px 기준뿐. M3 경량화 때 실측
- VRAM 값은 모두 추정. 실험마다 측정해 기록
- COCO 이미지 중 NC 비율, SkyFinder 원 사진 권리, GeoPose3K/CH1/CH2/CrossLocate 라이선스
- Baatz/Saurer, PeakLens의 공개 코드 유무
- 이 문서의 후보 외에 상업 이용이 명확한 산/하늘 분할 데이터셋은 찾지 못함 (DESIGN 4.3의 "직접 모은 사진 비중이 큼"과 같은 결론)

---

## 근거 (모두 확인일 2026-12-20)
- [1] torchvision 모델 문서 (가중치 라이선스 문구, LRASPP 3.2M, COCO_WITH_VOC_LABELS_V1): https://docs.pytorch.org/vision/main/models.html
- [2] MobileNetV3 논문 초록 (LR-ASPP 30% 빠름): https://arxiv.org/abs/1905.02244
- [3] MobileNetV4 논문 (파라미터, Pixel 6 CPU, Pixel 8 EdgeTPU, iPhone 13 지연): https://arxiv.org/html/2404.10518 , 초록 https://arxiv.org/abs/2404.10518
- [4] timm MobileNetV4-Conv-S 모델 카드 (3.8M, 0.2 GMACs, apache-2.0, ImageNet-1k): https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k
- [5] timm 저장소 Licenses 절 (코드 Apache-2.0, 가중치와 ImageNet 설명): https://github.com/huggingface/pytorch-image-models
- [6] DINOv2 저장소 (코드와 가중치 Apache-2.0, ViT-S/14 21M): https://github.com/facebookresearch/dinov2
- [7] DINOv2 논문 표 15 (LVD-142M 구성, ImageNet-22k "as is"): https://arxiv.org/html/2304.07193
- [8] ImageNet 접근 약관 (비상업 연구, 교육 목적만): https://image-net.org/accessagreement , https://huggingface.co/datasets/imagenet-1k/blob/main/README.md (image-net.org는 이번에 접속 시간 초과, 검색 결과 요약으로 확인)
- [9] COCO-Stuff 저장소 Licensing 절 (COCO 이미지 Flickr Terms of use, COCO 라벨 CC BY 4.0, COCO-Stuff 라벨 CC BY 4.0): https://github.com/nightrome/cocostuff
- [10] SegFormer LICENSE (NVIDIA Source Code License 3.3 비상업): https://github.com/NVlabs/SegFormer/blob/master/LICENSE
- [11] Ultralytics 저장소 License 절 (AGPL-3.0, Enterprise License): https://github.com/ultralytics/ultralytics
- [12] EfficientViT 저장소 (Apache-2.0, 가중치 라이선스 언급 없음): https://github.com/mit-han-lab/efficientvit
- [13] Cityscapes 라이선스 (상업 목적 금지, 학습 모델 배포 조건): https://www.cityscapes-dataset.com/license/
- [14] ADE20K 이용 조건: https://ade20k.csail.mit.edu/terms/
- [15] DINOv3 License: https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md
- [16] Baatz 외, Large Scale Visual Geo-Localization of Images in Mountainous Terrain, ECCV 2012: https://link.springer.com/content/pdf/10.1007/978-3-642-33709-3_37.pdf
- [17] Saurer 외, Image Based Geo-localization in the Alps, IJCV 116 (2016), DOI 10.1007/s11263-015-0830-0
- [18] LandscapeAR 논문 (ECCV 2020): https://www.ecva.net/papers/eccv_2020/papers_ECCV/papers/123740290.pdf
- [19] CrossLocate 논문 (WACV 2022): https://openaccess.thecvf.com/content/WACV2022/papers/Tomesek_CrossLocate_Cross-Modal_Large-Scale_Visual_Geo-Localization_in_Natural_Environments_Using_Rendered_WACV_2022_paper.pdf
- [20] LandscapeAR 저장소 (학습 데이터, Flickr 사진 "비상업 연구와 학술 목적" 사용): https://github.com/brejchajan/LandscapeAR
- [21] LandscapeAR LICENSE.txt (조건 3: 비상업 연구 협력과 시연 목적으로만 재배포): https://raw.githubusercontent.com/brejchajan/LandscapeAR/master/LICENSE.txt
- [22] CrossLocate 대학 등록 정보 (라이선스 필요, 무료): https://www.vut.cz/en/rad/results/detail/178427
- [23] Fedorov, Frajberg, Fraternali, A framework for outdoor mobile augmented reality and its application to mountain peak detection: https://re.public.polimi.it/bitstream/11311/1009316/1/framework-outdoor-mobile.pdf
- [24] Frajberg 외, Convolutional neural network for pixel-wise skyline detection (Nexus 6 273ms): https://re.public.polimi.it/bitstream/11311/1058516/1/convolutional-neural-network.pdf
- [25] SkyFinder Zenodo 기록 (Rights CC BY 4.0, 53대 AMOS 웹캠, 10.5GB): https://zenodo.org/records/5884485
- [26] SkyFinder 소개 (WUSTL MVRL): https://mvrl.cse.wustl.edu/datasets/skyfinder
- [27] COCO-Stuff 클래스 목록 (sky-other 157, clouds 106, fog 120, mountain 135, hill 127): https://raw.githubusercontent.com/nightrome/cocostuff/master/labels.md
- [28] GeoPose3K 페이지 (내용, 38GB, 라이선스 표시 없음): https://cphoto.fit.vut.cz/geoPose3K/
- [29] GeoPose3K 원고 PDF (원고 CC BY-NC-ND 4.0): https://www.fit.vut.cz/research/publication-file/11463/geoPose3K_submission.pdf
- [30] Mapillary Vistas: ICCV 2017 논문 https://openaccess.thecvf.com/content_ICCV_2017/papers/Neuhold_The_Mapillary_Vistas_ICCV_2017_paper.pdf , 정리 사이트 https://datasetninja.com/mapillary-vistas-dataset (공식 라이선스 페이지는 이번에 내용을 못 읽음)
