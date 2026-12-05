import {formError, postForm, refreshWorkspace, responseError} from './workspace.js';

// Отмена привязана к конкретному серверному действию; токен не попадает в URL.
const notice = document.querySelector('[data-archive-notice]');
if (notice) {
  const button = notice.querySelector('[data-undo-archive]');
  const message = notice.querySelector('[data-archive-message]');
  let token;
  let csrf;
  let timeout;
  const panel = document.querySelector('#item-panel');
  panel?.addEventListener('close', () => {
    if (!panel.open) document.body.append(notice);
  });
  function announce(result, csrfToken) {
    clearTimeout(timeout);
    token = result.undo_token;
    csrf = csrfToken;
    message.textContent = result.state === 'archived' ? 'Запись в архиве.' : 'Состояние записи обновлено.';
    button.hidden = !token;
    button.disabled = false;
    notice.hidden = false;
    (document.querySelector('dialog:modal') || document.body).append(notice);
    timeout = setTimeout(() => { notice.hidden = true; token = null; }, token ? 15000 : 4000);
  }
  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !/^\/items\/[0-9a-f-]{36}\/state$/.test(new URL(form.action).pathname)) return;
    event.preventDefault();
    if (!document.dispatchEvent(new Event('busyer:before-panel-change', {cancelable: true}))) return;
    try {
      const response = await postForm(form);
      if (!response.ok) throw new Error(await responseError(response));
      const result = await response.json();
      // Показываем возможность отмены даже если обновление списка временно не удалось.
      announce(result, form.elements.namedItem('csrf_token').value);
      await refreshWorkspace();
      document.dispatchEvent(new CustomEvent('busyer:item-changed', {detail: result}));
    } catch (error) { if (form.isConnected) formError(form, error.message); }
    finally { form.querySelectorAll('button').forEach(button => { button.disabled = false; }); }
  });
  button.addEventListener('click', async () => {
    if (!token || button.disabled) return;
    button.disabled = true;
    clearTimeout(timeout);
    try {
      const response = await fetch('/items/actions/undo-archive', {
        method: 'POST', credentials: 'same-origin',
        body: new URLSearchParams({csrf_token: csrf, token}), headers: {'Accept': 'application/json'}
      });
      if (!response.ok || response.redirected) throw new Error(await responseError(response));
      const result = await response.json();
      message.textContent = 'Архивирование отменено.';
      button.hidden = true;
      token = null;
      await refreshWorkspace();
      document.dispatchEvent(new CustomEvent('busyer:item-changed', {detail: result}));
    } catch (error) { message.textContent = error.message; button.hidden = true; }
    finally { timeout = setTimeout(() => { notice.hidden = true; }, 6000); }
  });
}
