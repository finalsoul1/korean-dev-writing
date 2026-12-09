#!/usr/bin/env python3
"""Flag korean-writing checklist candidates in a Korean document.

Only reports candidates; it never rewrites text. Whether to fix each one is the
writer's call under the skill's "고치지 않는 것" rules.
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter

FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"`[^`\n]+`")
TABLE_ROW = re.compile(r"^\s*\|")
HEADING = re.compile(r"^\s*#{1,6}\s")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
BOLD = re.compile(r"\*\*[^*\n]+\*\*")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]")

HABIT_VERBS = {
    "잡다": re.compile(r"잡(?:다|아|았|고|는|을|힌|혀|으면|습니다)"),
    "짚다": re.compile(r"짚(?:다|어|었|고|는|을|으면|습니다)"),
    "걸리다": re.compile(r"걸(?:리|린|려|릴)"),
    "갈리다": re.compile(r"갈(?:리|린|려|릴)"),
    "박다": re.compile(r"박(?:다|아|았|고|는|을|혀|힌)"),
    # 가르치다 is a different verb.
    "가르다": re.compile(r"가르(?!치)|갈라|가른"),
    "깔다": re.compile(r"깔(?:다|아|았|고|는|린|려)"),
}

TRANSLATIONESE = [
    ("§1", "~를 필요로 하다", re.compile(r"필요로 (?:하|한|합|했)")),
    ("§1", "~를 통해", re.compile(r"[을를] 통(?:해|하여)")),
    ("§1", "~에 있어", re.compile(r"함에 있어|에 있어서는")),
    # Needs a passive verb after it. A cause such as 「정책에 의해 차단된다」 still matches;
    # reference.md lists it as a keep case, so the writer decides.
    ("§1", "~에 의해 + 피동", re.compile(r"에 의해(?:서)? [^.\n]{0,20}?(?:되|된|됐|돼|됩|됨)")),
    ("§1", "이중 피동", re.compile(r"되어(?:지|진|졌)|(?:보여|쓰여|잊혀|불려|놓여|읽혀)(?:지|진|졌)")),
    ("§1", "가지고 있다", re.compile(r"가지고 있")),
    ("§1", "~것이 바로", re.compile(r"것이 바로")),
    ("§1", "무생물 사역", re.compile(r"가능하게 (?:한|합|했|해)|게 만(?:든|듭|들었|들어)")),
    ("§2-7", "명사화 + 진행·수행", re.compile(r"[을를] (?:진행|수행)(?:합|하|했|할|해)")),
    # Composition (「~로 이루어져 있다」「~로 이루어진」) is natural; only the event sense is a candidate.
    ("§2-7", "~이 이루어지다", re.compile(r"(?<!로 )이루어(?:집|졌|진다|지고|지며|지는)")),
]

BROKEN = [
    ("\\uXXXX 잔여", re.compile(r"\\u[0-9a-fA-F]{4}")),
    ("U+FFFD", re.compile("\uFFFD")),
    ("보이지 않는 문자", re.compile("[\u200B\u200C\u200D\u2060\uFEFF\u00A0]")),
]

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
PRESERVED_SPANS = [
    ("백틱", re.compile(r"`[^`\n]+`")),
    ("인용", re.compile("\u300c[^\u300d\n]+\u300d|\"[^\"\n]+\"|\u201c[^\u201d\n]+\u201d")),
    ("URL", re.compile(r"https?://[^\s)\]>]+")),
]
# Only negation: a lost 「않」 flips the meaning. Hedges, obligation and limits were tracked
# too, but a blind human review preferred rewrites that loosened them for readability.
MODALITY = [
    # 「A가 아니라 B」 is contrast, not negation; rewriting it away must not count as a lost negation.
    ("부정", re.compile(r"않|없|못|아니(?!라(?!면))")),
]


def read_text(path):
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def prose_lines(text):
    """Yield (line_no, line_without_inline_code, is_table) outside fenced code.

    A code block is yielded as one empty line so it still ends the paragraph
    around it.
    """
    fence = None
    for no, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            yield no, "", False
            continue
        if fence is not None:
            # A fence closes only on the same character, at least as long, with nothing after it.
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        yield no, INLINE_CODE.sub(" ", line), bool(TABLE_ROW.match(line))


def finding(line, code, message):
    return {"line": line, "code": code, "message": message}


def check_style(text):
    found = []
    lines = list(prose_lines(text))
    body = [(no, ln) for no, ln, table in lines if not table and not HEADING.match(ln)]

    dashes = [(no, ln.count("\u2014") + ln.count(" \u2013 ")) for no, ln in body]
    dashes = [(no, n) for no, n in dashes if n]
    if sum(n for _, n in dashes) > 2:
        for no, n in dashes:
            found.append(finding(no, "§3-7 대시", f"본문 대시 {n}개 (문서 전체 기준 2개 이하)"))

    para, start = [], None
    def flush():
        n = sum(len(BOLD.findall(x)) for x in para)
        if n > 1:
            found.append(finding(start, "§3-9 볼드", f"한 문단에 볼드 {n}개"))
    for no, ln, table in lines:
        if table or not ln.strip() or HEADING.match(ln) or LIST_ITEM.match(ln):
            flush()
            para, start = [], None
            if LIST_ITEM.match(ln) and not table:
                para, start = [ln], no
            continue
        if start is None:
            start = no
        para.append(ln)
    flush()

    for no, ln, _ in lines:
        if EMOJI.search(ln):
            found.append(finding(no, "§3-9 이모지", "".join(sorted(set(EMOJI.findall(ln))))))

    anira = [(no, ln.count("아니라")) for no, ln in body if "아니라" in ln]
    if sum(n for _, n in anira) >= 3:
        for no, _ in anira:
            found.append(finding(no, "§3-2 대구", "「A가 아니라 B」 문서 전체 3회 이상"))

    for verb, pat in HABIT_VERBS.items():
        hits = [no for no, ln, _ in lines for _ in pat.finditer(ln)]
        if len(hits) > 3:
            where = ", ".join(f"L{n}" for n in sorted(set(hits)))
            found.append(finding(hits[0], "§3-1 반복", f"「{verb}」 계열 {len(hits)}회 ({where})"))

    for no, ln, _ in lines:
        for sec, label, pat in TRANSLATIONESE:
            for m in pat.finditer(ln):
                found.append(finding(no, f"{sec} {label}", m.group(0)))

    # Code may legitimately contain \uXXXX escapes, so that one is checked in prose only.
    prose = {no: ln for no, ln, _ in lines}
    for no, line in enumerate(text.splitlines(), 1):
        for label, pat in BROKEN:
            target = prose.get(no, "") if label.startswith("\\u") else line
            for m in pat.finditer(target):
                shown = m.group(0) if label != "보이지 않는 문자" else unicodedata.name(m.group(0), hex(ord(m.group(0))))
                found.append(finding(no, f"깨진 문자 {label}", shown))

    sentences = Counter()
    first_line = {}
    for no, ln in body:
        for s in re.split(r"(?<=[.?!])\s+", ln.strip()):
            s = s.strip()
            if len(s) >= 20:
                sentences[s] += 1
                first_line.setdefault(s, no)
    for s, n in sentences.items():
        if n > 1:
            found.append(finding(first_line[s], "§3-10 같은 문장 반복", f"{n}회: {s[:40]}"))

    return sorted(found, key=lambda f: f["line"])


def line_of(text, index):
    return text.count("\n", 0, index) + 1


def check_meaning(source, rewrite):
    found = []
    left = Counter(m.group(0).replace(",", "") for m in NUMBER.finditer(rewrite))
    for m in NUMBER.finditer(source):
        n = m.group(0).replace(",", "")
        if left[n]:
            left[n] -= 1
        else:
            found.append(finding(line_of(source, m.start()), "의미 숫자", m.group(0)))

    for label, pat in PRESERVED_SPANS:
        for m in pat.finditer(source):
            if m.group(0) not in rewrite:
                found.append(finding(line_of(source, m.start()), f"의미 {label}", m.group(0)))

    for label, pat in MODALITY:
        src = list(pat.finditer(source))
        dst = len(pat.findall(rewrite))
        if dst < len(src):
            where = ", ".join(sorted({f"L{line_of(source, m.start())}" for m in src}))
            found.append(finding(line_of(source, src[0].start()), f"의미 {label}",
                                 f"원문 {len(src)}회 -> 고친 글 {dst}회 ({where})"))
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description="korean-writing 체크리스트 후보를 표시한다. 글은 고치지 않는다.")
    ap.add_argument("file", help="검사할 파일. - 이면 stdin")
    ap.add_argument("--source", help="고치기 전 원문 파일. 주면 의미 보존 검사를 한다")
    ap.add_argument("--json", action="store_true", help="JSON 으로 출력한다")
    args = ap.parse_args(argv)

    text = read_text(args.file)
    style = check_style(text)
    meaning = check_meaning(read_text(args.source), text) if args.source else []

    if args.json:
        print(json.dumps({"style": style, "meaning": meaning}, ensure_ascii=False, indent=1))
        return 0
    for title, items, where in (("의미 보존 (원문 기준 줄 번호)", meaning, "원문 "),
                                ("표현 후보", style, "")):
        if not items:
            continue
        print(f"## {title}")
        for f in items:
            print(f"{where}L{f['line']} [{f['code']}] {f['message']}")
        print()
    total = len(style) + len(meaning)
    print(f"후보 {total}건. 각 후보는 「고치지 않는 것」 기준으로 판단한다." if total else "후보 없음.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
