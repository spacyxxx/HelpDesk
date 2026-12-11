const PAGE_SIZE = 20;
export const statusLabels = {
  OPEN: 'Aberto',
  IN_PROGRESS: 'Em andamento',
  WAITING_USER: 'Aguardando usuário',
  WAITING_THIRD_PARTY: 'Aguardando terceiro',
  RESOLVED: 'Resolvido',
  CLOSED: 'Fechado',
};
export const priorityLabels = {
  LOW: 'Baixa',
  MEDIUM: 'Média',
  HIGH: 'Alta',
  CRITICAL: 'Crítica',
};
const viewsByRole = {
  employee: [{ title: 'Meus chamados', queue: '' }],
  technician: [
    { title: 'Fila de atendimento', queue: 'available' },
    { title: 'Atribuídos a mim', queue: 'mine' },
  ],
  admin: [{ title: 'Todos os chamados', queue: '' }],
};
const dateFormat = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short' });
const descriptions = {
  'Meus chamados': 'Consulte os chamados abertos por você.',
  'Fila de atendimento': 'Chamados abertos que ainda não têm um técnico responsável.',
  'Atribuídos a mim': 'Chamados sob sua responsabilidade, incluindo atendimentos concluídos.',
  'Todos os chamados': 'Consulte e acompanhe os chamados da central.',
};

function badge(value, labels) {
  const tag = document.createElement('span');
  tag.className = 'badge ticket-badge';
  tag.dataset.value = value;
  tag.textContent = labels[value] ?? value;
  return tag;
}

export function ticketBadges(ticket) {
  return [badge(ticket.status, statusLabels), badge(ticket.priority, priorityLabels)];
}

function ticketRow(ticket, categories, openDetail) {
  const row = document.createElement('tr');
  const identity = document.createElement('th');
  identity.scope = 'row';
  identity.className = 'ticket-identity';
  const code = document.createElement('small');
  code.textContent = ticket.public_id;
  const title = document.createElement('strong');
  title.textContent = ticket.title;
  const link = document.createElement('button');
  link.type = 'button';
  link.className = 'ticket-detail-link';
  link.append(code, title);
  row.addEventListener('click', () => openDetail(ticket.public_id));
  identity.append(link);
  row.append(identity);
  const cells = [
    ['Prioridade', badge(ticket.priority, priorityLabels)],
    ['Status', badge(ticket.status, statusLabels)],
    ['Categoria', categories.get(ticket.category_id) ?? String(ticket.category_id)],
    ['Criado em', dateFormat.format(new Date(ticket.created_at))],
  ];
  for (const [label, value] of cells) {
    const cell = row.insertCell();
    cell.dataset.label = label;
    cell.append(value);
  }
  return row;
}

export function createTicketList(request, onShowList, openDetail) {
  const navigation = document.querySelector('#ticket-navigation');
  const tabs = document.querySelector('#queue-tabs');
  const title = document.querySelector('#ticket-title');
  const description = document.querySelector('#ticket-description');
  const form = document.querySelector('#ticket-filters');
  const globalSearch = document.querySelector('#global-search');
  const globalQuery = document.querySelector('#global-query');
  const category = document.querySelector('#ticket-category');
  const rows = document.querySelector('#ticket-rows');
  const message = document.querySelector('#ticket-message');
  const results = document.querySelector('#ticket-results');
  const pagination = document.querySelector('#ticket-pagination');
  const retry = document.querySelector('#ticket-retry');
  const previous = document.querySelector('#previous-tickets');
  const next = document.querySelector('#next-tickets');

  let categories;
  let controller;
  let queue;
  let offset;
  let filters;

  for (const [name, labels] of Object.entries({ status: statusLabels, priority: priorityLabels })) {
    for (const [value, label] of Object.entries(labels)) {
      form.elements.namedItem(name).add(new Option(label, value));
    }
  }

  async function get(path, signal) {
    const response = await request(path, { signal });
    if (!response.ok) {
      throw new Error('Falha ao consultar chamados');
    }
    return response.json();
  }

  async function load() {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    results.hidden = true;
    pagination.hidden = true;
    retry.hidden = true;
    message.textContent = 'Carregando chamados…';

    const query = new URLSearchParams(filters);
    query.set('limit', PAGE_SIZE + 1);
    query.set('offset', offset);
    if (queue) {
      query.set('queue', queue);
    }
    navigation.querySelector(`[data-queue="${queue}"]`)?.setAttribute('aria-current', 'page');

    try {
      const [tickets, categoryList] = await Promise.all([
        get(`/tickets?${query}`, signal),
        categories ? null : get('/categories', signal),
      ]);
      if (signal.aborted) {
        return;
      }
      if (categoryList) {
        categories = new Map(categoryList.map(({ id, name }) => [id, name]));
        for (const [id, name] of categories) {
          category.add(new Option(name, id));
        }
      }

      const visibleTickets = tickets.slice(0, PAGE_SIZE);
      rows.replaceChildren(...visibleTickets.map((ticket) => ticketRow(ticket, categories, openDetail)));
      previous.disabled = offset === 0;
      next.disabled = tickets.length <= PAGE_SIZE;
      results.hidden = visibleTickets.length === 0;
      pagination.hidden = visibleTickets.length === 0 && offset === 0;
      message.textContent = visibleTickets.length
        ? `Chamados ${offset + 1} a ${offset + visibleTickets.length}`
        : filters.size ? 'Nenhum chamado encontrado com esses filtros.' : 'Nenhum chamado nesta lista.';
    } catch {
      if (!signal.aborted) {
        controller.abort();
        message.textContent = 'Não foi possível carregar os chamados.';
        retry.hidden = false;
      }
    }
  }

  function applyFilters() {
    filters = new URLSearchParams();
    for (const [name, value] of new FormData(form)) {
      const trimmed = value.trim();
      if (trimmed) {
        filters.set(name, trimmed);
      }
    }
    offset = 0;
    load();
  }

  function selectView(view) {
    onShowList();
    queue = view.queue;
    title.textContent = view.title;
    description.textContent = descriptions[view.title];
    for (const button of [...navigation.children, ...tabs.children]) {
      if (button.dataset.queue === queue) {
        button.setAttribute('aria-current', 'page');
      } else {
        button.removeAttribute('aria-current');
      }
    }
    title.focus();
    form.reset();
    globalSearch.reset();
    applyFilters();
  }

  function viewButton(view, label, className) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.dataset.queue = view.queue;
    button.textContent = label;
    button.addEventListener('click', () => selectView(view));
    return button;
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    applyFilters();
  });
  globalSearch.addEventListener('submit', (event) => {
    event.preventDefault();
    onShowList();
    title.focus();
    form.elements.namedItem('q').value = globalQuery.value;
    applyFilters();
  });
  document.querySelector('#clear-ticket-filters').addEventListener('click', () => {
    form.reset();
    globalSearch.reset();
    applyFilters();
  });
  function loadFromControl(change = 0) {
    offset += change;
    load();
    message.focus();
  }

  retry.addEventListener('click', () => loadFromControl());
  previous.addEventListener('click', () => loadFromControl(-PAGE_SIZE));
  next.addEventListener('click', () => loadFromControl(PAGE_SIZE));

  return {
    start(role) {
      const views = viewsByRole[role];
      navigation.replaceChildren(...views.map((view) => viewButton(view, view.title, 'nav-link')));
      tabs.hidden = role !== 'technician';
      tabs.replaceChildren(...(tabs.hidden ? [] : views.map((view) =>
        viewButton(view, view.queue === 'available' ? 'Disponíveis' : view.title, 'queue-tab')
      )));
      selectView(views[0]);
    },
    resume() {
      onShowList();
      title.focus();
      load();
    },
    invalidateCategories() {
      categories = undefined;
      category.options.length = 1;
    },
    stop() {
      controller?.abort();
      categories = undefined;
      category.options.length = 1;
      rows.replaceChildren();
    },
  };
}
