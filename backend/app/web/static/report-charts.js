import './chart.umd.js?v=4.4.9';

const colors = ['#2860c5', '#4681d7', '#65a5e6', '#7798bd', '#1b7b81', '#387766', '#477892', '#52647d'];

function groupLabel(value) {
  const label = this.getLabelForValue(value);
  const characters = Array.from(label);
  const limit = Math.max(20, Math.floor(this.chart.width / 15));
  if (characters.length <= limit) return label;
  // Preserve the ID suffix that distinguishes technicians with the same name.
  return `${characters.slice(0, limit - 8).join('')}…${characters.slice(-7).join('')}`;
}

function dayLabel(value) {
  const days = this.getLabels();
  const sameYear = days[0].slice(-4) === days.at(-1).slice(-4);
  return sameYear ? days[value].slice(0, 5) : days[value];
}

function scales(horizontal) {
  const counts = { beginAtZero: true, grid: { color: '#e7edf4' }, ticks: { color: '#4f6179', precision: 0 } };
  const groups = {
    grid: { display: false },
    ticks: { color: '#4f6179', callback: horizontal ? groupLabel : dayLabel },
  };
  if (horizontal) {
    counts.ticks.maxTicksLimit = 7;
    return { x: counts, y: groups };
  }
  groups.ticks.maxTicksLimit = 10;
  return { x: groups, y: counts };
}

export function createReportChart(canvas, type, rows) {
  const horizontal = type === 'bar';
  const line = type === 'line';
  const doughnut = type === 'doughnut';
  if (!canvas.getContext('2d')) throw new Error('Gráficos indisponíveis');
  return new window.Chart(canvas, {
    type,
    data: {
      labels: rows.map(([label]) => label),
      datasets: [{
        label: 'Chamados',
        data: rows.map(([, total]) => total),
        backgroundColor: line ? '#2461c218' : colors,
        borderColor: line ? colors[0] : undefined,
        borderRadius: horizontal ? 5 : 0,
        borderWidth: doughnut ? 0 : 2,
        maxBarThickness: 26,
        tension: 0.25,
        pointRadius: rows.length > 30 ? 0 : 2,
        fill: line,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: horizontal ? 'y' : 'x',
      animation: matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 240 },
      plugins: {
        legend: {
          display: doughnut,
          position: 'bottom',
          labels: { boxWidth: 10, color: '#3e5069' },
        },
      },
      scales: doughnut ? undefined : scales(horizontal),
    },
  });
}
