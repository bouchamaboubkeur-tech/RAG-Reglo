/* Réglo Option C — frontend logic */

const STORAGE_KEYS = {
  SESSION: 'reglo_session_id',
  MESSAGES: 'reglo_messages',
  VERBOSE: 'reglo_verbose',
};

const state = {
  sessionId: null,
  messages: [],
  verbose: false,
  sending: false,
};

// ─────────── Init ───────────
function init() {
  let sid = localStorage.getItem(STORAGE_KEYS.SESSION);
  if (!sid) {
    sid = 's_' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem(STORAGE_KEYS.SESSION, sid);
  }
  state.sessionId = sid;

  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEYS.MESSAGES) || '[]');
    if (Array.isArray(saved)) state.messages = saved.filter(m => !m.loading);
  } catch {}

  state.verbose = localStorage.getItem(STORAGE_KEYS.VERBOSE) === '1';

  updateVerboseButton();
  attachEvents();
  renderAll();
}

// ─────────── Rendering ───────────
function renderAll() {
  const container = document.getElementById('messages');
  container.innerHTML = '';

  const empty = document.getElementById('empty-state');
  if (state.messages.length === 0) empty.classList.remove('hidden');
  else empty.classList.add('hidden');

  state.messages.forEach(m => {
    const el = renderMessage(m);
    if (el) container.appendChild(el);
  });
  scrollToBottom();
}

function renderMessage(m) {
  if (m.role === 'user') {
    const el = document.createElement('div');
    el.className = 'msg msg-user';
    const body = document.createElement('div');
    body.className = 'msg-body';
    body.textContent = m.text;
    el.appendChild(body);
    return el;
  }

  const el = document.createElement('div');
  el.className = 'msg msg-assistant';
  if (m.error) el.classList.add('msg-error');

  const meta = document.createElement('div');
  meta.className = 'msg-meta';
  meta.innerHTML = `<span class="msg-author">Réglo</span>` +
                   (m.route ? routeBadge(m.route) : '');
  el.appendChild(meta);

  if (m.loading) {
    const body = document.createElement('div');
    body.className = 'msg-body loading';
    body.innerHTML = `<span class="spinner"></span><span>…</span>`;
    el.appendChild(body);
    return el;
  }

  if (m.error) {
    const body = document.createElement('div');
    body.className = 'msg-body';
    body.textContent = 'Erreur : ' + m.error;
    el.appendChild(body);
    return el;
  }

  const body = document.createElement('div');
  body.className = 'msg-body';
  body.textContent = m.answer || '';
  el.appendChild(body);

  if (m.kind === 'rag' && m.found && m.source) {
    el.appendChild(renderSourceCard(m));
  }

  if (m.kind === 'rag' && !m.found && m.not_found_note) {
    const note = document.createElement('div');
    note.className = 'note';
    note.textContent = m.not_found_note;
    el.appendChild(note);
  }

  if (m.quote_unverified) {
    const note = document.createElement('div');
    note.className = 'note';
    note.textContent = "La citation n'a pas pu être vérifiée dans le document.";
    el.appendChild(note);
  }

  if (m.disclaimer) {
    const d = document.createElement('div');
    d.className = 'disclaimer';
    d.textContent = m.disclaimer;
    el.appendChild(d);
  }

  if (m.verbose || m.router) {
    el.appendChild(renderDetails(m));
  }

  return el;
}

function renderSourceCard(m) {
  const card = document.createElement('div');
  card.className = 'source-card';

  const header = document.createElement('div');
  header.className = 'source-header';
  const title = document.createElement('div');
  title.className = 'source-title';
  title.textContent = m.source.title || 'Document';
  header.appendChild(title);
  if (m.source.date) {
    const date = document.createElement('div');
    date.className = 'source-date';
    date.textContent = m.source.date;
    header.appendChild(date);
  }
  card.appendChild(header);

  if (m.source.section) {
    const sec = document.createElement('div');
    sec.className = 'source-section';
    sec.textContent = m.source.section;
    card.appendChild(sec);
  }

  if (m.quote) {
    const q = document.createElement('div');
    q.className = 'source-quote';
    q.textContent = m.quote;
    card.appendChild(q);
  }

  if (m.source.url) {
    const link = document.createElement('a');
    link.className = 'source-link';
    link.href = m.source.url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.innerHTML = `${ICON_EXTERNAL} Voir le document`;
    card.appendChild(link);
  }
  return card;
}

function renderDetails(m) {
  const details = document.createElement('details');
  details.className = 'details';
  if (state.verbose) details.open = true;

  const summary = document.createElement('summary');
  summary.textContent = 'Détails';
  details.appendChild(summary);

  const content = document.createElement('div');
  content.className = 'details-content';

  const rows = [];
  if (m.router) {
    rows.push(['score', m.router.score.toFixed(3)]);
    rows.push(['margin', m.router.margin.toFixed(3)]);
    rows.push(['fallback', String(m.router.fallback_used)]);
    rows.push(['demoted', String(m.router.demoted)]);
  }
  if (m.verbose?.shaped_query) rows.push(['shaped_query', m.verbose.shaped_query]);
  if (m.verbose?.tokens) {
    rows.push(['tokens', `in=${m.verbose.tokens.input} out=${m.verbose.tokens.output}`]);
  }
  if (m.verbose?.latency_s !== undefined) {
    rows.push(['latence', `${m.verbose.latency_s} s`]);
  }
  if (m.verbose?.checks) rows.push(['checks', JSON.stringify(m.verbose.checks)]);
  if (m.verbose?.chunks?.length) {
    rows.push(['chunks', `${m.verbose.chunks.length} candidats`]);
  }

  rows.forEach(([k, v]) => {
    const row = document.createElement('div');
    row.className = 'details-row';
    const key = document.createElement('span');
    key.className = 'details-key';
    key.textContent = k;
    const val = document.createElement('span');
    val.className = 'details-value';
    val.textContent = String(v);
    row.appendChild(key);
    row.appendChild(val);
    content.appendChild(row);
  });

  if (m.verbose?.chunks?.length) {
    const wrap = document.createElement('div');
    wrap.className = 'details-chunks';
    m.verbose.chunks.forEach(c => {
      const row = document.createElement('div');
      row.className = 'details-chunk';
      const id = document.createElement('span');
      id.className = 'details-chunk-id';
      id.textContent = `#${c.rank} ${c.chunk_id}`;
      const sc = document.createElement('span');
      sc.className = 'details-chunk-score';
      sc.textContent = c.score.toFixed(2);
      row.appendChild(id);
      row.appendChild(sc);
      wrap.appendChild(row);
    });
    content.appendChild(wrap);
  }

  details.appendChild(content);
  return details;
}

function routeBadge(route) {
  const labels = { chat: 'chat', meta: 'meta', follow_up: 'follow-up', research: 'recherche' };
  const icons = { chat: '💬', meta: '🛠', follow_up: '🔄', research: '🔍' };
  const span = document.createElement('span');
  span.className = `badge badge-${route}`;
  span.innerHTML = `<span class="badge-icon">${icons[route] || ''}</span>${labels[route] || route}`;
  return span.outerHTML;
}

// ─────────── Sending ───────────
async function sendMessage(text) {
  if (state.sending || !text.trim()) return;

  const message = text.trim();
  state.sending = true;
  updateInput();

  state.messages.push({ role: 'user', text: message });
  const idx = state.messages.length;
  state.messages.push({ role: 'assistant', loading: true });
  renderAll();

  try {
    const resp = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: state.sessionId, message }),
    });
    if (!resp.ok) {
      const detail = await resp.text();
      throw new Error(detail || `HTTP ${resp.status}`);
    }
    const data = await resp.json();
    state.messages[idx] = { role: 'assistant', loading: false, ...data };
  } catch (e) {
    state.messages[idx] = { role: 'assistant', loading: false, error: String(e.message || e) };
  }

  state.sending = false;
  saveState();
  renderAll();
  updateInput();
}

// ─────────── Persistence ───────────
function saveState() {
  const saved = state.messages.filter(m => !m.loading);
  localStorage.setItem(STORAGE_KEYS.MESSAGES, JSON.stringify(saved));
}

// ─────────── Actions ───────────
async function newChat() {
  if (state.sending) return;
  await fetch('/api/reset', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: state.sessionId }),
  });
  state.messages = [];
  saveState();
  renderAll();
  document.getElementById('input').focus();
}

async function openHistory() {
  const drawer = document.getElementById('history-drawer');
  const content = document.getElementById('history-content');
  content.innerHTML = '<div class="loading"><span class="spinner"></span><span>Chargement…</span></div>';
  drawer.classList.remove('hidden');

  try {
    const resp = await fetch(`/api/history?session_id=${encodeURIComponent(state.sessionId)}`);
    const data = await resp.json();
    const turns = data.turns || [];
    if (turns.length === 0) {
      content.innerHTML = '<div style="color:var(--text-muted);text-align:center;padding:30px;">(historique vide)</div>';
      return;
    }
    content.innerHTML = '';
    turns.forEach(t => {
      const item = document.createElement('div');
      item.className = 'history-item';
      item.innerHTML = `
        <div class="history-item-header">
          <span>${routeBadge(t.route)}</span>
          <span>${escapeHtml(t.timestamp || '')}</span>
        </div>
        <div class="history-item-question">${escapeHtml(t.question || '')}</div>
        <div class="history-item-answer">${escapeHtml(t.answer_preview || '')}</div>
        ${t.cited_chunk_ids?.length
          ? `<div class="history-item-chunks">${escapeHtml(t.cited_chunk_ids.join(', '))}</div>`
          : ''}
      `;
      content.appendChild(item);
    });
  } catch (e) {
    content.innerHTML = `<div style="color:var(--danger);">Erreur : ${escapeHtml(String(e))}</div>`;
  }
}

function closeHistory() {
  document.getElementById('history-drawer').classList.add('hidden');
}

function toggleVerbose() {
  state.verbose = !state.verbose;
  localStorage.setItem(STORAGE_KEYS.VERBOSE, state.verbose ? '1' : '0');
  updateVerboseButton();
  renderAll();
}

function updateVerboseButton() {
  const btn = document.getElementById('btn-verbose');
  btn.classList.toggle('active', state.verbose);
}

// ─────────── Input ───────────
function updateInput() {
  const input = document.getElementById('input');
  const btn = document.getElementById('btn-send');
  btn.disabled = state.sending || !input.value.trim();
}

function autoResize() {
  const el = document.getElementById('input');
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 200) + 'px';
}

function scrollToBottom() {
  const c = document.getElementById('chat-container');
  c.scrollTop = c.scrollHeight;
}

// ─────────── Events ───────────
function attachEvents() {
  const input = document.getElementById('input');
  const btnSend = document.getElementById('btn-send');

  input.addEventListener('input', () => { autoResize(); updateInput(); });

  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      const text = input.value.trim();
      if (text && !state.sending) {
        input.value = '';
        autoResize();
        updateInput();
        sendMessage(text);
      }
    }
  });

  btnSend.addEventListener('click', () => {
    const text = input.value.trim();
    if (text && !state.sending) {
      input.value = '';
      autoResize();
      updateInput();
      sendMessage(text);
    }
  });

  document.getElementById('btn-new').addEventListener('click', newChat);
  document.getElementById('btn-verbose').addEventListener('click', toggleVerbose);
  document.getElementById('btn-history').addEventListener('click', openHistory);
  document.getElementById('btn-close-history').addEventListener('click', closeHistory);

  // Suggestion chips (empty state)
  document.querySelectorAll('.suggestion').forEach(btn => {
    btn.addEventListener('click', () => {
      const q = btn.dataset.q;
      if (q && !state.sending) {
        sendMessage(q);
        const input = document.getElementById('input');
        input.value = '';
        autoResize();
        updateInput();
      }
    });
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeHistory();
  });
}

// ─────────── Utils ───────────
function escapeHtml(s) {
  if (s === null || s === undefined) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const ICON_EXTERNAL = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>';

// ─────────── Boot ───────────
document.addEventListener('DOMContentLoaded', init);