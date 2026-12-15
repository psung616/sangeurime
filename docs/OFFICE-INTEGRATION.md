# Claude Office 연결

> 원칙 (D-004, D-005): 이 저장소는 Office 없이도 동작합니다. Office는 **조종석**(밤샘 작업, 아침 보고서, 폰 지시, 작업량·토큰 통계)으로 씁니다. 프로젝트 동안 Office 기능 추가는 동결하고, 아래 1번만 예외로 합니다.

## 1. Office 쪽에 꼭 필요한 변경: Rachel의 작업 폴더

**지금 상태 (Office 코드 확인, 2026-12-15)**: Rachel과 밤샘 작업은 Office 저장소 폴더에서만 Claude Code를 실행합니다 (`server/src/rachel.ts`의 `cwd: opts.root`). 그래서 Rachel이 이 저장소의 `CLAUDE.md`, 직원(`.claude/agents/`), 설정을 읽지 못합니다.

**필요한 변경 (Office 직원 olivia 담당, 대표님 승인 후)**:
- 밤샘 작업 목록(`staff/night-jobs.md`)에서 작업마다 `폴더: ../sangeurime` 같은 줄로 작업 폴더를 지정
- 폰 지시(✉ Rachel)에도 작업 폴더를 고를 수 있게 (Office 저장소 / sangeurime)
- Rachel의 역할 설명(`staff/roles/rachel.md`)은 지금처럼 Office에서 읽어 붙이고, 실행 폴더만 바꿈
- 지정할 수 있는 폴더는 미리 정한 목록 안에서만 (아무 폴더나 지정하지 못하게)

**Office에 줄 지시문 (대표님이 Office의 Rachel에게 낮에 보내는 용도)**:
```
olivia에게 맡겨 주세요. 밤샘 작업과 화면 지시에서 Rachel이 일할 폴더를 고를 수 있게 해 주세요.
- 고를 수 있는 폴더는 Office 저장소와 ../sangeurime 두 개만 (설정 파일의 목록)
- 밤샘 작업 목록에서는 작업 제목 아래 "폴더: sangeurime" 줄로 지정, 없으면 Office 저장소
- Rachel 역할 파일은 지금처럼 Office에서 읽고, 실행 폴더만 바꿈
- 회귀 검사와 FAILURES.md 항목 추가, qa:full 통과 후 PR로 보고
이 일은 프로젝트 동안 Office 기능 동결의 예외입니다.
```

## 2. 처음 연결할 때 순서
1. 1번 변경이 합쳐진 뒤, 대표님이 지켜보는 낮에 **"지금 한 번"**으로 아래 실험 루프를 한 번 돌립니다. 이것이 Office의 밤샘 작업을 실제 Claude로 처음 시험하는 것입니다 (지금까지는 가짜 Claude로만 시험됨)
2. 권한 카드가 뜨는 명령을 확인하고, 밤에 필요한 명령만 3번의 허용 목록에 넣습니다
3. 문제가 없으면 밤샘 작업을 켭니다

## 3. 밤에 필요한 명령 허용 (제안, 아직 적용하지 않음)
밤에는 권한 요청이 모두 거절됩니다. 실험 루프가 돌려면 아래 명령만 미리 허용해야 합니다. 적용 위치는 이 저장소의 `.claude/settings.json`(프로젝트 설정)이고, 적용은 대표님 승인 후입니다.
```json
{
  "permissions": {
    "allow": [
      "Bash(python experiments/tools/night_status.py)",
      "Bash(powershell -File experiments/tools/launch.ps1:*)",
      "Bash(nvidia-smi:*)",
      "Bash(git add experiments/*)",
      "Bash(git commit:*)",
      "Bash(git push origin main)"
    ]
  }
}
```
- push는 `git push origin main` 한 형태만 허용합니다 (강제 push 불가, D-015)
- 패키지 설치, 데이터 삭제는 허용 목록에 넣지 않습니다
- 노트북이 Windows라 셸이 PowerShell일 수 있습니다. 2번의 낮 시험에서 실제 명령 형태를 보고 맞춥니다

## 4. 밤샘 작업 항목 (Office의 `staff/night-jobs.md`에 추가할 내용)
1번 변경 뒤에 붙여 넣습니다. 그 전에는 `(꺼짐)` 상태로 둡니다.

```
## (꺼짐) 산그리메 실험 루프
폴더: sangeurime
experiments/README.md 의 "밤샘 실험 루프"를 그대로 하세요.
1. python experiments/tools/night_status.py 로 GPU와 지난 실험 상태를 봐요.
2. 끝난 실험이 있으면 summary.md 와 registry.md 를 써요.
3. GPU가 비어 있고 "승인" 실험이 있으면 맨 위 하나만 launch.ps1 로 시작해요. 없으면 시작하지 않아요.
4. 다음 실험 제안은 2개까지 "제안"으로 추가해요. 승인 칸은 건드리지 않아요.
5. experiments/reports/ 에 오늘 날짜로 아침 보고서를 쓰고, 커밋하고 git push origin main 으로 올려요.
보고는 5줄 이내로, 새 실험 승인은 "승인 필요:" 아래에 적어요.

## (꺼짐) 산그리메 수집함 정리
폴더: sangeurime
(M1 이후 켬) 수집 웹페이지의 새 사진을 data/inbox/ 로 내려받고, 검사와 이름표 초안까지 만들어요.
삭제는 하지 않아요. 대표님 확인이 필요한 사진 수를 보고해요.
```

## 5. Office 화면에 보이는 모습
- nadia, theo, hana는 Office 명단(`staff/roster.json`)과 그림이 없어서 **인턴**으로 보입니다
- 정식 직원으로 보이게 하려면 Office에 명단 추가와 그림(chloe)이 필요합니다. 기능 동결(D-005) 중이라 **대표님이 원할 때만** 합니다
- 제가 Anthropic 클라우드에서 한 작업(이 저장소 초안 작성)은 Office 화면에 나타나지 않습니다. Office는 노트북의 Claude Code 세션만 보여 줍니다

## 6. Office 없이 같은 일을 할 때
Office가 멈춰도 프로젝트는 계속됩니다.
- 노트북에서 이 폴더를 Claude Code로 열면 같은 규칙과 직원으로 동작합니다
- 밤샘 실험은 Claude 데스크톱 앱의 예약 작업이나 Windows 작업 스케줄러로 대신할 수 있습니다
- 폰 지시는 Claude Code의 Remote Control로 대신할 수 있습니다
