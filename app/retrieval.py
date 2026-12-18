"""Retrieval: find the rule in force, not just similar text.

  1. Filter on metadata before ranking: audience (restricted files), wording version, document kinds that are
     never rules for a general question (claim files, emails).
  2. Rank with BM25 and embeddings, merged by reciprocal rank fusion, weighted by the document's authority.
  3. Split the result: chunks in force, and chunks with no effect (drafts, withdrawn circulars, proposed
     endorsements, other insurers). The second list is kept, labelled, so an answer can say why it was not used.
  4. Follow cross-references to the rule in force: a footnote to its endorsements, "SOP section 4" to the
     circulars that vary it, a circular to the one that withdrew it, a defined term to its definition.
"""
import hashlib
import os
import re

import numpy as np

import config

STOP = set("a an the of to in on at for and or is are was were be been by with from as it its this that these those what which who whom how "
           "many much does do did can could will would should may must i my me we our you your they their he she his her there here not no "
           "yes if then than so such under after before up into about over per any all each every most more less has have had under lanesure "
           "claim claims policy customer".split())


# How people say it -> how LaneSure's documents say it (hackathon/PRIMER.md, "Twelve terms", and the manual's definitions).
THESAURUS = [
    (r"\b(report|reporting|reported|tell|telling|inform|informing|notify|notifying|notified)\b", "intimate intimation intimated"),
    (r"\b(excess|fixed deduction|deduction on every claim)\b", "compulsory deductible"),
    (r"\b(write[- ]?off|written off|writes? .{0,12}off|beyond repair)\b", "constructive total loss IDV"),
    (r"\bwear and tear\b", "depreciation"),
    (r"\bzero dep(reciation)?\b|\bnil dep\b|\bbumper to bumper\b", "Nil Depreciation add-on"),
    (r"\b(tow|towed|hauled|flatbed|carried to the (garage|workshop)|recovery truck)\b", "towing"),
    (r"\b(complain|complaint|complained)\b", "grievance"),
    (r"\b(windscreen|windshield)\b", "glass windshield"),
    (r"\b(in-person|in person|on-site) (inspection|survey)\b", "physical survey"),
    (r"\b(photos|pictures|photo)\b", "photographs photo assessment"),
    (r"\b(sign off|signs off|approve|approval)\b", "approval authority approves"),
    (r"\bbonus\b|\bNCB\b", "No Claim Bonus"),
    (r"\b(licen[cs]e)\b", "driving licence"),
    (r"\b(someone else|relative|family member|on (my|his|her) behalf)\b", "authorised in writing written authorisation"),
]


def stem(t):
    if len(t) > 5 and t.endswith("ation"):
        t = t[:-3]
    for suf in ("ies", "ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            t = t[:-len(suf)] + ("y" if suf == "ies" else "")
            break
    return t[:-1] if len(t) > 4 and t.endswith("e") else t


def tokens(text, drop_stop=False):
    out = []
    for t in re.findall(r"[a-z0-9]+(?:[./-][a-z0-9]+)*", (text or "").lower()):
        if drop_stop and t in STOP:
            continue
        out.append(stem(t))
        if any(ch in t for ch in "./-"):
            out += [stem(p) for p in re.split(r"[./-]", t) if p]
    return out


class Index:
    def __init__(self, chunks, R, use_embeddings=None):
        from rank_bm25 import BM25Okapi
        self.chunks, self.R = chunks, R
        self.texts = [f"{c.title}. {c.heading}. {c.locator}. {c.text}" for c in chunks]
        self.bm25 = BM25Okapi([tokens(t) for t in self.texts])
        self.emb, self.embedder = None, None
        if config.USE_EMBEDDINGS if use_embeddings is None else use_embeddings:
            try:
                self._embed()
            except Exception as e:
                print(f"[retrieval] embeddings unavailable ({type(e).__name__}: {str(e)[:120]}); using BM25 only")
        self.by_key = {}
        for c in chunks:
            self.by_key.setdefault((c.doc_type, c.key), []).append(c)
        self.by_file = {}
        for c in chunks:
            self.by_file.setdefault(c.file, []).append(c)
        # acronyms the documents themselves define or imply: RC -> Registration Certificate, NCB -> No Claim Bonus
        self.acronyms, counts = {}, {}
        for c in chunks:
            if c.status != "in_force":
                continue
            for m in re.finditer(r"\b((?:[A-Z][a-z]+ ){1,3}[A-Z][a-z]+)\b", c.text):
                phrase = m.group(1)
                counts[phrase] = counts.get(phrase, 0) + 1
        for phrase, n in sorted(counts.items(), key=lambda kv: kv[1]):
            words = phrase.split()
            for size in range(2, len(words) + 1):
                for start in range(0, len(words) - size + 1):
                    sub = words[start:start + size]
                    self.acronyms["".join(w[0] for w in sub)] = " ".join(sub)
        self.vocab = {}
        for t in self.texts:
            for tok in set(tokens(t)):
                self.vocab[tok] = self.vocab.get(tok, 0) + 1
        # the manual's definitions: term -> chunk
        self.glossary = {}
        for c in chunks:
            if c.doc_type == "manual" and c.key.startswith("1.") and c.status == "in_force":
                m = re.match(r"([A-Z][\w' -]{2,40}?):", c.text)
                if m:
                    self.glossary[m.group(1).strip()] = c

    def _embed(self):
        from fastembed import TextEmbedding
        self.embedder = TextEmbedding(model_name=config.EMBED_MODEL)
        key = hashlib.sha256(("\n".join(self.texts) + config.EMBED_MODEL).encode()).hexdigest()[:24]
        path = os.path.join(config.CACHE_DIR, "emb", f"{key}.npy")
        if os.path.exists(path):
            self.emb = np.load(path)
        else:
            vecs = np.array(list(self.embedder.embed([t[:1500] for t in self.texts])), dtype=np.float32)
            self.emb = vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9)
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                np.save(path, self.emb)
            except Exception:
                pass

    # ------------------------------------------------------------ ranking
    def allowed(self, c, role, versions, claim_no=None, types=None):
        if c.restricted and role != "claims_manager":
            return False
        if types is not None:
            return c.doc_type in types
        if c.doc_type in ("claim_file", "siu", "email"):
            return bool(claim_no) and claim_no in c.claim_nos
        if c.doc_type in ("it_export",):
            return False
        if c.doc_type == "wording" and c.status == "in_force" and versions and c.version not in versions:
            return False
        return True

    def rank(self, query, mode="hybrid"):
        """Chunk ids, best first."""
        q = tokens(query, drop_stop=True) or tokens(query)
        bm = self.bm25.get_scores(q)
        order_b = np.argsort(-np.round(bm, 4), kind="stable")  # stable: equal scores keep document order on every platform
        if mode == "bm25" or self.emb is None:
            return [int(i) for i in order_b if bm[i] > 0], {}
        qv = np.array(list(self.embedder.embed([query])), dtype=np.float32)[0]
        qv = qv / (np.linalg.norm(qv) + 1e-9)
        sim = self.emb @ qv
        order_e = np.argsort(-np.round(sim, 4), kind="stable")
        if mode == "embeddings":
            return [int(i) for i in order_e], {}
        score = {}
        for rank, i in enumerate(order_b[:150]):
            if bm[i] > 0:
                score[int(i)] = score.get(int(i), 0) + 1.0 / (60 + rank)
        for rank, i in enumerate(order_e[:150]):
            score[int(i)] = score.get(int(i), 0) + 1.0 / (60 + rank)
        return sorted(score, key=lambda i: (-round(score[i], 6), i)), score

    def foreign_share(self, query):
        """Share of the question's words that appear nowhere in LaneSure's documents (high for Hinglish)."""
        toks = [t for t in tokens(query) if t.isalpha() and len(t) > 1]
        return sum(1 for t in toks if t not in self.vocab) / max(1, len(toks))

    def rewrite(self, query):
        """Put the question into the documents' own words: spell out acronyms the corpus uses (RC, NCB, IDV) and
        complete an abbreviation the corpus never uses on its own ('dep' -> 'depreciation')."""
        extra = [words for pat, words in THESAURUS if re.search(pat, query, re.I)]
        for tok in re.findall(r"\b[A-Z]{2,5}\b", query):
            if tok in self.acronyms and self.acronyms[tok].lower() not in query.lower():
                extra.append(self.acronyms[tok])
        for tok in set(tokens(query, drop_stop=True)):
            if len(tok) >= 3 and tok not in self.vocab and tok.isalpha():
                full = sorted((v for v in self.vocab if v.startswith(tok) and len(v) > len(tok) + 2), key=lambda v: -self.vocab[v])[:1]
                extra += full
        return query + (" " + " ".join(extra) if extra else "")

    def search(self, query, role="claims_executive", versions=None, k=8, claim_no=None, types=None, mode="hybrid", expand=True,
               plain=False, rewrite=True, also=None, as_of=None):
        """Returns (in force, no effect). Each item is (chunk, why). `also` is a second wording of the question
        (the same question in the documents' vocabulary); the two rankings are fused."""
        q = self.rewrite(query) if rewrite else query
        ids, score = self.rank(q, mode)
        if also:
            ids2, score2 = self.rank(self.rewrite(also) if rewrite else also, mode)
            for n, i in enumerate(ids2[:150]):
                score[i] = score.get(i, 0) + score2.get(i, 1.0 / (61 + n))
            for n, i in enumerate(ids[:150]):
                score.setdefault(i, 1.0 / (61 + n))
            ids = sorted(score, key=lambda i: (-round(score[i], 6), i))
        if plain:  # baseline for the evaluation: no metadata at all
            return [(self.chunks[i], "search") for i in ids if not (self.chunks[i].restricted and role != "claims_manager")][:k], []
        cands = [(self.chunks[i], score.get(i, 1.0 / (61 + n))) for n, i in enumerate(ids) if self.allowed(self.chunks[i], role, versions, claim_no, types)]
        # authority: the wording outranks the manual, the manual outranks the FAQ (Manual section 2)
        cands = sorted(cands[:80], key=lambda cs: (-round(cs[1] * (1.0 + cs[0].authority / 150.0), 6), cs[0].id))
        st = lambda c: self.R.status_on(c, as_of)[0]
        live = [(c, "search") for c, _ in cands if st(c) == "in_force"][:k]
        dead = [(c, "search") for c, _ in cands[:k + 8] if st(c) != "in_force"][:4]
        if rewrite:
            # a retrieved definition names the term the documents use for what the user described: search again with it
            terms = [t for t, gc in self.glossary.items() if any(gc.id == c.id for c, _ in live[:5]) and t.lower() not in query.lower()]
            if terms:
                ids2, sc2 = self.rank(q + " " + " ".join(terms), mode)
                extra = [self.chunks[i] for i in ids2 if self.allowed(self.chunks[i], role, versions, claim_no, types) and st(self.chunks[i]) == "in_force"][:4]
                have = {c.id for c, _ in live}
                add = [(c, "search") for c in extra if c.id not in have][:3]
                live = live[:5] + add + live[5:]
                live = live[:k + 2]
        if expand:
            live, dead = self.follow(live, dead, role, versions, as_of=as_of)
        return live, dead

    # ------------------------------------------------------------ cross-references
    def lookup(self, kind, key, versions=None):
        if kind == "manual":
            return [c for c in self.by_key.get(("manual", key), []) if c.status == "in_force"]
        if kind == "sop":
            return [c for c in self.by_key.get(("sop", key), []) if c.status == "in_force"]
        if kind == "clause":
            out = []
            for t in ("wording", "addon_wording", "grievance_policy", "guideline"):
                for c in self.by_key.get((t, key), []):
                    if c.status == "in_force" and (t != "wording" or not versions or c.version in versions):
                        out.append(c)
            return out
        if kind == "circular":
            rec = self.R.circulars.get(key)
            return list(rec["chunks"]) if rec else []
        return []

    def follow(self, live, dead, role, versions, limit=16, as_of=None):
        """Follow references from the best results to the rule in force. Each added chunk records why it was added."""
        have = {c.id for c, _ in live} | {c.id for c, _ in dead}
        added = []

        def add(c, why):
            if c.id in have or (c.restricted and role != "claims_manager") or c.doc_type in ("claim_file", "siu", "email"):
                return
            have.add(c.id)
            if self.R.status_on(c, as_of)[0] == "in_force":
                added.append((c, why))
            else:
                dead.append((c, why))

        def step(c, defs):
            if c.doc_type == "manual":
                for e in self.chunks:  # endorsements that amend this section, whatever their status
                    if e.extra.get("endorsement") and e.extra.get("amends") == c.key:
                        add(e, f"endorsement to {c.source}")
            if c.extra.get("endorsement"):
                for t in self.lookup("manual", c.extra.get("amends", "")):
                    add(t, f"section amended by {c.source}")
            if c.doc_type in ("manual", "sop"):
                ref = (c.doc_type, c.key)
                for o in self.chunks:  # circulars and memos that vary this section
                    if o.doc_type in ("circular", "regional_memo") and ref in o.refs:
                        add(o, f"varies {c.source}")
            if c.doc_type in ("circular", "regional_memo"):
                rec = self.R.circulars.get(c.extra.get("number") or c.file)
                if rec:
                    for s2 in rec["chunks"]:
                        add(s2, f"same document as {c.source}")
                    by = rec.get("withdrawn_by")
                    if by and by in self.R.circulars:
                        for s2 in self.R.circulars[by]["chunks"]:
                            add(s2, f"withdraws {c.source}")
            sibs = self.by_file.get(c.file, [])
            if 1 < len(sibs) <= 4:  # a short document is read whole: its table belongs with its covering text
                for s2 in sibs:
                    add(s2, f"same document as {c.source}")
            for kind, key in c.refs:
                if kind != "annexure":
                    for t in self.lookup(kind, key, versions)[:3]:
                        add(t, f"cross-reference from {c.source}")
            if defs:
                for term, gc in self.glossary.items():  # a defined term the rule turns on
                    if " " in term and gc.id != c.id and re.search(r"\b" + re.escape(term) + r"\b", c.text, re.I) and "claims " not in term.lower():
                        add(gc, f"definition of '{term}' used in {c.source}")

        seeds = [c for c, _ in live[:6] if c.authority >= 50]
        for c in seeds:
            step(c, defs=True)
        for c, why in list(added)[:8]:  # second hop: only from what the first hop found
            step(c, defs=c.doc_type in ("manual", "circular"))
        for c, why in list(dead):  # a withdrawn circular among the excluded: bring the circular that withdrew it
            rec = self.R.circulars.get(c.extra.get("number") or "")
            if rec and rec.get("withdrawn_by") in self.R.circulars:
                for s2 in self.R.circulars[rec["withdrawn_by"]]["chunks"]:
                    add(s2, f"withdraws {c.source}")
        return (live + added)[:limit], dead[:8]


def render(live, dead, today, mask=None, status_on=None):
    """The context given to the model. Three groups, each chunk with its kind and its status in plain words:
    [S] rules in force, [N] informal material that is never the rule (FAQ, brochure, sample transcripts),
    [X] documents with no effect. `mask` removes what the person asking may not see before the model reads it."""
    from corpus import TYPE_LABEL
    mask = mask or (lambda t: t)
    note = (lambda c: status_on(c)[1]) if status_on else (lambda c: c.status_note)
    lines, sources = [], {}
    rules = [(c, w) for c, w in live if c.authority > 20]
    informal = [(c, w) for c, w in live if c.authority <= 20]
    for n, (c, why) in enumerate(rules, 1):
        sid = f"S{n}"
        sources[sid] = c
        lines.append(f"[{sid}] {c.source}\n    kind: {TYPE_LABEL.get(c.doc_type, c.doc_type)}\n    status: IN FORCE. {note(c)}\n    text: {mask(c.text[:1400])}")
    for n, (c, why) in enumerate(informal, 1):
        sid = f"N{n}"
        sources[sid] = c
        lines.append(f"[{sid}] {c.source}\n    kind: {TYPE_LABEL.get(c.doc_type, c.doc_type)}\n    status: INFORMAL, NOT A RULE. May be out of date or wrong; never cite it as the rule.\n    text: {mask(c.text[:500])}")
    for n, (c, why) in enumerate(dead, 1):
        sid = f"X{n}"
        sources[sid] = c
        lines.append(f"[{sid}] {c.source}\n    kind: {TYPE_LABEL.get(c.doc_type, c.doc_type)}\n    status: NO EFFECT, MUST NOT BE USED AS A RULE. {note(c)}\n    text: {mask(c.text[:450])}")
    return "\n\n".join(lines), sources
