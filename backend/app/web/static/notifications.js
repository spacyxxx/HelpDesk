const messages = {
  CREATED: 'Chamado aberto',
  ASSIGNED: 'Chamado atribuído',
  REASSIGNED: 'Chamado reatribuído',
  STATUS_CHANGED: 'Status alterado',
  COMMENT: 'Comentário publicado',
  RESOLVED: 'Chamado resolvido',
  REOPENED: 'Chamado reaberto',
  RESPONSE_AT_RISK: 'SLA próximo do vencimento · Primeira resposta',
  RESPONSE_BREACHED: 'SLA violado · Primeira resposta',
  RESOLUTION_AT_RISK: 'SLA próximo do vencimento · Resolução',
  RESOLUTION_BREACHED: 'SLA violado · Resolução',
};
const date = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' });

export function createNotifications(request, openDetail) {
  const bell = document.querySelector('#notification-bell');
  const badge = bell.querySelector('.bell-count');
  const view = document.querySelector('#notifications-view');
  const heading = view.querySelector('h1');
  const summary = view.querySelector('#notification-summary');
  const error = view.querySelector('#notification-error');
  const retry = view.querySelector('#notification-retry');
  const pane = view.querySelector('.pane');
  const empty = view.querySelector('#notifications-empty');
  const list = view.querySelector('.notice-list');
  const tabs = view.querySelectorAll('.inbox-tabs button');
  const total = view.querySelector('#unread-total');
  let read = false;
  let items = [];
  const readAll = view.querySelector('#read-all');
  let timer;
  let controller;
  let saving = false;

  function showCount(count) {
    bell.setAttribute('aria-label', `Notificações, ${count} ${count === 1 ? 'não lida' : 'não lidas'}`);
    badge.textContent = count > 99 ? '99+' : String(count);
    badge.hidden = !count;
  }

  function element(tag, className, text = '') {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
  }

  function check(rows, label) {
    const button = element('button', 'inbox-check');
    const hint = rows.length > 1 ? 'Marcar grupo como lido' : 'Marcar como lida';
    button.type = 'button';
    button.setAttribute('aria-label', hint + ', ' + label);
    button.dataset.focus = 'check-' + rows[0].id;
    const tooltip = element('span', '', hint);
    tooltip.setAttribute('aria-hidden', 'true');
    button.append(element('i', 'bi bi-check2'), tooltip);
    button.addEventListener('keydown', event => {
      if (event.key === 'Escape') tooltip.hidden = true;
    });
    button.addEventListener('blur', () => { tooltip.hidden = false; });
    button.addEventListener('pointerleave', () => { tooltip.hidden = false; });
    button.addEventListener('click', () => refresh(rows.map(item => '/' + item.id + '/read')));
    return button;
  }

  function row(key, rows, expanded) {
    const first = rows[0];
    const late = rows.filter(item => item.kind.endsWith('_BREACHED'));
    const soon = rows.filter(item => item.kind.endsWith('_AT_RISK'));
    const alerts = late.length ? late : soon;
    const icon = late.length ? 'late bi-exclamation-triangle' : soon.length ? 'soon bi-clock' : 'bi-bell';
    const group = element('article', read ? 'inbox-row' : 'inbox-row pending');
    const copy = element('div', 'inbox-copy');
    const title = element('h2', '');
    if (first.public_id) {
      const link = element('button', 'notice-ticket', first.title);
      link.type = 'button';
      link.dataset.focus = 'ticket-' + key;
      link.addEventListener('click', () => openDetail(first.public_id));
      title.append(link);
    } else {
      title.textContent = 'Chamado indisponível';
    }
    const description = alerts.length
      ? (late.length ? 'SLA violado' : 'SLA próximo do vencimento') + ' · ' +
        [...new Set(alerts.map(item => messages[item.kind].split(' · ')[1]))].join(' e ')
      : messages[first.kind];
    copy.append(title, element('p', '', (first.public_id ? first.public_id + ' · ' : '') + description));
    const time = element('time', '', date.format(new Date(first.created_at)));
    time.dateTime = first.created_at;
    group.append(element('i', 'bi inbox-icon ' + icon), copy, time);
    if (!read) group.append(check(rows, title.textContent));
    if (rows.length > 1) {
      const details = element('details', 'inbox-events');
      details.dataset.group = key;
      details.open = expanded.has(key);
      const toggle = element('summary', '', rows.length + ' avisos');
      toggle.dataset.focus = 'expand-' + key;
      toggle.append(element('i', 'bi bi-chevron-down'));
      details.append(toggle);
      for (const item of rows) {
        const event = element('div', '');
        const text = element('span', '', messages[item.kind]);
        text.append(element('small', '', date.format(new Date(item.created_at))));
        event.append(text);
        if (!read) {
          const single = check([item], messages[item.kind]);
          single.dataset.focus = 'single-' + item.id;
          event.append(single);
        }
        details.append(event);
      }
      group.append(details);
    }
    return group;
  }

  function render(data) {
    items = data;
    const count = items.filter(item => !item.read_at).length;
    showCount(count);
    total.textContent = count;
    summary.textContent = count ? count + (count === 1 ? ' aviso não lido.' : ' avisos não lidos.') : 'Todos os avisos foram lidos.';
    readAll.hidden = read || !count;
    tabs.forEach((tab, index) => tab.setAttribute('aria-pressed', String(Boolean(index) === read)));
    const focused = document.activeElement;
    const expanded = new Set([...list.querySelectorAll('details[open]')].map(node => node.dataset.group));
    const groups = new Map();
    for (const item of items) {
      if (Boolean(item.read_at) !== read) continue;
      // Avisos sem acesso não expõem o chamado nem são agrupados entre si.
      const key = item.public_id || 'unavailable-' + item.id;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    list.replaceChildren(...Array.from(groups, ([key, rows]) => row(key, rows, expanded)));
    list.hidden = groups.size === 0;
    empty.hidden = !list.hidden;
    empty.textContent = read ? 'Nenhum aviso lido.' : 'Nenhum aviso pendente.';
    pane.hidden = false;
    if (focused.dataset.focus || (focused === readAll && !count) || focused === retry) {
      const next = [...list.querySelectorAll('[data-focus]')].find(node => node.dataset.focus === focused.dataset.focus);
      if (next) next.focus({ preventScroll: true });
      else tabs[Number(read)].focus();
    }
  }

  tabs.forEach((tab, index) => tab.addEventListener('click', () => {
    read = Boolean(index);
    render(items);
  }));

  async function refresh(action) {
    if (saving || (controller && !action)) return;
    controller?.abort();
    saving = Boolean(action);
    controller = new AbortController();
    const { signal } = controller;
    const onlyCount = view.hidden;
    try {
      for (const path of action || []) {
        const response = await request('/notifications' + path, { method: 'PATCH', signal });
        if (!response.ok) throw new Error();
        if (signal.aborted) return;
      }
      const response = await request(onlyCount ? '/notifications/unread-count' : '/notifications', { signal });
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (signal.aborted) return;
      if (onlyCount) showCount(data.unread);
      else {
        render(data);
        error.hidden = retry.hidden = true;
      }
    } catch {
      if (signal.aborted || onlyCount) return;
      summary.textContent = '';
      error.textContent = action ? 'Não foi possível confirmar a leitura. Atualize os avisos.'
        : 'Não foi possível carregar os avisos.';
      error.hidden = false;
      retry.hidden = false;
    } finally {
      if (!signal.aborted) {
        controller = undefined;
        saving = false;
      }
    }
  }

  function cancel() {
    controller?.abort();
    controller = undefined;
    saving = false;
  }

  function hide() {
    if (view.hidden) return;
    cancel();
    view.hidden = pane.hidden = readAll.hidden = retry.hidden = error.hidden = true;
    read = false;
    items = [];
    list.replaceChildren();
  }

  function poll() {
    if (!document.hidden) refresh();
  }

  readAll.addEventListener('click', () => refresh(['/read-all']));
  retry.addEventListener('click', () => refresh());

  return {
    start() {
      refresh();
      timer = setInterval(poll, 30000);
      document.addEventListener('visibilitychange', poll);
    },
    get showingRead() { return read; },
    show(showRead = false) {
      cancel();
      read = showRead;
      view.hidden = false;
      summary.textContent = 'Carregando avisos…';
      heading.focus();
      refresh();
    },
    hide,
    stop() {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', poll);
      cancel();
      hide();
      showCount(0);
      summary.textContent = '';
    },
  };
}
