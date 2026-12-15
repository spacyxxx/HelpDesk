import { createTicketList } from './tickets.js?v=nav2';
import { createTicketPages } from './ticket-pages.js?v=nav2';
import { createAdminPages, initials, roleLabels } from './admin.js';
import { createOperationDialog } from './operation-dialog.js';
import { createDashboard } from './dashboard.js?v=reports';
import { createNotifications } from './notifications.js?v=nav2';

const login = document.querySelector('#login');
const form = document.querySelector('#login-form');
const errorMessage = document.querySelector('#login-error');
const submit = form.querySelector('button[type="submit"]');
const password = document.querySelector('#password');
const passwordToggle = document.querySelector('#password-toggle');
const workspace = document.querySelector('#workspace');
const userName = document.querySelector('#user-name');
const userRole = document.querySelector('#user-role');
const userAvatar = document.querySelector('#user-avatar');
const listView = document.querySelector('#ticket-list-view');
const sidebar = document.querySelector('#workspace-sidebar');
const sidebarToggle = document.querySelector('#sidebar-toggle');
const profileMenu = document.querySelector('.profile');
const profileToggle = document.querySelector('#profile-toggle');
const overviewNav = document.querySelector('#overview-nav');
const reportsNav = document.querySelector('#reports-nav');
const notificationsNav = document.querySelector('#notifications-nav');
const mobileNavigation = window.matchMedia('(max-width: 880px)');
let accessToken;
const backButtons = document.querySelectorAll('.page-back');
const previousPages = [];
let currentPage;

function updateBackButtons() {
  for (const button of backButtons) button.disabled = previousPages.length === 0;
}

function visit(key, restore) {
  if (currentPage && currentPage.key !== key) {
    if (currentPage.key.startsWith('list:')) currentPage.restore = ticketList.snapshot();
    if (currentPage.key === 'notifications') {
      const read = notifications.showingRead;
      currentPage.restore = () => showNotifications(read);
    }
    previousPages.push(currentPage);
  }
  currentPage = { key, restore };
  updateBackButtons();
}

function goBack() {
  const previous = previousPages.pop();
  if (!previous) return;
  setSidebarOpen(false);
  profileMenu.open = false;
  currentPage = undefined;
  previous.restore();
}

for (const button of backButtons) button.addEventListener('click', goBack);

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
    overviewNav.focus();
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

function setPasswordVisible(visible) {
  password.type = visible ? 'text' : 'password';
  passwordToggle.setAttribute('aria-label', visible ? 'Ocultar senha' : 'Mostrar senha');
}

passwordToggle.addEventListener('click', () => setPasswordVisible(password.type === 'password'));

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = false;
}

function closeWorkspace(message) {
  accessToken = undefined;
  previousPages.length = 0;
  currentPage = undefined;
  updateBackButtons();
  dialog.close();
  dashboard.stop();
  notifications.stop();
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
const notifications = createNotifications(request, openDetail);
const adminPages = createAdminPages(request, dialog, () => ticketList.invalidateCategories(), () => {
  closeWorkspace('Seu cadastro foi atualizado. Entre novamente para continuar.');
});
const ticketPages = createTicketPages(request, dialog, () => {
  const previous = previousPages.at(-1)?.key;
  if (previous?.startsWith('list:') || (currentPage.key !== 'opening' && previous)) {
    goBack();
  } else {
    currentPage = undefined;
    ticketList.resume();
  }
}, (publicId) => {
  // Replace the submitted form so Back cannot reopen it.
  currentPage = undefined;
  openDetail(publicId, 'Chamado aberto com sucesso.');
});
const ticketList = createTicketList(request, (queue) => {
  visit('list:' + queue);
  hideDashboardAndNotifications();
  adminPages.hide();
  ticketPages.hide();
  listView.hidden = false;
}, openDetail);
const dashboard = createDashboard(request, {
  detail: openDetail,
  open: openTicketForm,
  tickets: () => ticketList.show(),
  allTickets: () => ticketList.show('all'),
  mine: () => ticketList.show('mine'),
  users: () => showAdmin('users'),
  categories: () => showAdmin('categories'),
  reports: () => showDashboard('reports'),
  unavailable() {
    overviewNav.hidden = reportsNav.hidden = true;
    currentPage = undefined;
    ticketList.show();
  },
});

function hideDashboardAndNotifications() {
  dashboard.hide();
  notifications.hide();
  notificationsNav.removeAttribute('aria-current');
  overviewNav.removeAttribute('aria-current');
  reportsNav.removeAttribute('aria-current');
}

function hideTicketViews() {
  listView.hidden = true;
  ticketList.pause();
  ticketPages.hide();
}

function showDashboard(page) {
  visit(page, () => showDashboard(page));
  hideTicketViews();
  adminPages.hide();
  hideDashboardAndNotifications();
  document.querySelector('#ticket-navigation [aria-current]')?.removeAttribute('aria-current');
  if (page === 'overview') {
    overviewNav.setAttribute('aria-current', 'page');
    dashboard.showOverview();
  } else {
    reportsNav.setAttribute('aria-current', 'page');
    dashboard.showReports();
  }
}

function showNotifications(read = false) {
  visit('notifications');
  profileMenu.open = false;
  hideDashboardAndNotifications();
  hideTicketViews();
  adminPages.hide();
  document.querySelector('#ticket-navigation [aria-current]')?.removeAttribute('aria-current');
  notificationsNav.setAttribute('aria-current', 'page');
  notifications.show(read);
}

function showAdmin(section) {
  visit(section, () => showAdmin(section));
  hideDashboardAndNotifications();
  hideTicketViews();
  document.querySelector('#ticket-navigation [aria-current]')?.removeAttribute('aria-current');
  adminPages.show(section);
}

function openDetail(publicId, success = '') {
  visit('detail:' + publicId, () => openDetail(publicId));
  adminPages.hide();
  hideDashboardAndNotifications();
  hideTicketViews();
  const previous = previousPages.at(-1)?.key;
  document.querySelector('#ticket-navigation [aria-current]')?.removeAttribute('aria-current');
  if (previous === 'overview') overviewNav.setAttribute('aria-current', 'page');
  if (previous === 'notifications') notificationsNav.setAttribute('aria-current', 'page');
  if (previous?.startsWith('list:')) {
    const queue = previous.slice('list:'.length);
    document.querySelector(`#ticket-navigation [data-queue="${queue}"]`)?.setAttribute('aria-current', 'page');
  }
  let label = '← Voltar à lista';
  if (previous === 'notifications') label = '← Voltar às notificações';
  else if (previous === 'overview') label = '← Voltar à visão geral';
  else if (previous && !previous.startsWith('list:')) label = '← Voltar';
  document.querySelector('#ticket-detail [data-back-to-tickets]').textContent = label;
  ticketPages.openDetail(publicId, success);
}

function openTicketForm() {
  visit('opening', openTicketForm);
  adminPages.hide();
  hideDashboardAndNotifications();
  hideTicketViews();
  ticketPages.openForm();
}

overviewNav.addEventListener('click', () => showDashboard('overview'));
notificationsNav.addEventListener('click', () => showNotifications());
document.querySelector('#notification-bell').addEventListener('click', () => showNotifications());
reportsNav.addEventListener('click', () => showDashboard('reports'));
for (const button of document.querySelectorAll('[data-open-ticket]')) {
  button.addEventListener('click', openTicketForm);
}
for (const button of document.querySelectorAll('[data-admin]')) {
  button.addEventListener('click', () => showAdmin(button.dataset.admin));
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
  dashboard.start(profile);
  notifications.start();
  overviewNav.hidden = false;
  reportsNav.hidden = profile.role !== 'admin';
  showDashboard('overview');
}

form.addEventListener('submit', (event) => {
  event.preventDefault();
  signIn();
});

const demoButtons = document.querySelectorAll('[data-demo] .demo-access button');
for (const button of demoButtons) {
  button.addEventListener('click', () => signIn(button.dataset.role));
}

async function signIn(role) {
  if (submit.disabled) return;
  errorMessage.hidden = true;
  setPasswordVisible(false);
  passwordToggle.disabled = true;
  const credentials = new FormData(form);
  submit.disabled = true;
  for (const button of demoButtons) button.disabled = true;
  submit.textContent = 'Entrando…';
  try {
    const response = await fetch(role ? '/auth/demo/' + role : '/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: role ? undefined : JSON.stringify({
        email: credentials.get('email').trim(),
        password: credentials.get('password'),
      }),
    });

    if (role && !response.ok) {
      showError('Perfil indisponível. Escolha outro perfil ou restaure a demo.');
      return;
    }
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
    passwordToggle.disabled = false;
    submit.disabled = false;
    for (const button of demoButtons) button.disabled = false;
    submit.textContent = 'Entrar';
  }
}

document.querySelector('#logout').addEventListener('click', () => closeWorkspace());

submit.disabled = false;
