import { sendJson } from './operation-dialog.js';
import { priorityLabels } from './tickets.js?v=dashboard';

const transitions = {
  OPEN: [['Iniciar atendimento', 'IN_PROGRESS']],
  IN_PROGRESS: [
    ['Registrar solução', 'RESOLVED'],
    ['Aguardar usuário', 'WAITING_USER'],
    ['Aguardar terceiro', 'WAITING_THIRD_PARTY'],
  ],
  WAITING_USER: [['Retomar atendimento', 'IN_PROGRESS']],
  WAITING_THIRD_PARTY: [['Retomar atendimento', 'IN_PROGRESS']],
};

function changeStatus(title, status) {
  const resolving = status === 'RESOLVED';
  return {
    title,
    endpoint: 'status',
    fields: resolving ? [{ name: 'solution', label: 'Solução', type: 'textarea', maxLength: 10000 }] : [],
    data: (values) => resolving ? { status, solution: values.get('solution').trim() } : { status },
  };
}

function availableActions(ticket, user) {
  const { status } = ticket;
  const active = status in transitions;
  if (status === 'CLOSED') return [];
  if (status === 'RESOLVED' && (user.role === 'employee' || user.role === 'admin')) {
    const actions = [
      changeStatus(user.role === 'admin' ? 'Encerrar chamado' : 'Confirmar solução', 'CLOSED'),
      changeStatus('Reabrir chamado', 'IN_PROGRESS'),
    ];
    if (user.role === 'employee') return actions;
    return [...actions, priorityAction(ticket)];
  }
  if (user.role === 'admin') {
    return [
      {
        title: ticket.assignee_id ? 'Reatribuir técnico' : 'Atribuir técnico',
        endpoint: 'assignment',
        description: status === 'OPEN' ? 'O chamado ficará aberto até o técnico iniciar o atendimento.' : undefined,
        data: (values) => ({ technician_id: Number(values.get('technician_id')) }),
      },
      priorityAction(ticket),
    ];
  }
  if (user.role !== 'technician' || !active) return [];
  if (status === 'OPEN' && ticket.assignee_id == null) {
    return [{
      title: 'Assumir chamado',
      endpoint: 'claim',
      method: 'POST',
      description: 'O chamado sairá da fila e ficará em andamento sob sua responsabilidade.',
    }];
  }
  if (ticket.assignee_id !== user.id) return [];
  return [
    ...transitions[status].map(([label, target]) => changeStatus(label, target)),
    {
      title: 'Registrar diagnóstico',
      endpoint: 'diagnosis',
      fields: [{ name: 'diagnosis', label: 'Diagnóstico', type: 'textarea', value: ticket.diagnosis ?? '', maxLength: 10000 }],
      data: (values) => ({ diagnosis: values.get('diagnosis').trim() }),
    },
  ];
}

function priorityAction(ticket) {
  return {
    title: 'Alterar prioridade',
    endpoint: 'priority',
    fields: [{ name: 'priority', label: 'Prioridade', value: ticket.priority, options: Object.entries(priorityLabels) }],
    data: (values) => ({ priority: values.get('priority') }),
  };
}

export function renderTicketActions(ticket, user, { request, dialog, signal, onSuccess, onError }) {
  const container = document.querySelector('#detail-actions');
  const pane = document.querySelector('#detail-actions-pane');
  const actions = availableActions(ticket, user);
  pane.hidden = !actions.length;
  container.replaceChildren(...actions.map((action, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = action.title;
    button.className = index === 0 ? 'btn btn-primary' : 'btn btn-outline-secondary';
    button.addEventListener('click', async () => {
      let fields = action.fields;
      if (action.endpoint === 'assignment') {
        const controls = container.querySelectorAll('button');
        for (const control of controls) control.disabled = true;
        try {
          const response = await request('/users', { signal });
          if (!response.ok) throw new Error('Falha ao carregar técnicos');
          const users = await response.json();
          if (signal.aborted) return;
          const options = users.filter((account) => account.role === 'technician')
            .map((account) => [account.id, account.name]);
          if (!options.length) {
            onError('Cadastre uma conta com perfil de técnico para atribuir o chamado.');
            return;
          }
          fields = [{ name: 'technician_id', label: 'Técnico responsável', value: ticket.assignee_id ?? '', options }];
        } catch {
          if (!signal.aborted) onError('Não foi possível carregar os técnicos. Tente novamente.');
          return;
        } finally {
          for (const control of controls) control.disabled = false;
          if (!signal.aborted && document.activeElement === document.body) button.focus();
        }
      }
      const path = `/tickets/${encodeURIComponent(ticket.public_id)}/${action.endpoint}`;
      dialog.open({
        title: action.title,
        trigger: button,
        description: action.description,
        fields,
        execute: (values, operationSignal) => action.data
          ? sendJson(request, path, 'PATCH', action.data(values), operationSignal)
          : request(path, { method: action.method, signal: operationSignal }),
        onSuccess,
      });
    });
    return button;
  }));
}
