// Ссылки и формы работают без JS. Панель использует те же серверные шаблоны и права.
(() => {
  const panel = document.querySelector('#item-panel');
  if (!panel) return;
  const layout = panel.closest('.workspace-layout');
  const workspace = layout.querySelector('.workspace');
  const content = panel.querySelector('[data-panel-content]');
  const permalink = panel.querySelector('[data-panel-permalink]');
  const closeButton = panel.querySelector('[data-close-panel]');
  const narrowScreen = window.matchMedia('(max-width: 1100px)');
  let pendingRequest;
  let selectedLink;
  let selectedUrl;

  function clearSelection() {
    document.querySelectorAll('[data-item-preview][aria-expanded="true"]').forEach(link => {
      link.setAttribute('aria-expanded', 'false');
      link.closest('[data-item-row]')?.classList.remove('is-selected');
    });
  }
  function highlightSelection() {
    clearSelection();
    const link = [...workspace.querySelectorAll('a[data-item-preview]')].find(item => item.href === selectedUrl);
    if (!link) return;
    selectedLink = link;
    link.setAttribute('aria-expanded', 'true');
    link.closest('[data-item-row]')?.classList.add('is-selected');
  }
  function closePanel() {
    pendingRequest?.abort();
    if (panel.open) panel.close();
  }
  async function loadRecord(url, focus = false) {
    pendingRequest?.abort();
    const controller = new AbortController();
    pendingRequest = controller;
    selectedUrl = url;
    highlightSelection();
    permalink.href = url;
    content.textContent = 'Загружаем запись…';
    content.setAttribute('aria-busy', 'true');
    if (!panel.open) {
      if (narrowScreen.matches) panel.showModal();
      else panel.show();
      layout.classList.add('panel-open');
    }
    try {
      const response = await fetch(`${new URL(url).pathname}/panel`, {
        signal: controller.signal, credentials: 'same-origin', headers: {'Accept': 'text/html'}
      });
      if (response.redirected) { location.assign(url); return; }
      if (!response.ok || response.headers.get('X-Busyer-Panel') !== 'item') throw new Error('Panel unavailable');
      const html = await response.text();
      if (controller.signal.aborted) return;
      // HTML приходит только из собственного Jinja-шаблона с экранированием данных.
      content.innerHTML = html;
      document.dispatchEvent(new Event('busyer:panel-loaded'));
      if (focus && narrowScreen.matches) closeButton.focus();
    } catch (error) {
      if (error.name === 'AbortError') return;
      content.textContent = 'Не удалось загрузить запись. Открой её отдельно кнопкой вверху панели.';
    } finally {
      if (pendingRequest === controller) content.removeAttribute('aria-busy');
    }
  }

  panel.addEventListener('close', () => {
    if (panel.open) return;
    pendingRequest?.abort();
    layout.classList.remove('panel-open');
    clearSelection();
    if (selectedLink?.isConnected) selectedLink.focus({preventScroll: true});
    else workspace.focus({preventScroll: true});
  });
  closeButton.addEventListener('click', closePanel);
  narrowScreen.addEventListener('change', () => {
    if (!panel.open) return;
    const focused = panel.contains(document.activeElement) ? document.activeElement : null;
    panel.close();
    if (narrowScreen.matches) panel.showModal();
    else panel.show();
    focused?.focus({preventScroll: true});
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && panel.open && !document.querySelector('dialog:modal:not(.item-panel)')) {
      event.preventDefault();
      closePanel();
    }
  });
  document.addEventListener('click', event => {
    const link = event.target.closest('a[data-item-preview]');
    if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    selectedLink = link;
    loadRecord(link.href, true);
  });
  panel.addEventListener('submit', async event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method.toLowerCase() !== 'post') return;
    event.preventDefault();
    const recordUrl = selectedUrl;
    try {
      const response = await fetch(form.action, {
        method: 'POST', body: new FormData(form), credentials: 'same-origin'
      });
      if (new URL(response.url).pathname === '/login') { location.assign('/login'); return; }
      if (!response.ok) throw new Error('Saving failed');
      // Перечитываем текущий список: фильтры, счётчики и прогресс считает сервер.
      const page = await fetch(location.href, {credentials: 'same-origin'});
      if (page.redirected) { location.reload(); return; }
      if (!page.ok) throw new Error('List unavailable');
      const documentCopy = new DOMParser().parseFromString(await page.text(), 'text/html');
      const nextContent = documentCopy.querySelector('#content');
      if (!nextContent) throw new Error('List unavailable');
      const scrollTop = workspace.scrollTop;
      workspace.innerHTML = nextContent.innerHTML;
      workspace.scrollTop = scrollTop;
      highlightSelection();
      if (panel.open && selectedUrl === recordUrl) await loadRecord(recordUrl);
    } catch {
      const message = document.createElement('p');
      message.className = 'error-message';
      message.setAttribute('role', 'alert');
      message.textContent = 'Не удалось подтвердить изменение. Обнови страницу и проверь состояние записи.';
      if (form.isConnected) {
        form.after(message);
        form.querySelectorAll('button').forEach(button => { button.disabled = false; });
      }
    }
  });
})();
