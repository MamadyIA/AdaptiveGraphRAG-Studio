'use strict';

document.addEventListener('click', (event) => {
  const button = event.target.closest('[data-flow] [data-step]');
  if (!button) return;
  const diagram = button.closest('[data-flow]');
  for (const item of diagram.querySelectorAll('[data-step]')) {
    item.setAttribute('aria-pressed', String(item === button));
  }
  diagram.querySelector('[data-flow-caption]').textContent = button.dataset.description;
});

for (const gallery of document.querySelectorAll('[data-architecture-gallery]')) {
  const choice = gallery.querySelector('select');
  const update = () => {
    for (const panel of gallery.querySelectorAll('[data-architecture]')) {
      panel.hidden = panel.dataset.architecture !== choice.value;
    }
  };
  choice.addEventListener('change', update);
  update();
}

for (const diagram of document.querySelectorAll('[data-d3-diagram]')) {
  const status = diagram.querySelector('[data-flow-trace]');
  const steps = diagram.querySelectorAll('[data-step]');
  document.addEventListener('d3:trace', ({detail: trace}) => {
    if (trace) diagram.dataset.observedRoute = trace.route;
    else delete diagram.dataset.observedRoute;

    for (const button of steps) {
      const branch = button.closest('[data-lane]');
      const active = Boolean(trace && (branch
        ? branch.dataset.lane === trace.route
        : button.dataset.step !== 'generation' || trace.generated));
      button.toggleAttribute('data-trace-active', active);
    }

    status.hidden = !trace;
    status.textContent = trace
      ? `Parcours observé · ${trace.name} · ${trace.origin === 'archive' ? 'rejeu de l’archive' : 'exécution réelle'}`
      : '';
  });
}
