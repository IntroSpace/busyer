import {setupItemForms, updateItemFields} from './item-form.js';

// Черновики принадлежат текущему пользователю и этому origin. CSRF и пароли не сохраняем.
const owner = document.body.dataset.draftOwner;
const prefix = `busyer.draft.v1:${owner}:`;
const lifetime = 7 * 86400000;
const fields = ['kind', 'title', 'note', 'url', 'estimated_minutes', 'priority', 'project_id', 'due_date', 'visibility', 'source_item_id', 'activity'];
const initialized = new WeakSet();
const dirtyWithoutStorage = new Set();
let submittingForm;

function values(form) {
  const data = new FormData(form);
  return Object.fromEntries(fields.map(name => [name, String(data.get(name) || '')]));
}
function read(key) {
  try {
    const draft = JSON.parse(localStorage.getItem(prefix + key) || 'null');
    if (!draft || !Number.isFinite(draft.savedAt) || draft.savedAt > Date.now() || Date.now() - draft.savedAt > lifetime) {
      localStorage.removeItem(prefix + key);
      return null;
    }
    if (draft.values && draft.values.activity === undefined) draft.values.activity = 'auto';
    if (draft.values && draft.values.source_item_id === undefined) draft.values.source_item_id = '';
    if (!draft.values || fields.some(name => typeof draft.values[name] !== 'string' || draft.values[name].length > 20000)) {
      localStorage.removeItem(prefix + key);
      return null;
    }
    return draft;
  } catch { return null; }
}
export function clearDraft(form) {
  try { localStorage.removeItem(prefix + form.dataset.draftKey); } catch { /* Хранилище может быть запрещено. */ }
  dirtyWithoutStorage.delete(form);
}
function setupDrafts() {
  if (!owner) return;
  setupItemForms();
  document.querySelectorAll('[data-item-form][data-draft-key]').forEach(form => {
    if (initialized.has(form)) return;
    initialized.add(form);
    const key = form.dataset.draftKey;
    const notice = form.querySelector('[data-draft-notice]');
    const status = notice.querySelector('[data-draft-status]');
    const restore = notice.querySelector('[data-draft-restore]');
    const discard = notice.querySelector('[data-draft-discard]');
    const baseline = JSON.stringify(values(form));
    const draft = read(key);
    const version = form.elements.namedItem('expected_version')?.value || '';
    function message(text) { notice.hidden = false; status.textContent = text; }
    if (draft && JSON.stringify(draft.values) !== baseline) {
      message('Есть несохранённый черновик.');
      restore.hidden = discard.hidden = false;
    }
    function save() {
      restore.hidden = true;
      if (JSON.stringify(values(form)) === baseline) {
        clearDraft(form);
        notice.hidden = true;
        return;
      }
      try {
        localStorage.setItem(prefix + key, JSON.stringify({values: values(form), savedAt: Date.now(), version}));
        dirtyWithoutStorage.delete(form);
        message('Черновик сохранён на этом устройстве.');
        discard.hidden = false;
      } catch {
        dirtyWithoutStorage.add(form);
        message('Браузер не разрешил сохранить черновик. Сохрани запись перед выходом.');
      }
    }
    form.addEventListener('input', save);
    form.addEventListener('change', save);
    restore.addEventListener('click', () => {
      const kind = draft.values.kind;
      const radio = [...form.querySelectorAll('input[type="radio"][name="kind"]')].find(input => input.value === kind);
      if (radio && !radio.disabled && !radio.closest('fieldset:disabled')) radio.checked = true;
      updateItemFields(form);
      for (const name of fields.filter(name => name !== 'kind')) {
        const field = form.elements.namedItem(name);
        if (!field || field.disabled) continue;
        if (field instanceof HTMLSelectElement && ![...field.options].some(option => option.value === draft.values[name])) continue;
        field.value = draft.values[name];
      }
      restore.hidden = true;
      message(draft.version !== version ? 'Запись менялась после черновика. Проверь текст перед сохранением.' : 'Черновик восстановлен.');
      form.querySelector('[name="title"]').focus();
    });
    discard.addEventListener('click', () => {
      clearDraft(form);
      restore.hidden = discard.hidden = true;
      message('Сохранённый черновик удалён. Текст в форме оставлен.');
    });
  });
}
if (owner) {
  try { Object.keys(localStorage).filter(key => key.startsWith(prefix)).forEach(key => read(key.slice(prefix.length))); } catch { /* Хранилище необязательно. */ }
  const params = new URLSearchParams(location.search);
  const saved = params.get('saved_draft');
  if (saved && /^(new|(?:source-)?[0-9a-f-]{36})$/.test(saved)) {
    try { localStorage.removeItem(prefix + saved); } catch { /* Без хранилища форма тоже работает. */ }
    params.delete('saved_draft');
    history.replaceState(null, '', location.pathname + (params.size ? `?${params}` : '') + location.hash);
  }
  document.addEventListener('submit', event => {
    if (event.target.matches('[data-item-form]') && !event.target.closest('#item-panel')) submittingForm = event.target;
    if (new URL(event.target.action).pathname !== '/logout') return;
    try { Object.keys(localStorage).filter(key => key.startsWith(prefix)).forEach(key => localStorage.removeItem(key)); } catch { /* Не мешаем выходу. */ }
  });
}
window.addEventListener('beforeunload', event => {
  if ([...dirtyWithoutStorage].some(form => form.isConnected && form !== submittingForm)) { event.preventDefault(); event.returnValue = ''; }
});
window.addEventListener('pageshow', () => { submittingForm = null; });
setupDrafts();
document.addEventListener('busyer:panel-loaded', setupDrafts);
