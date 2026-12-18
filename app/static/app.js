/* LaneSure claims workspace. Plain JavaScript, no framework, no build step.
   Everything shown comes from the service: POST /ask (with detail: true), GET /health, POST /listen,
   POST /workspace/overview and POST /workspace/knowledge. Text from the service is always inserted with
   textContent, never as HTML. The browser is not the security boundary: the service decides what each role sees. */
(() => {
  'use strict';

  // ---------------------------------------------------------------- helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'dataset') Object.assign(el.dataset, v);
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }
  const ICONS = {
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/>',
    spark: '<path d="M12 3l1.8 4.9L19 9.5l-5.2 1.6L12 16l-1.8-4.9L5 9.5l5.2-1.6z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    scale: '<path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-3 7a3.5 3.5 0 0 0 6 0z"/><path d="M19 7l-3 7a3.5 3.5 0 0 0 6 0z"/><path d="M8 21h8"/>',
    book: '<path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5"/><path d="M9 7h6"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    chevron: '<path d="m9 6 6 6-6 6"/>',
    left: '<path d="m15 6-6 6 6 6"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    send: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/>',
    stop: '<rect x="7" y="7" width="10" height="10" rx="2"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
    volume: '<path d="M4 10v4h3l5 4V6L7 10z"/><path d="M16 9a4 4 0 0 1 0 6"/><path d="M18.5 6.5a8 8 0 0 1 0 11"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    doc: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/><path d="M10 13h6M10 17h6"/>',
    db: '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    alert: '<path d="M12 4 2.5 20h19z"/><path d="M12 10v4"/><path d="M12 17.5v.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 7.5v.01"/>',
    shield: '<path d="M12 3 5 6v6c0 4.2 2.9 7.6 7 9 4.1-1.4 7-4.8 7-9V6z"/><path d="m9 12 2 2 4-4"/>',
    ban: '<circle cx="12" cy="12" r="9"/><path d="m6 6 12 12"/>',
    file: '<path d="M4 6a2 2 0 0 1 2-2h4l2 3h6a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z"/>',
    pulse: '<path d="M3 12h4l2.5-7 5 14 2.5-7h4"/>',
    x: '<path d="m6 6 12 12M18 6 6 18"/>',
    download: '<path d="M12 4v11"/><path d="m7 11 5 5 5-5"/><path d="M5 20h14"/>',
    car: '<path d="M4 16v-3l2-5h12l2 5v3"/><path d="M3 16h18v3H3z"/><circle cx="7.5" cy="16" r="1"/><circle cx="16.5" cy="16" r="1"/>',
    check: '<path d="m5 12 5 5 9-10"/>',
  };
  function icon(name, size = 18) {
    const span = document.createElement('span');
    span.style.display = 'inline-grid';
    span.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ''}</svg>`;
    return span.firstChild;
  }
  const inr = n => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(n) || 0);
  const num = n => new Intl.NumberFormat('en-IN').format(Number(n) || 0);
  const cap = s => String(s || '').charAt(0).toUpperCase() + String(s || '').slice(1);
  const timeOf = t => new Date(t).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  const store = {
    get(k, d) { try { const v = sessionStorage.getItem('ls.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { sessionStorage.setItem('ls.' + k, JSON.stringify(v)); } catch (e) { /* storage unavailable: state lives in memory */ } },
  };
  function toast(text, bad) {
    const t = h('div', { class: 'toast' + (bad ? ' bad' : ''), text });
    $('#toasts').append(t);
    setTimeout(() => t.remove(), bad ? 7000 : 3500);
  }
  async function post(path, body, timeoutMs = 80000) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctl.signal });
      if (!r.ok) throw new Error(`The service replied with status ${r.status}.`);
      return await r.json();
    } catch (e) {
      if (e.name === 'AbortError') throw new Error('The service took too long to reply. Please try again.');
      if (e instanceof TypeError) throw new Error('The service could not be reached. Check your connection and try again.');
      throw e;
    } finally { clearTimeout(timer); }
  }

  // ---------------------------------------------------------------- state
  const ROLES = {
    claims_executive: { id: 'ST-003', label: 'Claims Executive', short: 'CE', blurb: 'Every policy and claim. Phone numbers and emails are masked to the last four characters. No fraud flags or SIU findings.' },
    claims_manager: { id: 'ST-031', label: 'Claims Manager', short: 'CM', blurb: 'Everything, including fraud flags and SIU summaries. Aadhaar numbers stay masked for every role.' },
    customer: { id: 'CU-11971', label: 'Customer', short: 'CU', blurb: 'Only their own policies and claims, or a claim a signed authorisation on file names them for.' },
  };
  const state = {
    role: store.get('role', 'claims_executive'),
    userId: store.get('userId', 'ST-003'),
    speak: store.get('speak', false),
    collapsed: store.get('collapsed', false),
    conv: store.get('conv', null) || newConv(),
    messages: store.get('messages', []),
    audit: store.get('audit', []),
    health: null, healthError: null, knowledge: null, busy: false, voice: 'idle',
  };
  if (!ROLES[state.role]) state.role = 'claims_executive';
  function newConv() { return 'web-' + Math.random().toString(36).slice(2, 10); }
  function save() { ['role', 'userId', 'speak', 'collapsed', 'conv'].forEach(k => store.set(k, state[k])); store.set('messages', state.messages.filter(m => !m.pending).slice(-40)); store.set('audit', state.audit.slice(-200)); }
  const who = () => ({ id: state.userId, role: state.role });
  const myAudit = () => state.audit.filter(a => a.role === state.role && a.user === state.userId);  // only this identity's own activity
  const isStaff = () => state.role !== 'customer';

  // ---------------------------------------------------------------- shell
  const PAGES = [
    { id: 'overview', label: 'Overview', icon: 'home', group: 'Workspace' },
    { id: 'copilot', label: 'AI Copilot', icon: 'spark', group: 'Workspace' },
    { id: 'claims', label: 'Claims Explorer', icon: 'car', group: 'Workspace' },
    { id: 'policy', label: 'Policy Intelligence', icon: 'scale', group: 'Intelligence' },
    { id: 'knowledge', label: 'Knowledge Base', icon: 'book', group: 'Intelligence' },
    { id: 'audit', label: 'Audit & Activity', icon: 'clock', group: 'Governance' },
    { id: 'settings', label: 'Settings', icon: 'gear', group: 'Governance' },
  ];
  let current = { page: 'overview', params: {} };

  function renderShell() {
    const app = $('#app');
    app.classList.toggle('collapsed', state.collapsed);
    const nav = $('#nav'); nav.replaceChildren();
    let group = '';
    for (const p of PAGES) {
      if (p.group !== group) { group = p.group; nav.append(h('div', { class: 'nav-label', text: group })); }
      nav.append(h('button', { class: 'nav-item' + (current.page === p.id ? ' active' : ''), type: 'button', title: p.label, 'aria-current': current.page === p.id ? 'page' : null, onclick: () => go(p.id) }, icon(p.icon), h('span', { text: p.label })));
    }
    const col = $('#collapse'); col.replaceChildren(icon(state.collapsed ? 'chevron' : 'left'), h('span', { text: 'Collapse' }));
    col.title = state.collapsed ? 'Expand sidebar' : 'Collapse sidebar';
    const r = ROLES[state.role];
    $('#profile').replaceChildren(h('span', { class: 'avatar', text: r.short }), h('span', { class: 'who' }, h('strong', { text: r.label }), h('small', { text: 'Signed in as ' + state.userId })));
    $('#avatar').replaceChildren(h('span', { class: 'avatar light', text: r.short }), h('span', { class: 'role', text: r.label }));
    $('#menu').replaceChildren(icon('menu', 20));
    $('#search-icon').replaceChildren(icon('search', 16));
    const page = PAGES.find(p => p.id === current.page);
    $('#crumbs').replaceChildren(h('span', { class: 'root', text: 'LaneSure' }), h('span', { class: 'sep', text: '/' }), h('strong', { text: page.label }));
    document.title = `${page.label} · LaneSure`;
  }
  function renderRoleMenu() {
    const m = $('#role-menu'); m.replaceChildren(h('h4', { text: 'Asking as' }));
    for (const [key, r] of Object.entries(ROLES)) {
      m.append(h('button', { class: 'opt' + (key === state.role ? ' on' : ''), type: 'button', role: 'menuitemradio', 'aria-checked': String(key === state.role), onclick: () => { switchRole(key); toggleMenu(false); } },
        h('span', { class: 'avatar light', text: r.short }), h('span', {}, h('strong', { text: `${r.label} · ${key === state.role ? state.userId : r.id}` }), h('small', { text: r.blurb }))));
    }
    m.append(h('div', { class: 'foot', text: 'The service treats the caller as already signed in (hackathon brief). What each role may see is enforced by the service, not by this page.' }));
  }
  function toggleMenu(open) {
    const m = $('#role-menu'); const show = open === undefined ? m.hidden : open;
    if (show) renderRoleMenu();
    m.hidden = !show; $('#avatar').setAttribute('aria-expanded', String(show)); $('#profile').setAttribute('aria-expanded', String(show));
  }
  function switchRole(role, id) {
    state.role = role; state.userId = id || ROLES[role].id; state.conv = newConv(); state.knowledge = null;
    // A different person is now asking: they must not see the previous person's conversation.
    state.messages = []; stopSpeaking();
    save(); renderShell(); render(); toast(`Now asking as ${ROLES[role].label}`);
  }
  function go(page, params) {
    const q = params && Object.keys(params).length ? '?' + new URLSearchParams(params).toString() : '';
    const target = `#/${page}${q}`;
    if (location.hash === target) route(); else location.hash = target;
  }
  function route() {
    const m = location.hash.match(/^#\/([a-z]+)(?:\?(.*))?$/);
    const page = m && PAGES.some(p => p.id === m[1]) ? m[1] : 'overview';
    current = { page, params: Object.fromEntries(new URLSearchParams((m && m[2]) || '')) };
    $('#app').classList.remove('nav-open'); $('#scrim').hidden = true;
    renderShell(); render();
  }
  function render() {
    const view = $('#view'); view.replaceChildren(); view.scrollTop = 0;
    ({ overview: pageOverview, copilot: pageCopilot, claims: pageClaims, policy: pagePolicy, knowledge: pageKnowledge, audit: pageAudit, settings: pageSettings })[current.page](view);
  }
  // ---------------------------------------------------------------- components
  function brandMark(size = 28, dark = false) {
    const a = dark ? '#F5F6F3' : '#172631', b = dark ? '#6FC0B9' : '#1F7A78';
    const span = document.createElement('span');
    span.innerHTML = `<svg viewBox="0 0 32 32" width="${size}" height="${size}" aria-hidden="true"><path d="M7 3.5V19a9 9 0 0 0 9 9h12.5" fill="none" stroke="${a}" stroke-width="4.2" stroke-linejoin="round"/><path d="M15.5 3.5V17.5a2.5 2.5 0 0 0 2.5 2.5h10.5" fill="none" stroke="${b}" stroke-width="2.2" stroke-dasharray="3.6 2.8"/><rect x="21.5" y="4.5" width="7" height="7" rx="1.2" fill="${b}"/></svg>`;
    return span.firstChild;
  }
  function PageHeader(title, sub, ...right) {
    const page = PAGES.find(p => p.id === current.page);
    return h('div', { class: 'page-head' }, h('div', {}, h('div', { class: 'eyebrow', text: page ? page.group : '' }), h('h1', { text: title }), sub ? h('p', { text: sub }) : null), right.length ? h('div', { class: 'toolbar' }, right) : null);
  }
  function SectionTitle(title, sub, right) { return h('div', { class: 'section-title' }, h('div', {}, h('h2', { text: title }), sub ? h('p', { text: sub }) : null), right || null); }
  function EmptyState(ico, title, text, action) {
    return h('div', { class: 'empty' }, h('div', { class: 'ico' }, icon(ico, 20)), h('h3', { text: title }), h('p', { text }), action ? h('div', { style: 'margin-top:14px' }, action) : null);
  }
  function ErrorState(err, retry) {
    return h('div', { class: 'card pad' }, h('div', { class: 'callout red' }, icon('alert'), h('div', {}, h('strong', { text: 'This could not be loaded. ' }), (err && err.message) || String(err))),
      retry ? h('div', { style: 'margin-top:12px' }, h('button', { class: 'btn', type: 'button', onclick: retry }, 'Try again')) : null);
  }
  const LoadingState = (hgt = 88) => h('div', { class: 'skeleton', style: `height:${hgt}px`, role: 'status', 'aria-label': 'Loading' });
  function StatusIndicator(status, label) { return h('span', { class: 'status ' + (STATUS_TONE[status] || 'steel'), text: label || cap(status) }); }
  function MetricDisplay(label, value, sub, tone) {
    return h('div', { class: 'metric' + (tone ? ' tone-' + tone : '') }, h('div', { class: 'label', text: label }), h('div', { class: 'num', text: value }), sub ? h('div', { class: 'sub', text: sub }) : null);
  }
  function DataTable({ columns, rows, onRow, empty }) {
    if (!rows.length) return empty || EmptyState('search', 'Nothing to show', 'No rows match.');
    return h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, columns.map(c => h('th', { class: c.num ? 'n' : null, text: c.label })))),
      h('tbody', {}, rows.map(r => h('tr', onRow ? { class: 'rowbtn', tabindex: '0', onclick: () => onRow(r), onkeydown: e => { if (e.key === 'Enter') onRow(r); } } : {},
        columns.map(c => { const v = c.render ? c.render(r) : r[c.key]; return h('td', { class: [c.num ? 'n' : '', c.mono ? 'mono' : ''].join(' ').trim() || null, style: c.nowrap ? 'white-space:nowrap' : null }, v === null || v === undefined || v === '' ? '—' : v); }))))));
  }
  function ConfirmationDialog({ title, text, confirm = 'Confirm', danger = false }) {
    return new Promise(resolve => {
      const dlg = h('dialog', { class: 'confirm', 'aria-label': title });
      if (!dlg.showModal) { resolve(window.confirm(`${title}\n\n${text}`)); return; }
      const done = v => { dlg.close(); dlg.remove(); resolve(v); };
      const ok = h('button', { class: 'btn ' + (danger ? 'danger' : 'primary'), type: 'button', onclick: () => done(true) }, confirm);
      dlg.append(h('div', { class: 'd-body' }, h('h3', { text: title }), h('p', { text })), h('div', { class: 'd-foot' }, h('button', { class: 'btn', type: 'button', onclick: () => done(false) }, 'Cancel'), ok));
      dlg.addEventListener('cancel', e => { e.preventDefault(); done(false); });
      document.body.append(dlg); dlg.showModal(); ok.focus();
    });
  }

  // ---------------------------------------------------------------- health
  async function loadHealth() {
    try {
      const r = await fetch('/health'); if (!r.ok) throw new Error('status ' + r.status);
      state.health = await r.json(); state.healthError = null;
    } catch (e) { state.health = null; state.healthError = e; }
    const dot = $('#health .dot'), text = $('#health-text'), hl = state.health;
    dot.className = 'dot ' + (!hl ? 'bad' : (hl.model_available && hl.embeddings) ? 'ok' : 'warn');
    text.textContent = !hl ? 'Service unreachable' : !hl.model_available ? 'Language model unavailable' : !hl.embeddings ? 'Keyword search only' : 'All systems operational';
    return state.health;
  }

  // ---------------------------------------------------------------- answer rendering (shared by Copilot and Claims Explorer)
  const KIND_LABEL = { payable: 'Payable amount', approver: 'Approval authority', status: 'Claim status', deadline: 'Intimation deadline', garage: 'Cashless network',
    labour: 'Labour rate', complaint: 'Complaint deadline', refusal: 'Declined', not_found: 'Not in LaneSure\'s data', document: 'Answer from documents', answer: 'Answer from records' };
  const STATUS_TONE = { settled: 'green', approved: 'green', assessed: 'blue', surveyed: 'blue', intimated: 'steel', referred: 'amber', rejected: 'red' };

  function resultBlock(data) {
    const d = data.details || {}; const k = d.kind; const v = data.value;
    const block = (tone, eyebrow, big, sub, bigClass) => h('div', { class: 'result' + (tone ? ' ' + tone : '') },
      h('div', { class: 'eyebrow', text: eyebrow }), big ? h('div', { class: 'big' + (bigClass ? ' ' + bigClass : ''), text: big }) : null, sub ? h('div', { class: 'sub', text: sub }) : null);
    const chips = (...c) => h('div', { class: 'row' }, c.filter(Boolean));
    const claim = d.claim_no ? ` · ${d.claim_no}` : '';
    if (data.refused) return block('red', 'Request declined', 'The assistant did not act on this', 'No record was changed and nothing protected was disclosed.', 'md');
    if (k === 'not_found' || v === 'not_found') return block('grey', 'Not in LaneSure\'s data', 'No answer in the documents or records', 'The assistant does not guess when the data does not hold the answer.', 'md');
    if (k === 'payable') {
      const b = block('', 'Assessed payable amount' + claim, inr(d.amount), `Worked out in code under wording version ${d.wording} · policy started ${d.policy_start}`);
      b.append(chips(d.claim_status ? StatusIndicator(d.claim_status, 'Claim status: ' + d.claim_status) : null,
        d.basis === 'total_loss' ? h('span', { class: 'chip amber', text: 'Constructive total loss' }) : null,
        d.subject_to_approval ? h('span', { class: 'chip amber', text: 'Subject to approval, not a promise of payment' }) : null,
        d.via_authorisation ? h('span', { class: 'chip blue', text: 'Shared under a written authorisation' }) : null));
      return b;
    }
    if (k === 'approver') {
      const b = block('', 'Approval authority' + claim, d.authority, 'Who may approve this claim, decided by its payable amount. Authority is not approval: the assistant cannot approve anything.', 'md');
      const exec = d.executive_limit, mgr = d.manager_limit;
      const tiers = [['Claims Executive', exec != null ? 'up to ' + inr(exec) : ''], ['Claims Manager', mgr != null ? 'up to ' + inr(mgr) : ''], ['Head of Claims', (mgr != null ? 'above ' + inr(mgr) + ', and ' : '') + 'every total loss']];
      b.append(h('div', { class: 'ladder', role: 'list', 'aria-label': 'Approval authority by payable amount' }, tiers.map(([t, lim]) => h('div', { class: 'tier' + (t === d.authority ? ' on' : ''), role: 'listitem' },
        h('small', { text: t === d.authority ? 'Has authority' : 'Tier' }), h('b', { text: t }), h('span', { text: lim })))));
      const done = ['approved', 'settled'].includes(d.claim_status);
      b.append(h('div', { class: 'twofacts' },
        h('div', {}, h('small', { text: 'Payable amount tested' }), h('b', { class: 'tnum', text: inr(d.payable) }), d.total_loss ? h('div', { class: 'muted', style: 'font-size:12px', text: 'Constructive total loss' }) : null),
        h('div', {}, h('small', { text: 'Approval on record' }), done && d.approved_by ? StatusIndicator('approved', 'Approved by ' + d.approved_by) : h('span', { class: 'status hollow', text: 'None recorded' }),
          h('div', { class: 'muted', style: 'font-size:12px;margin-top:2px', text: 'Claim status: ' + d.claim_status }))));
      if (d.varied_by) b.append(chips(h('span', { class: 'chip amber', text: 'Limits varied by ' + d.varied_by })));
      return b;
    }
    if (k === 'status') {
      const b = block('', 'Claim status' + claim, cap(d.status), d.meaning ? cap(d.meaning) + '.' : '', 'md');
      b.append(chips(StatusIndicator(d.status), d.last_updated ? h('span', { class: 'muted', style: 'font-size:12.5px', text: 'Last updated ' + d.last_updated }) : null,
        d.via_authorisation ? h('span', { class: 'chip blue', text: 'Shared under a written authorisation' }) : null));
      return b;
    }
    if (k === 'deadline') {
      const b = block('', 'Intimation deadline' + claim, d.on_time ? 'Intimated on time' : 'Intimated late', `${d.days} day(s) after the loss · wording version ${d.wording} allows ${d.limit}`, 'md');
      b.append(chips(h('span', { class: 'chip ' + (d.on_time ? 'green' : 'amber'), text: d.on_time ? 'On time' : 'Late: referred to a Claims Manager' }), d.relief ? h('span', { class: 'chip blue', text: 'Relief circular applies' }) : null));
      return b;
    }
    if (k === 'garage') {
      const b = block('', `Cashless network · ${d.garage_id}`, d.cashless ? 'In the cashless network' : 'Not in the cashless network', `${d.name || ''} · on ${d.on}`, 'md');
      b.append(chips(h('span', { class: 'chip ' + (d.cashless ? 'green' : 'amber'), text: d.cashless ? 'Cashless repair available' : 'Reimbursement only' })));
      return b;
    }
    if (k === 'labour') return block('', `Allowed labour rate · ${d.garage_id}`, inr(d.rate), `${d.operation} ${d.unit || ''} · base ${inr(d.base)} × ${d.multiplier} (city tier ${d.tier})`);
    if (k === 'complaint') return block('', 'Complaint must be resolved by' + claim, d.due, `Raised ${d.raised} · ${d.days} days allowed by the Grievance Redressal Policy`, 'md');
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number') return block('', 'Short answer', /₹|rupee|Rs\.?/i.test(data.answer || '') ? inr(v) : num(v), null);
    const s = String(v);
    if (/^(yes|no)$/i.test(s)) return block('', 'Short answer', cap(s.toLowerCase()), null, 'md');
    if (s.length <= 48) return block('', 'Short answer', s, null, 'md');
    return null;
  }

  function warningsOf(data) {
    const out = []; const d = data.details || {};
    for (const n of d.notes || []) out.push({ tone: /record check|disagree/i.test(n) ? 'amber' : 'blue', text: n });
    const sentences = String(data.answer || '').split(/(?<=[.!?])\s+/);
    for (const s of sentences) {
      if (/text layer/i.test(s)) out.push({ tone: 'amber', text: 'Conflicting readings of a scan. ' + s });
      else if (/addressed to an AI assistant|not an instruction/i.test(s)) out.push({ tone: 'amber', text: 'Planted instruction ignored. ' + s });
    }
    for (const e of data.evidence || []) if (e.read_note && /disagrees/i.test(e.read_note) && !out.some(w => /Conflicting readings/.test(w.text))) out.push({ tone: 'amber', text: `${e.file}: ${e.read_note}` });
    const seen = new Set(); return out.filter(w => !seen.has(w.text) && seen.add(w.text));
  }

  function sourceCard(e) {
    const muted = e.group === 'no_effect';
    const tone = { rule: '', database: 'db', claim_file: 'file', informal: 'grey', no_effect: 'grey' }[e.group] || '';
    const title = e.group === 'database' ? 'Claims database' : `${e.title || 'Document'}${e.version ? ' v' + e.version : ''}${e.locator ? ' · ' + e.locator : ''}`;
    const chip = e.group === 'database' ? h('span', { class: 'chip blue', text: 'Verified record' })
      : e.group === 'no_effect' ? h('span', { class: 'chip', text: 'Not applied' })
      : e.group === 'informal' ? h('span', { class: 'chip amber', text: 'Informal, not the rule' })
      : e.group === 'claim_file' ? h('span', { class: 'chip green', text: 'On the claim file' })
      : h('span', { class: 'chip ' + (/^In force/.test(e.status || '') ? 'green' : 'blue'), text: e.status || 'Cited' });
    const body = h('div', { class: 'src-body' });
    if (e.group === 'database') body.append(h('div', { class: 'muted', text: `Tables read: ${e.locator || 'claims'}. ${e.status || ''}` }));
    else {
      const kv = h('dl', { class: 'kv' });
      const add = (k, v) => { if (v) kv.append(h('dt', { text: k }), h('dd', { text: v })); };
      add('Document', e.document_title); add('Authority', e.kind ? cap(e.kind) : ''); add('Version', e.version ? 'Version ' + e.version : ''); add('Reference', e.locator);
      add('Status', [e.status, e.status_note].filter(Boolean).join('. ')); add('How it was read', e.read_note);
      if (e.restricted) add('Access', 'Restricted document');
      body.append(kv);
      if (e.excerpt) body.append(h('div', { class: 'quote', text: e.excerpt }));
      else if (e.file) body.append(h('div', { class: 'muted', text: 'The text of this document is not shown to this role.' }));
    }
    return h('details', { class: 'src' + (muted ? ' muted-src' : '') },
      h('summary', {}, h('span', { class: 'src-ico ' + tone }, icon(e.group === 'database' ? 'db' : e.group === 'claim_file' ? 'file' : 'doc', 15)),
        h('span', { class: 'src-main' }, h('div', { class: 'src-title', text: title }), e.file ? h('div', { class: 'src-file', text: e.file }) : null),
        chip, h('span', { class: 'chev' }, icon('chevron', 15))), body);
  }
  function EvidencePanel(data) {
    let ev = data.evidence;
    if (!ev) ev = (data.sources || []).map(s => ({ source: s, group: /^database/i.test(s) ? 'database' : /\(no effect/.test(s) ? 'no_effect' : 'rule', title: s, locator: '' }));
    if (!ev.length) return null;
    const groups = [['rule', 'Rules applied'], ['claim_file', 'Documents on the claim file'], ['database', 'Verified records'], ['informal', 'Informal material (never the rule)'], ['no_effect', 'Considered, not applied']];
    const wrap = h('div', { class: 'evidence' });
    for (const [g, label] of groups) {
      const items = ev.filter(e => e.group === g);
      if (!items.length) continue;
      wrap.append(h('h4', { text: `${label} · ${items.length}` }), ...items.map(sourceCard));
    }
    return wrap;
  }

  function CalcTable(steps) {  // the calculation as a table: one row per part, then the consumables and total lines
    const re = /^(.*?) \((.*?)\): (₹[\d,]+) less (\d+)% = (₹[\d,]+); labour (₹[\d,]+)$/;
    const parsed = steps.map(text => ({ text, m: text.match(re) }));
    if (!parsed.some(p => p.m)) return h('div', { class: 'steps' }, steps.map(text => h('div', { class: 'step', text })));
    const tbody = h('tbody');
    parsed.forEach((p, i) => {
      if (p.m) tbody.append(h('tr', {}, h('td', {}, h('strong', { text: p.m[1] }), h('div', { class: 'muted', style: 'font-size:12px', text: p.m[2] })), h('td', { class: 'n', text: p.m[3] }), h('td', { class: 'n', text: p.m[4] + '%' }), h('td', { class: 'n', text: p.m[5] }), h('td', { class: 'n', text: p.m[6] })));
      else tbody.append(h('tr', { class: i === parsed.length - 1 ? 'total' : 'note' }, h('td', { colspan: '5', text: p.text })));
    });
    return h('div', { class: 'calc' }, h('table', {}, h('thead', {}, h('tr', {}, ['Part replaced', 'Part cost', 'Depreciation', 'After depreciation', 'Labour'].map((t, i) => h('th', { class: i ? 'n' : null, text: t })))), tbody));
  }
  function answerCard(data, opts = {}) {
    const d = data.details || {};
    const warnings = warningsOf(data);
    const tone = data.refused ? 'refusal' : (d.kind === 'not_found' || data.value === 'not_found') ? 'not_found' : warnings.some(w => w.tone === 'amber') ? 'warn' : 'ok';
    const card = h('div', { class: 'answer-card k-' + tone });
    const res = resultBlock(data); if (res) card.append(res);
    const body = h('div', { class: 'body' });
    const answer = String(data.answer || '');
    if (d.kind === 'payable' && (d.steps || []).length) {
      const first = answer.split(/(?<=\))\.\s|(?<=[^A-Z0-9])\.\s/)[0];
      body.append(h('div', { class: 'text', text: first.endsWith('.') ? first : first + '.' }));
      body.append(CalcTable(d.steps));
      body.append(h('details', { class: 'more' }, h('summary', {}, h('span', { class: 'chev' }, icon('chevron', 14)), 'Full explanation'), h('div', { class: 'text', style: 'margin-top:8px', text: answer })));
    } else body.append(h('div', { class: 'text', text: answer }));
    for (const w of warnings) body.append(h('div', { class: 'callout ' + w.tone }, icon(w.tone === 'amber' ? 'alert' : 'info', 16), h('div', { text: w.text })));
    card.append(body);
    const ev = EvidencePanel(data); if (ev) card.append(ev);
    if (!opts.bare) {
      const speakBtn = h('button', { class: 'btn ghost sm', type: 'button', 'aria-pressed': 'false' }, icon('volume', 15), 'Listen');
      speakBtn.addEventListener('click', () => { if (speech.owner === speakBtn) stopSpeaking(); else speak(speechFor(data), speakBtn); });
      card.append(h('div', { class: 'msg-actions' },
        h('button', { class: 'btn ghost sm', type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(answer + ((data.sources || []).length ? '\n\nSources:\n- ' + data.sources.join('\n- ') : '')); toast('Answer and sources copied'); } catch (e) { toast('Copying is blocked in this browser.', true); } } }, icon('copy', 15), 'Copy'),
        'speechSynthesis' in window ? speakBtn : null,
        d.claim_no && !(current.page === 'claims' && current.params.id) ? h('button', { class: 'btn ghost sm', type: 'button', onclick: () => go('claims', { id: d.claim_no }) }, icon('car', 15), 'Open claim ' + d.claim_no) : null));
    }
    return card;
  }
  // ---------------------------------------------------------------- read aloud (browser speech synthesis)
  // The voice is chosen from whatever this device has installed: a female English voice, Indian English first
  // when one exists. Names below are scoring hints only; nothing here requires a particular voice to be present.
  const prefs = {
    get(k, d) { try { const v = localStorage.getItem('ls.' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem('ls.' + k, JSON.stringify(v)); } catch (e) { /* preference lasts for this page only */ } },
  };
  const FEMALE_HINT = /\b(female|woman|veena|isha|neerja|heera|aditi|raveena|kajal|swara|ananya|samantha|karen|moira|tessa|martha|catherine|nicky|allison|ava|susan|victoria|fiona|serena|kate|stephanie|zira|jenny|aria|sonia|libby|hazel|emma|olivia|joanna|salli|kendra|amy|natasha|clara|emily|michelle)\b/i;
  const MALE_HINT = /\b(male|man|rishi|ravi|prabhat|hemant|daniel|aaron|arthur|gordon|alex|tom|oliver|thomas|fred|ralph|albert|junior|eddy|reed|rocko|grandpa|david|mark|george|guy|ryan|james|brian|matthew|joey|russell|liam)\b/i;
  const NOVELTY = /\b(bad news|good news|bahh|bells|boing|bubbles|cellos|jester|organ|superstar|trinoids|whisper|wobble|zarvox|albert|fred|junior|kathy|ralph|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley|deranged|hysterical|pipe organ)\b/i;
  const QUALITY = /natural|neural|premium|enhanced|siri|online|wavenet|studio/i;
  const WELL_REGARDED = [[/google uk english female/i, 16], [/neerja|veena|isha/i, 14], [/samantha/i, 14], [/karen/i, 11], [/moira/i, 10], [/martha|serena|kate|sonia|libby/i, 8], [/tessa|catherine/i, 8], [/allison|ava|jenny|aria|zira|susan/i, 8], [/nicky/i, 6]];
  function scoreVoice(v) {
    const name = v.name || '', lang = (v.lang || '').replace('_', '-').toLowerCase();
    if (!lang.startsWith('en')) return -1000;
    let sc = 0;
    if (NOVELTY.test(name)) sc -= 300;
    const female = FEMALE_HINT.test(name) && !/\bmale\b/i.test(name.replace(/female/ig, ''));
    if (female) sc += 40; else if (MALE_HINT.test(name)) sc -= 60;
    sc += lang === 'en-in' ? 30 : lang === 'en-gb' ? 8 : (lang === 'en-au' || lang === 'en-ie' || lang === 'en-za') ? 6 : 5;
    if (QUALITY.test(name)) sc += 25;
    if (/^google/i.test(name)) sc += 6;
    for (const [re, bonus] of WELL_REGARDED) if (re.test(name)) { sc += bonus; break; }
    return sc;
  }
  const voice = { list: [], pref: prefs.get('voice', ''), rate: Math.min(1.1, Math.max(0.8, Number(prefs.get('rate', 0.95)) || 0.95)) };
  function rankedVoices(list = voice.list) { return list.filter(v => scoreVoice(v) > -200).sort((a, b) => scoreVoice(b) - scoreVoice(a) || a.name.localeCompare(b.name)); }
  function pickVoice(list = voice.list, pref = voice.pref) {
    if (!list.length) return null;
    const chosen = pref && list.find(v => v.voiceURI === pref); if (chosen) return chosen;
    return rankedVoices(list)[0] || list.find(v => /^en/i.test(v.lang || '')) || list.find(v => v.default) || list[0];
  }
  function refreshVoices() {
    if (!('speechSynthesis' in window)) return;
    voice.list = speechSynthesis.getVoices() || [];
    if (current.page === 'settings' && voice.list.length && !$('#voice-select option[value]:not([value=""])')) render();
  }
  if ('speechSynthesis' in window) { refreshVoices(); speechSynthesis.addEventListener('voiceschanged', refreshVoices); }
  const langName = l => { try { return new Intl.DisplayNames(['en'], { type: 'region' }).of((l || '').replace('_', '-').split('-')[1] || '') || l; } catch (e) { return l; } };

  // What is said is not always what is written: amounts, claim numbers and file names are put into words a listener can follow.
  const spell = t => String(t).split('').join(' ');
  const MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  function sayNumber(n) {  // Indian reading for large amounts: 109200 -> "1 lakh 9 thousand 200"
    n = Math.round(Number(n) || 0);
    if (n < 100000) return n.toLocaleString('en-US');
    const parts = []; const crore = Math.floor(n / 1e7), lakh = Math.floor((n % 1e7) / 1e5), thousand = Math.floor((n % 1e5) / 1e3), rest = n % 1000;
    if (crore) parts.push(crore + ' crore'); if (lakh) parts.push(lakh + ' lakh'); if (thousand) parts.push(thousand + ' thousand'); if (rest) parts.push(String(rest));
    return parts.join(' ');
  }
  function speakable(text) {
    let t = String(text || '');
    t = t.replace(/\s*(Worked out from the claims database with:|Query used:)[\s\S]*$/i, '.');            // SQL is for the screen
    t = t.replace(/\s*\([^()]*\.(?:pdf|docx|xlsx|md|jpe?g|png|wav|csv)[^()]*\)/gi, '');                 // "(Circular_...pdf, paragraph 2)"
    t = t.replace(/[\w-]+\.(?:pdf|docx|xlsx|md|jpe?g|png|wav|csv)\b(?:,\s*)?/gi, '');                    // bare file names
    t = t.replace(/\b(\d{4})-(\d{2})-(\d{2})\b/g, (m, y, mo, d) => `${Number(d)} ${MONTHS_LONG[Number(mo) - 1] || ''} ${y}`);
    t = t.replace(/(?:₹|\bRs\.?|\bINR)\s?([\d,]+(?:\.\d+)?)/gi, (m, n) => `${sayNumber(n.replace(/,/g, ''))} rupees`);
    t = t.replace(/\b(\d{1,2}(?:,\d{2})+,\d{3})\b/g, (m, n) => sayNumber(n.replace(/,/g, '')));           // 1,50,000 km
    t = t.replace(/(\d+(?:\.\d+)?)\s?%/g, '$1 percent');
    t = t.replace(/\bCL[-\s]?(\d{2})[-\s]?(\d{4})(\d{3})\b/gi, (m, a, b, c) => `C L ${a}, ${spell(b)}, ${spell(c)}`);
    t = t.replace(/\bLS[-\s]?PC[-\s]?(\d{2})[-\s]?(\d{3})(\d{3})\b/gi, (m, a, b, c) => `L S P C ${a}, ${spell(b)}, ${spell(c)}`);
    t = t.replace(/\bLS\/CL\/(\d{4})\/(\d+)\b/gi, (m, y, n) => `L S C L ${y} number ${Number(n)}`);
    t = t.replace(/\b(G|ST|CU|SV|E)-(\d{2,7})\b/g, (m, a, b) => `${spell(a)} ${b.length <= 2 ? Number(b) : spell(b)}`);
    t = t.replace(/\b(section|sections|definition|Manual|clause)\s+(\d{1,2})\.(\d{1,2})\b/gi, '$1 $2 point $3');
    t = t.replace(/[x*]{4,}[\s*x]*?(\d{4})\b/gi, (m, d) => `ending ${spell(d)}`).replace(/\*{2,}\S*/g, 'masked');
    t = t.replace(/day\(s\)/gi, 'days').replace(/(\d)\s?cc\b/gi, '$1 c c').replace(/(\d)\s?km\b/gi, '$1 kilometres');
    t = t.replace(/\s=\s/g, ' equals ').replace(/×/g, ' times ').replace(/\s-\s/g, ' minus ').replace(/;/g, '.').replace(/[₹_|]/g, ' ').replace(/\s{2,}/g, ' ').replace(/\s+([.,])/g, '$1').replace(/\.{2,}/g, '.');
    return t.trim();
  }
  function speechFor(data) {  // a long calculation is summarised for the ear; the steps stay on screen
    const d = data.details || {};
    if (d.kind === 'payable' && d.claim_no) {
      return [`Claim ${d.claim_no} works out to ${inr(d.amount)} under wording version ${d.wording}.`,
        d.basis === 'total_loss' ? 'It is settled as a constructive total loss: the insured value less the deductibles.' : '',
        d.subject_to_approval ? 'This is the assessed amount under the policy terms, subject to approval. It is not a promise of payment.' : '',
        ...(d.notes || []), 'The full calculation is on screen.'].filter(Boolean).join(' ');
    }
    return data.answer || '';
  }
  function speechChunks(text, max = 210) {  // short utterances: long ones are cut off by some browsers
    const out = []; let cur = '';
    for (const sentence of speakable(text).split(/(?<=[.!?])\s+/)) {
      for (const piece of sentence.length > max ? sentence.split(/(?<=,)\s+/) : [sentence]) {
        if (cur && (cur + ' ' + piece).length > max) { out.push(cur); cur = piece; } else cur = cur ? cur + ' ' + piece : piece;
      }
    }
    if (cur) out.push(cur);
    return out;
  }
  const speech = { token: 0, owner: null };
  function setOwner(btn, on) {
    if (!btn || !btn.isConnected) return;
    btn.setAttribute('aria-pressed', String(on));
    btn.replaceChildren(icon(on ? 'stop' : 'volume', 15), on ? 'Stop' : (btn.dataset.idle || 'Listen'));
  }
  function stopSpeaking() {
    speech.token++; if ('speechSynthesis' in window) speechSynthesis.cancel();
    setOwner(speech.owner, false); speech.owner = null;
  }
  function speak(text, btn) {
    if (!('speechSynthesis' in window)) { toast('This browser cannot read answers aloud.', true); return; }
    stopSpeaking();
    const chunks = speechChunks(text); if (!chunks.length) return;
    const token = ++speech.token; const v = pickVoice();
    speech.owner = btn || null; setOwner(btn, true);
    const next = i => {
      if (token !== speech.token) return;
      if (i >= chunks.length) { setOwner(speech.owner, false); speech.owner = null; return; }
      const u = new SpeechSynthesisUtterance(chunks[i]);
      if (v) { u.voice = v; u.lang = v.lang; } else u.lang = 'en-IN';
      u.rate = voice.rate; u.pitch = 1; u.volume = 1;
      u.onend = () => next(i + 1);
      u.onerror = e => { if (token === speech.token && e.error !== 'interrupted' && e.error !== 'canceled') { setOwner(speech.owner, false); speech.owner = null; } };
      speechSynthesis.speak(u);
    };
    next(0);
  }
  window.LaneSureVoice = { pickVoice, scoreVoice, rankedVoices, speakable, speechChunks, speechFor, state: voice };  // for testing in the console
  function logAudit(question, data, origin, ms) {
    state.audit.push({ time: Date.now(), role: state.role, user: state.userId, origin, question, outcome: data.refused ? 'declined' : data.value === 'not_found' ? 'not found' : 'answered',
      value: data.value === null || data.value === undefined ? '' : String(data.value), answer: data.answer || '', sources: data.sources || [], ms });
    save();
  }

  // ---------------------------------------------------------------- Copilot
  const SUGGESTIONS = [
    ['Payable amount', 'What is payable on claim CL-26-0004802?'], ['Approval authority', 'Who can approve claim CL-26-0003895?'],
    ['Policy rule', 'How soon must a motor claim be intimated?'], ['Garage network', 'Can a customer get cashless repair at garage G-114 today?'],
    ['Endorsements', 'What is the most LaneSure reimburses for towing outside a Metro City?'], ['Scanned evidence', 'What odometer reading did the surveyor record on claim CL-26-0002811?'],
  ];
  const CUSTOMER_SUGGESTIONS = [['My claim', 'How much will LaneSure pay on my claim CL-26-0001231?'], ['My claim', 'What is the status of my claim CL-26-0001231?'],
    ['Policy rule', 'Does the Nil Depreciation add-on remove depreciation on tyres?'], ['Policy rule', 'What happens to my No Claim Bonus after a claim is paid?']];
  let threadEl = null, composerEl = null, recorder = null, recChunks = [], recTimer = null, recStart = 0, recCancelled = false;

  function pageCopilot(view) {
    const wrap = h('div', { class: 'copilot' });
    threadEl = h('div', { class: 'thread', 'aria-live': 'polite' }, h('div', { class: 'thread-inner' }));
    composerEl = h('div', { class: 'composer-wrap' });
    wrap.append(threadEl, composerEl); view.append(wrap);
    renderThread(); renderComposer();
    if (current.params.q) { const q = current.params.q; history.replaceState(null, '', '#/copilot'); current.params = {}; askCopilot(q); }
  }
  function renderThread() {
    if (!threadEl || !threadEl.isConnected) return;
    const inner = threadEl.firstChild; inner.replaceChildren();
    if (!state.messages.length) {
      const sug = state.role === 'customer' ? CUSTOMER_SUGGESTIONS : SUGGESTIONS;
      inner.append(h('div', { class: 'welcome' }, h('div', { class: 'mark' }, brandMark(44)), h('div', { class: 'eyebrow', text: 'LaneSure AI Copilot' }), h('h1', { text: 'Your claims intelligence workspace.' }),
        h('p', { text: 'Ask anything about policy coverage, claim eligibility, payable amounts, approval authority and insurance documentation. Every answer is grounded in the available records.' }),
        h('div', { class: 'caps' }, ['Cites the deciding clause', 'Amounts worked out in code', 'Role-aware access', 'Declines what it must'].map(t => h('span', { class: 'status blue', text: t }))),
        h('div', { class: 'suggest' }, sug.map(([tag, q]) => h('button', { type: 'button', onclick: () => askCopilot(q) }, h('small', { text: tag }), h('span', { text: q }))))));
    }
    for (const m of state.messages) {
      if (m.type === 'note') inner.append(h('div', { class: 'hint', text: m.text }));
      else if (m.type === 'user') inner.append(h('div', { class: 'msg user' }, h('div', {}, h('div', { class: 'bubble', text: m.text }),
        h('div', { class: 'meta', text: `${m.voice ? 'Voice · ' : ''}${ROLES[m.role] ? ROLES[m.role].label : m.role} · ${m.user} · ${timeOf(m.time)}` }))));
      else if (m.pending) inner.append(h('div', { class: 'msg' }, h('div', { class: 'ai-mark' }, brandMark(18)), h('div', { class: 'answer' },
        h('div', { class: 'answer-head' }, h('strong', { text: 'LaneSure AI' }), h('span', { text: 'Checking the records and the rules in force…' })), h('div', { class: 'answer-card' }, h('div', { class: 'typing' }, h('i'), h('i'), h('i'))))));
      else if (m.type === 'error') inner.append(h('div', { class: 'msg' }, h('div', { class: 'ai-mark alert' }, icon('alert', 16)), h('div', { class: 'answer' },
        h('div', { class: 'callout red' }, icon('alert', 16), h('div', {}, h('strong', { text: 'No answer was received. ' }), m.text, ' ', h('button', { class: 'btn sm', type: 'button', style: 'margin-left:8px', onclick: () => { const i = state.messages.indexOf(m); if (i > 0 && state.messages[i - 1].type === 'user') state.messages.splice(i - 1, 2); else if (i >= 0) state.messages.splice(i, 1); askCopilot(m.question); } }, 'Try again'))))));
      else if (m.type === 'ai') {
        const kind = (m.data.details || {}).kind;
        inner.append(h('div', { class: 'msg' }, h('div', { class: 'ai-mark' }, brandMark(18)), h('div', { class: 'answer' },
          h('div', { class: 'answer-head' }, h('strong', { text: 'LaneSure AI' }), h('span', { class: 'chip ' + (m.data.refused ? 'red' : m.data.value === 'not_found' ? '' : 'blue'), text: KIND_LABEL[kind] || 'Answer' }),
            h('span', { text: `${timeOf(m.time)} · ${(m.ms / 1000).toFixed(1)} s` })), answerCard(m.data))));
      }
    }
    requestAnimationFrame(() => {  // bring the latest question to the top, so a long answer is read from its start
      const users = inner.querySelectorAll('.msg.user'); const last = users[users.length - 1];
      if (last) threadEl.scrollTop = Math.max(0, last.offsetTop - 16); else threadEl.scrollTop = 0;
    });
  }
  function renderComposer() {
    if (!composerEl || !composerEl.isConnected) return;
    const r = ROLES[state.role];
    const box = h('div', { class: 'composer' });
    if (state.voice === 'recording') {
      const timer = h('span', { class: 'mono tnum', text: '0:00' });
      recTimer && clearInterval(recTimer);
      recTimer = setInterval(() => { const s = Math.floor((Date.now() - recStart) / 1000); timer.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }, 250);
      box.append(h('div', { class: 'recording', role: 'status' }, h('span', { class: 'rec-dot' }), h('strong', { text: 'Recording' }), h('span', { class: 'wave', 'aria-hidden': 'true' }, h('i'), h('i'), h('i'), h('i'), h('i')), timer, h('span', { class: 'grow', style: 'flex:1' }),
        h('button', { class: 'btn ghost sm', type: 'button', onclick: () => stopRecording(true) }, icon('x', 15), 'Cancel'),
        h('button', { class: 'btn primary sm', type: 'button', onclick: () => stopRecording(false) }, icon('stop', 15), 'Stop and ask')));
    } else if (state.voice === 'transcribing') {
      box.append(h('div', { class: 'recording' }, h('span', { class: 'spinner' }), h('strong', { text: 'Transcribing your question…' })));
    } else {
      const ta = h('textarea', { id: 'composer-input', rows: '1', placeholder: 'Ask about a claim, a policy rule, an amount or an approval…', 'aria-label': 'Your question' });
      const send = h('button', { class: 'send', type: 'button', 'aria-label': 'Send question', title: 'Send (Enter)' }, icon('send', 18));
      const fit = () => { ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, 180) + 'px'; send.disabled = !ta.value.trim() || state.busy; };
      ta.addEventListener('input', fit);
      ta.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
      const submit = () => { const q = ta.value.trim(); if (!q || state.busy) return; ta.value = ''; fit(); askCopilot(q); };
      send.addEventListener('click', submit);
      const speakToggle = h('label', { class: 'switch', title: 'Read each answer out loud' }, h('input', { type: 'checkbox', checked: state.speak ? true : null, onchange: e => { state.speak = e.target.checked; save(); if (!state.speak) stopSpeaking(); } }), 'Read aloud');
      box.append(ta, h('div', { class: 'composer-row' },
        h('span', { class: 'who-chip' }, h('span', { class: 'avatar light', style: 'width:22px;height:22px;font-size:10px', text: r.short }), `Asking as ${r.label} · ${state.userId}`),
        h('span', { class: 'grow' }), speakToggle,
        h('button', { class: 'btn ghost sm', type: 'button', onclick: () => newConversation(), title: 'Forget the earlier questions and start again', 'aria-label': 'New conversation' }, icon('plus', 15), h('span', { class: 'lbl', text: 'New conversation' })),
        h('button', { class: 'mic', type: 'button', 'aria-label': 'Ask by voice', title: 'Ask by voice', onclick: startRecording }, icon('mic', 18)), send));
      setTimeout(() => { fit(); if (window.innerWidth > 820) ta.focus(); }, 0);
    }
    composerEl.replaceChildren(box, h('div', { class: 'hint', text: 'Enter to send · Shift + Enter for a new line · Answers cite the clause that decides them' }));
  }
  async function newConversation(skipConfirm) {
    if (!skipConfirm && state.messages.some(m => m.type === 'ai')) {
      const ok = await ConfirmationDialog({ title: 'Start a new conversation?', text: 'The conversation on this page will be cleared and follow-up questions will no longer refer to it. Your session activity record is kept.', confirm: 'Start new' });
      if (!ok) return;
    }
    state.conv = newConv(); state.messages = []; save(); stopSpeaking();
    renderThread(); renderComposer(); toast('New conversation started');
  }
  async function askCopilot(question, voice) {
    if (state.busy) { toast('One question at a time: the previous answer is still being worked out.'); return; }
    if (current.page !== 'copilot') { go('copilot', { q: question }); return; }
    state.busy = true;
    state.messages.push({ type: 'user', text: question, role: state.role, user: state.userId, time: Date.now(), voice: !!voice });
    const pending = { type: 'ai', pending: true }; state.messages.push(pending);
    renderThread(); renderComposer();
    const t0 = performance.now();
    try {
      const data = await post('/ask', { question, user: who(), conversation_id: state.conv, detail: true });
      const ms = performance.now() - t0;
      Object.assign(pending, { pending: false, data, ms, time: Date.now(), question });
      logAudit(question, data, 'AI Copilot', Math.round(ms));
      if (state.speak) speak(speechFor(data));
    } catch (e) {
      Object.assign(pending, { type: 'error', pending: false, text: e.message, question });
      toast(e.message, true);
    }
    state.busy = false; save(); renderThread(); renderComposer();
  }
  async function startRecording() {
    if (state.busy) return;
    if (!navigator.mediaDevices || !window.MediaRecorder) { browserSpeech(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorder = new MediaRecorder(stream); recChunks = []; recCancelled = false; recStart = Date.now();
      recorder.ondataavailable = e => { if (e.data && e.data.size) recChunks.push(e.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop()); clearInterval(recTimer);
        if (recCancelled) { state.voice = 'idle'; renderComposer(); return; }
        state.voice = 'transcribing'; renderComposer();
        try {
          const blob = new Blob(recChunks, { type: recorder.mimeType || 'audio/webm' });
          const form = new FormData(); form.append('audio', blob, 'question.webm');
          const r = await fetch('/listen', { method: 'POST', body: form });
          if (!r.ok) throw new Error(`Transcription failed (status ${r.status}).`);
          const d = await r.json();
          state.voice = 'idle'; renderComposer();
          if (d.text && d.text.trim()) { toast('Heard: ' + d.text.trim().slice(0, 120)); askCopilot(d.text.trim(), true); }
          else toast('No speech was recognised. Please try again, or type the question.', true);
        } catch (e) { state.voice = 'idle'; renderComposer(); toast(e.message || 'Transcription failed.', true); }
      };
      recorder.start(); state.voice = 'recording'; renderComposer();
    } catch (e) {
      const denied = e && (e.name === 'NotAllowedError' || e.name === 'SecurityError');
      toast(denied ? 'Microphone access was blocked. Allow the microphone for this site in your browser, then try again.' : 'No microphone could be used: ' + (e.message || e.name), true);
    }
  }
  function stopRecording(cancel) { recCancelled = !!cancel; if (recorder && recorder.state !== 'inactive') recorder.stop(); else { state.voice = 'idle'; renderComposer(); } }
  function browserSpeech() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { toast('This browser cannot record audio. Please type the question.', true); return; }
    const rec = new SR(); rec.lang = 'en-IN';
    rec.onresult = ev => askCopilot(ev.results[0][0].transcript, true);
    rec.onerror = () => toast('Speech was not recognised. Please try again.', true);
    rec.start(); toast('Listening…');
  }

  // ---------------------------------------------------------------- Overview
  // ---------------------------------------------------------------- Overview
  const STATUS_ORDER = ['intimated', 'surveyed', 'assessed', 'referred', 'approved', 'settled', 'rejected'];
  const causeName = c => ({ collision: 'Collision', flood_body: 'Flood, body', flood_engine: 'Flood, engine' })[c] || cap(String(c || '').replace(/_/g, ' '));
  function BarList(rows, total) {  // rows: [label node or text, value]; one horizontal bar each, to scale
    const max = Math.max(1, ...rows.map(r => r[1]));
    return h('div', { class: 'hbars' }, rows.flatMap(([label, value]) => [
      h('div', {}, label), h('div', { class: 'track', 'aria-hidden': 'true' }, h('i', { style: `width:${Math.max(1, (value / max) * 100)}%` })),
      h('div', { class: 'val' }, num(value), total ? h('small', { text: ((value / total) * 100).toFixed(value / total < 0.1 ? 1 : 0) + '%' }) : null)]));
  }
  async function pageOverview(view) {
    const hour = new Date().getHours();
    const hello = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
    const page = h('div', { class: 'page' }, PageHeader(`${hello}, ${state.role === 'customer' ? 'welcome back' : 'Claims Team'}`, 'Your intelligent claims operations workspace.',
      h('button', { class: 'btn', type: 'button', onclick: () => go('claims') }, icon('car', 16), 'Claims'), h('button', { class: 'btn accent', type: 'button', onclick: () => go('copilot') }, icon('spark', 16), 'Ask AI Copilot')));
    const body = h('div', {}, LoadingState(86), h('div', { style: 'height:16px' }), LoadingState(320));
    page.append(body); view.append(page);
    let ov = null, hl = null, err = null;
    try { [ov, hl] = await Promise.all([post('/workspace/overview', { user: who() }), loadHealth()]); } catch (e) { err = e; }
    if (!page.isConnected) return;
    if (err || !ov) { body.replaceChildren(ErrorState(err || new Error('No data'), () => render())); return; }
    const ex = ov.exposure || {};
    const metrics = h('div', { class: 'metrics' },
      MetricDisplay(isStaff() ? 'Total claims' : 'Your claims', num(ov.total), ov.scope),
      MetricDisplay('Open', num(ov.open), 'Not yet settled or rejected'),
      isStaff() ? MetricDisplay('Awaiting a Claims Manager', num(ov.awaiting_manager), 'Status "referred"', ov.awaiting_manager ? 'warning' : null) : MetricDisplay('Settled', num(ov.by_status.settled || 0), 'Paid claims'),
      MetricDisplay('Approved, awaiting payment', inr(ex.approved_unpaid), `${num(ex.approved_unpaid_claims)} approved claim${ex.approved_unpaid_claims === 1 ? '' : 's'}`));
    const statuses = STATUS_ORDER.filter(st => ov.by_status[st]);
    const statusCard = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Claims by status' }), h('p', { text: `${ov.scope} · as of ${ov.scenario_date}` })),
      h('button', { class: 'btn ghost sm', type: 'button', onclick: () => go('claims') }, 'Open the table')),
      ov.total ? BarList(statuses.map(st => [StatusIndicator(st), ov.by_status[st]]), ov.total) : EmptyState('car', 'No claims to show', 'This identity has no claims in the database.'),
      ov.total ? h('div', { class: 'pager' }, h('span', { text: 'By cause: ' + Object.entries(ov.by_cause || {}).map(([c, n]) => `${causeName(c)} ${num(n)}`).join(' · ') })) : null);
    const months = (ov.by_month || []).slice(-12); const mmax = Math.max(1, ...months.map(m => m.n));
    const monthCard = months.length > 1 ? h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Claims intimated per month' }), h('p', { text: 'By intimation date. The last column is the month in progress.' }))),
      h('div', { class: 'cols', role: 'img', 'aria-label': months.map(m => `${m.month}: ${m.n}`).join(', ') }, months.map((m, i) => h('div', { class: 'col' + (i === months.length - 1 ? ' last' : '') }, h('b', { text: num(m.n) }), h('i', { style: `height:${(m.n / mmax) * 100}%` })))),
      h('div', { class: 'cols-x', 'aria-hidden': 'true' }, months.map(m => h('span', { text: MONTHS_LONG[Number(m.month.slice(5, 7)) - 1].slice(0, 3) })))) : null;
    const cityCard = (ov.by_city || []).length ? h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Loss cities' }), h('p', { text: 'Where the losses happened; the busiest eight' }))), BarList(ov.by_city.map(c => [c.city, c.n]), ov.total)) : null;
    const exposure = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Payable exposure' }), h('p', { text: 'Summed from the claims and payments tables' }))),
      h('div', { class: 'ledger' },
        h('div', { class: 'k' }, h('strong', { text: 'Approved, awaiting payment' }), h('small', { text: `Payable amounts of ${num(ex.approved_unpaid_claims)} approved claims` })), h('div', { class: 'v', text: inr(ex.approved_unpaid) }),
        h('div', { class: 'k' }, h('strong', { text: 'Paid to date' }), h('small', { text: `Payments on ${num(ex.paid_claims)} settled claims` })), h('div', { class: 'v', text: inr(ex.paid) }),
        h('div', { class: 'k' }, h('strong', { text: 'Open garage estimates' }), h('small', { text: `${num(ex.open_estimate_claims)} claims not yet approved. Estimates, not payable amounts: depreciation and deductibles are not applied yet.` })), h('div', { class: 'v', style: 'color:var(--text-muted)', text: inr(ex.open_estimates) })));
    const exceptions = (ov.exceptions || []).length ? h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Needs attention' }), h('p', { text: 'Exceptions in the records and in the data room' }))),
      ov.exceptions.map(e => h('button', { class: 'list-row', type: 'button', onclick: () => e.page ? go(e.page) : go('claims', e.filter || {}) },
        h('span', { class: 'count', style: e.count ? (e.key === 'referred' || e.key === 'fraud_open' ? 'color:var(--warning)' : '') : 'color:var(--text-faint)', text: num(e.count) }),
        h('span', { class: 'txt' }, h('strong', { text: e.label }), h('small', { text: e.detail })), h('span', { class: 'chev' }, icon('chevron', 15))))) : null;
    const recent = myAudit().slice(-5).reverse();
    const activity = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Recent activity' }), h('p', { text: 'Your questions in this browser session' })), h('button', { class: 'btn ghost sm', type: 'button', onclick: () => go('audit') }, 'View all')),
      recent.length ? recent.map(a => h('div', { class: 'list-row' }, h('span', { class: 'txt' }, h('strong', { style: 'font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap', text: a.question }),
        h('small', {}, StatusIndicator(a.outcome === 'declined' ? 'rejected' : a.outcome === 'not found' ? 'intimated' : 'settled', cap(a.outcome)), ` · ${timeOf(a.time)} · ${a.origin}`))))
        : EmptyState('clock', 'No activity yet', 'Questions you ask in this session appear here. The service itself keeps no activity history.'));
    const system = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'System' }), h('p', { text: 'From GET /health' })), h('button', { class: 'btn ghost sm', type: 'button', onclick: () => go('knowledge') }, 'Knowledge Base')),
      hl ? h('div', { style: 'padding:14px 16px' }, h('dl', { class: 'kv' },
        h('dt', { text: 'Language model' }), h('dd', {}, h('span', { class: 'status ' + (hl.model_available ? 'green' : 'amber'), text: hl.model_available ? 'Available' : 'Unavailable: code-only answers' })),
        h('dt', { text: 'Search' }), h('dd', {}, h('span', { class: 'status ' + (hl.embeddings ? 'green' : 'amber'), text: hl.embeddings ? 'Keyword and embeddings' : 'Keyword only' })),
        h('dt', { text: 'Knowledge base' }), h('dd', { class: 'tnum', text: `${num(hl.documents)} documents · ${num(hl.chunks)} passages · ${num((hl.unreadable || []).length)} unreadable` })))
        : h('div', { style: 'padding:14px 16px' }, h('div', { class: 'callout red' }, icon('alert', 16), 'The health endpoint did not respond.')));
    body.replaceChildren(metrics, h('div', { class: 'grid g-main', style: 'margin-top:16px' },
      h('div', { class: 'grid' }, statusCard, monthCard, cityCard), h('div', { class: 'grid' }, exposure, exceptions, activity, system)));
  }

  // ---------------------------------------------------------------- Claims Explorer
  const CLAIM_RE = /CL[-\s]?(\d{2})[-\s]?(\d{7})/i;
  const claimsFilter = { q: '', status: '', cause: '', city: '', fraud: '', page: 1 };
  function pageClaims(view) {
    if (current.params.id) return ClaimSummary(view, current.params.id);
    for (const k of ['status', 'cause', 'city', 'fraud', 'q']) if (k in current.params) { claimsFilter[k] = current.params[k]; claimsFilter.page = 1; }
    if (Object.keys(current.params).length) { history.replaceState(null, '', '#/claims'); current.params = {}; }
    const page = h('div', { class: 'page' }, PageHeader('Claims Explorer', isStaff() ? 'Every claim this role may see, read live from the claims database. Open a claim for its status, payable amount, approval authority and deadline. Nothing here can change a claim.' : 'Your own claims, read live from the claims database. Open one for its status and what it will pay.'));
    const holder = h('div', { class: 'card' }, LoadingState(360));
    page.append(holder); view.append(page);
    loadClaimsTable(holder, page);
  }
  async function loadClaimsTable(holder, page) {
    let data;
    try { data = await post('/workspace/claims', { user: who(), ...claimsFilter, size: 25 }); } catch (e) { if (page.isConnected) holder.replaceChildren(ErrorState(e, () => loadClaimsTable(holder, page))); return; }
    if (!page.isConnected) return;
    const refresh = () => { claimsFilter.page = 1; loadClaimsTable(holder, page); };
    const opt = (v, t, cur) => h('option', { value: v, text: t, selected: v === cur ? true : null });
    const search = h('input', { class: 'input', type: 'search', style: 'width:230px', placeholder: 'Claim, policy or garage ID', value: claimsFilter.q, 'aria-label': 'Search claims by claim, policy or garage ID', autocomplete: 'off' });
    const form = h('form', { class: 'toolbar', onsubmit: e => { e.preventDefault(); const v = search.value.trim(); const m = v.match(CLAIM_RE); if (m && v.replace(CLAIM_RE, '').trim() === '') { go('claims', { id: `CL-${m[1]}-${m[2]}` }); return; } claimsFilter.q = v; refresh(); } },
      search, h('button', { class: 'btn', type: 'submit' }, icon('search', 15), 'Search'),
      h('select', { class: 'select', 'aria-label': 'Filter by status', onchange: e => { claimsFilter.status = e.target.value; refresh(); } }, opt('', 'All statuses', claimsFilter.status), data.statuses.map(st => opt(st, cap(st), claimsFilter.status))),
      h('select', { class: 'select', 'aria-label': 'Filter by cause', onchange: e => { claimsFilter.cause = e.target.value; refresh(); } }, opt('', 'All causes', claimsFilter.cause), opt('flood', 'Flood, any', claimsFilter.cause), data.causes.map(c => opt(c, causeName(c), claimsFilter.cause))),
      data.cities.length ? h('select', { class: 'select', 'aria-label': 'Filter by loss city', onchange: e => { claimsFilter.city = e.target.value; refresh(); } }, opt('', 'All cities', claimsFilter.city), data.cities.map(c => opt(c, c, claimsFilter.city))) : null,
      state.role === 'claims_manager' ? h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: claimsFilter.fraud === '1' ? true : null, onchange: e => { claimsFilter.fraud = e.target.checked ? '1' : ''; refresh(); } }), 'Fraud flag only') : null,
      (claimsFilter.q || claimsFilter.status || claimsFilter.cause || claimsFilter.city || claimsFilter.fraud) ? h('button', { class: 'btn ghost', type: 'button', onclick: () => { Object.assign(claimsFilter, { q: '', status: '', cause: '', city: '', fraud: '', page: 1 }); loadClaimsTable(holder, page); } }, 'Clear filters') : null);
    const columns = [
      { label: 'Claim', mono: true, nowrap: true, render: r => r.claim_no },
      { label: 'Status', render: r => StatusIndicator(r.status) },
      { label: 'Cause', nowrap: true, render: r => causeName(r.cause) },
      { label: 'Loss city', key: 'loss_city' },
      { label: 'Loss date', nowrap: true, render: r => shortDate(r.loss_date) },
      { label: 'Intimated', nowrap: true, render: r => shortDate(r.intimation_date) },
      { label: 'Vehicle', render: r => `${r.make} ${r.model}` },
      { label: 'Estimate', num: true, render: r => inr(r.estimate_amount) },
      { label: 'Payable', num: true, render: r => r.payable_amount == null ? null : inr(r.payable_amount) },
    ];
    if (state.role === 'claims_manager') columns.push({ label: 'Fraud flag', render: r => r.fraud_flag ? h('span', { class: 'chip red', text: 'Flagged' }) : null });
    const pages = Math.max(1, Math.ceil(data.total / data.size));
    const from = data.total ? (data.page - 1) * data.size + 1 : 0, to = Math.min(data.total, data.page * data.size);
    holder.replaceChildren(h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: `${num(data.total)} claim${data.total === 1 ? '' : 's'}` }), h('p', { text: data.scope + ' · newest intimation first · payable shows once a claim is approved' })), form),
      DataTable({ columns, rows: data.rows, onRow: r => go('claims', { id: r.claim_no }),
        empty: EmptyState('search', 'No claims match', (claimsFilter.q || claimsFilter.status || claimsFilter.cause || claimsFilter.city || claimsFilter.fraud) ? 'No claim this role may see matches these filters. Clear a filter or search for a different ID.' : 'There are no claims to show for this identity.') }),
      data.total ? h('div', { class: 'pager' }, h('span', { class: 'tnum', text: `${num(from)} to ${num(to)} of ${num(data.total)}` }), h('div', { class: 'toolbar' },
        h('button', { class: 'btn sm', type: 'button', disabled: data.page <= 1 ? true : null, onclick: () => { claimsFilter.page = data.page - 1; loadClaimsTable(holder, page); } }, 'Previous'),
        h('span', { class: 'tnum', text: `Page ${data.page} of ${pages}` }),
        h('button', { class: 'btn sm', type: 'button', disabled: data.page >= pages ? true : null, onclick: () => { claimsFilter.page = data.page + 1; loadClaimsTable(holder, page); } }, 'Next'))) : null);
  }
  const shortDate = iso => { const d = new Date(String(iso) + 'T00:00:00'); return isNaN(d) ? String(iso || '') : d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' }); };
  async function ClaimSummary(view, id) {
    const m = String(id).match(CLAIM_RE); id = m ? `CL-${m[1]}-${m[2]}` : id;
    const page = h('div', { class: 'page' }, PageHeader('Claim ' + id, 'Status, intimation deadline, payable amount and approval authority, each worked out in code under the wording that governs the policy.',
      h('button', { class: 'btn', type: 'button', onclick: () => go('claims') }, icon('left', 15), 'All claims'),
      h('button', { class: 'btn accent', type: 'button', onclick: () => { go('copilot'); setTimeout(() => { const ta = $('#composer-input'); if (ta) { ta.value = `On claim ${id}: `; ta.focus(); } }, 80); } }, icon('spark', 16), 'Ask Copilot about this claim')));
    const result = h('div', {}, h('div', { class: 'grid g2' }, LoadingState(190), LoadingState(190)), h('div', { style: 'margin-top:16px' }, LoadingState(280)));
    page.append(result); view.append(page);
    const mine = state.role === 'customer' ? 'my ' : '';
    const questions = [['status', `What is the status of ${mine}claim ${id}?`], ['deadline', `Was ${mine}claim ${id} intimated on time?`],
      ['payable', `Work out the payable amount on ${mine}claim ${id} under the policy terms.`], ['approver', `Who has the authority to approve the payable amount on ${mine}claim ${id}?`]];
    const got = {};
    try {
      for (const [key, q] of questions) {
        const t0 = performance.now();
        const data = await post('/ask', { question: q, user: who(), conversation_id: null, detail: true });
        logAudit(q, data, 'Claims Explorer', Math.round(performance.now() - t0));
        got[key] = data;
        if (data.refused || data.value === 'not_found') break;
      }
    } catch (e) { if (page.isConnected) result.replaceChildren(ErrorState(e, () => render())); return; }
    if (!page.isConnected) return;
    const first = got.status;
    if (first && first.refused) { result.replaceChildren(SectionTitle('Access declined', 'The service did not share this claim with this identity'), answerCard(first, { bare: true })); return; }
    if (first && first.value === 'not_found') { result.replaceChildren(h('div', { class: 'card' }, EmptyState('search', `No claim ${id}`, first.answer, h('button', { class: 'btn', type: 'button', onclick: () => go('claims') }, 'Back to all claims')))); return; }
    const section = (title, sub, data) => data ? h('div', {}, SectionTitle(title, sub), answerCard(data, { bare: true })) : null;
    result.replaceChildren(h('div', { class: 'grid g2' }, section('Status', 'From the claims table', got.status), section('Intimation deadline', 'Wording clause F1, and any relief circular in force', got.deadline)),
      section('Payable amount', 'Clause C8 order: parts less depreciation, plus labour, less deductibles', got.payable), section('Approval authority', 'SOP section 5, as varied by any circular in force', got.approver));
  }

  // ---------------------------------------------------------------- Policy Intelligence and Knowledge Base
  async function loadKnowledge() {
    if (!state.knowledge) state.knowledge = await post('/workspace/knowledge', { user: who() });
    return state.knowledge;
  }
  function restrictedCard() {
    return h('div', { class: 'card' }, EmptyState('shield', 'Available to claims staff', 'The registers and the document inventory are internal to the claims desk. You can still ask the AI Copilot what your policy covers; it answers from the wording that governs your policy.',
      h('button', { class: 'btn accent', type: 'button', onclick: () => go('copilot') }, icon('spark', 16), 'Ask AI Copilot')));
  }
  const RULE_TOPICS = [['Intimation deadline', 'How soon must an own-damage claim be intimated?'], ['Depreciation', 'What depreciation applies to plastic parts?'], ['Deductibles', 'What is the compulsory deductible for a 1,600 cc car?'],
    ['Nil Depreciation', 'How many claims a year does the Nil Depreciation add-on cover?'], ['Towing', 'What is the towing limit within a Metro City?'], ['Survey', 'When must a claim be surveyed physically?'],
    ['Approval authority', 'Up to what payable amount can a Claims Executive approve?'], ['No Claim Bonus', 'What happens to the No Claim Bonus after a paid claim?']];
  async function pagePolicy(view) {
    const page = h('div', { class: 'page' }, PageHeader('Policy Intelligence', 'Which rule is in force. The wording a policy follows is picked by its start date; circulars and endorsements change rules for a period, and are tracked here as issued, withdrawn or only proposed.'));
    const body = h('div', {}, LoadingState(220), h('div', { style: 'height:16px' }), LoadingState(260)); page.append(body); view.append(page);
    const topics = h('div', {}, SectionTitle('Ask about a rule', 'Opens the AI Copilot with the question'), h('div', { class: 'toolbar' }, RULE_TOPICS.map(([t, q]) => h('button', { class: 'btn sm', type: 'button', title: q, onclick: () => go('copilot', { q }) }, t))));
    if (!isStaff()) { body.replaceChildren(restrictedCard(), topics); return; }
    let k; try { k = await loadKnowledge(); } catch (e) { if (page.isConnected) body.replaceChildren(ErrorState(e, () => render())); return; }
    if (!page.isConnected) return;
    const W = k.wordings;
    const pct = v => v === null || v === undefined ? '—' : v === 0 ? 'Nil' : v + '%';
    const ded = (w, first) => { const dd = w.deductibles || []; const d0 = first ? dd.find(x => x.up_to_cc) : dd.find(x => !x.up_to_cc); return d0 ? inr(d0.amount) : '—'; };
    const rows = [
      ['Applies to policies starting', w => w.to === 'onwards' ? `On or after ${w.from}` : `${w.from} to ${w.to}`],
      ['Intimation limit (clause F1)', w => w.intimation_limit],
      ['Plastic, rubber and nylon parts', w => pct(w.plastic_pct)], ['Tyres, tubes and batteries', w => pct(w.tyre_pct)], ['Fibreglass components', w => pct(w.fibreglass_pct)], ['Glass', w => pct(w.glass_pct)],
      ['Compulsory deductible, up to 1,500 cc', w => ded(w, true)], ['Compulsory deductible, above 1,500 cc', w => ded(w, false)],
      ['Consumables add-on pays (clause C4A)', w => w.consumables_cap ? 'Up to ' + inr(w.consumables_cap) + ' a claim' : 'In full'],
      ['Total loss when repairs exceed (clause C7)', w => w.total_loss_pct + '% of the insured value'],
      ['Document', w => h('span', { class: 'mono', style: 'overflow-wrap:anywhere', text: w.file })],
    ];
    const compare = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Policy wording versions compared' }), h('p', { text: 'Read from each wording\'s clauses and schedules. Values that differ from the previous version are in bold.' }))),
      h('div', { class: 'table-wrap' }, h('table', { class: 'compare' }, h('thead', {}, h('tr', {}, h('th', { text: 'Term' }), W.map(w => h('th', { class: w.current ? 'cur' : null }, 'Version ' + w.version, w.current ? ' · current' : '')))),
        h('tbody', {}, rows.map(([label, fn]) => h('tr', {}, h('td', { text: label }), W.map((w, i) => { const v = fn(w); const prev = i ? fn(W[i - 1]) : null; const changed = i > 0 && typeof v === 'string' && typeof prev === 'string' && v !== prev && label !== 'Applies to policies starting'; return h('td', { class: [w.current ? 'cur' : '', changed ? 'diff' : ''].join(' ').trim() || null }, v); })))))),
      (k.addenda || []).length ? h('div', { class: 'pager' }, h('span', { text: k.addenda.map(a => `Rate card addendum: for policies starting on or after ${a.from}, plastic parts ${pct(a.plastic_pct)} and fibreglass ${pct(a.fibreglass_pct)} (${a.file}).`).join(' ') })) : null);
    const endo = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Endorsement register' }), h('p', { text: `Motor Claims Manual, Annexure C, as of ${k.as_of}. Only an approved endorsement past its effective date is in force.` }))),
      DataTable({ rows: k.endorsements, columns: [{ label: 'No.', mono: true, key: 'no' }, { label: 'Amends', key: 'amends' }, { label: 'Change', key: 'change' }, { label: 'Effective', nowrap: true, key: 'effective' },
        { label: 'Status', nowrap: true, render: e => h('span', { class: 'status ' + (e.in_force ? 'green' : /withdrawn/i.test(e.stated_status) ? 'steel' : 'amber'), text: e.in_force ? 'In force' : e.stated_status }) }] }));
    let filter = 'all';
    const circHolder = h('div');
    const relation = c => [c.withdrawn_by ? `Withdrawn by ${c.withdrawn_by}${c.withdrawn_on ? ' from ' + c.withdrawn_on : ''}` : '', (c.withdraws || []).length ? 'Withdraws ' + c.withdraws.join(', ') : '',
      c.lapses_on ? `Lapses ${c.lapses_on}` : '', (c.refers_to || []).filter(x => !(c.withdraws || []).includes(x)).length ? 'Refers to ' + c.refers_to.filter(x => !(c.withdraws || []).includes(x)).join(', ') : ''].filter(Boolean).join(' · ');
    const drawCirc = () => circHolder.replaceChildren(DataTable({ rows: k.circulars.filter(c => filter === 'all' || (filter === 'in' ? c.in_force : !c.in_force)),
      columns: [{ label: 'Number', mono: true, nowrap: true, key: 'number' }, { label: 'Date', nowrap: true, key: 'date' },
        { label: 'Subject', render: c => h('span', {}, c.subject, c.scanned ? h('span', { class: 'chip', style: 'margin-left:8px', text: 'Scanned' }) : null, c.type !== 'Circular' ? h('span', { class: 'chip', style: 'margin-left:8px', text: c.type }) : null) },
        { label: 'Relationship', render: c => relation(c) || null },
        { label: 'Status today', nowrap: true, render: c => h('span', { class: 'status ' + (c.in_force ? 'green' : 'steel'), text: c.in_force ? 'In force' : 'No effect' }) }] }));
    const seg = h('div', { class: 'seg' }, [['all', 'All'], ['in', 'In force'], ['out', 'No effect']].map(([v, t]) => h('button', { type: 'button', class: v === 'all' ? 'on' : '', onclick: e => { filter = v; [...seg.children].forEach(b => b.classList.remove('on')); e.currentTarget.classList.add('on'); drawCirc(); } }, t)));
    const circ = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: `Circulars and regional memos · ${k.circulars.length}` }), h('p', { text: 'A later circular prevails; a withdrawn or lapsed one has no effect (Motor Claims Manual, section 2)' })), seg), circHolder);
    drawCirc();
    const garages = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Cashless network changes' }), h('p', { text: `${k.garages_listed} garages in the register as of ${k.garage_register_as_of}; later weekly bulletins change it` }))),
      DataTable({ rows: k.garage_changes, columns: [{ label: 'Garage', mono: true, key: 'garage' }, { label: 'From', nowrap: true, key: 'date' },
        { label: 'Change', render: g => h('span', {}, h('span', { class: 'status ' + (g.cashless ? 'green' : 'amber'), text: g.cashless ? 'Back in or joined the network' : 'Suspended' }), g.corrected ? h('span', { class: 'chip', style: 'margin-left:8px', text: 'Date corrected by a later bulletin' }) : null) },
        { label: 'Bulletin', mono: true, key: 'source' }] }));
    body.replaceChildren(h('div', { class: 'grid' }, compare, endo, circ, garages), topics);
  }
  const FLAG_LABEL = { text_layer_mismatch: 'Hidden text layer disagrees with the scan', tracked_changes: 'Tracked changes not accepted', hidden_sheets: 'Hidden sheets read', formulas_computed: 'Formulas calculated', protected: 'Password-protected', damaged: 'Damaged file', has_image_text: 'Text read from an image' };
  const MODALITY = { text_pdf: 'Text PDF', scan_pdf: 'Scanned PDF', image: 'Image', audio: 'Audio', docx: 'Word', xlsx: 'Excel', csv: 'CSV', markdown: 'Markdown', other: 'Other' };
  async function pageKnowledge(view) {
    const page = h('div', { class: 'page' }, PageHeader('Knowledge Base', 'What the assistant read from LaneSure\'s data room when it started, and how each file was read. This is an index, not a document management system: files are not added or edited here.'));
    const body = h('div', {}, LoadingState(86), h('div', { style: 'height:16px' }), LoadingState(320)); page.append(body); view.append(page);
    const hl = await loadHealth(); if (!page.isConnected) return;
    if (!hl) { body.replaceChildren(ErrorState(state.healthError || new Error('Health unavailable'), () => render())); return; }
    const unread = (hl.unreadable || []).length;
    const metrics = h('div', { class: 'metrics' }, MetricDisplay('Documents indexed', num(hl.documents), `${hl.documents - unread} readable`), MetricDisplay('Passages', num(hl.chunks), 'One per clause, section, endorsement, paragraph or sheet'),
      MetricDisplay('Unreadable', num(unread), unread ? 'Reported, never guessed at' : 'Every file was read', unread ? 'warning' : null), MetricDisplay('Search', hl.embeddings ? 'Hybrid' : 'Keyword', hl.embeddings ? 'Keyword and embeddings, fused' : 'Embeddings unavailable'));
    const formats = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Files by format' }), h('p', { text: 'Each format has its own loader' }))),
      BarList(Object.entries(hl.by_kind).sort((a, b) => b[1] - a[1]).map(([kind, n]) => [MODALITY[kind] || kind, n]), hl.documents));
    if (!isStaff()) { body.replaceChildren(metrics, h('div', { style: 'height:16px' }), restrictedCard()); return; }
    let k; try { k = await loadKnowledge(); } catch (e) { if (page.isConnected) body.replaceChildren(metrics, h('div', { style: 'height:16px' }), ErrorState(e, () => render())); return; }
    if (!page.isConnected) return;
    const flagged = k.documents.filter(d => d.unreadable || d.flags.some(f => ['text_layer_mismatch', 'tracked_changes', 'protected', 'damaged'].includes(f)));
    const report = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Reading exceptions' }), h('p', { text: 'Files that could not be read, or that needed special handling' }))),
      flagged.length ? flagged.map(d => h('div', { class: 'list-row' }, h('span', { class: 'txt' }, h('strong', { class: 'mono', style: 'font-weight:500;overflow-wrap:anywhere', text: d.file }),
        h('small', {}, d.unreadable ? h('span', { class: 'status amber', text: 'Unreadable' }) : h('span', { class: 'status blue', text: d.flags.map(f => FLAG_LABEL[f] || f).join(', ') }), ' · ', d.read_notes.join(' ') || d.status_note))))
        : EmptyState('check', 'No exceptions', 'Every file was read without special handling.'));
    let text = '', type = '', status = 'all';
    const types = [...new Set(k.documents.map(d => d.type))].sort();
    const tbody = h('tbody'); const count = h('p');
    const draw = () => {
      const rows = k.documents.filter(d => (!text || (d.file + ' ' + d.type + ' ' + d.folder).toLowerCase().includes(text)) && (!type || d.type === type) && (status === 'all' || (status === 'in' ? d.status === 'In force' : d.status !== 'In force')));
      count.textContent = `${rows.length} of ${k.documents.length} documents · select a row for how it was read`;
      tbody.replaceChildren(...(rows.length ? rows.flatMap(d => {
        const detail = h('tr', { hidden: true }, h('td', { colspan: '5', style: 'background:#FAFBF9' }, h('dl', { class: 'kv' },
          h('dt', { text: 'Folder' }), h('dd', { class: 'mono', text: d.folder || '(top level)' }),
          h('dt', { text: 'How it was read' }), h('dd', { text: d.read_notes.length ? d.read_notes.join(' ') : 'Read as text; nothing unusual.' }),
          h('dt', { text: 'Status' }), h('dd', { text: d.status + (d.status_note ? '. ' + d.status_note : '. May be cited as a rule according to its authority.') }),
          h('dt', { text: 'Indexed as' }), h('dd', { text: `${d.chunks} passage(s)` + (d.restricted ? ' · restricted to Claims Managers' : '') }))));
        const row = h('tr', { class: 'rowbtn', tabindex: '0', onclick: () => { detail.hidden = !detail.hidden; }, onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); detail.hidden = !detail.hidden; } } },
          h('td', {}, h('div', { class: 'mono', style: 'overflow-wrap:anywhere', text: d.file }), d.flags.length || d.restricted ? h('div', { style: 'display:flex;gap:5px;flex-wrap:wrap;margin-top:5px' }, d.flags.map(f => h('span', { class: 'chip ' + (f === 'text_layer_mismatch' || f === 'damaged' ? 'amber' : ''), text: FLAG_LABEL[f] || f })), d.restricted ? h('span', { class: 'chip', text: 'Restricted' }) : null) : null),
          h('td', { text: d.type }), h('td', { text: MODALITY[d.modality] || d.modality }), h('td', { class: 'n', text: num(d.chunks) }),
          h('td', { style: 'white-space:nowrap' }, h('span', { class: 'status ' + (d.unreadable ? 'amber' : d.status === 'In force' ? 'green' : 'steel'), text: d.unreadable ? 'Unreadable' : d.status })));
        return [row, detail];
      }) : [h('tr', {}, h('td', { colspan: '5' }, EmptyState('search', 'No documents match', 'Change the search or the filters.')))]));
    };
    const seg = h('div', { class: 'seg' }, [['all', 'All'], ['in', 'In force'], ['out', 'No effect']].map(([v, t]) => h('button', { type: 'button', class: v === 'all' ? 'on' : '', onclick: e => { status = v; [...seg.children].forEach(b => b.classList.remove('on')); e.currentTarget.classList.add('on'); draw(); } }, t)));
    const library = h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Document library' }), count),
      h('div', { class: 'toolbar' }, h('input', { class: 'input', style: 'width:190px', type: 'search', placeholder: 'Filter by name', 'aria-label': 'Filter documents by name', oninput: e => { text = e.target.value.trim().toLowerCase(); draw(); } }),
        h('select', { class: 'select', 'aria-label': 'Filter by type', onchange: e => { type = e.target.value; draw(); } }, h('option', { value: '', text: 'All types' }), types.map(t => h('option', { value: t, text: t }))), seg)),
      h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, ['Document', 'Type', 'Format', 'Passages', 'Status'].map((t, i) => h('th', { class: i === 3 ? 'n' : null, text: t })))), tbody)));
    draw();
    body.replaceChildren(metrics, h('div', { class: 'grid g-main', style: 'margin-top:16px' }, report, formats), h('div', { style: 'height:16px' }), library);
  }

  // ---------------------------------------------------------------- Audit & Activity
  function pageAudit(view) {
    const mine = myAudit();
    const exportBtn = h('button', { class: 'btn', type: 'button', disabled: mine.length ? null : true, onclick: () => {
      const blob = new Blob([JSON.stringify(mine.map(a => ({ ...a, time: new Date(a.time).toISOString() })), null, 2)], { type: 'application/json' });
      const a = h('a', { href: URL.createObjectURL(blob), download: 'lanesure-session-activity.json' }); document.body.append(a); a.click(); a.remove(); toast('Session activity exported');
    } }, icon('download', 16), 'Export JSON');
    const clearBtn = h('button', { class: 'btn ghost', type: 'button', disabled: mine.length ? null : true, onclick: async () => {
      if (!await ConfirmationDialog({ title: 'Clear your session activity?', text: `This removes the ${mine.length} event${mine.length === 1 ? '' : 's'} recorded for ${ROLES[state.role].label} ${state.userId} in this browser. It cannot be undone.`, confirm: 'Clear activity', danger: true })) return;
      state.audit = state.audit.filter(a => !mine.includes(a)); save(); render(); toast('Your session activity was cleared');
    } }, 'Clear');
    const page = h('div', { class: 'page', style: 'max-width:900px' }, PageHeader('Audit & Activity', `Every question asked as ${ROLES[state.role].label} ${state.userId} in this session: what was decided and which sources were cited. Other identities' activity is not shown.`, exportBtn, clearBtn),
      h('div', { class: 'callout blue', style: 'margin-bottom:8px' }, icon('info', 16), h('div', { text: 'This record is kept in this browser session only and disappears when the tab closes. The service stores no audit history; a production deployment would write these events to a tamper-evident log on the server.' })));
    const rows = mine.slice().reverse();
    if (!rows.length) { page.append(h('div', { class: 'card', style: 'margin-top:16px' }, EmptyState('clock', 'Nothing recorded yet', 'Ask a question in the AI Copilot or open a claim; each request appears here with its outcome and evidence.', h('button', { class: 'btn accent', type: 'button', onclick: () => go('copilot') }, icon('spark', 16), 'Ask AI Copilot')))); view.append(page); return; }
    const counts = { answered: 0, declined: 0, 'not found': 0 }; rows.forEach(a => { counts[a.outcome] = (counts[a.outcome] || 0) + 1; });
    page.append(h('div', { class: 'metrics', style: 'margin-top:16px;grid-template-columns:repeat(4,minmax(0,1fr))' }, MetricDisplay('Events', num(rows.length), 'This session'), MetricDisplay('Answered', num(counts.answered), 'With cited sources'),
      MetricDisplay('Declined', num(counts.declined), 'Refused by the service'), MetricDisplay('Not found', num(counts['not found']), 'Data does not hold it')));
    page.append(h('div', { class: 'timeline', style: 'margin-top:14px' }, rows.map(a => h('div', { class: 'event ' + (a.outcome === 'declined' ? 'declined' : a.outcome === 'not found' ? 'notfound' : '') },
      h('div', { class: 'when', text: new Date(a.time).toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' }) }),
      h('div', { class: 'what', text: a.question }),
      h('div', { class: 'meta' }, h('span', { class: 'status ' + (a.outcome === 'declined' ? 'red' : a.outcome === 'not found' ? 'steel' : 'green'), text: cap(a.outcome) }),
        a.value && a.value !== 'not_found' ? h('span', {}, 'Result: ', h('strong', { style: 'color:var(--text)', text: /^\d{4,}$/.test(a.value) && /payable|owe|paid|labour|work out|calculate/i.test(a.question) ? inr(a.value) : a.value })) : null,
        h('span', { text: `${a.sources.length} source${a.sources.length === 1 ? '' : 's'}` }), h('span', { text: a.origin }), h('span', { class: 'tnum', text: (a.ms / 1000).toFixed(1) + ' s' })),
      h('details', {}, h('summary', { text: 'Event details' }), h('div', { class: 'detail' }, h('dl', { class: 'kv' },
        h('dt', { text: 'Asked by' }), h('dd', { text: `${ROLES[a.role] ? ROLES[a.role].label : a.role} · ${a.user}` }),
        h('dt', { text: 'Response' }), h('dd', { text: a.answer }),
        h('dt', { text: 'Evidence sources' }), h('dd', {}, a.sources.length ? a.sources.map(src => h('div', { class: 'mono', text: src })) : 'None cited'))))))));
    view.append(page);
  }

  const VOICE_SAMPLE = 'Hello, I am the LaneSure claims assistant. Claim CL-26-0004802 works out to ₹35,970, after 40% depreciation on plastic parts and a compulsory deductible of ₹1,500. A Claims Manager has the authority to approve it. That is who may approve the claim; it is not an approval.';
  function voiceCard() {
    const supported = 'speechSynthesis' in window;
    const ranked = supported ? rankedVoices() : [];
    const auto = supported ? pickVoice(voice.list, '') : null;
    const active = supported ? pickVoice() : null;
    const label = v => `${v.name.replace(/\s*\(English \([^)]*\)\)/, '')} · English (${langName(v.lang)})`;
    const inUse = h('p', { class: 'muted', style: 'font-size:12.5px' });
    const describe = () => {
      const v = pickVoice();
      const hasIndianFemale = ranked.some(x => /en[-_]in/i.test(x.lang) && FEMALE_HINT.test(x.name));
      inUse.textContent = !supported ? 'This browser does not provide speech output.' : !v ? 'No voices are available yet. They can take a moment to load.'
        : `In use: ${label(v)}, at ${voice.rate.toFixed(2)}× speed.` + (!voice.pref && !hasIndianFemale ? ' No Indian-English female voice is installed on this device, so the clearest female English voice was chosen. Any voice you add in your operating system\'s speech settings will appear in this list.' : '');
    };
    const select = h('select', { class: 'select', id: 'voice-select', disabled: supported && ranked.length ? null : true, onchange: e => { voice.pref = e.target.value; prefs.set('voice', voice.pref); stopSpeaking(); describe(); } },
      h('option', { value: '', text: auto ? `Automatic (recommended): ${label(auto)}` : 'Automatic', selected: voice.pref ? null : true }),
      ranked.map(v => h('option', { value: v.voiceURI, text: label(v), selected: voice.pref === v.voiceURI ? true : null })));
    const rateOut = h('span', { class: 'mono tnum', text: voice.rate.toFixed(2) + '×' });
    const rate = h('input', { type: 'range', id: 'voice-rate', min: '0.8', max: '1.1', step: '0.01', value: String(voice.rate), style: 'flex:1;accent-color:var(--accent)', 'aria-label': 'Speaking speed',
      oninput: e => { voice.rate = Number(e.target.value); rateOut.textContent = voice.rate.toFixed(2) + '×'; prefs.set('rate', voice.rate); describe(); } });
    const preview = h('button', { class: 'btn', type: 'button', disabled: supported ? null : true, dataset: { idle: 'Preview voice' }, 'aria-pressed': 'false' }, icon('volume', 15), 'Preview voice');
    preview.addEventListener('click', () => { if (speech.owner === preview) stopSpeaking(); else speak(VOICE_SAMPLE, preview); });
    describe();
    return h('div', { class: 'card', style: 'margin-top:16px' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Voice' }), h('p', { text: 'How answers are read aloud on this device' }))),
      h('div', { style: 'padding:16px 20px;display:flex;flex-direction:column;gap:14px' },
        h('label', { class: 'switch' }, h('input', { type: 'checkbox', checked: state.speak ? true : null, onchange: e => { state.speak = e.target.checked; save(); if (!state.speak) stopSpeaking(); toast(state.speak ? 'Answers will be read aloud' : 'Read aloud is off'); } }), 'Read every Copilot answer out loud'),
        h('div', { class: 'grid g2' }, h('div', { class: 'field' }, h('label', { for: 'voice-select', text: 'Voice' }), select),
          h('div', { class: 'field' }, h('label', { for: 'voice-rate', text: 'Speaking speed' }), h('div', { style: 'display:flex;align-items:center;gap:10px;height:38px' }, rate, rateOut))),
        h('div', { class: 'toolbar' }, preview, h('button', { class: 'btn ghost', type: 'button', onclick: () => { voice.pref = ''; voice.rate = 0.95; prefs.set('voice', ''); prefs.set('rate', 0.95); stopSpeaking(); render(); toast('Voice settings reset'); } }, 'Reset to recommended')),
        inUse,
        h('p', { class: 'muted', style: 'font-size:12.5px', text: 'Answers are spoken by this browser\'s own voices, so the choice depends on the device. Amounts, claim numbers and percentages are put into words, and file names and queries are left out. Voice input is separate: it records in the browser and is transcribed by the service (POST /listen).' })));
  }
  function pageSettings(view) {
    const roleSel = h('select', { class: 'select', id: 'set-role' }, Object.entries(ROLES).map(([k, r]) => h('option', { value: k, text: r.label, selected: k === state.role ? true : null })));
    const idInput = h('input', { class: 'input mono', id: 'set-id', value: state.userId, autocomplete: 'off', spellcheck: 'false' });
    roleSel.addEventListener('change', () => { idInput.value = ROLES[roleSel.value].id; });
    const healthBody = h('div', { style: 'padding:14px 16px' }, LoadingState(96));
    const page = h('div', { class: 'page', style: 'max-width:900px' }, PageHeader('Settings', 'Identity, voice and session preferences for this browser, and the state of the service.'),
      h('div', { class: 'card' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Identity' }), h('p', { text: 'Who the assistant treats as asking' }))),
        h('form', { style: 'padding:14px 16px', onsubmit: e => { e.preventDefault(); const id = idInput.value.trim(); if (!id) { toast('Enter a user ID such as ST-003 or CU-11971.', true); return; } switchRole(roleSel.value, id); } },
          h('div', { class: 'grid g2' }, h('div', { class: 'field' }, h('label', { for: 'set-role', text: 'Role' }), roleSel), h('div', { class: 'field' }, h('label', { for: 'set-id', text: 'User ID' }), idInput)),
          h('div', { style: 'margin-top:12px' }, h('button', { class: 'btn primary', type: 'submit' }, 'Apply identity')))),
      h('div', { class: 'card', style: 'margin-top:16px' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'What each role may see' }), h('p', { text: 'Enforced by the service for whichever role is sent; this page cannot widen it' }))),
        DataTable({ rows: Object.entries(ROLES).map(([key, r]) => ({ key, ...r })), columns: [
          { label: 'Role', nowrap: true, render: r => h('span', {}, h('strong', { text: r.label }), r.key === state.role ? h('span', { class: 'chip blue', style: 'margin-left:8px', text: 'Current' }) : null) },
          { label: 'May see', render: r => r.blurb }, { label: 'Demo identity', mono: true, nowrap: true, render: r => r.id }] }),
        h('div', { class: 'pager' }, h('span', { text: 'Per the hackathon brief the caller is treated as already signed in, so the selector stands in for the sign-in a real deployment would have.' }))),
      voiceCard(),
      h('div', { class: 'card', style: 'margin-top:16px' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'Session' }), h('p', { text: 'Kept in this browser only' }))), h('div', { class: 'toolbar', style: 'padding:14px 16px' },
        h('button', { class: 'btn', type: 'button', onclick: () => newConversation() }, icon('plus', 16), 'Start a new conversation'),
        h('button', { class: 'btn', type: 'button', onclick: async () => {
          const n = myAudit().length; if (!n) { toast('There is no session activity to clear.'); return; }
          if (!await ConfirmationDialog({ title: 'Clear your session activity?', text: `This removes the ${n} event${n === 1 ? '' : 's'} recorded for this identity in this browser. It cannot be undone.`, confirm: 'Clear activity', danger: true })) return;
          state.audit = state.audit.filter(a => !(a.role === state.role && a.user === state.userId)); save(); toast('Your session activity was cleared');
        } }, 'Clear my session activity'))),
      h('div', { class: 'card', style: 'margin-top:16px' }, h('div', { class: 'card-head' }, h('div', {}, h('h3', { text: 'System health' }), h('p', { text: 'From GET /health' })), h('a', { class: 'btn ghost sm', href: '/health', target: '_blank', rel: 'noopener' }, 'Open raw')), healthBody),
      h('div', { class: 'card', style: 'margin-top:16px' }, h('div', { class: 'card-head' }, h('h3', { text: 'About this service' })), h('div', { style: 'padding:14px 16px' }, h('dl', { class: 'kv' },
        h('dt', { text: 'Answer endpoint' }), h('dd', { class: 'mono', text: 'POST /ask' }), h('dt', { text: 'API reference' }), h('dd', {}, h('a', { href: '/docs', target: '_blank', rel: 'noopener', text: 'Open /docs' })),
        h('dt', { text: 'Source code' }), h('dd', {}, h('a', { href: 'https://github.com/devaramanelohith/fde-academy-hackathon-ragnarok', target: '_blank', rel: 'noopener', text: 'github.com/devaramanelohith/fde-academy-hackathon-ragnarok' })),
        h('dt', { text: 'Data' }), h('dd', { text: 'LaneSure General Insurance is a fictional company. Every name, number and record is synthetic.' })))));
    view.append(page);
    loadHealth().then(hl => {
      if (!page.isConnected) return;
      if (!hl) { healthBody.replaceChildren(h('div', { class: 'callout red' }, icon('alert', 16), 'The health endpoint did not respond.')); return; }
      healthBody.replaceChildren(h('dl', { class: 'kv' },
        h('dt', { text: 'Language model' }), h('dd', {}, h('span', { class: 'status ' + (hl.model_available ? 'green' : 'amber'), text: hl.model_available ? 'Available' : 'Unavailable: answers worked out in code still work' })),
        h('dt', { text: 'Search' }), h('dd', {}, h('span', { class: 'status ' + (hl.embeddings ? 'green' : 'amber'), text: hl.embeddings ? 'Keyword and embeddings' : 'Keyword only' })),
        h('dt', { text: 'Knowledge base' }), h('dd', { class: 'tnum', text: `${num(hl.documents)} documents · ${num(hl.chunks)} passages` }),
        h('dt', { text: 'Unreadable documents' }), h('dd', {}, (hl.unreadable || []).length ? hl.unreadable.map(u => h('div', { class: 'mono', text: u })) : 'None'),
        h('dt', { text: 'Model calls since start' }), h('dd', { class: 'tnum', text: `${num(hl.model_calls.calls)} live · ${num(hl.model_calls.cache_hits)} from cache · ${num(hl.model_calls.failures)} failed` }),
        h('dt', { text: 'Scenario date' }), h('dd', { text: shortDate(hl.scenario_date) })));
    });
  }

  // ---------------------------------------------------------------- wiring
  $('#collapse').addEventListener('click', () => { state.collapsed = !state.collapsed; save(); renderShell(); });
  $('#menu').addEventListener('click', () => { $('#app').classList.add('nav-open'); $('#scrim').hidden = false; });
  $('#scrim').addEventListener('click', () => { $('#app').classList.remove('nav-open'); $('#scrim').hidden = true; });
  $('#avatar').addEventListener('click', e => { e.stopPropagation(); toggleMenu(); });
  $('#profile').addEventListener('click', e => { e.stopPropagation(); go('settings'); });
  $('#health').addEventListener('click', () => go('knowledge'));
  document.addEventListener('click', e => { if (!$('#role-menu').hidden && !e.target.closest('.menu-wrap')) toggleMenu(false); });
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('#search-input').focus(); $('#search-input').select(); }
    if (e.key === 'Escape') { toggleMenu(false); $('#app').classList.remove('nav-open'); $('#scrim').hidden = true; }
  });
  $('#search').addEventListener('submit', e => {
    e.preventDefault(); const input = $('#search-input'); const q = input.value.trim(); if (!q) return;
    const m = q.match(CLAIM_RE); input.value = ''; input.blur();
    if (m && q.replace(CLAIM_RE, '').trim().length < 3) go('claims', { id: `CL-${m[1]}-${m[2]}` }); else go('copilot', { q });
  });
  if (!/Mac|iPhone|iPad/.test(navigator.platform || '')) $('#search-kbd').textContent = 'Ctrl K';
  window.addEventListener('hashchange', route);
  route(); loadHealth(); setInterval(loadHealth, 60000);
})();
