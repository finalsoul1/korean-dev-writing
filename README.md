# korean-dev-writing

개발자가 쓰고 읽는 한국어 글(채팅 답변, 코드 주석, PR·이슈 본문, 기술 문서)을 다듬는 에이전트 스킬입니다. [Agent Skills](https://agentskills.io) 표준을 지원하는 에이전트(Claude Code, Codex, Antigravity 등)에서 쓸 수 있습니다.

스킬 이름은 `korean-writing`입니다. 규칙은 실제로 지적받은 표현에서 모았고, 지적받은 적 없는 규칙은 넣지 않습니다. 금지어 목록처럼 기계적으로 바꾸지 않도록 「고치지 않는 것」을 함께 둡니다.

## 다른 한국어 교정 스킬과 다른 점

- 개발 용어(캐시·훅·머지·SOT)와 코드 식별자는 우리말로 풀지 않습니다. 「캐시를 박아 둔다」라면 「캐시」는 두고 「박다」를 고칩니다.
- 번역투 외에 그럴듯하지만 구체적인 내용이 없는 표현(비유 동사, 무엇을 세는지 안 밝힌 수량, 상태를 안 말하는 「남다」)과 문서에 넣지 말아야 할 내용(검토 과정, 완료 기준 없는 표)을 다룹니다.
- 고친 글이 원문의 숫자, 식별자, 인용, 부정 표현을 잃지 않았는지 검사하는 스크립트가 있습니다.
- 채팅에는 짧은 체크리스트(`SKILL.md`, 약 5천 토큰)만 쓰고, 근거와 예시(`reference.md`, 약 2.2만 토큰)는 문서를 다룰 때만 읽습니다.

## 설치

```bash
npx skills add finalsoul1/korean-dev-writing --global
```

설치할 에이전트는 자동으로 감지하고, 직접 고르려면 `-a` 옵션으로 지정합니다.

직접 연결하려면 `skills/korean-writing` 디렉터리를 에이전트의 스킬 디렉터리에 심볼릭 링크로 연결합니다. 다른 에이전트는 각자 문서에 나온 스킬 경로를 따릅니다.

| 에이전트 | 전역 스킬 경로 |
|---|---|
| Claude Code | `~/.claude/skills/korean-writing` |
| Codex | `~/.agents/skills/korean-writing` |
| Antigravity | `~/.gemini/antigravity/skills/korean-writing` |

어느 에이전트에서나 `description`을 보고 자동으로 호출되고, 이름으로 직접 부를 수도 있습니다.

## 구성

```text
skills/korean-writing/
├─ SKILL.md            체크리스트와 판정 규칙
├─ reference.md        항목별 근거와 고치기 전후 예시
├─ agents/openai.yaml  Codex UI 표시 정보 (다른 에이전트는 읽지 않음)
└─ scripts/check.py    후보 표시 스크립트 (Python 3 표준 라이브러리)
tests/                 check.py 단위 테스트
evals/                 개선 전후를 비교하는 회귀 평가
AGENTS.md              이 저장소를 수정하는 에이전트용 지침
```

## 검사 스크립트

```bash
python3 skills/korean-writing/scripts/check.py 고친글.md --source 원문.md
```

글을 고치지 않고 후보만 표시합니다. `--source`를 주면 원문의 숫자, 백틱 구간, 인용, URL, 부정 표현이 고친 글에서 줄었는지 알려 줍니다. 원문 없이 실행하면 대시·볼드·「아니라」 개수, 자주 쓰는 동사의 반복, 번역투 후보, 깨진 문자를 알려 줍니다. 각 후보를 고칠지는 `SKILL.md`의 「고치지 않는 것」 기준으로 판단합니다.

```bash
python3 -m unittest discover -s tests
```

## 회귀 평가

규칙을 바꾸기 전후의 출력을 같은 사례로 비교합니다. 실행 방법과 지표는 [evals/README.md](evals/README.md)에 있습니다.

## 출처

규칙별 출처는 `reference.md` 끝에 있습니다. 가져온 저장소는 모두 MIT License이고, 저작권 표시는 [LICENSE](LICENSE)에 함께 적었습니다.
