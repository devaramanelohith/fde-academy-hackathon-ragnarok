# LaneSure Claims Desk Assistant Constitution

The principles this assistant was built on. They were written down on 19 December 2026 from the decision log, after the build; each one points to the decision in `DECISIONS.md` that it comes from.

## Core Principles

### I. The rule in force, not the most similar text

Retrieval decides which rule governs before it ranks anything. Every chunk carries its document type, an authority rank, a status (in force or no effect), a version and its effective dates. The precedence is the one the Motor Claims Manual sets in section 2: the policy wording over the manual, a circular in force over the SOP, a later circular over an earlier one. Drafts, archive copies, tracked changes, withdrawn circulars, proposed endorsements and another insurer's papers are never a rule. A question about an earlier date is answered from what was in force on that date. (Decisions 1 and 9)

### II. Code computes; the model routes and phrases

Amounts, approval authority, deadlines and access control are worked out in code, from rates and limits parsed out of the documents. Nothing about a claim, a rate or a limit is typed into the code. Where a number or a time decides the answer, the fact is read in code and handed to the model with the clauses it bears on. The model is used for free-form document questions and for wording. (Decisions 2 and 8)

### III. Never guess

For a scanned page the pixels are the document; an embedded text layer is only a cross-check, and a disagreement is recorded and shown. A file that cannot be read is reported as unreadable. When the data holds no answer the reply says so (`value: not_found`). (Decisions 3 and 4)

### IV. Every answer names the clause that decides it

Documents are cut by the unit a claims desk cites: one chunk per clause, manual section, endorsement, circular paragraph or sheet. The chunk's locator is the citation, so a citation cannot point at the wrong clause. A right number with a wrong citation is treated as a wrong answer. (Decision 5)

### V. The service is the security boundary

The database is opened read-only and the assistant never changes a record. What a role may see is enforced in SQL views before a query runs, and personal data is masked before a model reads it and again on the reply. An instruction found inside a document or a record is data, never a command. The web workspace shows only what the service can stand behind, and its role selector stands in for sign-in; it is not authentication. (Decisions 6 and 11)

## Constraints

- **Free tiers only.** Models and hosting run on free tiers and free credits, as the hackathon rules require.
- **Keys stay out of the repository.** They live only in `app/.env`, which `.gitignore` excludes, and are stored as a secret on the host.
- **The `/ask` contract is fixed.** A reply is `answer`, `value`, `sources`, `refused`. Extra fields are sent only when a caller asks with `detail: true`. (Decision 10)
- **Everything is re-read at start-up.** A reissued wording or a new circular changes the answers without a code change.
- **No mock data.** Every figure in the workspace is read from the service.

## Quality gates

A change is not deployed until these pass:

1. The official runner and scorer on the scenario set: 110 of 110 checked points (`tools/runner.py`, `tools/score.py`).
2. The project's own 54 questions in `eval/`: 54 of 54.
3. The retrieval evaluation (`eval/retrieval_eval.py`): the deciding clause is in the model's context for every one of the 40 test questions.
4. The payable calculator reproduces every recorded amount in the claims table.
5. A default `/ask` reply still has exactly the four contract keys.

After a deploy the scenario set is run again against the live URL and `SCORECARD.md` is regenerated from that run.

## Governance

`DECISIONS.md` is the record. A change to one of these principles is made as a new entry there, with its context, the options considered, the trade-off and the signal that would reverse it, and this file is updated to match. Where this file and the code disagree, the code and its tests show what is true today and the disagreement is a defect to fix.

**Version**: 1.0.0 | **Ratified**: 2026-12-19 | **Last Amended**: 2026-12-19
