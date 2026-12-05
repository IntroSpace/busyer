const handle = document.querySelector('[data-panel-resize]');
if (handle) {
  const layout = handle.closest('.workspace-layout');
  const wide = window.matchMedia('(min-width: 1101px)');
  const key = 'busyer.panel-width';
  let preferred = 390;
  try { const saved = Number(localStorage.getItem(key)); if (saved >= 340 && saved <= 640) preferred = saved; } catch { /* Размер остаётся стандартным. */ }
  function maximum() { return Math.max(340, Math.min(640, layout.clientWidth - 360)); }
  function apply(width = preferred) {
    const value = Math.round(Math.max(340, Math.min(maximum(), width)));
    layout.style.setProperty('--panel-width', `${value}px`);
    handle.setAttribute('aria-valuenow', value);
    handle.setAttribute('aria-valuemax', maximum());
    return value;
  }
  function remember(width) {
    preferred = apply(width);
    try { localStorage.setItem(key, preferred); } catch { /* Перетаскивание работает без localStorage. */ }
  }
  handle.addEventListener('pointerdown', event => {
    if (!wide.matches || event.button !== 0) return;
    event.preventDefault();
    handle.focus({preventScroll: true});
    handle.setPointerCapture(event.pointerId);
    layout.classList.add('panel-resizing');
  });
  handle.addEventListener('pointermove', event => {
    if (handle.hasPointerCapture(event.pointerId)) remember(layout.getBoundingClientRect().right - event.clientX);
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    handle.addEventListener(name, () => layout.classList.remove('panel-resizing'));
  }
  handle.addEventListener('keydown', event => {
    const current = Number(handle.getAttribute('aria-valuenow'));
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      remember(current + (event.key === 'ArrowLeft' ? 20 : -20));
    } else if (event.key === 'Home') { event.preventDefault(); remember(340); }
    else if (event.key === 'End') { event.preventDefault(); remember(maximum()); }
  });
  handle.addEventListener('dblclick', () => remember(390));
  new ResizeObserver(() => apply()).observe(layout);
  apply();
}
