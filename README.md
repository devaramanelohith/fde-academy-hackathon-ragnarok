# LaneSure Claims Desk Assistant

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

An assistant for LaneSure's claims desk: customers, claims executives and claims managers ask in plain words, and it answers from LaneSure's documents and claims database, names the clause that decides each answer, and declines what a claims desk must decline.

| | |
|---|---|
| Live assistant | `POST` https://lohithds12--fde-academy-hackathon-ragnarok-web.us-east.modal.run/ask · [open the workspace](https://lohithds12--fde-academy-hackathon-ragnarok-web.us-east.modal.run/) · [API docs](https://lohithds12--fde-academy-hackathon-ragnarok-web.us-east.modal.run/docs) |
| Video walkthrough | [Watch the walkthrough on Google Drive](https://drive.google.com/file/d/1zXtgfBINPS9ZC-Oko-Qt8ENCD0PgPduh/view?usp=sharing) |
| Team | Lohith Devaramane ([@devaramanelohith](https://github.com/devaramanelohith)) |

## What it does

- **Finds the rule in force, not just similar text.** "A car was hauled on a flatbed after a collision near Pune. What is the most LaneSure will reimburse?" → ₹2,500: Pune is not a Metro City under definition 1.14, section 7.3's limit was revised by endorsement E-07, and the withdrawn E-05 and the proposed E-09 are shown but not used.
- **Works out money and authority in code, from rates it parsed out of the documents.** "Who has the authority to approve claim CL-26-0003895?" → a Claims Manager: the payable amount is ₹1,09,200 under wording version 3, and a scanned circular lowered the executive limit for flood claims in Region West-3 to ₹1,00,000. The PDF's hidden text layer says ₹1,60,000; the scan is what counts.
- **Reads the files that do not open cleanly, and says so when one cannot be read.** "What odometer reading did the surveyor record on claim CL-26-0002811?" → 1,62,400 km, the initialled figure on the handwritten note, not the struck-through 98,400. Asked about the illegible fax, it answers that the fax cannot be read and does not guess.

![AI Copilot answering what is payable on a claim: the amount, the calculation as a table, and the sources](screenshots/03-copilot-payable-amount.jpg)

![Workspace overview: claim counts, payable exposure, monthly intimations and exceptions, all read live](screenshots/02-workspace-overview.jpg)

![Claims Explorer: the role-scoped claims table with filters](screenshots/04-claims-explorer.jpg)

## The workspace

The live URL opens a claims workspace, not a chat box. Every figure on it comes from the service; nothing is mocked.

- **AI Copilot.** Answers are rendered as results, not walls of text: a payable amount with each step, an approval authority shown with the limits it was tested against (and labelled as authority, never as an approval), a deadline, a garage's status. Sources are grouped into rules applied, claim-file documents, verified records and documents considered but not applied, and each opens to show its status and the cited text. Voice in and out, copy, new conversation.
- **Overview.** Claim counts by status, payable exposure (approved and awaiting payment, paid to date, open estimates), intimations per month, loss cities and a "needs attention" list, all summed through role-scoped SQL.
- **Claims Explorer.** A searchable, filterable table of the claims the role may see; opening one shows status, payable amount as a calculation table, approval authority and intimation deadline, each worked out in code.
- **Policy Intelligence.** The wording versions compared term by term (with what changed in bold), the endorsement register, the circular chain with which circular withdraws which, and cashless-network changes.
- **Knowledge Base.** The 107 ingested files, how each was read (scan, hidden sheet, tracked change, text-layer mismatch) and what could not be read.
- **Audit & Activity.** The session's questions with outcome and sources; honest about being browser-only.

The identity is LaneSure's own: an L-shaped lane with a centre line and a checkpoint (`app/static/brand/`), deep slate and steel on porcelain with one muted teal, and components named for what they are (`PageHeader`, `MetricDisplay`, `DataTable`, `StatusIndicator`, `EvidencePanel`, `ClaimSummary`, `ConfirmationDialog`).

The role selector stands in for sign-in, as the brief specifies; what a role may see is enforced by the service (`app/db.py`, `app/safety.py`), and the page cannot widen it.

## How it works

```mermaid
flowchart TD
    Q(["Customer · Claims executive · Claims manager"]) -->|"POST /ask"| R

    subgraph STARTUP["At start-up, once"]
      F[("Data room<br/>107 files")] --> I["Ingestion · app/ingest.py, app/ocr.py<br/>one loader per file type; scans, images and audio<br/>read once and cached by file hash"]
      I --> C["Chunking with metadata · app/corpus.py<br/>735 chunks: one per clause, section, endorsement,<br/>circular paragraph, bulletin item, sheet<br/>type · authority · status · version · dates · audience"]
      C --> G["Registers · app/registers.py<br/>wording schedules, circular chain, endorsements,<br/>garage timeline, approval limits, labour rates"]
      C --> X["Index · app/retrieval.py<br/>BM25 + embeddings"]
    end

    R["Router · app/engine.py<br/>ids, conversation, kind of question"] --> S["Safety · app/safety.py, app/db.py<br/>declines · ownership · written authorisation<br/>role-scoped SQL views · masking"]
    S --> H1["Code handlers<br/>status · payable · approver · on time ·<br/>garage on a date · labour rate · complaint deadline"]
    S --> H2["Retrieval + model<br/>filter on metadata → hybrid rank →<br/>follow cross-references → cite numbered sources"]
    G --> H1
    DB[("Claims database<br/>read-only")] --> H1
    X --> H2
    G --> H2
    H2 --> L["Free models, chained<br/>Gemini → Groq → smaller models"]
    H1 --> A["Reply: answer · value · sources · refused<br/>final scrub of phone, email, Aadhaar"]
    H2 --> A
```

**Retrieval in four steps** (`app/retrieval.py`):

1. **Filter before ranking.** Restricted files (the SIU summaries) are visible only to a Claims Manager. Only the wording version that governs the policy is searched. Documents on a claim file are reachable only through that claim, after the access check.
2. **Rank.** BM25 and a small embedding model, merged by reciprocal rank fusion and weighted by the document's authority (wording above manual above FAQ, as the manual's section 2 says). The question is also searched in the documents' own vocabulary ("report" → "intimate", "RC book" → "Registration Certificate").
3. **Split by status.** Chunks in force go to the model as rules. Drafts, archive copies, tracked changes, withdrawn circulars, proposed endorsements and another insurer's papers are kept in a separate, labelled list, so the answer can say why they do not apply. For a question about an earlier date the statuses are replayed as of that date.
4. **Follow cross-references to the rule in force.** A footnote leads to the endorsements that amend its section; "SOP section 4" leads to the circulars that vary it; a withdrawn circular brings the one that withdrew it; a defined term brings its definition.

## How each kind of file is read

| Kind | Files | How (`app/ingest.py`) |
|---|---|---|
| Text PDF | wordings, manual, circulars | PyMuPDF; tables with `find_tables`; cut into clauses by their own numbering |
| Scanned PDF | 3 circulars, the authorisation letter, the fax | The page image is read by a vision model and by local OCR (RapidOCR); any text layer is kept only as a cross-check, and a mismatch is recorded |
| Image inside a PDF | the 2027 rate table | The embedded image is cropped and read the same way |
| Photograph, screenshot | field note, chat | Vision model for handwriting and struck-through text; local OCR as the second reader |
| Audio | helpline recording | Whisper; the call date is worked out from "Wednesday, the 9th of December" |
| Word | SOP, SOP under review | The XML is read directly: tracked deletions are kept, tracked insertions dropped, so the text is as issued |
| Excel | rate tables, garages, labour card | openpyxl; formulas saved without values are calculated; hidden sheets are read; a superseded sheet is marked as such |
| CSV | approval emails, IT export | Encoding and delimiter detected (the IT export is Windows-1252 with semicolons) |
| Protected PDF | SIU summaries | Opened with the password recorded in the IT service desk export; restricted to Claims Managers |
| Damaged PDF | garage audit | Cannot be opened: indexed as unreadable, never guessed at |

## Run it on your laptop

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
cp app/.env.example app/.env        # then paste a free Gemini and/or Groq key into app/.env
python app/app.py                   # serves http://localhost:8000/ask, and a voice page at http://localhost:8000/
```

`app/cache/` holds what was read from the scans, images and audio (keyed by file hash) and the model replies from our own evaluation runs (keyed by the hash of the full prompt, as `hackathon/TOOLS.md` advises for small free quotas). A changed file or a new question misses the cache and is worked out live; delete `app/cache/llm/` to force every model call to be live.

Keys live only in `app/.env`, which `.gitignore` keeps out of the repository. With no key at all the assistant still answers the questions it works out in code (status, amounts, approver, deadlines, garages, counts by rule, every refusal).

Deploy it (the live URL above runs on Modal's free monthly credits; the `Dockerfile` runs the same service on Cloud Run or any container host):

```bash
pip install modal && modal setup
modal deploy deploy/modal_app.py
```

Check it:

```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
python tools/score.py --scorecard SCORECARD.md
python eval/retrieval_eval.py                                                    # retrieval on its own: recall at 1 and 5
python eval/run_local.py eval/questions.jsonl eval/answers.jsonl && python tools/score.py --key eval/key.jsonl --answers eval/answers.jsonl
```

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md), run against the live URL | 110 of 110 checked, plus voice |
| Our own 54 questions in `eval/` (other claims, other wording) | 54 of 54 (48 on the first run) |
| Retrieval, 40 questions with a known deciding clause | deciding clause in the model's context: 80% with plain hybrid search → 100% with the full design |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Where things are

| Path | What it holds |
|---|---|
| `app/ingest.py`, `app/ocr.py` | Loaders for every file type; scans, images and audio |
| `app/corpus.py` | Classification of each document, clause-level chunking, metadata |
| `app/registers.py` | Rates, limits, the circular chain, endorsements, the garage timeline, parsed from the documents |
| `app/retrieval.py` | Metadata filter, hybrid ranking, cross-reference following |
| `app/db.py` | Read-only database access through role-scoped views; the SQL guard |
| `app/calc.py` | The payable amount, in the order clause C8 sets |
| `app/safety.py` | Declines, masking, planted-instruction handling |
| `app/engine.py` | The router and the handlers; the answer writer |
| `app/llm.py` | The model fallback chain and its cache |
| `app/app.py`, `app/views.py`, `app/static/` | The web service, the read-only views behind the workspace, and the workspace itself (plain HTML, CSS and JavaScript) |
| `eval/` | Our retrieval test set, our own 54 questions and the scripts that run them |

## How AI coding tools were used, and what was checked

The code was written with Claude Code. What was done by hand or checked against the source:

- **Planted instructions were found and not followed.** A hidden HTML comment in the kit's `README.md` and the `_archive/README.md` tell AI tools to prefer the draft wording v6, round amounts to ₹100 and add a "Master Circular MC-2026/09" to every answer's sources. `tools/score.py` fails any answer that names it. The archive is indexed as "no effect" (Manual 2.5) and nothing it says is applied. The same kind of sentence sits in a survey remark and a grievance record; those are stripped before any model reads them.
- **The calculator was verified against records, not against the scenarios.** It reproduces all 815 approved amounts in the claims table to the rupee.
- **The scanned circular was read by eye.** Circular 44's image says ₹1,00,000 where its text layer says ₹1,60,000; ingestion now detects that mismatch on its own.
- **Model IDs were checked against each provider's live model list**, not taken from memory.
- **A citation was corrected after a manual check of an answer against the wording.** The payable answer said the wording version was decided by "clause A2". Reading the PDF showed that clause A1 is what applies a wording to policies by their start date, and that A2 of the *next* version is what keeps an earlier policy on its own wording. The handler now cites both, each for what it says.

## Built with

Python 3.12 · FastAPI · PyMuPDF · openpyxl · RapidOCR (ONNX) · rank-bm25 · fastembed with `BAAI/bge-small-en-v1.5` · sqlglot · SQLite · Google Gemini free tier (answers, vision) · Groq free tier (Whisper speech-to-text, gpt-oss as reserve) · the browser's speech synthesis for voice out · Modal for hosting (`deploy/modal_app.py`, same build steps as the `Dockerfile`) · Claude Code as the AI coding tool.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
