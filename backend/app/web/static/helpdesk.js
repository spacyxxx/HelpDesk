import { createTicketList } from './tickets.js?v=history-2';
import { createTicketPages } from './ticket-pages.js?v=history-2';
import { createAdminPages, initials, roleLabels } from './admin.js';
import { createOperationDialog } from './operation-dialog.js';

const login = document.querySelector('#login');
const form = document.querySelector('#login-form');
const errorMessage = document.querySelector('#login-error');
const submit = form.querySelector('button[type="submit"]');
const workspace = document.querySelector('#workspace');
const userName = document.querySelector('#user-name');
const userRole = document.querySelector('#user-role');
const userAvatar = document.querySelector('#user-avatar');
const listView = document.querySelector('#ticket-list-view');
const sidebar = document.querySelector('#workspace-sidebar');
const sidebarToggle = document.querySelector('#sidebar-toggle');
const profileMenu = document.querySelector('.profile');
const profileToggle = document.querySelector('#profile-toggle');
const mobileNavigation = window.matchMedia('(max-width: 880px)');
let accessToken;

function setSidebarOpen(open) {
  workspace.classList.toggle('menu-open', open);
  sidebarToggle.setAttribute('aria-expanded', String(open));
  sidebarToggle.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
}

sidebarToggle.addEventListener('click', () => {
  const open = !workspace.classList.contains('menu-open');
  setSidebarOpen(open);
  if (open) {
    profileMenu.open = false;
    sidebar.querySelector('#ticket-navigation button')?.focus();
  }
});
sidebar.addEventListener('click', (event) => {
  if (event.target.closest('button')) setSidebarOpen(false);
});
workspace.addEventListener('focusout', (event) => {
  if (sidebar.contains(event.target) && event.relatedTarget && !sidebar.contains(event.relatedTarget)) {
    setSidebarOpen(false);
  }
});
workspace.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (profileMenu.open && profileMenu.contains(event.target)) {
    profileMenu.open = false;
    profileToggle.focus();
  } else if (workspace.classList.contains('menu-open')) {
    setSidebarOpen(false);
    sidebarToggle.focus();
  }
});
mobileNavigation.addEventListener('change', () => {
  setSidebarOpen(false);
  if (mobileNavigation.matches && sidebar.contains(document.activeElement)) {
    sidebarToggle.focus();
  }
});

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = false;
}

function closeWorkspace(message) {
  accessToken = undefined;
  dialog.close();
  adminPages.hide();
  ticketPages.stop();
  ticketList.stop();
  workspace.hidden = true;
  userName.textContent = '';
  userRole.textContent = '';
  userAvatar.textContent = '';
  profileMenu.open = false;
  setSidebarOpen(false);
  login.hidden = false;
  errorMessage.hidden = true;
  if (message) {
    showError(message);
  }
  document.querySelector('#email').focus();
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers);
  headers.set('Authorization', `Bearer ${accessToken}`);
  const response = await fetch(path, { ...options, headers, cache: 'no-store' });
  if (response.status === 401 && !options.signal?.aborted) {
    closeWorkspace('Sua sessão expirou. Entre novamente.');
  }
  return response;
}

const dialog = createOperationDialog();
const adminPages = createAdminPages(request, dialog, () => ticketList.invalidateCategories(), () => {
  closeWorkspace('Seu cadastro foi atualizado. Entre novamente para continuar.');
});
const ticketPages = createTicketPages(request, dialog, () => ticketList.resume());
const ticketList = createTicketList(request, () => {
  adminPages.hide();
  ticketPages.hide();
  listView.hidden = false;
}, (publicId) => {
  listView.hidden = true;
  ticketPages.openDetail(publicId);
});
for (const button of document.querySelectorAll('[data-open-ticket]')) {
  button.addEventListener('click', () => {
    listView.hidden = true;
    ticketPages.openForm();
  });
}
for (const button of document.querySelectorAll('[data-admin]')) {
  button.addEventListener('click', () => {
    listView.hidden = true;
    ticketPages.hide();
    document.querySelector('#ticket-navigation [aria-current]')?.removeAttribute('aria-current');
    adminPages.show(button.dataset.admin);
  });
}

function showWorkspace(profile, token) {
  accessToken = token;
  userName.textContent = profile.name;
  userRole.textContent = roleLabels[profile.role] ?? '';
  userAvatar.textContent = initials(profile.name);
  profileToggle.setAttribute('aria-label', `Menu da conta de ${profile.name} (${userRole.textContent})`);
  login.hidden = true;
  workspace.hidden = false;
  ticketPages.start(profile);
  adminPages.start(profile);
  ticketList.start(profile.role);
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  errorMessage.hidden = true;
  const credentials = new FormData(form);
  submit.disabled = true;
  submit.textContent = 'Entrando…';
  try {
    const response = await fetch('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: credentials.get('email').trim(),
        password: credentials.get('password'),
      }),
    });

    if (response.status === 401) {
      showError('E-mail ou senha inválidos.');
      return;
    }
    if (response.status === 422) {
      showError('Verifique o e-mail e a senha e tente novamente.');
      return;
    }
    if (!response.ok) {
      throw new Error('Falha na autenticação');
    }

    const { access_token: token } = await response.json();
    const profileResponse = await fetch('/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
      cache: 'no-store',
    });
    if (!profileResponse.ok) {
      throw new Error('Falha ao carregar o perfil');
    }

    const profile = await profileResponse.json();
    form.reset();
    showWorkspace(profile, token);
  } catch {
    showError('Não foi possível entrar agora. Tente novamente.');
  } finally {
    submit.disabled = false;
    submit.textContent = 'Entrar no HelpDesk';
  }
});

document.querySelector('#logout').addEventListener('click', () => closeWorkspace());

submit.disabled = false;
