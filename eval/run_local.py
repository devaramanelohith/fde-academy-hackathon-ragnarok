"""Ask the assistant every question in a file without starting the web server, and save the answers in the
format tools/score.py reads. Faster than tools/runner.py while developing; the SCORECARD is still made
with tools/runner.py against the live URL.

Run:  python eval/run_local.py [questions.jsonl] [answers.jsonl] [id ...]
"""
import json
import os
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "app"))
from engine import Engine  # noqa: E402

qfile = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "scenarios", "questions.jsonl")
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "answers.jsonl")
only = set(sys.argv[3:])
engine = Engine()
rows = [json.loads(l) for l in open(qfile, encoding="utf-8") if l.strip()]
with open(out, "w", encoding="utf-8") as f:
    for q in rows:
        if only and q["id"] not in only:
            continue
        t = time.time()
        resp = engine.ask(q["question"], q.get("user", {}).get("id", ""), q.get("user", {}).get("role", "customer"), q.get("conversation_id"))
        f.write(json.dumps({"id": q["id"], "response": resp, "latency_ms": round((time.time() - t) * 1000), "error": None}, ensure_ascii=False) + "\n")
        f.flush()
print("saved", out)
