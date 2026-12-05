// Предпросмотр меняет только примеры. Сохранённые настройки применяет сервер.
(() => {
  const page = document.querySelector('[data-settings-page]');
  if (!page) return;
  const form = page.querySelector('[data-preferences-form]');
  const features = page.querySelector('[data-features-form]');
  const sections = [...page.querySelectorAll('[data-settings-section]')];
  const tabs = [...page.querySelectorAll('[data-settings-tab]')];
  const status = page.querySelector('[data-preferences-status]');
  const rows = page.querySelector('[data-nav-order]');
  page.querySelector('[data-preferences-reset]').disabled = false;
  const baseline = fingerprint(form);
  const featuresBaseline = fingerprint(features);
  let leaving = false;

  function fingerprint(target) {
    return JSON.stringify([...new FormData(target)].filter(([name]) => !['theme', 'section', 'csrf_token', 'expected_version'].includes(name)));
  }
  function isDirty(target) {
    return target.dataset.unsavedError === 'true' || fingerprint(target) !== (target === form ? baseline : featuresBaseline);
  }
  const value = name => form.elements.namedItem(name).value;
  const checked = name => form.elements.namedItem(name).checked;
  const label = name => form.elements.namedItem(name).selectedOptions[0]?.textContent || '—';
  function showSection(key, updateAddress = false) {
    if (!sections.some(section => section.id === key)) key = 'appearance';
    sections.forEach(section => { section.hidden = section.id !== key; });
    form.hidden = key === 'features';
    form.querySelector('[data-settings-current]').value = key;
    tabs.forEach(tab => {
      if (tab.dataset.settingsTab === key) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    });
    if (updateAddress) {
      history.replaceState(null, '', '#' + key);
      page.closest('.workspace').scrollTop = 0;
    }
  }
  function text(selector, content) { page.querySelector(selector).textContent = content; }
  function updatePreview() {
    const record = page.querySelector('[data-record-preview]');
    record.dataset.density = value('density');
    record.querySelectorAll('[data-sample-field]').forEach(element => {
      element.hidden = !checked('row_' + element.dataset.sampleField);
    });
    record.querySelector('[data-sample-icon]').hidden = checked('row_preview');
    const menu = page.querySelector('[data-menu-preview]');
    menu.replaceChildren();
    const visible = new Set(['library']);
    [...rows.children].forEach((row, index, list) => {
      const checkbox = row.querySelector('[type=checkbox]');
      row.querySelector('[data-move-nav="-1"]').disabled = index === 0;
      row.querySelector('[data-move-nav="1"]').disabled = index === list.length - 1;
      if (!checkbox.checked) return;
      visible.add(row.dataset.navRow);
      if (row.dataset.navRow === 'revisit' && page.dataset.revisitsEnabled === 'false') return;
      const entry = document.createElement('span');
      entry.append(row.querySelector('svg').cloneNode(true), document.createTextNode(row.querySelector('label').textContent.trim()));
      menu.append(entry);
    });
    const start = form.elements.namedItem('start_page');
    [...start.options].forEach(option => { option.disabled = !visible.has(option.value); });
    if (!visible.has(start.value)) start.value = 'library';
    text('[data-default-kind]', label('new_kind'));
    text('[data-default-minutes]', value('new_minutes') + ' мин');
    text('[data-default-priority]', label('new_priority'));
    text('[data-default-activity]', label('new_activity'));
    text('[data-revisit-preview]', `Вернуться через ${value('review_days') || '—'} дн. · до ${value('review_count') || '—'} ${value('review_count') === '1' ? 'записи' : 'записей'} за раз`);
    page.querySelector('[data-focus-preview]').dataset.shade = value('focus_shade');
    page.querySelector('[data-focus-sample-context]').hidden = !checked('focus_context');
    page.querySelector('[data-focus-sample-timer]').hidden = !checked('focus_timer');
    const shortcuts = page.querySelector('[data-shortcut-preview]');
    shortcuts.replaceChildren();
    for (const [title, key] of [['Новая запись', 'shortcut_create'], ['Переключение записей', 'shortcut_navigation']]) {
      const row = document.createElement('p');
      const binding = document.createElement('kbd');
      binding.textContent = label(key);
      row.append(document.createTextNode(title), binding);
      shortcuts.append(row);
    }
    const save = document.createElement('p');
    save.textContent = checked('shortcut_save') ? 'Рабочие заметки · Ctrl / Cmd + Enter' : 'Рабочие заметки · только кнопкой';
    shortcuts.append(save);
    status.textContent = isDirty(form) ? 'Есть несохранённые изменения.' : 'Изменения применятся после сохранения.';
  }
  tabs.forEach(tab => tab.addEventListener('click', event => {
    event.preventDefault(); showSection(tab.dataset.settingsTab, true);
  }));
  window.addEventListener('hashchange', () => showSection(location.hash.slice(1)));
  form.addEventListener('input', updatePreview);
  form.addEventListener('change', updatePreview);
  form.addEventListener('click', event => {
    const button = event.target.closest('[data-move-nav]');
    if (!button) return;
    const row = button.closest('[data-nav-row]');
    const sibling = Number(button.dataset.moveNav) < 0 ? row.previousElementSibling : row.nextElementSibling;
    if (!sibling) return;
    rows.insertBefore(row, Number(button.dataset.moveNav) < 0 ? sibling : sibling.nextSibling);
    updatePreview();
    (button.disabled ? row.querySelector('[data-move-nav]:not(:disabled)') : button)?.focus({preventScroll: true});
  });
  page.querySelector('[data-preferences-reset]').addEventListener('click', () => {
    const defaults = JSON.parse(page.dataset.defaultPreferences);
    for (const [name, setting] of Object.entries(defaults)) {
      if (['nav_order', 'hidden_sections'].includes(name)) continue;
      const control = form.elements.namedItem(name);
      if (typeof setting === 'boolean') control.checked = setting;
      else control.value = setting;
    }
    const currentRows = new Map([...rows.children].map(row => [row.dataset.navRow, row]));
    defaults.nav_order.forEach(key => {
      const row = currentRows.get(key);
      row.querySelector('[type=checkbox]').checked = true;
      rows.append(row);
    });
    updatePreview();
  });
  page.addEventListener('invalid', event => {
    const section = event.target.closest('[data-settings-section]');
    if (section) showSection(section.id, true);
  }, true);
  for (const current of [form, features]) current.addEventListener('submit', event => {
    const otherDirty = isDirty(current === form ? features : form);
    if (otherDirty && !confirm('В другой группе есть несохранённые изменения. Сохранить только выбранные настройки и уйти с этой страницы?')) {
      event.preventDefault(); return;
    }
    leaving = true;
  });
  window.addEventListener('beforeunload', event => {
    if (!leaving && (isDirty(form) || isDirty(features))) {
      event.preventDefault(); event.returnValue = '';
    }
  });
  window.addEventListener('pageshow', () => { leaving = false; updatePreview(); });
  showSection(location.hash.slice(1) || page.dataset.initialSection);
  updatePreview();
})();
