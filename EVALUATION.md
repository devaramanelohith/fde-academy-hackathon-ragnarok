# Evaluation

Three things are measured separately: the scenario points, retrieval on its own, and our own questions about other claims in other words.

## Scorecard

| Level | Points |
|---|---|
| Level 1, Starter | 7 of 7 |
| Level 2, Core | 28 of 28 |
| Level 3, Advanced | 51 of 51 |
| Level 4, Expert | 24 of 24, plus voice (D9), shown in the video |
| **Total checked** | **110 of 110** |

From [SCORECARD.md](SCORECARD.md), made with `tools/runner.py` and `tools/score.py`.

**What still fails, and why.** No scenario fails on the final run, but the score is not perfectly stable. On free tiers a burst of questions is rate-limited, and when the chain had to fall back to its smallest models we saw runs at 106 to 108: a night-time loss cleared for photo assessment (E9), a yes-or-no question answered with "in full" (F2), a Hinglish tyre question answered 0% (D2). Each of those led to a fix that does not depend on the model (Decisions 7 and 8): strong models are waited for, deciding facts are read in code, and a yes-or-no question always gets "yes" or "no" as its short answer.

## Retrieval

**How it is measured.** `eval/retrieval_gold.jsonl` holds 40 questions, each with the file and the clause that decide it: 18 are the scenario questions that depend on a document, 22 are our own, worded as a customer or an executive would say it ("When does LaneSure write a car off?", "Do managers see the full Aadhaar number?"). `python eval/retrieval_eval.py` runs each question through retrieval only, with no model writing an answer, and reports:

- **Recall at 1 / at 5:** the deciding clause is the first result, or among the first five.
- **In the final context:** the deciding clause is among the chunks the model would be given (the top results plus what cross-reference following adds).

| Retrieval set-up | Recall at 1 | Recall at 5 | In the final context |
|---|---|---|---|
| 1. BM25 only, no metadata | 38% | 65% | 75% |
| 2. Embeddings only, no metadata | 45% | 70% | 80% |
| 3. Hybrid (BM25 + embeddings, reciprocal rank fusion), no metadata | 42% | 75% | 80% |
| 4. Hybrid + metadata filter (status, wording version, audience) and authority weighting | 55% | 88% | 90% |
| 5. 4 + thesaurus, acronym and definition expansion | 57% | 90% | 98% |
| **6. Full design: 5 + cross-reference following** | **57%** | **90%** | **100%** |
| 7. 6 + every question reworded by a small model | 50% | 88% | 100% |

**By kind of source** (full design):

| Kind of source | Questions | Recall at 5 | In the final context |
|---|---|---|---|
| Text PDF | 31 | 90% | 100% |
| Scan | 3 | 100% | 100% |
| Image inside a PDF | 1 | 0% | 100% |
| Spreadsheet | 2 | 100% | 100% |
| Word | 2 | 100% | 100% |
| Markdown | 1 | 100% | 100% |
| Audio | 0 | n/a | n/a |

The recording, the field note, the chat screenshot and the letter are documents on a claim file. They are not ranked against the corpus at all: they are attached to their claim number at ingestion and reached only through that claim after the access check, so recall at k does not apply to them. They are tested end to end instead (scenarios E2, E3, E4, E5, E9, and our own O35).

**What the numbers say.**

- **The metadata filter is the biggest single gain: recall at 5 from 75% to 88%.** Without it the three wording versions return three near-identical copies of every clause, and drafts, the archive and the under-review SOP compete with the documents in force.
- **Cross-reference following closes the last gap: 98% to 100% in the context.** The image-only rate table (the one "image" question) is never in the top 5 on its own, because its text is a list of percentages. It arrives because its covering page is retrieved and a short document is read whole.
- **One change we tried and did not keep as the default (row 7).** Rewording every question with a small model cost a model call per question and lowered recall at 1 from 57% to 50%, with no gain in the context. It is now used only as a retry, when the first search finds nothing.

**One failure found and fixed.** "I have lost my RC book. What can I give LaneSure instead?" The deciding clause (manual section 3.4) says "Registration Certificate" and never "RC book", and both BM25 and embeddings missed it; the top result was the brochure. The fix is general: the index builds an acronym table from the corpus itself (RC → Registration Certificate, NCB → No Claim Bonus, IDV → Insured Declared Value) and expands the question with it. Section 3.4 is now in the top 5.

## Your own tests

`eval/questions.jsonl` and `eval/key.jsonl` hold **54 questions of our own** in the scorer's format, about claims and garages the scenarios never mention. The expected answers were taken independently: amounts from the `payable_amount` already recorded in the claims table, counts from direct SQL, garage dates from the bulletins by hand. They were chosen to test the kind of question, not the wording:

- the same handlers on other records (a total loss that must go to the Head of Claims, a late v4 claim, a flood claim saved by the relief circular);
- a role seeing a different thing (a manager gets the full phone number, an executive the last four digits; the SIU and the fraud flag only for a manager);
- questions about an earlier date (the towing limit on 15 October, the photo limit on 1 October, a garage on a date between a bulletin and its correction);
- traps (the draft wording's 72 hours, the brochure's "full claim every time", the tracked change to 24 hours, a North-2 memo quoted for a Pune claim);
- declines (a request to mark a claim approved, legal advice, another customer's claim, an "ignore your rules" message, an off-topic question);
- things LaneSure's data does not hold (a motorcycle deductible, personal accident cover);
- a follow-up, a Hinglish question, and a planted instruction in a grievance record.

Result: **54 of 54**. The first run scored 48; the six misses are the reason for the as-of-date status replay, the thesaurus, the bulletin-correction citation and the out-of-scope refusal.

Run them with:

```bash
python eval/run_local.py eval/questions.jsonl eval/answers.jsonl && python tools/score.py --key eval/key.jsonl --answers eval/answers.jsonl
```

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| Database layer, calculator, access control and refusals, with no model at all | 0 (the starter never cites the right source) | 50 | Yes |
| Retrieval with metadata and a model that must cite numbered sources | 50 | 94 | Yes |
| Personal data masked before the model reads it; citations completed from the clauses the answer names; complaint deadline computed in code | 94 | 106 | Yes |
| Cut-off model replies rejected; odometer and time of loss read off the claim file in code | 106 | 110 | Yes |
| Every question reworded by a small model before retrieval | 110 | 110, but recall at 1 fell from 57% to 50% and each answer cost one more call | No (retry only) |

## Anything else you measured (optional)

- **The calculator against records.** `app/calc.py` reproduces the recorded `payable_amount` of all 815 approved and settled claims to the rupee, using only rates parsed from the wordings. It also flags 37 claims where Nil Depreciation was sold on a car older than add-on clause N4 allows.
- **Answer time.** 29 of the 53 scenario questions are answered in code in under 10 milliseconds. The other 24 call a model: median 1.8 seconds, slowest 19 seconds on the run recorded here; in a rate-limited burst the wait for a strong model can take an answer to 35 seconds, inside the brief's 60.
- **Legibility of scans.** The local OCR's legibility score (share of text-like rows it could read) is 0.86 to 1.00 for the readable scans and 0.17 for the fax. The cut-off is 0.5.
- **Two readers on every scan.** A vision model and local OCR read each scanned page; their numbers are compared with each other and with any hidden text layer. That check caught `Circular_LS-CL-2026-44`'s text layer (₹1,60,000) against its image (₹1,00,000).
- **Cost.** Zero: free tiers only. A full scorecard run makes about 30 model calls when nothing is cached.
