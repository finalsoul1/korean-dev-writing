# 회귀 평가

규칙을 바꾸기 전과 후의 스킬로 같은 사례를 생성하고 비교합니다. 실행에는 `claude` CLI가 필요하고, 호출마다 사용량이 듭니다.

## 사례

`cases.jsonl` 한 줄이 사례 하나입니다.

| 필드 | 뜻 |
|---|---|
| `genre` | `chat` · `comment` · `doc` · `mr` · `issue` · `prd` · `concept` |
| `expect` | `fix`(고칠 곳이 있다) · `keep`(이미 자연스러워 거의 바뀌지 않아야 한다) · `compose`(사실만 주고 새로 쓰게 한다) · `translate`(영어 원문을 주고 번역하게 한다) |
| `source` | `reported`(실제로 지적받은 문장을 일반 예시로 바꾼 것) · `past-reply`(과거 답변) · `synthetic` |
| `must_keep` | 결과에 그대로 있어야 하는 문자열 |
| `must_keep_modality` | 결과에 있어야 하는 부정·출처 표현이나 한국어 용어. 같은 뜻의 다른 말을 인정하려고 정규식으로 쓴다 |

사내 이름, 티켓 번호, 내부 식별자는 넣지 않습니다. 실제 사례를 가져올 때는 같은 구조의 일반 예시로 바꿉니다.

## 실행

```bash
# 비교할 이전 버전을 꺼내 둔다
git worktree add /tmp/kw-base <비교할 커밋>

python3 evals/run.py --skill base=/tmp/kw-base/skills/korean-writing \
                     --skill new=skills/korean-writing --runs 3
python3 evals/score.py
python3 evals/judge.py base new --blind   # 페이지만 만들려면 --no-llm 추가
```

- `run.py`는 사례마다 도구와 사용자 설정이 없는 `claude -p` 세션을 따로 띄우고, 스킬 본문을 시스템 프롬프트에 붙입니다. `doc`·`mr`·`issue`·`prd`에는 `reference.md`도 붙입니다. 이미 있는 출력은 건너뛰므로 중단된 실행을 이어서 돌릴 수 있습니다.
- `score.py`는 LLM 없이 지표를 계산합니다.
- `judge.py`는 두 버전의 출력을 LLM에게 A/B 순서를 바꿔 두 번 비교하게 하고, 두 번 모두 같은 쪽을 고른 경우만 승리로 셉니다. `--blind`는 사람이 판정하는 `out/blind.html`을 만듭니다. 한 화면에 한 쌍씩 순서를 섞어 보여 주고, 원문 대비 바뀐 곳을 표시합니다. 클릭이나 키보드 1·2·3으로 고르면 마지막에 버전별 결과가 나옵니다. `--no-llm`을 주면 LLM 판정 없이 이 페이지만 만듭니다.

## 지표

| 지표 | 계산 |
|---|---|
| `must_keep` | `must_keep`과 `must_keep_modality` 중 결과에 있는 수 |
| `meaning_findings` | `check.py --source` 가 원문 대비 빠졌다고 본 항목 수(평균) |
| `style_fix_before` / `after` | `fix` 사례에서 고치기 전과 후의 `check.py` 후보 수(평균) |
| `keep_change` | `keep` 사례의 변경률. `1 - difflib.SequenceMatcher.ratio()` |
| `keep_over_0.1` | `keep` 사례 중 변경률이 10%를 넘은 출력 수. 과잉 교정의 근사치 |
| `length_ratio` | 결과 길이 / 원문 길이 |
| `out_tokens` | 출력 토큰 수(평균) |

`compose`·`translate` 사례는 비교할 한국어 원문이 없어서 `must_keep`과 `out_tokens`에만 들어갑니다.

결정적 지표는 자연스러움을 재지 못합니다. 자연스러움과 정보 전달력은 `judge.py`와 사람 판정으로 봅니다. 한 번의 실행 결과로 결론을 내지 않고, 버전마다 같은 사례를 여러 번 생성해 차이가 실행마다 생기는 편차보다 큰지 봅니다.
