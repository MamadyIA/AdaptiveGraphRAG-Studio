'use strict';

for (const diagram of document.querySelectorAll('[data-d3-diagram]')) {
  const buttons = [...diagram.querySelectorAll('[data-step]')];
  const detail = diagram.querySelector('[data-flow-caption]');
  for (const button of buttons) button.addEventListener('click', () => {
    for (const item of buttons) item.setAttribute('aria-pressed', String(item === button));
    detail.textContent = button.dataset.description;
  });
  document.addEventListener('d3:trace', ({detail: trace}) => {
    for (const button of buttons) {
      const active = button.dataset.step === trace.route || (trace.route === 'graph' && button.dataset.step === 'protection');
      button.classList.toggle('trace-active', active);
      if (active) button.setAttribute('data-trace-active', '');
      else button.removeAttribute('data-trace-active');
    }
    detail.textContent = `Branche observée · ${trace.name} (${trace.origin === 'archive' ? 'archive' : 'exécution réelle'})`;
  });
}
