// Загружаем до CSS: сохранённая тема применяется ещё до первого отображения страницы.
(() => {
  const key = 'busyer:theme';
  const normalize = value => ['system', 'light', 'dark'].includes(value) ? value : 'system';
  const root = document.documentElement;
  const system = window.matchMedia('(prefers-color-scheme: dark)');
  let preference = 'system';
  let canRemember = true;
  try { preference = normalize(localStorage.getItem(key)); }
  catch { canRemember = false; }
  root.dataset.theme = preference;

  function updateControls() {
    const controls = document.querySelector('[data-theme-controls]');
    if (controls) controls.disabled = false;
    document.querySelectorAll('[data-theme-option]').forEach(input => {
      input.checked = input.value === preference;
    });
    const status = document.querySelector('[data-theme-status]');
    if (!status) return;
    const dark = preference === 'dark' || (preference === 'system' && system.matches);
    status.textContent = preference === 'system'
      ? `Система выбрала ${dark ? 'тёмную' : 'светлую'} тему.`
      : `Выбрана ${dark ? 'тёмная' : 'светлая'} тема.`;
    if (!canRemember) status.textContent += ' Хранилище браузера недоступно: выбор действует до перезагрузки.';
  }

  document.addEventListener('DOMContentLoaded', updateControls, {once: true});
  document.addEventListener('change', event => {
    if (!event.target.matches('[data-theme-option]')) return;
    preference = normalize(event.target.value);
    root.dataset.theme = preference;
    try { localStorage.setItem(key, preference); canRemember = true; }
    catch { canRemember = false; }
    updateControls();
  });
  // CSS сам следует системе; подпись и открытые вкладки тоже остаются актуальными.
  system.addEventListener('change', updateControls);
  window.addEventListener('storage', event => {
    if (event.key !== key && event.key !== null) return;
    try { if (event.storageArea !== localStorage) return; }
    catch { return; }
    preference = normalize(event.newValue);
    root.dataset.theme = preference;
    updateControls();
  });
  window.addEventListener('pageshow', () => {
    if (canRemember) {
      try { preference = normalize(localStorage.getItem(key)); root.dataset.theme = preference; }
      catch { canRemember = false; }
    }
    updateControls();
  });
})();
