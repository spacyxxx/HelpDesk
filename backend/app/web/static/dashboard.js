import { badge, priorityLabels, ticketBadges, watchSla } from './tickets.js?v=sla';
import { eventTitles } from './ticket-history.js?v=sla';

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
    description: 'Acompanhe o volume de chamados, os prazos e a atividade da central.',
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

function slaMetric({ on_time, active, percentage }, openDeadlines) {
  const value = percentage === null ? '—' : `${percentage}%`;
  const note = `${on_time} de ${active} ativos, com ambos os marcos dentro do prazo`;
  const card = metric('SLA dentro do prazo', value, 'shield-check', 'slate', note);
  card.classList.add('sla-metric');
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'sla-deadlines';
  button.setAttribute('aria-haspopup', 'dialog');
  button.setAttribute('aria-controls', 'sla-dialog');
  button.append(icon('exclamation-triangle-fill'), 'Prazos');
  button.addEventListener('click', openDeadlines);
  card.append(button);
  return card;
}

function duration(minutes) {
  return minutes % 60 ? `${minutes}\u00a0min` : `${minutes / 60}\u00a0h`;
}

function deadlineRow({ priority, first_response_minutes, resolution_minutes }) {
  const row = document.createElement('tr');
  const label = document.createElement('th');
  label.scope = 'row';
  label.append(badge(priority, priorityLabels));
  row.append(label);
  row.insertCell().textContent = duration(first_response_minutes);
  row.insertCell().textContent = duration(resolution_minutes);
  return row;
}

function policyRow({ priority, first_response_minutes, resolution_minutes }) {
  const row = document.createElement('div');
  const term = document.createElement('dt');
  term.append(badge(priority, priorityLabels));
  const response = document.createElement('dd');
  response.textContent = `Primeira resposta · ${duration(first_response_minutes)}`;
  const resolution = document.createElement('dd');
  resolution.textContent = `Resolução · ${duration(resolution_minutes)}`;
  row.append(term, response, resolution);
  return row;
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
  if (person.technician_id === null) return person.name;
  return people.some((other) => other.technician_id !== person.technician_id && other.name === person.name)
    ? `${person.name} · #${person.technician_id}`
    : person.name;
}

function reportFigures(report) {
  const byCount = (left, right) => right[1] - left[1] || left[0].localeCompare(right[0], 'pt-BR');
  return [
    {
      id: 'categories', title: 'Chamados por categoria', column: 'Categoria', type: 'bar',
      rows: report.by_category.map(({ name, total }) => [name, total]).sort(byCount),
    },
    {
      id: 'priorities', title: 'Chamados por prioridade', column: 'Prioridade', type: 'doughnut',
      rows: report.by_priority.map(({ priority, total }) => [priorityLabels[priority], total]).sort(byCount),
    },
    {
      id: 'technicians', title: 'Chamados por técnico', column: 'Técnico', type: 'bar',
      rows: report.by_technician.map((row) => [technicianLabel(row, report.by_technician), row.total]).sort(byCount),
    },
    {
      id: 'evolution', title: 'Aberturas por dia', column: 'Data', type: 'line',
      rows: report.by_day.map(({ day, total }) => [calendarDate.format(new Date(day)), total]),
    },
  ];
}

function reportTable({ id, title, column, rows }) {
  const details = document.createElement('details');
  details.className = 'chart-data';
  const summary = document.createElement('summary');
  summary.textContent = 'Consultar dados';
  summary.setAttribute('aria-label', `Consultar dados de ${title.toLocaleLowerCase('pt-BR')}`);
  details.append(summary);
  const viewport = document.createElement('div');
  viewport.className = 'chart-table-scroll';
  viewport.tabIndex = 0;
  viewport.setAttribute('role', 'region');
  viewport.setAttribute('aria-label', title);
  const table = document.createElement('table');
  table.className = 'table';
  table.setAttribute('aria-label', title);
  const header = table.createTHead().insertRow();
  for (const label of [column, 'Chamados']) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = label;
    header.append(cell);
  }
  const body = table.createTBody();
  const emptyDays = [];
  for (const [label, total] of rows) {
    const row = body.insertRow();
    if (id === 'evolution' && total === 0) emptyDays.push(row);
    const group = document.createElement('th');
    group.scope = 'row';
    group.textContent = label;
    row.append(group);
    row.insertCell().textContent = number.format(total);
  }
  if (emptyDays.length) {
    const count = document.createElement('span');
    count.className = 'chart-day-count';
    summary.append(count);
    const label = document.createElement('label');
    label.className = 'chart-day-filter';
    const includeEmpty = document.createElement('input');
    includeEmpty.type = 'checkbox';
    label.append(includeEmpty, 'Incluir dias sem chamados');
    details.append(label);

    function updateDays() {
      for (const day of emptyDays) day.hidden = !includeEmpty.checked;
      count.textContent = includeEmpty.checked
        ? `${rows.length} dias`
        : `${rows.length - emptyDays.length} de ${rows.length} dias`;
      viewport.scrollTop = 0;
    }
    includeEmpty.addEventListener('change', updateDays);
    updateDays();
  }
  viewport.append(table);
  details.append(viewport);
  return details;
}

function reportPanel(figure) {
  const panel = document.createElement('section');
  panel.className = 'pane';
  const heading = document.createElement('h2');
  heading.className = 'pane-heading';
  heading.textContent = figure.title;
  const content = document.createElement('div');
  content.className = 'pane-body chart-body';
  const frame = document.createElement('div');
  frame.className = 'chart-frame';
  const canvas = document.createElement('canvas');
  canvas.id = `chart-${figure.id}`;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', figure.title);
  frame.append(canvas);
  content.append(frame, reportTable(figure));
  panel.append(heading, content);
  return panel;
}

export function createDashboard(request, actions) {
  const overview = document.querySelector('#overview-view');
  const overviewMessage = document.querySelector('#overview-message');
  const overviewRetry = document.querySelector('#overview-retry');
  const overviewMetrics = document.querySelector('#overview-metrics');
  const slaDialog = document.querySelector('#sla-dialog');
  const deadlineRows = slaDialog.querySelector('tbody');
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
  const reportPolicy = document.querySelector('#report-policy');
  const policyList = reportPolicy.querySelector('.policy-list');
  const reportMessage = document.querySelector('#reports-message');
  const reportRetry = document.querySelector('#reports-retry');
  const reportCategory = reportFilters.elements.category_id;
  const reportTechnician = reportFilters.elements.technician;
  const charts = [];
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

  function renderOverviewMetrics({ metrics, sla_policies }) {
    const restoreFocus = overviewMetrics.contains(document.activeElement);
    overviewMetrics.replaceChildren(
      metric('Abertos', metrics.opened, 'inbox', 'blue'),
      metric('Em andamento', metrics.in_progress, 'clock', 'amber'),
      metric('Resolvidos hoje', metrics.resolved_today, 'check2-circle', 'green'),
      metrics.sla
        ? slaMetric(metrics.sla, () => {
            deadlineRows.replaceChildren(...sla_policies.map(deadlineRow));
            slaDialog.showModal();
          })
        : metric('Meus chamados', metrics.total, 'ticket-perforated', 'slate'),
    );
    if (restoreFocus) overviewMetrics.querySelector('.sla-deadlines')?.focus({ preventScroll: true });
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
      const data = await response.json();
      if (signal.aborted) return;
      const { metrics, recent_tickets: tickets, recent_activity: events } = data;
      renderOverviewMetrics(data);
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
      if (metrics.sla) {
        watchSla(signal, async () => {
          const current = await get('/dashboard/overview', signal);
          if (signal.aborted) return false;
          renderOverviewMetrics(current);
          return Boolean(current.metrics.sla);
        });
      }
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

  function destroyCharts() {
    for (const chart of charts) chart.destroy();
    charts.length = 0;
  }

  async function renderReports(report, signal) {
    const average = report.mean_resolution_hours;
    reportMetrics.replaceChildren(
      metric('Total de chamados', report.total, 'ticket-perforated', 'blue'),
      metric('Abertos', report.opened, 'inbox', 'blue'),
      metric('Em andamento', report.in_progress, 'clock', 'amber'),
      metric('Resolvidos', report.resolved, 'check2-circle', 'green', 'Inclui chamados fechados'),
      metric('Críticos', report.critical, 'exclamation-circle', 'rose'),
      metric('Tempo médio de resolução', average === null ? '—' : `${number.format(average)} h`, 'clock', 'slate'),
    );
    reportMetrics.hidden = false;
    reportData.hidden = report.total === 0;
    reportEmpty.hidden = report.total > 0;
    policyList.replaceChildren(...report.sla_policies.map(policyRow));
    reportPolicy.hidden = false;
    reportMessage.hidden = true;
    if (!report.total) return;

    const figures = reportFigures(report);
    reportData.replaceChildren(...figures.map(reportPanel));
    try {
      const { createReportChart } = await import('./report-charts.js?v=1');
      if (signal.aborted) return;
      for (const { id, type, rows } of figures) {
        const canvas = reportData.querySelector(`#chart-${id}`);
        charts.push(createReportChart(canvas, type, rows));
      }
    } catch {
      if (signal.aborted) return;
      destroyCharts();
      for (const frame of reportData.querySelectorAll('.chart-frame')) frame.hidden = true;
      for (const table of reportData.querySelectorAll('details')) table.open = true;
    }
  }

  async function loadReports() {
    const signal = newSignal();
    destroyCharts();
    reportData.replaceChildren();
    const query = new URLSearchParams(new FormData(reportFilters));
    for (const [key, value] of [...query]) {
      if (!value) query.delete(key);
    }
    reportMetrics.hidden = reportData.hidden = reportEmpty.hidden = reportRetry.hidden = true;
    reportPolicy.hidden = true;
    reportMessage.textContent = 'Carregando relatórios…';
    reportMessage.hidden = false;
    try {
      const [report] = await Promise.all([get(`/dashboard/reports?${query}`, signal), loadReportOptions(signal)]);
      if (signal.aborted) return;
      await renderReports(report, signal);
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
    slaDialog.close();
    deadlineRows.replaceChildren();
    destroyCharts();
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
      policyList.replaceChildren();
      reportPolicy.hidden = true;
      for (const node of [overviewMetrics, ticketRows, activity, extraActivity, reportMetrics, reportData]) {
        node.replaceChildren();
      }
    },
  };
}
