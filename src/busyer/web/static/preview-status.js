import {postForm, responseError} from './workspace.js';

// Одна тихая строка под снимком. Опрос идёт только пока открытая запись ожидает рендер.
const watchers = new WeakMap();
function setupPreviews() {
  document.querySelectorAll('[data-site-preview]').forEach(root => {
    if (watchers.has(root)) return;
    const label = root.querySelector('[data-preview-label]');
    const button = root.querySelector('[data-preview-refresh] button');
    const explanation = root.querySelector('[data-preview-error]');
    label.addEventListener('click', () => {
      explanation.hidden = !explanation.hidden;
      label.setAttribute('aria-expanded', String(!explanation.hidden));
    });
    let timer;
    let attempts = 0;
    let pending = false;
    let generation = 0;
    const connected = () => root.isConnected && (!root.closest('dialog') || root.closest('dialog').open);
    function text(message, detail = '') {
      label.textContent = message;
      label.title = detail;
      label.disabled = !detail;
      label.setAttribute('aria-expanded', 'false');
      explanation.textContent = detail;
      explanation.hidden = true;
    }
    function busy(value) { pending = value; if (button) button.disabled = value; }
    function picture(status) {
      if (!status.image_url) return;
      let image = root.querySelector('.resource-cover');
      if (!image) {
        const link = document.createElement('a');
        link.className = 'record-image-link';
        link.dataset.imagePreview = '';
        link.setAttribute('aria-haspopup', 'dialog');
        link.setAttribute('aria-controls', 'image-preview');
        link.setAttribute('aria-label', 'Открыть превью крупнее');
        image = document.createElement('img');
        image.className = 'resource-cover';
        image.alt = 'Снимок страницы у заголовка';
        link.append(image);
        root.prepend(link);
      }
      if (image.getAttribute('src') !== status.image_url) image.src = status.image_url;
      image.closest('a').href = status.image_url;
    }
    async function check() {
      if (!connected()) return;
      const current = generation;
      try {
        const response = await fetch(root.dataset.previewStatus, {credentials: 'same-origin'});
        if (!response.ok || response.redirected) throw new Error('Не удалось проверить снимок.');
        const status = await response.json();
        if (!connected() || current !== generation) return;
        picture(status);
        busy(status.state === 'pending');
        if (status.state === 'pending') {
          text('Обновляем снимок…');
          if (++attempts < 30) { timer = setTimeout(check, 1500); return; }
          busy(false);
          text('Снимок пока не готов', 'Можно повторить обновление позже.');
        } else if (status.state === 'ready') text(`Снимок · ${status.updated_label}`);
        else if (status.state === 'failed') text('Не удалось обновить снимок', status.error);
        else if (status.state === 'disabled') text('Загрузка снимков отключена');
        else text('Снимок ещё не создан');
      } catch (error) {
        if (current !== generation || !connected()) return;
        busy(false);
        text('Не удалось проверить снимок', error.message);
      }
    }
    async function refresh(form) {
      if (pending) return;
      generation++;
      busy(true);
      clearTimeout(timer);
      text('Обновляем снимок…');
      try {
        const response = await postForm(form);
        if (!response.ok) throw new Error(await responseError(response));
        attempts = 0;
        timer = setTimeout(check, 1200);
      } catch (error) { busy(false); text('Не удалось обновить снимок', error.message); }
    }
    watchers.set(root, {refresh});
    if (root.hasAttribute('data-preview-enabled')) timer = setTimeout(check, 500);
  });
}
document.addEventListener('submit', event => {
  const form = event.target.closest('[data-preview-refresh]');
  if (!form) return;
  const watcher = watchers.get(form.closest('[data-site-preview]'));
  if (!watcher) return;
  event.preventDefault();
  watcher.refresh(form);
});
setupPreviews();
document.addEventListener('busyer:panel-loaded', setupPreviews);
document.addEventListener('busyer:workspace-updated', setupPreviews);
