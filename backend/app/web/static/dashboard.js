import { priorityLabels, ticketBadges } from './tickets.js?v=dashboard';
import { eventTitles } from './ticket-history.js?v=dashboard';

const number = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });
const timestamp = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
const calendarDate = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeZone: 'UTC' });

const overviewContent = {
  employee: {
    description: 'Acompanhe os chamados que você abriu e as respostas da equipe de TI.',
    action: ['Abrir chamado', 'plus-lg', 'open'],
    shortcuts: [['Meus chamados', 'inbox', 'tickets']],
  },
  technician: {
    description: 'Consulte a fila disponível e acompanhe os chamados sob sua responsabilidade.',
    action: ['Abrir fila', null, 'tickets'],
    shortcuts: [['Fila de atendimento', 'collection', 'tickets'], ['Atribuídos a mim', 'inbox', 'mine']],
  },
  admin: {
    description: 'Acompanhe o volume de chamados e a atividade da central.',
    action: ['Ver chamados', null, 'tickets'],
    shortcuts: [
      ['Gerenciar usuários', 'people', 'users'], ['Gerenciar categorias', 'tags', 'categories'],
      ['Ver relatórios', 'bar-chart', 'reports'],
    ],
  },
};

function icon(name) {
  const element = document.createElement('i');
  element.className = `bi bi-${name}`;
  element.setAttribute('aria-hidden', 'true');
  return element;
}

function tileIcon(name, tone = 'blue') {
  const tile = document.createElement('span');
  tile.className = `tile-icon tile-${tone}`;
  tile.append(icon(name));
  return tile;
}

function metric(label, value, name, tone, note) {
  const card = document.createElement('div');
  card.className = 'metric';
  const body = document.createElement('div');
  const caption = document.createElement('span');
  caption.className = 'metric-label';
  caption.textContent = label;
  const amount = document.createElement('strong');
  amount.textContent = typeof value === 'number' ? number.format(value) : value;
  body.append(caption, amount);
  if (note) {
    const details = document.createElement('small');
    details.textContent = note;
    body.append(details);
  }
  card.append(tileIcon(name, tone), body);
  return card;
}

function ticketRow(ticket, openDetail, role) {
  const row = document.createElement('tr');
  const identity = document.createElement('th');
  identity.scope = 'row';
  identity.className = 'ticket-identity';
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'ticket-detail-link';
  const code = document.createElement('small');
  code.textContent = ticket.public_id;
  const title = document.createElement('strong');
  title.textContent = ticket.title;
  button.append(code, title);
  row.addEventListener('click', () => openDetail(ticket.public_id));
  identity.append(button);
  row.append(identity);
  const [status, priority] = ticketBadges(ticket);
  const assignee = role === 'employee' ? '—' : ticket.assignee_name ?? 'Sem responsável';
  for (const [label, value] of [['Prioridade', priority], ['Status', status], ['Responsável', assignee]]) {
    const cell = row.insertCell();
    cell.dataset.label = label;
    cell.append(value);
  }
  return row;
}

function activityRow(activity, openDetail) {
  const item = document.createElement('li');
  const symbol = document.createElement('span');
  symbol.className = 'event-icon';
  symbol.append(icon(activity.internal ? 'shield-check' : activity.event_type === 'RESOLVED' ? 'check2-circle' : 'activity'));
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'activity-link';
  button.addEventListener('click', () => openDetail(activity.public_id));
  const title = document.createElement('strong');
  title.className = 'event-title';
  title.textContent = eventTitles[activity.event_type];
  if (activity.internal && activity.event_type !== 'NOTE') {
    const label = document.createElement('span');
    label.className = 'internal-label';
    label.textContent = 'Interno';
    title.append(label);
  }
  const reference = document.createElement('span');
  reference.className = 'event-meta';
  reference.textContent = `${activity.public_id} · ${activity.title}`;
  const meta = document.createElement('span');
  meta.className = 'event-meta';
  const time = document.createElement('time');
  time.dateTime = activity.created_at;
  time.textContent = timestamp.format(new Date(activity.created_at));
  meta.append(`${activity.author_name} · `, time);
  button.append(title, reference, meta);
  item.append(symbol, button);
  return item;
}

function technicianLabel(person, people) {
  return people.some((other) => other.technician_id !== person.technician_id && other.name === person.name)
    ? `${person.name} · #${person.technician_id}`
    : person.name;
}

function reportTable(title, rows) {
  const panel = document.createElement('section');
  panel.className = 'pane';
  const heading = document.createElement('h2');
  heading.className = 'pane-heading';
  heading.textContent = title;
  const details = document.createElement('details');
  details.className = 'pane-body report-table';
  details.open = true;
  const summary = document.createElement('summary');
  summary.textContent = 'Consultar dados';
  const table = document.createElement('table');
  table.className = 'table';
  table.setAttribute('aria-label', title);
  const header = table.createTHead().insertRow();
  for (const label of ['Grupo', 'Chamados']) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = label;
    header.append(cell);
  }
  const body = table.createTBody();
  for (const [label, total] of rows) {
    const row = body.insertRow();
    const group = document.createElement('th');
    group.scope = 'row';
    group.textContent = label;
    row.append(group);
    row.insertCell().textContent = number.format(total);
  }
  details.append(summary, table);
  panel.append(heading, details);
  return panel;
}

export function createDashboard(request, actions) {
  const overview = document.querySelector('#overview-view');
  const overviewMessage = document.querySelector('#overview-message');
  const overviewRetry = document.querySelector('#overview-retry');
  const overviewMetrics = document.querySelector('#overview-metrics');
  const overviewPanels = document.querySelector('#overview-panels');
  const overviewAction = document.querySelector('#overview-action');
  const ticketRows = document.querySelector('#overview-ticket-rows');
  const activity = document.querySelector('#overview-activity');
  const extraActivity = document.querySelector('#overview-activity-extra');
  const moreActivity = document.querySelector('#overview-more-activity');
  const reports = document.querySelector('#reports-view');
  const reportFilters = document.querySelector('#report-filters');
  const reportMetrics = document.querySelector('#report-metrics');
  const reportData = document.querySelector('#report-data');
  const reportEmpty = document.querySelector('#report-empty');
  const reportMessage = document.querySelector('#reports-message');
  const reportRetry = document.querySelector('#reports-retry');
  const reportCategory = reportFilters.elements.category_id;
  const reportTechnician = reportFilters.elements.technician;
  let controller;
  let user;
  let filterOptionsLoaded;

  for (const [value, label] of Object.entries(priorityLabels)) {
    reportFilters.elements.priority.add(new Option(label, value));
  }

  function newSignal() {
    controller?.abort();
    controller = new AbortController();
    return controller.signal;
  }

  async function get(path, signal) {
    const response = await request(path, { signal });
    if (!response.ok) throw new Error('Falha ao consultar indicadores');
    return response.json();
  }

  async function loadOverview() {
    const signal = newSignal();
    overviewMetrics.hidden = overviewPanels.hidden = overviewRetry.hidden = true;
    overviewMessage.textContent = 'Carregando visão geral…';
    overviewMessage.hidden = false;
    try {
      const response = await request('/dashboard/overview', { signal });
      if (signal.aborted) return;
      if (response.status === 404) {
        actions.unavailable();
        return;
      }
      if (!response.ok) throw new Error('Falha ao consultar indicadores');
      const { metrics, recent_tickets: tickets, recent_activity: events } = await response.json();
      if (signal.aborted) return;
      overviewMetrics.replaceChildren(
        metric('Abertos', metrics.opened, 'inbox', 'blue'),
        metric('Em andamento', metrics.in_progress, 'clock', 'amber'),
        metric('Resolvidos hoje', metrics.resolved_today, 'check2-circle', 'green'),
        user.role === 'employee'
          ? metric('Meus chamados', metrics.total, 'ticket-perforated', 'slate')
          : metric('SLA dentro do prazo', '—', 'shield-check', 'slate', 'Aguardando integração do SLA'),
      );
      ticketRows.replaceChildren(...tickets.map((ticket) => ticketRow(ticket, actions.detail, user.role)));
      document.querySelector('#overview-tickets-table').hidden = tickets.length === 0;
      document.querySelector('#overview-tickets-empty').hidden = tickets.length > 0;
      const eventRows = events.map((event) => activityRow(event, actions.detail));
      activity.replaceChildren(...eventRows.slice(0, 4));
      extraActivity.replaceChildren(...eventRows.slice(4));
      moreActivity.open = false;
      moreActivity.hidden = events.length <= 4;
      document.querySelector('#overview-activity-empty').hidden = events.length > 0;
      overviewMessage.hidden = true;
      overviewMetrics.hidden = overviewPanels.hidden = false;
    } catch {
      if (signal.aborted) return;
      overviewMessage.textContent = 'Não foi possível carregar a visão geral.';
      overviewRetry.hidden = false;
    }
  }

  async function loadReportOptions(signal) {
    if (filterOptionsLoaded) return;
    const [categories, users] = await Promise.all([get('/categories', signal), get('/users', signal)]);
    if (signal.aborted) return;
    const technicians = users.filter(({ role }) => role === 'technician')
      .map(({ id, name }) => ({ technician_id: id, name }));
    reportCategory.options.length = 1;
    reportTechnician.options.length = 2;
    for (const { id, name } of categories) reportCategory.add(new Option(name, id));
    for (const person of technicians) {
      reportTechnician.add(new Option(technicianLabel(person, technicians), person.technician_id));
    }
    filterOptionsLoaded = true;
  }

  function renderReports(report) {
    const average = report.mean_resolution_hours;
    reportMetrics.replaceChildren(
      metric('Total de chamados', report.total, 'ticket-perforated', 'blue'),
      metric('Abertos', report.opened, 'inbox', 'blue'),
      metric('Em andamento', report.in_progress, 'clock', 'amber'),
      metric('Resolvidos', report.resolved, 'check2-circle', 'green', 'Inclui chamados fechados'),
      metric('Críticos', report.critical, 'exclamation-circle', 'rose'),
      metric('Tempo médio de resolução', average === null ? '—' : `${number.format(average)} h`, 'clock', 'slate'),
    );
    const byCount = (left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'pt-BR');
    reportData.replaceChildren(...(report.total ? [
      reportTable('Chamados por categoria', report.by_category.map(({ name, total }) => [name, total]).sort(byCount)),
      reportTable('Chamados por prioridade', report.by_priority.map(({ priority, total }) => [priorityLabels[priority], total]).sort(byCount)),
      reportTable('Chamados por técnico', report.by_technician.map((row) => [technicianLabel(row, report.by_technician), row.total]).sort(byCount)),
      reportTable('Aberturas por dia', report.by_day.map(({ day, total }) => [calendarDate.format(new Date(day)), total])),
    ] : []));
    reportMetrics.hidden = false;
    reportData.hidden = report.total === 0;
    reportEmpty.hidden = report.total > 0;
  }

  async function loadReports() {
    const signal = newSignal();
    const query = new URLSearchParams(new FormData(reportFilters));
    for (const [key, value] of [...query]) {
      if (!value) query.delete(key);
    }
    reportMetrics.hidden = reportData.hidden = reportEmpty.hidden = reportRetry.hidden = true;
    reportMessage.textContent = 'Carregando relatórios…';
    reportMessage.hidden = false;
    try {
      const [report] = await Promise.all([get(`/dashboard/reports?${query}`, signal), loadReportOptions(signal)]);
      if (signal.aborted) return;
      renderReports(report);
      reportMessage.hidden = true;
    } catch {
      if (signal.aborted) return;
      controller.abort();
      reportMessage.textContent = 'Não foi possível carregar os relatórios.';
      reportRetry.hidden = false;
    }
  }

  overviewRetry.addEventListener('click', () => {
    document.querySelector('#overview-title').focus();
    loadOverview();
  });
  reportRetry.addEventListener('click', () => {
    document.querySelector('#reports-title').focus();
    loadReports();
  });
  reportFilters.addEventListener('submit', (event) => {
    event.preventDefault();
    loadReports();
  });
  document.querySelector('#clear-report-filters').addEventListener('click', () => {
    reportFilters.reset();
    reportFilters.elements.period.focus();
    loadReports();
  });
  document.querySelector('#overview-all-tickets').addEventListener('click', actions.allTickets);

  function hide() {
    controller?.abort();
    overview.hidden = reports.hidden = true;
  }

  return {
    start(profile) {
      user = profile;
      const config = overviewContent[user.role];
      document.querySelector('#overview-description').textContent = config.description;
      const [label, name, action] = config.action;
      overviewAction.replaceChildren(...(name ? [icon(name), ` ${label}`] : [label]));
      overviewAction.onclick = actions[action];
      const shortcuts = user.role === 'employee' ? [config.action, ...config.shortcuts] : config.shortcuts;
      document.querySelector('#overview-shortcuts').replaceChildren(...shortcuts.map(([label, name, key]) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.append(tileIcon(name), label, icon('chevron-right'));
        button.addEventListener('click', actions[key]);
        return button;
      }));
    },
    showOverview() {
      overview.hidden = false;
      document.querySelector('#overview-title').focus();
      loadOverview();
    },
    showReports() {
      filterOptionsLoaded = false;
      reportFilters.reset();
      reportCategory.options.length = 1;
      reportTechnician.options.length = 2;
      reports.hidden = false;
      document.querySelector('#reports-title').focus();
      loadReports();
    },
    hide,
    stop() {
      hide();
      user = undefined;
      filterOptionsLoaded = false;
      reportFilters.reset();
      reportCategory.options.length = 1;
      reportTechnician.options.length = 2;
      for (const node of [overviewMetrics, ticketRows, activity, extraActivity, reportMetrics, reportData]) {
        node.replaceChildren();
      }
    },
  };
}
