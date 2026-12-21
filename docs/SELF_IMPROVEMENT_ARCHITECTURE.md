# AI POISON — 자기개선형 개발 시스템

## 목표
AI POISON이 저장소를 주기적으로 점검하고, 개선 과제를 만들고, 제한된 파일 변경을 수행한 뒤 자동 테스트를 통과한 변경만 별도 브랜치의 Draft PR로 제출한다. 기존 Harvester → Architect → Judge → PD 파이프라인은 유지한다.

## 실제 실행 구조

1. **Observer** — 저장소의 문서 상태, 추적 중인 Python bytecode, 기존 재시도 제한 등을 읽고 개선안을 만든다. 소스 파일은 수정하지 않는다.
2. **Planner** — 모델 또는 기본 Mock 모드로 개선안을 작업 명세(JSON)로 바꾸고 제안된 파일 목록과 보호 경로를 검증한다.
3. **Coder** — 명세에 적힌 파일만 수정한다. 경로 탈출, 심볼릭 링크, 중복 경로, 보호 파일, 큰 파일, UTF-8이 아닌 파일을 거부한다. 모델이 반환한 셸 명령은 실행하지 않는다.
4. **Reviewer** — QA와 별개로 실제 변경 목록, 보호 경로, 파일 크기, 텍스트 인코딩 및 비밀정보 패턴을 다시 검사한다.
5. **QA** — 실제 Git 변경 파일 목록이 Coder의 허용 목록과 일치하는지 확인한 뒤 단위 테스트, Python 컴파일, git diff --check를 실행한다.
6. **Publisher** — QA 성공 이후에만 별도 작업 브랜치를 원격에 push하고 feature/multi-agent-automation을 대상으로 Draft PR을 만든다. 토큰은 이 최종 단계에만 제공된다.
6. **Human review** — 사람은 PR diff와 CI 결과를 확인한 뒤 직접 병합 여부를 결정한다. 자동 병합은 없다.

## 실행 흐름

    Push / Manual dispatch / Weekly schedule
                    |
                    v
          Observer (read-only scan)
                    |
                    v
       Planner (validated task JSON)
                    |
                    v
       Coder (isolated task branch)
                    |
                    v
          QA (tests + compile + diff)
                    |
              pass only
                    v
       Publisher (push + Draft PR)
                    |
                    v
             Human review

## 기본 동작 및 한계

- 기본 provider는 mock이다. Mock은 문서 정리 및 bytecode 정리 같은 소수의 결정론적 관리 작업만 수행한다.
- 외부 모델을 설정하면 Coder가 작업 파일의 전체 UTF-8 콘텐츠를 JSON으로 생성한다. 파일 경로와 크기, secret 패턴은 다시 검사한다.
- 모델 호출 수, 작업 수, 파일 수, prompt 크기, 파일 크기 및 실행 시간에 제한이 있다.
- Coder/QA 단계에는 GitHub 쓰기 토큰이 전달되지 않는다. 토큰은 테스트가 끝난 뒤 고정 Git 작업을 수행하는 Publisher 단계에서만 사용한다.
- 테스트 실패, 파일 목록 불일치, 모델 출력 검증 실패 시 PR을 만들지 않는다.
- Workflow는 main을 수정하지 않으며 자동 병합하지 않는다.
- 저장소 설정에서 Settings → Actions → General의 **Allow GitHub Actions to create and approve pull requests** 옵션이 켜져 있어야 Actions가 Draft PR을 자동 생성한다. 꺼져 있으면 검증된 작업 브랜치와 artifact는 생성되고, PR 생성은 경고로 표시한다.
- schedule 이벤트는 GitHub 정책상 기본 브랜치에 workflow가 존재해야 활성화된다. 기능 브랜치에서는 push와 수동 실행을 사용할 수 있다.

## 현재 브랜치에서의 실행 조건

- `push` 트리거는 `feature/multi-agent-automation`에 push될 때 실제 실행되는 것을 확인했다.
- GitHub 규칙상 `workflow_dispatch`와 `schedule`은 workflow 파일이 기본 브랜치에 있어야 작동한다. 현재 작업은 기능 브랜치만 수정했으므로 주간 예약 실행과 Actions의 수동 실행 버튼은 이 파일을 기본 브랜치에도 반영하기 전까지 활성화되지 않는다.
- 자동 Draft PR 생성에는 저장소의 **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests** 옵션이 필요하다. 꺼져 있으면 자동화는 성공적으로 끝나지만 PR 생성 단계에서 안내 경고를 남긴다.

## 관련 파일

- agents/self_improver.py — Observer
- agents/planner.py — task planner 및 검증
- agents/model_client.py — Mock / OpenAI-compatible API client
- agents/coder.py — allowlist 기반 코드 적용
- agents/reviewer.py — 독립 정적 검토
- agents/qa.py — 고정 테스트 및 변경 파일 검증
- config/self_improvement.json — 작업·파일·보호 경로 제한
- .github/workflows/self-improvement.yml — 실행 및 Draft PR 연결
- docs/MODEL_PROVIDER_SETUP.md — 모델 연결 안내

## 로컬 검증

    python -m unittest discover -s tests -v
    python -m compileall -q agents tools

로컬 실행은 Observer와 Planner 검증에 사용할 수 있다. 실제 자동 push/PR은 GitHub Actions runner에서만 수행한다.
