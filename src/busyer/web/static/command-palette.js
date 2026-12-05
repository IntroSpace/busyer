(() => {
  const dialog = document.querySelector('#command-palette');
  if (!dialog) return;
  const input = dialog.querySelector('input');
  const list = dialog.querySelector('[role="listbox"]');
  const status = dialog.querySelector('[data-command-status]');
  let opener;
  let timer;
  let controller;
  let links = [];
  let selected = -1;
  function select(index) {
    selected = index;
    links.forEach((link, position) => link.parentElement.setAttribute('aria-selected', String(position === index)));
    if (links[index]) {
      input.setAttribute('aria-activedescendant', links[index].parentElement.id);
      links[index].scrollIntoView({block: 'nearest'});
    } else input.removeAttribute('aria-activedescendant');
  }
  async function search() {
    controller?.abort();
    const request = new AbortController();
    controller = request;
    list.setAttribute('aria-busy', 'true');
    status.textContent = 'Ищем…';
    try {
      const response = await fetch('/api/v1/commands?' + new URLSearchParams({q: input.value}), {credentials: 'same-origin', signal: request.signal});
      if (response.status === 401) { location.assign('/login'); return; }
      if (!response.ok) throw new Error('Поиск недоступен. Попробуй ещё раз.');
      const data = await response.json();
      if (request.signal.aborted || !dialog.open) return;
      list.replaceChildren();
      links = [...data.commands, ...data.items, ...data.projects].map((entry, index) => {
        const row = document.createElement('li');
        row.id = `command-result-${index}`;
        row.setAttribute('role', 'option');
        const link = document.createElement('a');
        link.href = entry.url;
        link.tabIndex = -1;
        const title = document.createElement('span');
        title.textContent = entry.title;
        const detail = document.createElement('small');
        detail.textContent = entry.detail;
        link.append(title, detail);
        row.append(link);
        list.append(row);
        return link;
      });
      status.textContent = links.length ? '' : 'Ничего не найдено. Попробуй другое название.';
      select(links.length ? 0 : -1);
    } catch (error) {
      if (error.name === 'AbortError' || !dialog.open) return;
      list.replaceChildren(); links = []; select(-1);
      status.textContent = error.message || 'Не удалось выполнить поиск.';
    } finally { if (controller === request) list.removeAttribute('aria-busy'); }
  }
  function open(button) {
    if (document.querySelector('dialog:modal:not(#item-panel):not(#command-palette)')) return;
    if (dialog.open) { dialog.close(); return; }
    opener = button || document.activeElement;
    input.value = '';
    list.replaceChildren(); links = []; select(-1);
    dialog.showModal(); input.focus();
    search();
  }
  document.querySelectorAll('[data-command-open]').forEach(button => button.addEventListener('click', () => open(button)));
  document.addEventListener('keydown', event => {
    if (!window.BusyerShortcuts.opensPalette(event) || event.defaultPrevented) return;
    if (!dialog.open && event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"]')) return;
    event.preventDefault(); open();
  });
  input.addEventListener('input', () => {
    clearTimeout(timer); controller?.abort();
    // Старые результаты нельзя открыть, пока выполняется новый запрос.
    links = []; list.replaceChildren(); select(-1);
    status.textContent = 'Ищем…';
    timer = setTimeout(search, 150);
  });
  input.addEventListener('keydown', event => {
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (links.length) select((selected + (event.key === 'ArrowDown' ? 1 : -1) + links.length) % links.length);
    } else if (event.key === 'Enter') { event.preventDefault(); links[selected]?.click(); }
  });
  list.addEventListener('pointermove', event => {
    const index = links.indexOf(event.target.closest('a'));
    if (index >= 0 && index !== selected) select(index);
  });
  list.addEventListener('click', event => {
    const link = event.target.closest('a');
    if (!link || !dialog.open) return;
    dialog.close();
  });
  dialog.addEventListener('close', () => {
    clearTimeout(timer); controller?.abort();
    if (opener?.isConnected) opener.focus({preventScroll: true});
  });
})();
