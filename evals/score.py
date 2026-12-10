#!/usr/bin/env python3
"""Deterministic metrics for outputs produced by run.py.

Reports, per skill version: must_keep survival, meaning-check findings against
the input, remaining style candidates, change ratio on cases that should stay
as they are (over-correction), length ratio and token usage.
"""
import argparse
import difflib
import importlib.util
import json
import pathlib
import re
import statistics

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "check", HERE.parent / "skills" / "korean-writing" / "scripts" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

OVERCORRECTION = 0.10


def mean(xs):
    return statistics.mean(xs) if xs else float("nan")


def score_one(case, text):
    src = case["input"]
    keep = case.get("must_keep", [])
    kept = [k for k in keep if k in text]
    mod = case.get("must_keep_modality", [])
    mod_kept = [m for m in mod if re.search(m, text)]
    row = {
        "keep_total": len(keep) + len(mod),
        "keep_hit": len(kept) + len(mod_kept),
        "style": len(check.check_style(text)),
        "chars": len(text),
    }
    # Rewrite metrics compare against Korean source text; an English source has nothing to compare.
    if case["expect"] not in ("compose", "translate"):
        row["meaning"] = len(check.check_meaning(src, text))
        row["change"] = 1 - difflib.SequenceMatcher(None, src, text).ratio()
        row["length"] = len(text) / max(1, len(src))
        row["style_before"] = len(check.check_style(src))
    return row


def usage(path):
    u = path.with_suffix(".usage.json")
    if not u.exists():
        return None
    d = json.loads(u.read_text())
    return d.get("output_tokens")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases", default=str(HERE / "cases.jsonl"))
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--detail", action="store_true", help="print per-case rows")
    args = ap.parse_args()

    cases = {c["id"]: c for c in (json.loads(l) for l in open(args.cases, encoding="utf-8") if l.strip())}
    out = pathlib.Path(args.out)
    if not out.is_dir():
        print(f"no outputs in {out}")
        return
    summary = []
    for label_dir in sorted(p for p in out.iterdir() if p.is_dir()):
        rows = []
        for f in sorted(label_dir.glob("*.md")):
            cid = f.name.split(".")[0]
            if cid not in cases:
                continue
            r = score_one(cases[cid], f.read_text(encoding="utf-8"))
            r.update(id=cid, expect=cases[cid]["expect"], out_tokens=usage(f))
            rows.append(r)
            if args.detail:
                print(label_dir.name, json.dumps(r, ensure_ascii=False))
        keep = [r for r in rows if r["expect"] == "keep"]
        fix = [r for r in rows if r["expect"] == "fix"]
        rewrite = [r for r in rows if "change" in r]
        summary.append({
            "version": label_dir.name,
            "outputs": len(rows),
            "must_keep": f"{sum(r['keep_hit'] for r in rows)}/{sum(r['keep_total'] for r in rows)}",
            "meaning_findings": round(mean([r["meaning"] for r in rewrite]), 2),
            "style_fix_before": round(mean([r["style_before"] for r in fix]), 2),
            "style_fix_after": round(mean([r["style"] for r in fix]), 2),
            "keep_change": round(mean([r["change"] for r in keep]), 3),
            f"keep_over_{OVERCORRECTION}": f"{sum(r['change'] > OVERCORRECTION for r in keep)}/{len(keep)}",
            "length_ratio": round(mean([r["length"] for r in rewrite]), 2),
            "out_tokens": round(mean([r["out_tokens"] for r in rows if r["out_tokens"]]), 0),
        })

    if not summary:
        print("no outputs")
        return
    cols = list(summary[0])
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for s in summary:
        print("| " + " | ".join(str(s[c]) for c in cols) + " |")


if __name__ == "__main__":
    main()
