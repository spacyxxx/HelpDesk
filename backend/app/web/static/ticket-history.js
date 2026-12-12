import { priorityLabels, statusLabels } from './tickets.js?v=sla';

const PAGE_SIZE = 3;

export const eventTitles = {
  CREATED: 'Chamado aberto',
  ASSIGNED: 'Chamado atribuído',
  REASSIGNED: 'Chamado reatribuído',
  PRIORITY_CHANGED: 'Prioridade alterada',
  DIAGNOSIS_CHANGED: 'Diagnóstico registrado',
  STATUS_CHANGED: 'Status alterado',
  RESOLVED: 'Chamado resolvido',
  REOPENED: 'Chamado reaberto',
  COMMENT: 'Comentário publicado',
  NOTE: 'Nota interna',
};

const valueLabels = {
  category_id: 'Categoria',
  assignee_id: 'Responsável',
  priority: 'Prioridade',
  status: 'Status',
  first_response_at: 'Primeira resposta',
  resolved_at: 'Data de resolução',
  diagnosis: 'Diagnóstico',
  solution: 'Solução',
};

function formatValue(field, value, formatDate, categoryName) {
  if (field === 'assignee_id') return value == null ? 'Sem responsável' : `Técnico #${value}`;
  if (value == null) return '—';
  if (field === 'priority') return priorityLabels[value] ?? value;
  if (field === 'status') return statusLabels[value] ?? value;
  if (field === 'category_id') return categoryName;
  if (field === 'first_response_at' || field === 'resolved_at') return formatDate(value);
  return String(value);
}

function makeEntry(entry, formatDate, categoryName) {
  const item = document.createElement('li');
  const icon = document.createElement('span');
  icon.className = 'event-icon';
  icon.setAttribute('aria-hidden', 'true');
  const glyph = document.createElement('i');
  glyph.className = entry.internal ? 'bi bi-shield-lock'
    : entry.event_type === 'RESOLVED' ? 'bi bi-check-circle' : 'bi bi-clock-history';
  icon.append(glyph);
  const body = document.createElement('div');
  const heading = document.createElement('div');
  heading.className = 'event-title';
  const title = document.createElement('strong');
  title.textContent = eventTitles[entry.event_type];
  heading.append(title);
  if (entry.internal && entry.event_type !== 'NOTE') {
    const label = document.createElement('span');
    label.className = 'internal-label';
    label.textContent = 'Interno';
    heading.append(label);
  }
  const metadata = document.createElement('div');
  metadata.className = 'event-meta';
  const time = document.createElement('time');
  time.dateTime = entry.created_at;
  time.textContent = formatDate(entry.created_at);
  metadata.append(`${entry.author_name} · `, time);
  const header = document.createElement('div');
  header.className = 'event-header';
  header.append(heading, metadata);
  body.append(header);

  const extra = [];
  function appendText(parent, value) {
    const text = document.createElement('p');
    text.className = 'event-text prose';
    text.textContent = value;
    parent.append(text);
  }

  for (const [field, value] of Object.entries(entry.new_values ?? {})) {
    const next = formatValue(field, value, formatDate, categoryName);
    const previous = entry.previous_values
      ? formatValue(field, entry.previous_values[field], formatDate, categoryName)
      : null;
    const change = previous === null ? next : `${previous} → ${next}`;
    if (previous !== null && ['priority', 'status', 'assignee_id'].includes(field)) {
      appendText(body, change);
    } else {
      extra.push(`${valueLabels[field]}: ${change}`);
    }
  }
  if (entry.content) extra.push(entry.content);
  if (extra.length) {
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = entry.content ? 'Mensagem' : 'Detalhes';
    const values = document.createElement('div');
    for (const text of extra) appendText(values, text);
    details.append(summary, values);
    body.append(details);
  }
  item.append(icon, body);
  return item;
}

export function createTicketHistory(request, formatDate) {
  const entries = document.querySelector('#history-entries');
  const status = document.querySelector('#history-status');
  const retryPanel = document.querySelector('#history-retry-panel');
  const toggle = document.querySelector('#history-toggle');
  const body = document.querySelector('#history-body');
  const pagination = document.querySelector('#history-pagination');
  const range = document.querySelector('#history-range');
  const previous = document.querySelector('#history-previous');
  const next = document.querySelector('#history-next');
  let current;
  let controller;
  let items = [];
  let offset = 0;

  function expand(open) {
    body.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  }

  function renderPage(start) {
    offset = start;
    const page = items.slice(offset, offset + PAGE_SIZE);
    entries.replaceChildren(...page.map(entry => makeEntry(entry, formatDate, current.categoryName)));
    entries.hidden = !page.length;
    pagination.hidden = items.length <= PAGE_SIZE;
    const end = offset + page.length;
    range.textContent = pagination.hidden ? '' : `${offset + 1}–${end} de ${items.length}`;
    previous.disabled = offset === 0;
    next.disabled = end >= items.length;
  }

  toggle.addEventListener('click', () => expand(body.hidden));
  previous.addEventListener('click', () => {
    renderPage(offset - PAGE_SIZE);
    if (previous.disabled) next.focus({ preventScroll: true });
  });
  next.addEventListener('click', () => {
    renderPage(offset + PAGE_SIZE);
    if (next.disabled) previous.focus({ preventScroll: true });
  });

  function showStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  async function refresh() {
    const { path, pageSignal } = current;
    controller?.abort();
    controller = new AbortController();
    const signal = AbortSignal.any([pageSignal, controller.signal]);
    retryPanel.hidden = true;
    if (!items.length) showStatus('Carregando histórico…');
    try {
      const response = await request(path, { signal });
      if (!response.ok) throw new Error('Falha ao consultar histórico');
      const data = await response.json();
      if (signal.aborted) return;
      items = data;
      renderPage(0);
      showStatus(items.length ? '' : 'Ainda não há eventos visíveis neste chamado.');
    } catch {
      if (signal.aborted) return;
      items = [];
      renderPage(0);
      showStatus('Não foi possível carregar o histórico.');
      retryPanel.hidden = false;
    }
  }

  document.querySelector('#history-retry').addEventListener('click', () => {
    toggle.focus();
    refresh();
  });

  return {
    refresh,
    show(ticket, categoryName, pageSignal) {
      current = {
        path: `/tickets/${encodeURIComponent(ticket.public_id)}/history`,
        categoryName,
        pageSignal,
      };
      refresh();
    },
    reset() {
      controller?.abort();
      items = [];
      renderPage(0);
      current = undefined;
      expand(true);
      retryPanel.hidden = true;
      showStatus('');
    },
  };
}
