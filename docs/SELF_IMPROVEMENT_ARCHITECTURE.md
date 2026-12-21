# AI POISON — 자기개선형 개발 시스템

## 목표
AI POISON이 저장소와 파이프라인 상태를 주기적으로 점검하고, 개선 과제를 제안한 뒤, 향후 코딩 에이전트가 격리 브랜치에서 구현·테스트·수정하도록 확장한다.

## 전체 구조
1. **Observer** — 저장소, 테스트 결과, 파이프라인 상태, QA 보고서를 읽는다.
2. **Planner** — 문제를 우선순위화하고 작고 검증 가능한 작업으로 쪼갠다.
3. **Coder** — 승인된 작업만 별도 작업 브랜치에서 수정한다. (다음 구현 단계)
4. **QA** — 단위 테스트, 스키마 검사, 파이프라인 시뮬레이션을 실행한다.
5. **Reviewer** — 변경 범위, 회귀 위험, 비밀정보 노출 여부를 검사한다.
6. **Repair loop** — 실패 로그를 바탕으로 제한된 횟수만 수정·재검증한다.
7. **Publisher** — 검증 통과 결과를 PR로 제출한다. 기본 브랜치 자동 병합은 하지 않는다.
8. **Memory** — 결정, 실패 원인, 테스트 결과를 다음 실행의 입력으로 저장한다.

## 이번 커밋의 범위 (Milestone 1)
- agents/self_improver.py: 저장소 신호를 읽고 결정론적인 개선 제안 생성
- config/self_improvement.json: 실행 횟수와 쓰기 권한 정책
- tests/test_self_improver.py: 제안 생성 로직 회귀 테스트
- .github/workflows/self-improvement.yml: 매주 월요일 자동 점검 및 수동 실행
- 보고서는 Actions artifact로 보관

현재 단계는 **읽기 전용 평가·계획**이다. ModelClient는 기본 Mock 모드와 OpenAI-compatible API를 지원하고, Planner는 개선 제안을 검증된 작업 명세로 바꾼다. AI가 코드를 수정하거나 PR을 만들지는 않는다. 실제 코딩 에이전트는 다음 단계에서 격리 실행 및 QA 경계와 함께 연결한다.

## 실행 흐름
```text
GitHub Actions (schedule / manual)
        |
        v
Observer + Self-Improvement Planner
        |
        v
Prioritized proposal report
        |
        v
ModelClient (Mock / OpenAI-compatible)
        |
        v
LLM task planner + strict task validation
        |
        v
[Milestone 3] isolated coding branch
        |
        v
Tests -> Review -> bounded repair
        |
        v
Pull Request (human merge gate)
```

## 안전·비용 경계
- 실행당 개선 제안 수와 반복 횟수 제한
- 기본값은 소스 코드 쓰기 비활성화
- 기본 브랜치 직접 수정 및 자동 병합 금지
- API 키는 GitHub Actions Secrets에만 저장하고 로그에 출력하지 않음
- 모델 호출 수, 토큰, 시간, 재시도 횟수에 상한 적용
- 외부 이슈·문서는 신뢰할 수 없는 입력으로 취급
- 테스트 또는 검토 실패 시 PR 제출 금지

## 다음 구현 단계
1. 기존 run_pipeline.py의 재시도 상한과 상태 전이를 테스트로 고정한다.
2. LLM 공급자와 무관한 ModelClient 인터페이스를 추가한다.
3. Planner가 제안 하나를 실행 가능한 작업 명세(JSON)로 변환한다.
4. Coder가 격리 브랜치에서 허용된 파일만 변경하도록 한다.
5. QA 및 Reviewer 통과 시에만 PR을 생성한다.
6. 실패 로그와 결과를 shared_state/의 장기 기록에 축적한다.
