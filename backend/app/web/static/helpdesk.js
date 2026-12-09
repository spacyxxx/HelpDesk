const login = document.querySelector('#login');
const form = document.querySelector('#login-form');
const errorMessage = document.querySelector('#login-error');
const submit = form.querySelector('button[type="submit"]');
const workspace = document.querySelector('#workspace');
const userName = document.querySelector('#user-name');
const userRole = document.querySelector('#user-role');
const roleLabels = {
  admin: 'Administrador',
  technician: 'Técnico',
  employee: 'Funcionário',
};

function showError(message) {
  errorMessage.textContent = message;
  errorMessage.hidden = false;
}

function showWorkspace(profile) {
  userName.textContent = profile.name;
  userRole.textContent = roleLabels[profile.role] ?? '';
  login.hidden = true;
  workspace.hidden = false;
  document.querySelector('#inicio').focus();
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
    showWorkspace(profile);
  } catch {
    showError('Não foi possível entrar agora. Tente novamente.');
  } finally {
    submit.disabled = false;
    submit.textContent = 'Entrar no HelpDesk';
  }
});

document.querySelector('#logout').addEventListener('click', () => {
  workspace.hidden = true;
  userName.textContent = '';
  userRole.textContent = '';
  login.hidden = false;
  document.querySelector('#email').focus();
});

submit.disabled = false;
