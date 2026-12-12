import { initials, roleLabels } from './admin.js';
import { sendJson } from './operation-dialog.js';

function makeEntry(message, formatDate) {
  const item = document.createElement('li');
  const avatar = document.createElement('span');
  avatar.className = 'avatar';
  avatar.setAttribute('aria-hidden', 'true');
  avatar.textContent = initials(message.author_name);
  const body = document.createElement('div');
  const author = document.createElement('div');
  author.className = 'comment-author';
  const name = document.createElement('strong');
  name.textContent = message.author_name;
  author.append(name);
  const role = document.createElement('span');
  role.className = 'comment-role';
  role.textContent = roleLabels[message.author_role];
  author.append(role);
  if (message.internal) {
    item.className = 'private-comment';
    const label = document.createElement('span');
    label.className = 'internal-label';
    label.textContent = 'Nota interna';
    author.append(label);
  }
  const time = document.createElement('time');
  time.dateTime = message.created_at;
  time.textContent = formatDate(message.created_at);
  author.append(time);
  const content = document.createElement('p');
  content.className = 'prose';
  content.textContent = message.content;
  body.append(author, content);
  item.append(avatar, body);
  return item;
}

export function createTicketDiscussion(request, formatDate, onPublished) {
  const entries = document.querySelector('#discussion-entries');
  const status = document.querySelector('#discussion-status');
  const retryPanel = document.querySelector('#discussion-retry-panel');
  const retry = document.querySelector('#discussion-retry');
  const form = document.querySelector('#discussion-form');
  const visibilityField = document.querySelector('#discussion-visibility-field');
  const visibility = document.querySelector('#discussion-visibility');
  const content = document.querySelector('#discussion-content');
  const error = document.querySelector('#discussion-error');
  const submit = document.querySelector('#discussion-submit');
  let current;
  let messages = [];

  function showStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  function showError(message) {
    error.textContent = message;
    error.hidden = !message;
  }

  function updateSubmitLabel() {
    submit.textContent = visibility.value === 'notes' ? 'Publicar nota interna' : 'Publicar comentário';
  }

  function render() {
    messages.sort((left, right) => Date.parse(left.created_at) - Date.parse(right.created_at)
      || left.id - right.id);
    entries.replaceChildren(...messages.map((message) => makeEntry(message, formatDate)));
    entries.hidden = !messages.length;
    // Keep the start of the newest message visible even when it fills the panel.
    if (entries.lastElementChild) {
      entries.scrollTop = entries.scrollHeight - entries.lastElementChild.offsetHeight;
    }
  }

  async function fetchEntries(path, signal) {
    const response = await request(path, { signal });
    if (!response.ok) throw new Error('Falha ao consultar mensagens');
    return response.json();
  }

  async function load() {
    const { path, signal, staff, closed } = current;
    retryPanel.hidden = true;
    submit.disabled = true;
    showError('');
    showStatus('Carregando comentários…');
    try {
      const [publicComments, notes] = await Promise.all([
        fetchEntries(`${path}/comments`, signal),
        staff ? fetchEntries(`${path}/notes`, signal) : [],
      ]);
      if (signal.aborted) return;
      messages = [...publicComments, ...notes.map((note) => ({ ...note, internal: true }))];
      render();
      showStatus(messages.length ? '' : 'Ainda não há comentários visíveis para esta conta.');
      visibilityField.hidden = !staff;
      form.hidden = closed;
      submit.disabled = closed;
    } catch {
      if (!signal.aborted) {
        messages = [];
        render();
        showStatus('Não foi possível carregar os comentários. Se a atribuição mudou, volte à lista e abra o chamado novamente.');
        retryPanel.hidden = false;
      }
    }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!current || submit.disabled) return;
    const { path, signal, staff } = current;
    const text = content.value.trim();
    if (!text) {
      showError('Preencha a mensagem antes de publicar.');
      content.focus();
      return;
    }

    const internal = staff && visibility.value === 'notes';
    const destination = internal ? 'notes' : 'comments';
    showError('');
    submit.disabled = true;
    visibility.disabled = true;
    content.readOnly = true;
    try {
      const response = await sendJson(request, `${path}/${destination}`, 'POST', { content: text }, signal);
      if (signal.aborted) return;
      if (response.status === 403 || response.status === 404) {
        messages = [];
        render();
        form.hidden = true;
        showStatus('O acesso ao chamado ou às notas mudou. Volte à lista e abra o chamado novamente.');
        return;
      }
      if (response.status === 409) {
        form.hidden = true;
        showStatus('Chamado fechado. Os comentários e notas existentes continuam disponíveis para consulta.');
        return;
      }
      if (response.status === 422) {
        showError('Verifique o conteúdo da mensagem antes de publicar.');
        return;
      }
      if (!response.ok) throw new Error('Falha ao publicar mensagem');
      const message = await response.json();
      if (signal.aborted) return;
      messages.push({ ...message, internal });
      render();
      content.value = '';
      showStatus(internal ? 'Nota interna publicada.' : 'Comentário publicado.');
      onPublished();
      if (document.activeElement === document.body || form.contains(document.activeElement)) {
        content.focus();
      }
    } catch {
      if (!signal.aborted) {
        showError('Não foi possível confirmar a publicação. Atualize os comentários antes de reenviar.');
        retryPanel.hidden = false;
      }
    } finally {
      if (!signal.aborted) {
        visibility.disabled = false;
        content.readOnly = false;
        submit.disabled = form.hidden || !retryPanel.hidden;
      }
    }
  });

  visibility.addEventListener('change', updateSubmitLabel);
  retry.addEventListener('click', () => {
    load();
    status.focus();
  });

  function reset() {
    current = undefined;
    messages = [];
    render();
    form.reset();
    updateSubmitLabel();
    form.hidden = true;
    visibility.disabled = false;
    content.readOnly = false;
    submit.disabled = true;
    retryPanel.hidden = true;
    showError('');
    showStatus('');
  }

  return {
    reset,
    show(ticket, user, signal) {
      current = {
        path: `/tickets/${encodeURIComponent(ticket.public_id)}`,
        signal,
        staff: user.role === 'admin' || (user.role === 'technician' && ticket.assignee_id === user.id),
        closed: ticket.status === 'CLOSED',
      };
      load();
    },
  };
}
