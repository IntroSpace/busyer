import {formError, responseError} from './workspace.js';

// Заметки сохраняются на сервер явно. Локальный черновик защищает от закрытия панели и сбоев сети.
const owner = document.body.dataset.draftOwner;
const prefix = `busyer.work-draft.v1:${owner}:`;
const lifetime = 7 * 86400000;
let tabId;
try {
  tabId = sessionStorage.getItem('busyer.work-tab') || crypto.randomUUID();
  sessionStorage.setItem('busyer.work-tab', tabId);
} catch { tabId = `${Date.now()}-${Math.random()}`; }
const forms = new WeakSet();
const unprotected = new Set();
function values(form) {
  return {body: form.elements.body.value, next_step: form.elements.next_step.value, next_step_minutes: form.elements.next_step_minutes?.value || '', position: form.elements.position?.value || ''};
}
function readDraft(key) {
  try {
    const draft = JSON.parse(localStorage.getItem(key) || 'null');
    if (!draft || !Number.isFinite(draft.savedAt) || draft.savedAt > Date.now() || Date.now() - draft.savedAt > lifetime ||
        typeof draft.body !== 'string' || draft.body.length > 20000 ||
        typeof draft.next_step !== 'string' || draft.next_step.length > 2000 ||
        (draft.next_step_minutes != null && typeof draft.next_step_minutes !== 'string') ||
        (draft.position != null && (typeof draft.position !== 'string' || draft.position.length > 200))) {
      localStorage.removeItem(key); return null;
    }
    return draft;
  } catch { return null; }
}
function setup() {
  if (!owner) return;
  document.querySelectorAll('[data-work-form]').forEach(form => {
    if (forms.has(form)) return;
    forms.add(form);
    const itemPrefix = prefix + form.dataset.workKey + ':';
    const key = itemPrefix + tabId;
    const status = form.querySelector('[data-work-status]');
    const notice = form.querySelector('[data-work-draft]');
    const message = form.querySelector('[data-work-draft-message]');
    const restore = form.querySelector('[data-work-restore]');
    const discard = form.querySelector('[data-work-discard]');
    let baseline = JSON.stringify(values(form));
    let posting = false;
    let draftKey = key;
    let draft = readDraft(key);
    if (!draft) {
      try {
        const latest = Object.keys(localStorage).filter(name => name.startsWith(itemPrefix))
          .map(key => ({key, draft: readDraft(key)})).filter(entry => entry.draft)
          .sort((a, b) => b.draft.savedAt - a.draft.savedAt)[0];
        draft = latest?.draft;
        draftKey = latest?.key;
      } catch { /* Хранилище необязательно. */ }
    }
    function removeDraft() {
      try { localStorage.removeItem(key); } catch { /* Хранилище необязательно. */ }
      unprotected.delete(form);
    }
    function persist() {
      if (JSON.stringify(values(form)) === baseline && !form.hasAttribute('data-work-error')) {
        removeDraft(); notice.hidden = true; status.textContent = 'Сохранено'; return;
      }
      status.textContent = 'Есть несохранённые изменения';
      try {
        localStorage.setItem(key, JSON.stringify({...values(form), savedAt: Date.now(), version: form.elements.expected_version.value}));
        unprotected.delete(form);
        message.textContent = 'Черновик на этом устройстве. Для сохранения в Busyer нажми кнопку ниже.';
      } catch {
        unprotected.add(form);
        message.textContent = 'Браузер не разрешил сохранить черновик. Сохрани заметки перед выходом.';
      }
      notice.hidden = false; discard.hidden = false; restore.hidden = true;
    }
    if (draft && JSON.stringify({body: draft.body, next_step: draft.next_step, next_step_minutes: draft.next_step_minutes || '', position: draft.position || ''}) !== baseline) {
      notice.hidden = restore.hidden = discard.hidden = false;
      message.textContent = 'Есть несохранённый черновик заметок.';
    }
    if (form.hasAttribute('data-work-error')) persist();
    form.addEventListener('input', persist);
    restore.addEventListener('click', () => {
      form.elements.body.value = draft.body;
      form.elements.next_step.value = draft.next_step;
      if (form.elements.next_step_minutes) form.elements.next_step_minutes.value = draft.next_step_minutes || '';
      if (form.elements.position) form.elements.position.value = draft.position || '';
      persist();
      if (draft.version !== form.elements.expected_version.value) {
        message.textContent = 'Заметки менялись после черновика. Сравни текст перед сохранением.';
      }
      form.elements.body.focus();
    });
    discard.addEventListener('click', () => {
      removeDraft();
      // Удаляем предложенный черновик, даже если он пришёл из другой вкладки.
      // Её более свежий текст, появившийся после открытия формы, сохраняем.
      if (draft && draftKey !== key) {
        try {
          if (JSON.stringify(readDraft(draftKey)) === JSON.stringify(draft)) localStorage.removeItem(draftKey);
        } catch { /* Хранилище необязательно. */ }
      }
      draft = null;
      restore.hidden = discard.hidden = true;
      message.textContent = 'Черновик удалён. Текст в форме оставлен.';
      // Без черновика предупреждаем при уходе с несохранённым текстом.
      if (JSON.stringify(values(form)) !== baseline) unprotected.add(form);
    });
    form.addEventListener('keydown', event => {
      if (window.BusyerShortcuts.savesNotes(event)) {
        event.preventDefault(); form.requestSubmit(form.querySelector('button[type="submit"]'));
      }
    });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (posting) return;
      posting = true;
      const finish = event.submitter?.hasAttribute('data-finish-focus');
      const target = event.submitter?.getAttribute('formaction') || form.action;
      const snapshot = JSON.stringify(values(form));
      const data = new FormData(form);
      if (finish) form.querySelectorAll('textarea').forEach(field => { field.readOnly = true; });
      status.textContent = 'Сохраняем…';
      try {
        const response = await fetch(target, {method: 'POST', body: data, credentials: 'same-origin', headers: {'Accept': 'application/json'}});
        if (new URL(response.url).pathname === '/login') { location.assign('/login'); return; }
        if (!response.ok) {
          const error = new Error(await responseError(response));
          error.conflict = response.status === 409;
          throw error;
        }
        const result = await response.json();
        form.elements.expected_version.value = result.version;
        const summary = form.closest('[data-record-id]')?.querySelector('[data-resume-summary]');
        if (summary) {
          summary.querySelector('[data-resume-text]').textContent = result.next_step;
          summary.hidden = !result.next_step && !result.position;
          const position = summary.querySelector('[data-resume-position]');
          if (position) {
            position.textContent = result.position || '';
            summary.querySelector('[data-position-summary]').hidden = !result.position;
            summary.querySelector('[data-next-step-summary]').hidden = !result.next_step;
          }
          const duration = summary.querySelector('[data-resume-duration]');
          if (duration) { duration.hidden = !result.next_step_minutes; duration.textContent = `Маленький шаг · ${result.next_step_minutes} мин`; }
        }
        const focusPosition = document.querySelector('[data-focus-position]');
        if (focusPosition) { focusPosition.hidden = !result.position; focusPosition.querySelector('p').textContent = result.position || ''; }
        form.removeAttribute('data-work-error');
        baseline = snapshot;
        form.querySelector('[data-form-error]')?.remove();
        if (JSON.stringify(values(form)) === snapshot) { removeDraft(); notice.hidden = true; status.textContent = 'Сохранено'; }
        else persist();
        if (finish) location.assign(result.redirect_url);
      } catch (error) {
        persist(); formError(form, error.message || 'Не удалось сохранить заметки. Текст остался в форме.');
        if (error.conflict && !form.querySelector('[data-fresh-work]')) {
          const link = document.createElement('a');
          link.href = `/focus/${form.dataset.workKey}`;
          link.target = '_blank'; link.rel = 'noopener noreferrer';
          link.dataset.freshWork = ''; link.className = 'quiet-link';
          link.textContent = 'Открыть сохранённую версию';
          form.querySelector('[data-form-error]')?.append(document.createTextNode(' '), link);
        }
        status.textContent = 'Не сохранено';
      } finally {
        posting = false;
        form.querySelectorAll('button').forEach(button => { button.disabled = false; });
        form.querySelectorAll('textarea').forEach(field => { field.readOnly = false; });
      }
    });
  });
}
if (owner) {
  try { Object.keys(localStorage).filter(key => key.startsWith(prefix)).forEach(readDraft); } catch { /* Без хранилища можно сохранять на сервер. */ }
  document.addEventListener('submit', event => {
    if (new URL(event.target.action).pathname !== '/logout') return;
    try { Object.keys(localStorage).filter(key => key.startsWith(prefix)).forEach(key => localStorage.removeItem(key)); } catch { /* Не мешаем выходу. */ }
    unprotected.clear();
  });
}
window.addEventListener('beforeunload', event => {
  if ([...unprotected].some(form => form.isConnected)) { event.preventDefault(); event.returnValue = ''; }
});
setup();
document.addEventListener('busyer:panel-loaded', setup);

// При запрещённом хранилище не теряем текст от Esc, стрелок или закрытия панели.
document.addEventListener('busyer:before-panel-change', event => {
  const unsafe = [...unprotected].some(form => form.isConnected && form.closest('#item-panel[open]'));
  if (!unsafe) return;
  if (!window.confirm('Заметки ещё не сохранены, а локальный черновик недоступен. Закрыть их без сохранения?')) event.preventDefault();
  else [...unprotected].filter(form => form.closest('#item-panel[open]')).forEach(form => unprotected.delete(form));
});
