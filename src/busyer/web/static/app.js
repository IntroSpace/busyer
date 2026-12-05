// Сервер хранит данные и проверяет права. JS отвечает только за удобство интерфейса.
const toast = document.querySelector('#toast');
let toastTimeout;
function showToast(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => { toast.hidden = true; }, 3500);
}
document.querySelectorAll('[data-open]').forEach(button => {
  button.addEventListener('click', () => document.getElementById(button.dataset.open)?.showModal());
});
document.querySelectorAll('[data-close]').forEach(button => {
  button.addEventListener('click', () => button.closest('dialog').close());
});
document.querySelectorAll('dialog').forEach(dialog => {
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });
});
document.addEventListener('keydown', event => {
  const editing = event.target.closest('input, textarea, select, [contenteditable="true"]');
  if (event.key.toLowerCase() === 'n' && !editing && !event.ctrlKey && !event.metaKey && !event.altKey && !document.querySelector('dialog[open]')) {
    const link = document.querySelector('[data-new]');
    if (link) { event.preventDefault(); link.click(); }
  }
});
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-copy]');
  if (!button) return;
  try { await navigator.clipboard.writeText(button.dataset.copy); showToast('Ссылка скопирована'); }
  catch { showToast('Не удалось скопировать. Скопируй адрес из ссылки вручную.'); }
});
document.addEventListener('click', event => {
  event.target.closest('[data-dismiss]')?.closest('.notice')?.remove();
});
document.addEventListener('change', event => {
  if (event.target.matches('[data-auto-submit]')) event.target.form.requestSubmit();
});
document.addEventListener('invalid', event => {
  const section = event.target.closest('details');
  if (section) section.open = true;
}, true);
document.querySelectorAll('[data-back]').forEach(button => {
  button.addEventListener('click', () => { if (history.length > 1) history.back(); else location.assign('/'); });
});
const itemForm = document.querySelector('[data-item-form]');
if (itemForm) {
  function updateFields() {
    const kind = itemForm.querySelector('input[type="hidden"][name="kind"]')?.value || itemForm.querySelector('input[name="kind"]:checked')?.value;
    const urlField = itemForm.querySelector('[data-url-field]');
    const dueField = itemForm.querySelector('[data-due-field]');
    urlField.hidden = kind !== 'resource';
    urlField.querySelector('input').disabled = kind !== 'resource';
    urlField.querySelector('input').required = kind === 'resource';
    itemForm.querySelector('[data-url-hint]').hidden = kind !== 'resource';
    dueField.hidden = kind !== 'task';
    dueField.querySelector('input').disabled = kind !== 'task';
    itemForm.querySelector('[name="title"]').required = kind !== 'resource';
  }
  itemForm.querySelectorAll('input[name="kind"]').forEach(input => input.addEventListener('change', updateFields));
  updateFields();
}
document.addEventListener('submit', event => {
  const form = event.target;
  if (form.method.toLowerCase() !== 'post') return;
  form.querySelectorAll('button[type="submit"], button:not([type])').forEach(button => { button.disabled = true; });
});
window.addEventListener('pageshow', () => document.querySelectorAll('button:disabled').forEach(button => { button.disabled = false; }));
