# Our own tests

| File | What it is | Run it |
|---|---|---|
| `retrieval_gold.jsonl` | 40 questions, each with the file and clause that decide it | `python eval/retrieval_eval.py` prints recall at 1, at 5 and in the final context, for seven retrieval set-ups |
| `questions.jsonl`, `key.jsonl` | 54 questions of our own in the scorer's format: other claims, other wording, earlier dates, traps, declines | `python eval/run_local.py eval/questions.jsonl eval/answers.jsonl && python tools/score.py --key eval/key.jsonl --answers eval/answers.jsonl` |
| `run_local.py` | Asks the assistant a question file without starting the web server | `python eval/run_local.py [questions] [answers] [id ...]` |

The expected answers in `key.jsonl` were taken independently of the assistant: amounts from the `payable_amount` recorded in the claims table, counts from direct SQL, garage dates from the bulletins read by hand. The results are in [EVALUATION.md](../EVALUATION.md).
