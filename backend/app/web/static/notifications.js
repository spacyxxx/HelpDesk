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
  const template = view.querySelector('#notice-template');
  const readAll = view.querySelector('#read-all');
  let timer;
  let controller;
  let saving = false;

  function showCount(count) {
    bell.setAttribute('aria-label', `Notificações, ${count} ${count === 1 ? 'não lida' : 'não lidas'}`);
    badge.textContent = count > 99 ? '99+' : String(count);
    badge.hidden = !count;
  }

  function row(item) {
    const li = template.content.firstElementChild.cloneNode(true);
    li.dataset.id = item.id;
    li.classList.toggle('notice-unread', !item.read_at);
    const isSla = item.kind.startsWith('RESPONSE_') || item.kind.startsWith('RESOLUTION_');
    li.querySelector('i').classList.add(isSla ? 'bi-clock' : 'bi-bell');
    li.querySelector('strong').textContent = messages[item.kind];
    if (item.public_id) {
      const link = li.querySelector('.notice-ticket');
      link.textContent = `${item.public_id} · ${item.title}`;
      link.addEventListener('click', () => openDetail(item.public_id));
    } else {
      li.querySelector('p').textContent = 'Chamado indisponível';
    }
    const time = li.querySelector('time');
    time.dateTime = item.created_at;
    time.textContent = date.format(new Date(item.created_at));
    li.querySelector('.notice-status').textContent = item.read_at ? 'Lido' : 'Não lido';
    const button = li.querySelector('.btn');
    if (item.read_at) button.remove();
    else button.addEventListener('click', () => refresh(`/${item.id}/read`));
    return li;
  }

  function render(items) {
    const count = items.filter(item => !item.read_at).length;
    showCount(count);
    const focused = document.activeElement;
    const id = focused.closest('.notice-list li')?.dataset.id;
    summary.textContent = count
      ? `${count} ${count === 1 ? 'aviso não lido' : 'avisos não lidos'}.`
      : 'Todos os avisos foram lidos.';
    readAll.hidden = !count;
    list.replaceChildren(...items.map(row));
    list.hidden = items.length === 0;
    empty.hidden = !list.hidden;
    pane.hidden = false;
    if (id) {
      const current = list.querySelector(`[data-id="${id}"]`);
      const action = focused.matches('.btn') && current?.querySelector('.btn');
      (action || current?.querySelector('.notice-ticket') || heading).focus({ preventScroll: true });
    } else if ((focused === readAll && !count) || focused === retry) {
      heading.focus();
    }
  }

  async function refresh(action) {
    if (saving || (controller && !action)) return;
    controller?.abort();
    saving = Boolean(action);
    controller = new AbortController();
    const { signal } = controller;
    const onlyCount = view.hidden;
    try {
      if (action) {
        const response = await request('/notifications' + action, { method: 'PATCH', signal });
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
      retry.hidden = !pane.hidden;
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
    list.replaceChildren();
  }

  function poll() {
    if (!document.hidden) refresh();
  }

  readAll.addEventListener('click', () => refresh('/read-all'));
  retry.addEventListener('click', () => refresh());

  return {
    start() {
      refresh();
      timer = setInterval(poll, 30000);
      document.addEventListener('visibilitychange', poll);
    },
    show() {
      cancel();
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
