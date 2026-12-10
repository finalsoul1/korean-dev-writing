#!/usr/bin/env python3
"""Generate outputs for each eval case under one or more skill versions.

Each call is an isolated `claude -p` session with no tools and no settings, so
only the appended skill text differs between versions. (Measured: a session with
nothing appended uses about 2.7K input tokens, so the user's CLAUDE.md and
memory are not loaded.)
Existing outputs are skipped, so an interrupted run can be resumed.
"""
import argparse
import concurrent.futures
import json
import pathlib
import subprocess
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
# The skill tells the writer to read reference.md for these; a tool-less session
# cannot read files, so it is appended up front instead.
DOC_GENRES = {"doc", "pr", "issue", "prd"}

PROMPT_REWRITE = (
    "아래 글은 {genre_ko}이다. korean-writing 기준으로 다듬어라. "
    "고칠 것이 없으면 그대로 둔다. 설명 없이 다듬은 글만 출력한다.\n\n<글>\n{text}\n</글>"
)
PROMPT_COMPOSE = "{text}\n\nkorean-writing 기준을 지켜 쓰고, 설명 없이 결과 글만 출력한다."
PROMPT_TRANSLATE = (
    "아래 영어 글을 한국 개발자가 읽는 {genre_ko}로 번역해라. korean-writing 기준을 지키고, "
    "설명 없이 번역문만 출력한다.\n\n<글>\n{text}\n</글>"
)
GENRE_KO = {
    "chat": "개발자 동료에게 보내는 채팅 답변", "comment": "코드 주석", "doc": "기술 문서",
    "pr": "PR 본문", "issue": "이슈 본문", "prd": "PRD", "concept": "개념 설명",
}


def load_cases(path, only):
    cases = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    return [c for c in cases if not only or c["id"] in only]


def system_prompt(skill_dir, genre):
    parts = [(skill_dir / "SKILL.md").read_text(encoding="utf-8")]
    ref = skill_dir / "reference.md"
    if genre in DOC_GENRES and ref.exists():
        parts.append(ref.read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def prompt_for(case):
    if case["expect"] == "compose":
        return PROMPT_COMPOSE.format(text=case["input"])
    if case["expect"] == "translate":
        return PROMPT_TRANSLATE.format(genre_ko=GENRE_KO[case["genre"]], text=case["input"])
    return PROMPT_REWRITE.format(genre_ko=GENRE_KO[case["genre"]], text=case["input"])


def generate(job):
    label, skill_dir, case, k, out_dir, model = job
    out = out_dir / label / f"{case['id']}.{k}.md"
    if out.exists():
        return out, "skip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(system_prompt(skill_dir, case["genre"]))
        sys_file = f.name
    cmd = ["claude", "-p", "--setting-sources", "", "--tools", "", "--no-session-persistence",
           "--model", model, "--output-format", "json", "--append-system-prompt-file", sys_file]
    try:
        proc = subprocess.run(cmd, input=prompt_for(case), capture_output=True, text=True,
                              cwd=tempfile.gettempdir(), timeout=600)
        data = json.loads(proc.stdout) if proc.returncode == 0 else {}
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        return out, f"error: {e}"
    finally:
        pathlib.Path(sys_file).unlink(missing_ok=True)
    # A rate limit can exit 0 with is_error; writing it would make resume skip the case for good.
    if proc.returncode != 0 or data.get("is_error"):
        return out, f"error: {(proc.stderr or data.get('result', '')).strip()[:200]}"
    out.write_text(data.get("result", ""), encoding="utf-8")
    out.with_suffix(".usage.json").write_text(json.dumps(data.get("usage", {})), encoding="utf-8")
    return out, "ok"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skill", action="append", required=True, metavar="LABEL=DIR",
                    help="skill version to test, e.g. base=/tmp/kw-base/skills/korean-writing (repeatable)")
    ap.add_argument("--cases", default=str(HERE / "cases.jsonl"))
    ap.add_argument("--only", default="", help="comma-separated case ids")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=str(HERE / "out"))
    args = ap.parse_args()

    skills = dict(s.split("=", 1) for s in args.skill)
    cases = load_cases(args.cases, set(filter(None, args.only.split(","))))
    out_dir = pathlib.Path(args.out)
    jobs = [(label, pathlib.Path(d).resolve(), c, k, out_dir, args.model)
            for c in cases for k in range(1, args.runs + 1) for label, d in skills.items()]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for out, status in pool.map(generate, jobs):
            print(f"{status:5} {out.relative_to(out_dir)}", flush=True)


if __name__ == "__main__":
    main()
