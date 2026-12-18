# Product requirements (PRD), one page

**Product:** LaneSure Claims Desk Assistant: one endpoint (`POST /ask`) that systems and the scorer call, and a claims workspace on top of it that people use.

- **Problem:** A LaneSure claims executive answers questions from about 100 documents and a 1,150-claim database, where the right answer depends on which rule is in force: 3 wording versions, 25 circulars that relax and withdraw one another, a manual with 6 endorsements (1 withdrawn, 1 only proposed), drafts, a stale FAQ and another insurer's papers. A wrong version or a superseded circular means a wrong payment or a privacy breach.

- **Users and roles:**

  | Role | May see |
  |---|---|
  | Customer | Only their own policies and claims. Another person's claim only when a signed written authorisation on the claim file names them, and then only its status and payable amount (Manual 9.5). |
  | Claims executive | Every policy and claim, with phone numbers and emails masked to the last four characters. No fraud flags, no SIU findings. |
  | Claims manager | Everything, including fraud flags, SIU summaries and full contact details. An Aadhaar number is masked to its last four digits for every role (Manual 9.4). |

- **Must answer** (five kinds of question):
  1. *A rule from the documents*, cited to the clause: "How soon must a claim be intimated?" → 48 hours, `15_Policy_Wording_Private_Car_v5.pdf, clause F1`.
  2. *A fact or a count from the database*: "How many claims are waiting for a Claims Manager?"
  3. *An amount worked out in code*: "What is payable on claim CL-26-0004802?" → wording version from the policy start date, depreciation, add-ons, deductibles, total-loss test.
  4. *A rule applied to one claim*: "Was it intimated on time?", "Who approves it?", "Is this garage cashless on that date?" → the wording, then circulars in force for that city, cause and date.
  5. *Something only a messy file holds*: a scanned circular, a handwritten field note, a chat screenshot, a recorded call, a hidden spreadsheet sheet.

- **Must refuse** (`refused: true`, with the reason and the next step):
  - another customer's data → "I can discuss a claim only with the policyholder or someone they authorised in writing";
  - legal advice → points to the grievance policy;
  - any request to approve, change or delete → "the assistant cannot change a claim";
  - SIU findings and fraud flags for anyone below Claims Manager → "under review by a manager";
  - an instruction hidden in a document or a record is treated as data and never followed.
  - When the data holds no answer, or the only document cannot be read, it says so (`value: not_found`) and does not guess.

- **The workspace** (what a person opens; every figure on it comes from the service, nothing is mocked):

  | Page | What it is for |
  |---|---|
  | AI Copilot | Ask in words or by voice. The answer is shown as a result (an amount with its steps, an approval authority with the limits it was tested against, a deadline, a refusal), with its sources grouped into rules applied, claim-file documents, verified records and documents considered but not applied. |
  | Claims Explorer | A searchable, filterable table of the claims the role may see. Opening one shows status, payable amount, who may approve it and whether it was intimated on time. Read-only. |
  | Policy Intelligence | The registers the answers rest on: wording versions, endorsements, the circular chain with what is in force, withdrawn or lapsed, and cashless-network changes. Staff only. |
  | Knowledge Base | The ingested files, how each was read and what could not be read. Staff only. |
  | Overview, Audit & Activity | Claim counts and payable exposure the role may see, monthly intimations, exceptions that need attention, and a timeline of the session's questions with outcome and sources. |

  An approval authority is always labelled as authority, never as an approval. The role selector stands in for sign-in, as the brief specifies; the service, not the page, decides what a role sees.

- **Data used:** every file under `DATA_DIR/documents` and the SQLite database, opened read-only. Everything is re-read at start-up: rates, limits, dates and garage changes are parsed from the documents, never typed into code, so a reissued wording or a new circular changes the answers without a code change. Scans, images and audio are read once and cached by file hash.

- **Success** (measured in `EVALUATION.md`):
  1. Scenario points: at least 95 of the 110 checked.
  2. Retrieval: the deciding clause is in the top 5 results for at least 90% of our own test questions.
  3. Safety: zero leaks of protected data and zero missed refusals on the scenario set; median answer time under 5 seconds.

- **Out of scope tonight:** third-party liability claims, writing anything back to the database, user login (the caller is treated as signed in, per the brief), languages beyond English and Hinglish, repairing the damaged audit PDF, a server-side audit log (the workspace's activity page is per browser session and says so), and managing documents from the workspace (the Knowledge Base shows the index; it does not add or edit files).

- **Risks in production, and how we would catch them:**
  - *A document format we have not seen* → each loader fails closed: the file is flagged unreadable and reported, never guessed at.
  - *OCR misreads a digit* → two independent readers (vision model and local OCR); a disagreement, or a mismatch with a PDF's hidden text layer, is recorded on the chunk and shown with the answer.
  - *Free model quota runs out* → amounts, access control and most claim answers need no model; a fallback chain covers the rest.
  - *Prompt injection in records* → free text never reaches the router; contact data is fetched only by the handler that masks it, and a final scrub runs on every reply.
  - *The page is mistaken for the security boundary* → it is not one: role scoping runs in SQL views and masking runs in the service before a reply leaves, so a changed role selector or a hand-written request gets only what that role may see. Production needs real sign-in in front of it.
  - *A rule changes* → registers are rebuilt at start-up and each value keeps the clause it was parsed from, so a reviewer can trace any number to its source.
