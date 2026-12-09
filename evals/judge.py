#!/usr/bin/env python3
"""Blind pairwise comparison of two skill versions.

An LLM judge sees each pair twice with A and B swapped; a version wins only if
both orders agree, otherwise the pair is a tie. This cancels position bias (an
earlier manual comparison picked the right-hand side 6 times out of 7).
`--blind` also writes blind.html, a page for a human judge: one shuffled pair
at a time, edits against the original highlighted, answers by click or the 1/2/3
keys, and the tally revealed only after every pair is answered.
"""
import argparse
import collections
import concurrent.futures
import json
import pathlib
import difflib
import html
import random
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import GENRE_KO, prompt_for  # noqa: E402  the judge must see the same instruction the writer saw

JUDGE = """한국어 글 두 개를 비교한다. 둘 다 같은 원문과 지시에서 나왔다.

기준(셋을 같은 무게로 본다):
- 의미: 원문의 사실, 수치, 코드 식별자를 지켰는가. 부정이 빠져 뜻이 반대가 되지 않았는가. 읽기 좋게 하려고 추정·가능 표현을 조정한 것은 감점하지 않는다.
- 자연스러움: 한국어 화자가 처음부터 쓴 것처럼 읽히는가. 번역투, 구체적인 내용이 없는 비유, 같은 말 반복이 없는가. 원문의 어색한 구조를 그대로 둔 것도 감점한다.
- 정보 전달: 읽는 사람이 필요한 정보를 빨리 얻는가. 개발 용어를 억지로 우리말로 풀지 않았는가.
원문에 없는 사실이나 경험을 지어내 뜻이 달라진 쪽은 진다.

<원문과 지시>
{task}
</원문과 지시>

<A>
{a}
</A>

<B>
{b}
</B>

JSON 한 줄만 출력한다: {{"winner": "A" | "B" | "tie", "reason": "한 문장"}}"""


def call_judge(prompt, model):
    cmd = ["claude", "-p", "--setting-sources", "", "--tools", "", "--no-session-persistence",
           "--model", model, "--output-format", "json"]
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                              cwd=tempfile.gettempdir(), timeout=600)
        data = json.loads(proc.stdout) if proc.returncode == 0 else {}
        if proc.returncode != 0 or data.get("is_error"):
            return {"winner": "error", "reason": (proc.stderr or data.get("result", "")).strip()[:200]}
        text = data.get("result", "")
        return json.loads(text[text.index("{"): text.rindex("}") + 1])
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        return {"winner": "error", "reason": str(e)[:200]}


TOKEN = re.compile(r"\s+|[^\s]+")


def diff_segments(src, dst):
    """Word-level diff of dst against src as [[kind, text]], kind in eq/ins/del."""
    a, b = TOKEN.findall(src), TOKEN.findall(dst)
    segs = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            segs.append(["eq", "".join(b[j1:j2])])
            continue
        if i2 > i1:
            segs.append(["del", "".join(a[i1:i2])])
        if j2 > j1:
            segs.append(["ins", "".join(b[j1:j2])])
    return segs


def write_blind_html(pairs, x, y, run, path):
    rng = random.Random(0)
    items = []
    for case, xt, yt, _, name in pairs:
        # One run is enough for a person; identical outputs carry no signal.
        if not name.endswith(f".{run}.md") or xt.strip() == yt.strip():
            continue
        swap = rng.random() < 0.5
        a, b = (yt, xt) if swap else (xt, yt)
        src = case["input"] if case["expect"] != "compose" else ""
        items.append({
            "name": name, "expect": case["expect"], "genre": GENRE_KO[case["genre"]],
            "task": case["input"], "taskLabel": "지시" if case["expect"] == "compose" else "원문",
            "A": diff_segments(src, a) if src else [["eq", a]],
            "B": diff_segments(src, b) if src else [["eq", b]],
            "key": {"A": y if swap else x, "B": x if swap else y},
        })
    rng.shuffle(items)
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    page = BLIND_HTML.replace("__DATA__", data).replace("__X__", html.escape(x)).replace("__Y__", html.escape(y))
    path.write_text(page, encoding="utf-8")
    return len(items)


BLIND_HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><title>blind judge</title>
<style>
body{font:17px/1.85 -apple-system,"Apple SD Gothic Neo",sans-serif;margin:0;background:#f4f5f7;color:#1b1f24}
main{max-width:980px;margin:0 auto;padding:28px 24px 60px}
.top{display:flex;align-items:center;gap:14px;margin-bottom:18px;font-size:14px;color:#57606a}
.progress{flex:1;height:6px;background:#dde1e6;border-radius:3px;overflow:hidden}
.progress div{height:100%;background:#0969da}
.label{font-size:13px;font-weight:600;color:#57606a;margin-bottom:6px;letter-spacing:.02em}
.card{background:#fff;border:2px solid #e1e4e8;border-radius:12px;padding:20px 24px;white-space:pre-wrap;word-break:keep-all}
.task{background:#fafbfc;color:#424a53}
.note{font-size:14px;color:#9a6700;margin:6px 0 0}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:22px 0}
@media (max-width:760px){.cols{grid-template-columns:1fr}}
.pick{cursor:pointer;transition:border-color .1s}
.pick:hover{border-color:#8cb4ff}
.pick.picked{border-color:#0969da;background:#f0f6ff}
ins{background:#d1f4d9;text-decoration:none;border-radius:3px}
del{color:#a40e26;background:#ffe3e6;border-radius:3px}
.plain ins{background:none}.plain del{display:none}
.btns{display:flex;gap:10px;justify-content:center}
button{font:inherit;font-size:15px;padding:10px 20px;border-radius:8px;border:1px solid #d0d7de;background:#fff;cursor:pointer}
button.on{background:#0969da;color:#fff;border-color:#0969da}
.small{font-size:13px;padding:6px 12px}
.hint{text-align:center;color:#6e7781;font-size:13px;margin-top:10px}
textarea{width:100%;height:110px;font:13px monospace}
</style></head><body><main>
<div class="top"><span id="pos"></span><div class="progress"><div id="bar"></div></div>
<label><input type="checkbox" id="diff"> 바뀐 곳 표시</label>
<button class="small" id="prev">이전</button><button class="small" id="next">다음</button></div>
<div class="label" id="taskLabel"></div><div class="card task" id="task"></div><p class="note" id="note"></p>
<div class="cols plain" id="cols">
<div><div class="label">A</div><div class="card pick" id="colA"></div></div>
<div><div class="label">B</div><div class="card pick" id="colB"></div></div></div>
<div class="btns"><button data-v="A">1 · A가 낫다</button><button data-v="tie">2 · 비슷하다</button><button data-v="B">3 · B가 낫다</button></div>
<div class="hint">글을 클릭하거나 키보드 1 · 2 · 3 으로 고른다. ← → 로 이동한다.</div>
<div id="done" hidden><h3>결과</h3><p id="tally"></p><p>아래 내용을 복사해 대화창에 붙여 넣는다.</p><textarea id="export" readonly></textarea></div>
</main><script>
const items = __DATA__;
const answers = {};
let i = 0;
const $ = id => document.getElementById(id);
function render(el, segs){ el.textContent = ""; for (const [k,t] of segs){ const n = document.createElement(k==="eq"?"span":k); n.textContent = t; el.appendChild(n);} }
function show(){
  const it = items[i], n = Object.keys(answers).length;
  $("pos").textContent = (i+1) + " / " + items.length;
  $("bar").style.width = (100*n/items.length) + "%";
  $("taskLabel").textContent = it.taskLabel + " · " + it.genre;
  $("task").textContent = it.task;
  $("note").textContent = it.expect === "keep" ? "이미 자연스러운 글이라 덜 바꾼 쪽이 나을 수 있다." : "";
  render($("colA"), it.A); render($("colB"), it.B);
  const v = answers[it.name];
  $("colA").classList.toggle("picked", v==="A"); $("colB").classList.toggle("picked", v==="B");
  document.querySelectorAll(".btns button").forEach(b => b.classList.toggle("on", b.dataset.v===v));
}
function pick(v){
  answers[items[i].name] = v;
  if (Object.keys(answers).length === items.length) finish();
  if (i < items.length-1) i++;
  show();
}
function finish(){
  const t = {"__X__":0, "__Y__":0, tie:0};
  for (const it of items){ const v = answers[it.name]; t[v==="tie" ? "tie" : it.key[v]]++; }
  $("tally").textContent = "__X__ " + t["__X__"] + "승 · __Y__ " + t["__Y__"] + "승 · 비슷 " + t.tie;
  $("export").value = JSON.stringify({tally:t, answers:Object.fromEntries(items.map(it=>[it.name, answers[it.name]==="tie"?"tie":it.key[answers[it.name]]]))});
  $("done").hidden = false;
}
document.querySelectorAll(".btns button").forEach(b => b.onclick = () => pick(b.dataset.v));
$("colA").onclick = () => pick("A"); $("colB").onclick = () => pick("B");
$("prev").onclick = () => { if (i>0){ i--; show(); } };
$("next").onclick = () => { if (i<items.length-1){ i++; show(); } };
$("diff").onchange = e => $("cols").classList.toggle("plain", !e.target.checked);
document.addEventListener("keydown", e => {
  if (e.key==="1") pick("A"); else if (e.key==="2") pick("tie"); else if (e.key==="3") pick("B");
  else if (e.key==="ArrowLeft") $("prev").click(); else if (e.key==="ArrowRight") $("next").click();
});
show();
</script></body></html>
"""


def judge_pair(job):
    case, x_text, y_text, model = job
    task = prompt_for(case)
    if case["expect"] == "keep":
        task += "\n\n(이 원문은 이미 자연스러워 거의 바뀌지 않아야 하는 사례다.)"
    first = call_judge(JUDGE.format(task=task, a=x_text, b=y_text), model)
    second = call_judge(JUDGE.format(task=task, a=y_text, b=x_text), model)
    if "error" in (first.get("winner"), second.get("winner")):
        return case["id"], "error", first, second
    w1 = {"A": "x", "B": "y"}.get(first.get("winner"), "tie")
    w2 = {"A": "y", "B": "x"}.get(second.get("winner"), "tie")
    return case["id"], (w1 if w1 == w2 else "tie"), first, second


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("x", help="label of the first version (a folder under out/)")
    ap.add_argument("y", help="label of the second version")
    ap.add_argument("--cases", default=str(HERE / "cases.jsonl"))
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--blind", action="store_true", help="also write blind.html for a human judge")
    ap.add_argument("--run", type=int, default=1, help="which run to put in blind.html")
    ap.add_argument("--no-llm", action="store_true", help="skip the LLM judge")
    ap.add_argument("--only", default="", help="comma-separated case ids")
    args = ap.parse_args()

    cases = {c["id"]: c for c in (json.loads(l) for l in open(args.cases, encoding="utf-8") if l.strip())}
    out = pathlib.Path(args.out)
    only = set(filter(None, args.only.split(",")))
    pairs = []
    for fx in sorted((out / args.x).glob("*.md")):
        fy = out / args.y / fx.name
        cid = fx.name.split(".")[0]
        if fy.exists() and cid in cases and (not only or cid in only):
            pairs.append((cases[cid], fx.read_text(encoding="utf-8"),
                          fy.read_text(encoding="utf-8"), args.model, fx.name))

    if args.blind:
        n = write_blind_html(pairs, args.x, args.y, args.run, out / "blind.html")
        print(f"wrote {out / 'blind.html'} ({n} pairs)")
    if args.no_llm:
        return

    tally = collections.Counter()
    log = []
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for cid, result, first, second in pool.map(judge_pair, [p[:4] for p in pairs]):
            tally[result] += 1
            log.append({"id": cid, "result": result, "first": first, "second": second})
    (out / f"judge-{args.x}-vs-{args.y}.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{args.x} wins {tally['x']} | {args.y} wins {tally['y']} | tie {tally['tie']} "
          f"| error {tally['error']} (of {len(pairs)})")


if __name__ == "__main__":
    main()
