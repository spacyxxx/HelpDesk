import { badge, ticketBadges, watchSla } from './tickets.js?v=sla';
import { renderTicketActions } from './ticket-actions.js?v=sla';
import { createTicketDiscussion } from './ticket-discussion.js?v=history';
import { createTicketHistory } from './ticket-history.js?v=sla';

const dateTimeFormat = new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
});
const slaLabels = {
  ON_TIME: 'Dentro do prazo',
  AT_RISK: 'Próximo do vencimento',
  BREACHED: 'Violado',
};

function formatDate(value) {
  return value ? dateTimeFormat.format(new Date(value)) : '—';
}

function renderMilestone(container, label, milestone, done) {
  const title = document.createElement('strong');
  title.textContent = label;
  const deadline = document.createElement('span');
  deadline.textContent = `Limite em ${formatDate(milestone.due_at)}`;
  container.replaceChildren(title, deadline);
  if (done) {
    const completed = document.createElement('span');
    completed.textContent = `Registrado em ${formatDate(done)}`;
    container.append(completed);
  }
  container.append(badge(milestone.state, slaLabels));
}

function fact(label, value) {
  const row = document.createElement('div');
  const term = document.createElement('dt');
  const description = document.createElement('dd');
  term.textContent = label;
  description.textContent = value;
  row.append(term, description);
  return row;
}

export function createTicketPages(request, dialog, backToList) {
  const opening = document.querySelector('#ticket-opening');
  const openingTitle = document.querySelector('#opening-title');
  const form = document.querySelector('#ticket-opening-form');
  const selection = document.querySelector('#opening-category');
  const send = document.querySelector('#send-ticket');
  const openingError = document.querySelector('#opening-error');
  const detail = document.querySelector('#ticket-detail');
  const detailTitle = document.querySelector('#detail-title');
  const detailCode = document.querySelector('#detail-code');
  const detailCategory = document.querySelector('#detail-category');
  const detailBadges = document.querySelector('#detail-badges');
  const detailMessage = document.querySelector('#detail-message');
  const detailContent = document.querySelector('#detail-content');
  const detailDescription = document.querySelector('#detail-description');
  const detailFacts = document.querySelector('#detail-facts');
  const slaPanel = document.querySelector('#detail-sla');
  const slaState = document.querySelector('#sla-state');
  const slaResponse = document.querySelector('#sla-response');
  const slaResolution = document.querySelector('#sla-resolution');
  const openButtons = document.querySelectorAll('[data-open-ticket]');
  const history = createTicketHistory(request, formatDate);
  const discussion = createTicketDiscussion(request, formatDate, history.refresh);
  let profile;
  let controller;

  function hide() {
    controller?.abort();
    discussion.reset();
    history.reset();
    slaPanel.hidden = true;
    slaPanel.querySelector('details').open = false;
    slaState.replaceChildren();
    slaResponse.replaceChildren();
    slaResolution.replaceChildren();
    opening.hidden = true;
    detail.hidden = true;
  }

  function show(page, heading) {
    hide();
    controller = new AbortController();
    page.hidden = false;
    heading.focus();
    return controller.signal;
  }

  function showFormError(message) {
    openingError.textContent = message;
    openingError.hidden = false;
  }

  async function getCategories(signal) {
    const response = await request('/categories', { signal });
    if (!response.ok) {
      throw new Error('Falha ao consultar categorias');
    }
    return response.json();
  }

  async function openForm() {
    if (profile.role !== 'employee') {
      return;
    }
    form.reset();
    selection.options.length = 1;
    selection.disabled = true;
    openingError.hidden = true;
    send.disabled = true;
    send.textContent = 'Abrir chamado';
    document.querySelector('#opening-user').textContent = profile.name;
    const signal = show(opening, openingTitle);
    try {
      const categories = await getCategories(signal);
      if (signal.aborted) {
        return;
      }
      for (const { id, name } of categories) {
        selection.add(new Option(name, id));
      }
      selection.disabled = !categories.length;
      send.disabled = !categories.length;
      if (!categories.length) {
        showFormError('Nenhuma categoria está disponível. Solicite o cadastro de uma categoria.');
      }
    } catch {
      if (!signal.aborted) {
        showFormError('Não foi possível carregar as categorias. Volte à lista e tente novamente.');
      }
    }
  }

  function renderDetail(ticket, categoryName) {
    detailTitle.textContent = ticket.title;
    detailCode.textContent = ticket.public_id;
    detailCategory.textContent = ` · ${categoryName}`;
    detailBadges.replaceChildren(...ticketBadges(ticket));
    detailDescription.textContent = ticket.description;
    for (const field of ['solution', 'diagnosis']) {
      document.querySelector(`#detail-${field}-pane`).hidden = !ticket[field];
      document.querySelector(`#detail-${field}`).textContent = ticket[field] ?? '';
    }

    const items = [fact('Código', ticket.public_id)];
    if (profile.role === 'employee') {
      items.push(fact('Solicitante', profile.name));
    }
    if ('assignee_id' in ticket) {
      items.push(fact('Responsável', ticket.assignee_id === profile.id
        ? profile.name
        : ticket.assignee_id == null ? 'Sem responsável' : `Técnico #${ticket.assignee_id}`));
    }
    items.push(
      fact('Categoria', categoryName),
      fact('Criado em', formatDate(ticket.created_at)),
      fact('Última atualização', formatDate(ticket.updated_at)),
      fact('Primeira resposta', formatDate(ticket.first_response_at)),
      fact('Resolvido em', formatDate(ticket.resolved_at)),
    );
    detailFacts.replaceChildren(...items);
    if (ticket.sla) renderSla(ticket);
    detailContent.hidden = false;
  }

  function renderSla(ticket) {
    const { state, first_response, resolution } = ticket.sla;
    slaState.replaceChildren(badge(state, slaLabels));
    renderMilestone(slaResponse, 'Primeira resposta', first_response, ticket.first_response_at);
    renderMilestone(slaResolution, 'Resolução', resolution, ticket.resolved_at);
    slaPanel.hidden = false;
  }

  async function openDetail(publicId, success = '') {
    detailTitle.textContent = 'Detalhes do chamado';
    detailContent.hidden = true;
    detailCode.textContent = '';
    detailCategory.textContent = '';
    detailBadges.replaceChildren();
    detailMessage.hidden = false;
    detailMessage.className = 'alert alert-light';
    detailMessage.textContent = 'Carregando chamado…';
    const signal = show(detail, detailTitle);
    const path = `/tickets/${encodeURIComponent(publicId)}`;
    try {
      const response = await request(path, { signal });
      if (signal.aborted) {
        return;
      }
      if (response.status === 404) {
        detailTitle.textContent = 'Chamado indisponível';
        detailMessage.textContent = 'O chamado solicitado está indisponível.';
        return;
      }
      if (!response.ok) {
        throw new Error('Falha ao consultar chamado');
      }
      const [ticket, categories] = await Promise.all([response.json(), getCategories(signal)]);
      if (signal.aborted) {
        return;
      }
      const categoryName = categories.find(({ id }) => id === ticket.category_id)?.name ?? '—';
      renderDetail(ticket, categoryName);
      history.show(ticket, categoryName, signal);
      discussion.show(ticket, profile, signal);
      const actionOptions = {
        request,
        dialog,
        signal,
        onSuccess: () => openDetail(publicId, 'Chamado atualizado com sucesso.'),
        onError(message) {
          detailMessage.hidden = false;
          detailMessage.className = 'alert alert-danger';
          detailMessage.textContent = message;
        },
      };
      renderTicketActions(ticket, profile, actionOptions);
      detailMessage.hidden = !success;
      detailMessage.className = 'alert alert-success';
      detailMessage.textContent = success;
      if (ticket.sla && !ticket.resolved_at) {
        let previous = ticket;
        watchSla(signal, async () => {
          const latest = await request(path, { signal });
          if (signal.aborted) return false;
          if (latest.status === 404 || latest.status === 403) {
            openDetail(publicId);
            return false;
          }
          if (!latest.ok) return true;
          const current = await latest.json();
          if (signal.aborted) return false;
          if (!current.sla || ('assignee_id' in current) !== ('assignee_id' in previous)) {
            openDetail(publicId);
            return false;
          }
          if (current.updated_at !== previous.updated_at) {
            renderDetail(current, categoryName);
            renderTicketActions(current, profile, actionOptions);
            history.show(current, categoryName, signal);
            if (current.status === 'CLOSED') discussion.show(current, profile, signal);
          } else {
            renderSla(current);
          }
          previous = current;
          return !current.resolved_at;
        });
      }
    } catch {
      if (!signal.aborted) {
        detailMessage.className = 'alert alert-danger';
        detailMessage.textContent = success
          ? `${success} Volte à lista para consultar os detalhes.`
          : 'Não foi possível carregar o chamado. Volte à lista e tente novamente.';
      }
    }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (send.disabled) {
      return;
    }
    const data = new FormData(form);
    const title = data.get('title').trim();
    const description = data.get('description').trim();
    if (!title || !description) {
      showFormError('Preencha o título e a descrição do chamado.');
      return;
    }

    const { signal } = controller;
    openingError.hidden = true;
    send.disabled = true;
    send.textContent = 'Abrindo chamado…';
    try {
      const response = await request('/tickets', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description, category_id: Number(data.get('category_id')) }),
        signal,
      });
      if (signal.aborted) {
        return;
      }
      if (response.status === 404) {
        showFormError('A categoria selecionada ficou indisponível. Volte à lista e abra o formulário novamente.');
        return;
      }
      if (response.status === 422) {
        showFormError('Verifique o título, a descrição e a categoria.');
        return;
      }
      if (!response.ok) {
        throw new Error('Falha ao abrir chamado');
      }
      const ticket = await response.json();
      if (!signal.aborted) {
        openDetail(ticket.public_id, 'Chamado aberto com sucesso.');
      }
    } catch {
      if (!signal.aborted) {
        showFormError('Não foi possível confirmar a abertura. Confira a lista antes de enviar novamente.');
      }
    } finally {
      if (!signal.aborted) {
        send.disabled = false;
        send.textContent = 'Abrir chamado';
      }
    }
  });

  for (const button of document.querySelectorAll('[data-back-to-tickets]')) {
    button.addEventListener('click', backToList);
  }

  return {
    start(user) {
      profile = user;
      for (const button of openButtons) {
        button.hidden = user.role !== 'employee';
      }
    },
    openForm,
    openDetail,
    hide,
    stop() {
      hide();
      form.reset();
      detailFacts.replaceChildren();
      detailDescription.textContent = '';
      profile = undefined;
    },
  };
}
