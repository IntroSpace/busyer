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
// Горячие клавиши не включают рамку Tab-навигации на уже выбранном элементе.
const shortcutNavigation = document.documentElement;
document.addEventListener('pointerdown', () => shortcutNavigation.removeAttribute('data-shortcut-navigation'));
document.addEventListener('keydown', event => {
  if (event.key === 'Tab') shortcutNavigation.removeAttribute('data-shortcut-navigation');
  const editing = event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="separator"]');
  if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === 'Escape') {
    const dialog = document.querySelector('dialog[open]');
    const cancel = document.querySelector('[data-editor-cancel]');
    if (dialog || cancel) shortcutNavigation.setAttribute('data-shortcut-navigation', '');
    if (cancel && !dialog && !event.repeat) { event.preventDefault(); cancel.click(); return; }
  }
  if (editing) return;
  const panel = document.querySelector('#item-panel[open]');
  const editor = panel?.querySelector('[data-item-form]');
  const blockingDialog = document.querySelector('dialog[open]:not(#item-panel)');
  const navigating = !editor && !blockingDialog && !event.target.closest('form') && (panel || event.target.closest('a[data-item-preview]'));
  if (navigating && window.BusyerShortcuts.navigationDelta(event)) {
    shortcutNavigation.setAttribute('data-shortcut-navigation', '');
  }
  const newItem = window.BusyerShortcuts.creates(event);
  if (newItem && !event.repeat && !editor && !blockingDialog && !event.target.closest('form')) {
    const link = document.querySelector('[data-new]');
    if (link) {
      event.preventDefault();
      if (panel && !document.dispatchEvent(new Event('busyer:before-panel-change', {cancelable: true}))) return;
      shortcutNavigation.setAttribute('data-shortcut-navigation', '');
      // На узком экране шапка за модальной панелью inert: сначала закрываем просмотр.
      panel?.close();
      link.click();
    }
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
  button.addEventListener('click', () => { if (history.length > 1) history.back(); else location.assign('/library'); });
});
// После возврата назад восстанавливаем только кнопки, заблокированные отправкой.
const submittedButtons = new Set();
document.addEventListener('submit', event => {
  const form = event.target;
  if (event.defaultPrevented || form.method.toLowerCase() !== 'post') return;
  form.querySelectorAll('button[type="submit"], button:not([type])').forEach(button => {
    if (button.matches(':disabled')) return;
    submittedButtons.add(button);
    button.disabled = true;
  });
});
window.addEventListener('pageshow', () => {
  submittedButtons.forEach(button => { button.disabled = false; });
  submittedButtons.clear();
});
