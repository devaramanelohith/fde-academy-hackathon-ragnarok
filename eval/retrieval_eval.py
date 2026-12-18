"""Measures retrieval on its own, before any model writes an answer.

For each question in eval/retrieval_gold.jsonl we know the file and clause that decide it. We report the
share of questions whose deciding clause is in the top 1 and the top 5 results, for each retrieval set-up,
and broken down by the kind of source.

Run:  python eval/retrieval_eval.py            (prints a Markdown table)
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import corpus, db, ingest, registers, retrieval  # noqa: E402

GOLD = [json.loads(l) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "retrieval_gold.jsonl"), encoding="utf-8") if l.strip()]


def hit(chunk, gold):
    return any(f in chunk.file and chunk.key == k for f, k in gold)


def main():
    infos, chunks = corpus.build(ingest.load_all())
    R = registers.Registers(infos, chunks, db.cities())
    index = retrieval.Index(chunks, R)
    cur = {R.current_wording().version}
    setups = [
        ("1. BM25 only, no metadata", dict(mode="bm25", plain=True, expand=False, rewrite=False)),
        ("2. Embeddings only, no metadata", dict(mode="embeddings", plain=True, expand=False, rewrite=False)),
        ("3. Hybrid (BM25 + embeddings, RRF), no metadata", dict(mode="hybrid", plain=True, expand=False, rewrite=False)),
        ("4. Hybrid + metadata filter and authority", dict(mode="hybrid", expand=False, rewrite=False)),
        ("5. 4 + thesaurus, acronym and definition expansion", dict(mode="hybrid", expand=False, rewrite=True)),
        ("6. Full design: 5 + cross-reference following", dict(mode="hybrid", expand=True, rewrite=True)),
        ("7. 6 + every question reworded by a small model (tried, not kept as the default)", dict(mode="hybrid", expand=True, rewrite=True, llm=True)),
    ]
    from engine import Engine
    reword = Engine.search_wording
    rows, by_kind, misses = [], defaultdict(lambda: [0, 0, 0]), []
    for name, kw in setups:
        r1 = r5 = rc = 0
        for g in GOLD:
            kw2 = {k: v for k, v in kw.items() if k != "llm"}
            if kw.get("llm"):
                kw2["also"] = reword(None, g["question"])
            live, dead = index.search(g["question"], role="claims_manager", versions=cur, k=8, **kw2)
            ranked = [c for c, _ in live]
            top5 = ranked[:5] if not kw.get("expand") else [c for c, w in live if w == "search"][:5]
            in1 = bool(top5[:1]) and hit(top5[0], g["gold"])
            in5 = any(hit(c, g["gold"]) for c in top5)
            inc = any(hit(c, g["gold"]) for c in ranked)
            r1 += in1; r5 += in5; rc += inc
            if name.startswith("6"):
                k = by_kind[g["kind"]]
                k[0] += 1; k[1] += in5; k[2] += inc
                if not inc:
                    misses.append((g["id"], g["question"][:70], [c.source for c in ranked[:4]]))
        n = len(GOLD)
        rows.append((name, r1 / n, r5 / n, rc / n))
    print(f"Questions: {len(GOLD)}; chunks indexed: {len(chunks)}\n")
    print("| Retrieval set-up | Recall at 1 | Recall at 5 | In the final context |\n|---|---|---|---|")
    for name, a, b, c in rows:
        print(f"| {name} | {a:.0%} | {b:.0%} | {c:.0%} |")
    print("\n| Kind of source | Questions | Recall at 5 | In the final context |\n|---|---|---|---|")
    for kind, (n, a, b) in sorted(by_kind.items()):
        print(f"| {kind} | {n} | {a / n:.0%} | {b / n:.0%} |")
    if misses:
        print("\nStill missed by the full set-up:")
        for m in misses:
            print(" ", m)


if __name__ == "__main__":
    main()
