# sangeurime (산그리메)

> 코드네임입니다. 앱 이름은 아직 정하지 않았습니다 (D-007).

산에서 찍은 사진을 넣으면 **사진 속 봉우리마다 이름을 자동으로 붙여 주는** 앱을 만드는 프로젝트입니다.

- 블랙야크 명산100 같은 앱은 "내가 이 산 정상에 왔다"를 인증합니다. 이 프로젝트는 "**지금 내 눈앞에 보이는 저 산들이 무엇인지**"를 알려 줍니다.
- 해외 앱(PeakVisor, PeakFinder)과 달리 나침반 보정이나 손 정렬 없이 **딥러닝으로 사진과 3D 지형을 자동으로 맞추는 것**, 그리고 연무 속에 **겹겹이 보이는 한국 산 능선**을 읽어 내는 것이 목표입니다.
- 학습은 대표님 노트북(RTX 4050 Laptop, VRAM 6GB)에서 하고, Claude Code 직원들이 실험을 설계하고 코드를 쓰며 결과를 분석합니다.

## 처음 읽을 문서 (이 순서로)
1. `CLAUDE.md`: 작업 규칙, 직원과 담당 폴더, 대표님 승인이 필요한 일
2. `docs/CURRENT-STATE.md`: 지금 이 순간 유효한 사실. 다른 문서와 다르면 이 문서가 우선
3. `docs/DESIGN.md`: 설계 문서 (무엇을, 왜, 어떻게)
4. `docs/ROADMAP.md`: 마일스톤 M0~M6과 각 단계의 완료 조건
5. `docs/M0-TASKS.md`: 지금 할 일
6. `docs/DECISIONS.md`: 지금까지의 결정과 그 이유

그 밖의 문서:
- `docs/DATA-COLLECTION.md`: 산에서 사진을 모으는 방법 (아이폰, 안드로이드)
- `docs/OFFICE-INTEGRATION.md`: Claude Office와 연결하는 방법, 밤샘 실험 루프
- `docs/LICENSES.md`: 데이터, 모델, 라이브러리 라이선스 확인표
- `experiments/README.md`: 실험 기록 규칙과 대기열
- `docs/specs/M0-13-PROTO0.md`: 시험판 0 명세 (지금 가장 먼저 할 일)
- 로드맵 화이트보드 (claude.ai, 대표님 계정): https://claude.ai/artifact/7VMJAGJNirxoj2MnQxQxKC

## 폴더 구조
```
sangeurime/
├── CLAUDE.md            # Claude Code 작업 규칙
├── .claude/agents/      # 직원: nadia, theo, hana, henry
├── docs/                # 설계, 로드맵, 결정, 현재 상태
│   └── research/        # 논문 조사 노트 (nadia)
├── experiments/         # 실험 대기열, 기록, 아침 보고서
├── ml/                  # 모델, 학습, 경량화 (nadia)
├── geo/                 # DEM, 지형 렌더러, 봉우리 DB (theo)
├── pipeline/            # 수집함 → 검사 → 학습셋 정리 (theo)
├── eval/                # 평가셋 목록과 벤치마크 (theo 소유, nadia는 실행만)
├── web/collect/         # 사진 수집 웹페이지 (hana)
├── viewer/              # 3D 지형 뷰어 (hana)
├── app/                 # 모바일 앱 (hana, M4부터)
└── data/                # 내려받은 데이터와 사진. git에 올리지 않음
```

## 상태
M0(준비) 시작 전입니다. 자세한 상태는 `docs/CURRENT-STATE.md`를 보세요.
