import {formError, responseError} from './workspace.js';

// Список заменяется целиком только после успешного сохранения его версии.
const roots = () => [...document.querySelectorAll('[data-checklist]')];
const edited = root => [...root.querySelectorAll('input[name="title"]')].some(input => input.value !== input.defaultValue);
function enhance() { roots().forEach(root => { root.dataset.enhanced = ''; }); }
enhance();
document.addEventListener('busyer:panel-loaded', enhance);
document.addEventListener('submit', async event => {
  const form = event.target;
  const root = form.closest('[data-checklist]');
  if (!root) return;
  event.preventDefault();
  if (root.dataset.busy) return;
  const otherEdits = [...root.querySelectorAll('input[name="title"]')].some(input => input.form !== form && input.value !== input.defaultValue);
  if (otherEdits) {
    formError(form, 'Сначала сохрани изменение другого шага или новый пункт.');
    if (form.elements.done) form.elements.done.checked = form.elements.done.defaultChecked;
    return;
  }
  if (form.elements.operation.value === 'remove' && !confirm('Удалить этот шаг из чек-листа?')) return;
  const data = new FormData(form);
  const entryId = form.elements.entry_id?.value;
  const open = root.querySelector('details').open;
  const controls = [...root.querySelectorAll('input, button')].filter(control => !control.disabled);
  root.dataset.busy = 'true';
  controls.forEach(control => { control.disabled = true; });
  try {
    const response = await fetch(form.action, {method: 'POST', body: data, credentials: 'same-origin', headers: {'Accept': 'text/html+checklist'}});
    if (new URL(response.url).pathname === '/login') { location.assign('/login'); return; }
    if (!response.ok || response.headers.get('X-Busyer-Checklist') !== '1') throw new Error(await responseError(response));
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    const next = page.querySelector('[data-checklist]');
    if (!next) throw new Error('Обнови запись, чтобы увидеть сохранённые шаги.');
    if (!root.isConnected) return;
    next.dataset.enhanced = '';
    next.querySelector('details').open = open;
    root.replaceWith(next);
    const target = entryId && next.querySelector(`[data-checklist-entry="${entryId}"] input[type="checkbox"]`);
    (target || next.querySelector('[data-checklist-add]'))?.focus({preventScroll: true});
    next.querySelector('[data-checklist-status]').textContent = 'Сохранено';
  } catch (error) {
    if (form.elements.done) form.elements.done.checked = form.elements.done.defaultChecked;
    formError(form, error.message || 'Не удалось сохранить шаг. Текст остался в форме.');
  } finally {
    delete root.dataset.busy;
    controls.forEach(control => { control.disabled = false; });
  }
}, true);
window.addEventListener('beforeunload', event => {
  if (roots().some(edited)) { event.preventDefault(); event.returnValue = ''; }
});
document.addEventListener('busyer:before-panel-change', event => {
  if (!roots().some(edited)) return;
  if (!confirm('Есть несохранённый текст чек-листа. Закрыть его без сохранения?')) event.preventDefault();
});
