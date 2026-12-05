// Общая граница AJAX: собственные ответы, сообщения сервера и обновление текущего списка.
export async function responseError(response) {
  const page = new DOMParser().parseFromString(await response.text(), 'text/html');
  return page.querySelector('[role="alert"]')?.textContent?.trim() || 'Не удалось выполнить действие. Попробуй ещё раз.';
}

export async function postForm(form, json = true) {
  const response = await fetch(form.action, {
    method: 'POST', body: new FormData(form), credentials: 'same-origin',
    headers: {'Accept': json ? 'application/json' : 'text/html'}
  });
  if (new URL(response.url).pathname === '/login') { location.assign('/login'); throw new Error('Войди снова.'); }
  return response;
}

export function formError(form, message) {
  let error = form.querySelector('[data-form-error]');
  if (!error) {
    error = document.createElement('p');
    error.dataset.formError = '';
    error.className = 'error-message';
    error.setAttribute('role', 'alert');
    form.append(error);
  }
  error.textContent = message;
}

let refreshRequest;
export async function refreshWorkspace() {
  refreshRequest?.abort();
  const controller = new AbortController();
  refreshRequest = controller;
  try {
    const response = await fetch(location.href, {credentials: 'same-origin', signal: controller.signal});
    if (response.redirected) { location.assign(response.url); return; }
    if (!response.ok) throw new Error('Не удалось обновить список. Обнови страницу.');
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    const next = page.querySelector('#content');
    const workspace = document.querySelector('.workspace');
    if (!next || !workspace) throw new Error('Не удалось обновить список. Обнови страницу.');
    if (controller.signal.aborted) return;
    const scrollTop = workspace.scrollTop;
    workspace.innerHTML = next.innerHTML;
    workspace.scrollTop = scrollTop;
    document.dispatchEvent(new Event('busyer:workspace-updated'));
  } catch (error) {
    if (error.name !== 'AbortError') throw error;
  }
}
