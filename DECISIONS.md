# Decision log

## Decision 1: Retrieval decides "which rule is in force", not only "which text is similar"
- **Context:** The data room is small (107 files, 733 chunks) but full of conflicts: three wording versions that differ in four places, a circular that raises a limit and another that withdraws it, a proposed endorsement next to an approved one, a draft v6 in an archive, another insurer's wording with look-alike clause numbers.
- **Options:** (a) plain top-k similarity search over everything; (b) filter by folder or file name; (c) classify every document from its own text and give each chunk a status, an authority rank, effective dates and a scope, then filter and rank on those.
- **Chosen because:** (c). Plain similarity returns the v3, v4 and v5 copies of a clause side by side and cannot know which governs. The Motor Claims Manual, section 2, states the precedence rules, so we encode exactly those: wording over manual, circular in force over SOP, later circular over earlier, drafts, tracked changes, archives and other insurers never.
- **Trade-off:** More ingestion code, and the classifier depends on documents saying what they are in their header.
- **Revisit when:** LaneSure adds a document type whose header we do not recognise (it falls back to low authority, which is safe but may hide a real rule).

## Decision 2: Amounts, access control and dates are computed in code; the model only routes and phrases
- **Context:** Free model quotas are about 100 requests a day per model, the scorer alone asks 53 questions, and language models slip on sums.
- **Options:** (a) an agent that plans and calls tools for every question; (b) deterministic handlers for the structured kinds of question, with the model used only for free-form document questions.
- **Chosen because:** (b). The payable calculator reads its rates from the parsed wording schedules and reproduces all 815 approved amounts already in the database, to the rupee. Role scoping is applied in SQL before a query runs, so no prompt can talk its way past it.
- **Trade-off:** A question shaped unlike any handler falls to the general retrieval path, which costs one or two model calls.
- **Revisit when:** paid model access is available; an agent loop would then generalise further.

## Decision 3: For a scanned page, the pixels are the document
- **Context:** `Circular_LS-CL-2026-44_scanned.pdf` carries a hidden text layer that says the executive approval limit is ₹1,60,000. The scanned image says ₹1,00,000. A text-only parser reads the wrong number without any error.
- **Options:** (a) trust embedded text when present; (b) always read the image when a page is a full-page scan, and keep the text layer only as a cross-check.
- **Chosen because:** (b), following Manual 9.6 ("the desk works from the original scan"). Ingestion compares the numbers in both readings and records the mismatch on the chunk, so the answer can say the scan was followed.
- **Trade-off:** OCR for every scanned page at first start (cached by file hash afterwards).
- **Revisit when:** a scan is too poor for both readers; then the text layer may be the better evidence and a person should decide.

## Decision 4: An unreadable document is reported as unreadable
- **Context:** The fax of 11 December is line noise below its header; the audit PDF is truncated. A model asked to "transcribe" such a page invents plausible content.
- **Options:** (a) pass whatever OCR returns to the model; (b) score legibility and stop.
- **Chosen because:** (b). We measure the share of text-like rows the local OCR could read: clean scans score 0.86 to 1.00, the fax scores 0.17. Below 0.5 the document is indexed as "cannot be read" with only its legible header, and the answer is `not_found` (Manual 2.8).
- **Trade-off:** A faint but readable page near the threshold could be refused.
- **Revisit when:** we see a false refusal; the threshold is one constant.

## Decision 5: Chunk by the unit the desk cites
- **Context:** The scorer, and a real auditor, want "file, clause", not "file, page 3".
- **Options:** (a) fixed-size windows; (b) one chunk per clause, manual section, endorsement row, circular paragraph, bulletin item, spreadsheet sheet.
- **Chosen because:** (b). The chunk's locator is the citation, so a citation can never point at the wrong clause. A footnote is attached to the clause that carries its mark, and each endorsement row links to the section it amends, so retrieval can follow "see Annexure C" to the rule in force.
- **Trade-off:** A parser per document layout.
- **Revisit when:** a long unstructured document arrives; it falls back to paragraph windows.
