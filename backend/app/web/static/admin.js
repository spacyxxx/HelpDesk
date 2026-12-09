import { sendJson } from './operation-dialog.js';

export const roleLabels = {
  admin: 'Administrador',
  technician: 'Técnico',
  employee: 'Funcionário',
};

export function initials(name) {
  return name.trim().split(/\s+/).slice(0, 2)
    .map((part) => [...part][0]).join('').toUpperCase();
}

const pages = {
  users: {
    title: 'Usuários',
    description: 'Gerencie as contas e seus perfis de acesso.',
    panel: 'Contas da central',
    create: 'Novo usuário',
  },
  categories: {
    title: 'Categorias',
    description: 'Organize os chamados por assunto.',
    panel: 'Categorias da central',
    create: 'Nova categoria',
  },
};

function textElement(tag, value, className = '') {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = value;
  return element;
}

function actionButton(label, name, action) {
  const button = textElement('button', label, 'btn btn-outline-secondary');
  button.type = 'button';
  button.setAttribute('aria-label', `${label} ${name}`);
  button.addEventListener('click', action);
  return button;
}

export function createAdminPages(request, dialog, onCategoryChange, onProfileChange) {
  const view = document.querySelector('#admin-view');
  const navigation = document.querySelector('#admin-navigation');
  const title = document.querySelector('#admin-title');
  const description = document.querySelector('#admin-description');
  const panelTitle = document.querySelector('#admin-panel-title');
  const add = document.querySelector('#admin-create');
  const message = document.querySelector('#admin-message');
  const rows = document.querySelector('#admin-rows');
  const links = navigation.querySelectorAll('[data-admin]');
  let user;
  let section;
  let controller;

  function showMessage(text) {
    message.textContent = text;
    message.hidden = !text;
  }

  function editUser(account) {
    const fields = [
      { name: 'name', label: 'Nome completo', value: account?.name, maxLength: 150 },
      { name: 'email', label: 'E-mail', type: 'email', value: account?.email, maxLength: 254 },
      { name: 'role', label: 'Perfil', value: account?.role, options: Object.entries(roleLabels) },
    ];
    if (!account) {
      fields.push({ name: 'password', label: 'Senha', type: 'password', minLength: 6, maxLength: 30 });
    }
    dialog.open({
      title: account ? 'Editar usuário' : 'Novo usuário',
      label: account ? 'Salvar alterações' : 'Criar usuário',
      fields,
      execute(values, signal) {
        const data = Object.fromEntries(values);
        data.name = data.name.trim();
        data.email = data.email.trim();
        return sendJson(request, account ? `/users/${account.id}` : '/users',
          account ? 'PUT' : 'POST', data, signal);
      },
      onSuccess() {
        if (account?.id === user.id) {
          onProfileChange();
        } else {
          load(account ? 'Usuário atualizado.' : 'Usuário criado.');
        }
      },
    });
  }

  function editCategory(category, remove = false) {
    const path = category ? `/categories/${category.id}` : '/categories';
    dialog.open({
      title: remove ? 'Excluir categoria' : category ? 'Renomear categoria' : 'Nova categoria',
      label: remove ? 'Excluir categoria' : category ? 'Salvar nome' : 'Criar categoria',
      description: remove ? `Confirme a exclusão de ${category.name}.` : undefined,
      fields: remove ? [] : [{ name: 'name', label: 'Nome da categoria', value: category?.name, maxLength: 100 }],
      execute(values, signal) {
        return remove ? request(path, { method: 'DELETE', signal })
          : sendJson(request, path, category ? 'PUT' : 'POST', { name: values.get('name').trim() }, signal);
      },
      onSuccess() {
        onCategoryChange();
        load(remove ? 'Categoria excluída.' : category ? 'Categoria renomeada.' : 'Categoria criada.');
      },
    });
  }

  function buildRow(item) {
    const row = document.createElement('div');
    row.className = 'admin-row';
    const name = textElement('div', '', 'admin-name');
    name.append(textElement('strong', item.name));
    const avatar = textElement('span', initials(item.name), 'avatar');
    avatar.setAttribute('aria-hidden', 'true');
    row.append(avatar, name);
    if (section === 'users') {
      name.append(textElement('small', item.email));
      row.append(textElement('span', roleLabels[item.role], 'role-label'),
        actionButton('Editar', item.name, () => editUser(item)));
    } else {
      row.append(actionButton('Renomear', item.name, () => editCategory(item)),
        actionButton('Excluir', item.name, () => editCategory(item, true)));
    }
    return row;
  }

  async function load(success = '') {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    rows.replaceChildren();
    add.disabled = true;
    showMessage('Carregando…');
    try {
      const response = await request(`/${section}`, { signal });
      if (!response.ok) throw new Error('Falha ao carregar a lista');
      const items = await response.json();
      if (signal.aborted) return;
      rows.append(...items.map(buildRow));
      showMessage(success || (items.length ? '' : 'Nenhum cadastro encontrado.'));
      add.disabled = false;
    } catch {
      if (!signal.aborted) {
        showMessage(success
          ? `${success} Clique no item da barra lateral para recarregar a lista.`
          : 'Não foi possível carregar. Clique no item da barra lateral para tentar novamente.');
      }
    }
  }

  add.addEventListener('click', () => {
    if (section === 'users') editUser();
    else editCategory();
  });

  function hide() {
    controller?.abort();
    view.hidden = true;
    rows.replaceChildren();
    for (const link of links) link.removeAttribute('aria-current');
  }

  return {
    start(profile) {
      user = profile;
      navigation.hidden = profile.role !== 'admin';
    },
    show(key) {
      if (user.role !== 'admin') return;
      section = key;
      const config = pages[key];
      for (const link of links) {
        if (link.dataset.admin === key) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
      }
      title.textContent = config.title;
      description.textContent = config.description;
      panelTitle.textContent = config.panel;
      add.textContent = `＋ ${config.create}`;
      view.hidden = false;
      title.focus();
      load();
    },
    hide,
  };
}
