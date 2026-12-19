# Decision log

## Decision 1: Retrieval decides "which rule is in force", not only "which text is similar"
- **Context:** The data room is small (107 files, 735 chunks) but full of conflicts: three wording versions that differ in four places, a circular that raises a limit and another that withdraws it, a proposed endorsement next to an approved one, a draft v6 in an archive, another insurer's wording with look-alike clause numbers.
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

## Decision 6: Personal data is masked before a model reads it, not only after
- **Context:** A model shown a full Aadhaar or phone number can repeat it, however the prompt is worded. In an early run a small fallback model "masked" a mobile number itself and got the last four digits wrong.
- **Options:** (a) give the model the raw record and scrub its reply; (b) scrub the documents for the asker's role before they enter the prompt, and scrub the reply as well.
- **Chosen because:** (b). The model can only quote what it was given, so a leak needs two independent failures. Role scoping is also applied in SQL through per-role views (`app/db.py`), so a query a model writes cannot reach another customer's rows.
- **Trade-off:** A Claims Manager's full-detail answers go through a separate code path (`contact`), since the model path never holds full numbers for other roles.
- **Revisit when:** a role needs a field the scrub removes; the mask is per role, in one function.

## Decision 7: A strong model answers, even if it means waiting; small models are the last resort
- **Context:** Free tiers are rate-limited per minute. With a plain fallback chain, a burst of questions dropped to the smallest model, and our score moved between 106 and 110 from run to run with no code change. The misses were reasoning slips (a night-time loss assessed on photos, a yes-or-no value left as "in full").
- **Options:** (a) first model that answers; (b) wait up to 30 seconds for one of the three strongest models before using the rest of the chain; (c) pay for a model.
- **Chosen because:** (b), within the brief's 60 seconds a question and its free-tier rule. Answers are also cached by the hash of the full prompt, so a repeated question costs nothing, and a cut-off reply is rejected rather than cached.
- **Trade-off:** In a burst an answer can take 20 to 40 seconds instead of 3.
- **Revisit when:** a paid tier is allowed; then the wait disappears.

## Decision 8: Facts a rule turns on are read in code where a number or a time decides the answer
- **Context:** "Does this claim need a physical survey?" depends on a chain: the chat screenshot gives 11:40 pm, definition 1.16 makes that a night-time loss, section 4.7 then requires a physical survey whatever the estimate. Small models broke the chain at the first link.
- **Options:** (a) leave the whole chain to the model; (b) one rule per scenario; (c) read the deciding fact in code (the corrected odometer figure, the time of loss, the days from loss to intimation, the payable amount) and hand it to the model with the clauses it bears on.
- **Chosen because:** (c). The model still decides and cites, but it starts from facts that are already right. The thresholds themselves (1,50,000 km, 11 PM to 5 AM) are parsed from the manual, not typed in.
- **Trade-off:** A new kind of deciding fact needs a few lines of extraction.
- **Revisit when:** our own test set shows a chain the model keeps breaking.

## Decision 9: A question about an earlier date is answered from what was in force then
- **Context:** "On 1 October 2026, up to what estimate could a collision claim be assessed on photographs?" The answer is ₹75,000, from a circular that was withdrawn on 20 October. With statuses fixed as of today, that circular sat in the "no effect" list and the model answered ₹50,000.
- **Options:** (a) explain the dates in the prompt and hope; (b) replay the circular chain and the endorsement register as of the date in the question.
- **Chosen because:** (b). `Registers.status_on(chunk, date)` recomputes in-force status from effective, withdrawal and lapse dates, and retrieval splits and labels the context with it. The garage timeline works the same way, including a bulletin that corrected an earlier bulletin's date.
- **Trade-off:** Only documents with parsed dates take part; an undated notice is treated as always in force.
- **Revisit when:** a question mixes two dates (a loss date and an approval date).

## Decision 10: The workspace is built on the same endpoint, with the structure sent only when asked for
- **Context:** A reply of `answer`, `value`, `sources`, `refused` is right for the scorer, but a person reading a payable amount wants the steps, and a person reading "Claims Manager" needs to see that it is an authority and not an approval. Parsing those out of the answer sentence in the browser would be guesswork.
- **Options:** (a) keep the page a chat box that prints the answer text; (b) add fields to every `/ask` reply; (c) leave the reply exactly as the brief defines it, and add the answer's facts and evidence cards only when the caller sends `detail: true`.
- **Chosen because:** (c). The handlers already hold these facts (the calculation steps, the limits, the claim status, the chunk behind each citation), so nothing is recomputed or invented for the page. Without the flag the reply has the same four keys as before, which we check with the official runner: 110 of 110 before and after. The page itself is plain HTML, CSS and JavaScript with no build step, so the container and the deploy did not change.
- **Trade-off:** Two shapes of reply to keep in step. A framework would make the larger pages easier to grow.
- **Revisit when:** a second client needs the structured fields; then they belong in a versioned, documented response rather than behind a flag.

## Decision 11: The workspace shows only what the service can stand behind
- **Context:** A dashboard invites invented numbers: activity feeds, document management, approval buttons, an audit trail. None of those exist in the service, and on a claims desk a made-up figure or a button that pretends to approve is worse than a missing one.
- **Options:** (a) fill the pages with demonstration data; (b) build only what real data backs, and say plainly where something does not exist.
- **Chosen because:** (b). Claim counts come through the same role-scoped SQL views that guard model-written queries, so a customer's overview counts only their own claims. The registers and the document inventory are the ones the engine built at start-up. The activity page is the browser session's own record and says it is not a server audit log. There is no approve, edit or upload control anywhere, because the service can do none of those. Switching identity clears the conversation, so one person never sees another's answers. Text from the model is always inserted as text, never as HTML.
- **Trade-off:** Some pages are thinner than a mock-up would be, and the activity record is lost when the tab closes.
- **Revisit when:** the service gains a real audit log or document store; the pages are ready to read from them.

## Decision 12: An identity and a design system of its own, on the same plain front end
- **Context:** The first workspace worked but looked like any dashboard: blue accent, rounded cards for every fact, pill badges. A claims desk reads tables and amounts all day; the interface should look like a tool for that, and be recognisably LaneSure.
- **Options:** (a) restyle the colours; (b) adopt a component framework and a UI kit; (c) keep plain HTML, CSS and JavaScript, and rebuild the tokens, the components and the page structures.
- **Chosen because:** (c). The symbol is an L-shaped lane with a dashed centre line and a square checkpoint: a path, something that guards it, and a point of verification, without a shield or a tick. Colour is deep slate and steel on porcelain with one muted teal for interaction and verification; amber, red and green appear only as states. Structure changed with it: metrics became one strip instead of four cards, statuses are a dot and a word instead of pills, a payable amount is a calculation table, approval authority is a three-tier ladder with "approval on record" shown as a separate fact, the claims page is a real filterable table, and wording versions are compared term by term. Every new figure (exposure, monthly intimations, the claims table) is read through the same role-scoped views, so a customer sees only their own.
- **Trade-off:** One large stylesheet and script instead of a component library; fine at seven pages, not at seventy.
- **Revisit when:** a second team works on the front end; then the components should move into a framework with tests. A rollback point is tagged `ui-before-redesign`.
