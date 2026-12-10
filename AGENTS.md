# AGENTS.md

이 저장소를 수정하는 코딩 에이전트용 지침입니다. 스킬 사용법과 구성은 [README.md](README.md)에 있습니다.

## 규칙을 바꿀 때

`skills/korean-writing/SKILL.md`나 `reference.md`의 규칙을 바꾸면, 작업을 마치기 전에 [evals](evals/README.md)로 이전 버전과 비교할지 사용자에게 묻습니다. 평가는 `claude` CLI가 필요하고 호출마다 사용량이 들기 때문에, 사용자가 원할 때만 실행합니다. 오탈자나 링크만 고쳤으면 묻지 않습니다.

`scripts/check.py`를 바꾸면 `python3 -m unittest discover -s tests`를 실행합니다.
