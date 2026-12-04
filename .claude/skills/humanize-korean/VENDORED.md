# 출처

https://github.com/epoko77-ai/im-not-ai (커밋 501bc12, MIT 라이선스 — `LICENSE` 참조, © 2026 epoko77-ai)에서 옮겨 왔다. 내용은 고치지 않았다. 원본의 `install.sh --copy`가 하는 것과 같은 배치다.

| 여기 | 원본 |
|---|---|
| `.claude/skills/humanize-korean/` | `skills/humanize-korean/` |
| `.claude/skills/humanize-korean/scripts/` | `scripts/`의 런타임 스크립트 10종 |
| `.claude/skills/humanize/`, `humanize-scan/`, `humanize-redo/` | `skills/`의 같은 이름 |
| `.claude/agents/humanize-{monolith,diagnostician,finalizer}.md` | `agents/`의 런타임 에이전트 3종 |

이 저장소에서의 쓰임은 `rules/style.md`와 `.claude/skills/style-check/SKILL.md`가 정한다. GM 서술 점검에는 `references/quick-rules.md`와 어휘 사전(`scripts/lexical_layer.py`, `tools/stylecheck.py --lexicon`으로 호출)만 쓴다. 원본의 수치는 칼럼·에세이·보고서로 잰 것이어서 소설 서술에는 참고로 본다. 윤문 스킬 자체(`/humanize` 등)는 게임 밖의 한국어 글을 다듬을 때 그대로 쓸 수 있다.
