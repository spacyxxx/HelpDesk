import { priorityLabels, statusLabels } from './tickets.js?v=dashboard';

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
  icon.textContent = entry.internal ? '◆' : entry.event_type === 'RESOLVED' ? '✓' : '↻';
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
  body.append(heading, metadata);

  function appendText(value) {
    const text = document.createElement('p');
    text.className = 'event-text prose';
    text.textContent = value;
    body.append(text);
  }

  for (const [field, value] of Object.entries(entry.new_values ?? {})) {
    const next = formatValue(field, value, formatDate, categoryName);
    const label = valueLabels[field];
    if (entry.previous_values) {
      const previous = formatValue(field, entry.previous_values[field], formatDate, categoryName);
      appendText(`${label}: ${previous} → ${next}`);
    } else {
      appendText(`${label}: ${next}`);
    }
  }
  if (entry.content) appendText(entry.content);
  item.append(icon, body);
  return item;
}

export function createTicketHistory(request, formatDate) {
  const entries = document.querySelector('#history-entries');
  const status = document.querySelector('#history-status');
  const retryPanel = document.querySelector('#history-retry-panel');
  let current;
  let controller;

  function showStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  async function refresh() {
    const { path, pageSignal, categoryName } = current;
    controller?.abort();
    controller = new AbortController();
    const signal = AbortSignal.any([pageSignal, controller.signal]);
    entries.replaceChildren();
    entries.hidden = true;
    retryPanel.hidden = true;
    showStatus('Carregando histórico…');
    try {
      const response = await request(path, { signal });
      if (!response.ok) throw new Error('Falha ao consultar histórico');
      const items = await response.json();
      if (signal.aborted) return;
      entries.replaceChildren(...items.map((entry) => makeEntry(entry, formatDate, categoryName)));
      entries.hidden = !items.length;
      showStatus(items.length ? '' : 'Ainda não há eventos visíveis neste chamado.');
    } catch {
      if (signal.aborted) return;
      showStatus('Não foi possível carregar o histórico.');
      retryPanel.hidden = false;
    }
  }

  document.querySelector('#history-retry').addEventListener('click', () => {
    document.querySelector('#history-title').focus();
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
      current = undefined;
      entries.replaceChildren();
      entries.hidden = true;
      retryPanel.hidden = true;
      showStatus('');
    },
  };
}
