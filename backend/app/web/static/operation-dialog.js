function buildField({ name, label, type = 'text', value = '', options, minLength, maxLength }) {
  const field = document.createElement('div');
  field.className = 'field';
  const id = `operation-${name}`;
  const caption = document.createElement('label');
  caption.htmlFor = id;
  caption.textContent = label;
  const control = document.createElement(options ? 'select' : type === 'textarea' ? 'textarea' : 'input');
  control.className = options ? 'form-select' : 'form-control';
  control.name = name;
  control.id = id;
  control.required = true;
  if (options) {
    control.add(new Option('Selecione uma opção', ''));
    for (const [key, text] of options) {
      control.add(new Option(text, key));
    }
  } else if (type !== 'textarea') {
    control.type = type;
  }
  if (type === 'password') {
    control.autocomplete = 'new-password';
  }
  if (minLength) control.minLength = minLength;
  if (maxLength) control.maxLength = maxLength;
  control.value = value;
  field.append(caption, control);
  return field;
}

export function createOperationDialog() {
  const dialog = document.querySelector('#action-dialog');
  const title = document.querySelector('#dialog-title');
  const form = document.querySelector('#dialog-form');
  const fields = document.querySelector('#dialog-fields');
  const error = document.querySelector('#dialog-error');
  const submit = document.querySelector('#dialog-submit');
  const cancel = document.querySelector('#dialog-cancel');
  let operation;
  let controller;
  let trigger;

  function close() {
    controller?.abort();
    const wasOpen = dialog.open;
    dialog.close();
    fields.replaceChildren();
    operation = undefined;
    if (wasOpen && trigger?.isConnected) trigger.focus();
    trigger = undefined;
  }

  function open(config) {
    close();
    trigger = config.trigger ?? document.activeElement;
    operation = config;
    controller = new AbortController();
    title.textContent = config.title;
    submit.textContent = config.label ?? config.title;
    submit.disabled = false;
    cancel.disabled = false;
    error.hidden = true;
    if (config.description) {
      const description = document.createElement('p');
      description.textContent = config.description;
      fields.append(description);
    }
    fields.append(...(config.fields ?? []).map(buildField));
    dialog.showModal();
  }

  cancel.addEventListener('click', close);
  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    if (!submit.disabled) close();
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (submit.disabled) return;
    const values = new FormData(form);
    const { execute, onSuccess } = operation;
    const { signal } = controller;
    submit.disabled = true;
    cancel.disabled = true;
    error.hidden = true;
    try {
      const response = await execute(values, signal);
      if (signal.aborted) return;
      if (response.ok) {
        close();
        onSuccess();
        return;
      }
      const result = await response.json();
      error.textContent = typeof result.detail === 'string'
        ? result.detail
        : 'Verifique os campos e tente novamente.';
      error.hidden = false;
    } catch {
      if (!signal.aborted) {
        error.textContent = 'Não foi possível confirmar a operação. Confira os dados antes de tentar novamente.';
        error.hidden = false;
      }
    } finally {
      if (!signal.aborted) {
        submit.disabled = false;
        cancel.disabled = false;
      }
    }
  });
  return { open, close };
}

export function sendJson(request, path, method, data, signal) {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
    signal,
  });
}
