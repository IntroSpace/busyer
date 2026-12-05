// Один просмотрщик для обычной страницы и записей, загруженных в боковую панель.
(() => {
  const dialog = document.querySelector('#image-preview');
  if (!dialog) return;
  const image = dialog.querySelector('[data-image-preview-full]');
  const title = dialog.querySelector('#image-preview-title');
  const status = dialog.querySelector('[data-image-preview-status]');
  let opener;

  document.addEventListener('click', event => {
    const link = event.target.closest('a[data-image-preview]');
    if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    opener = link;
    title.textContent = link.closest('.record-content')?.querySelector('.record-title')?.textContent || 'Превью страницы';
    image.alt = link.querySelector('img')?.alt || 'Снимок страницы';
    image.hidden = true;
    status.hidden = false;
    status.textContent = 'Загружаем снимок…';
    dialog.showModal();
    image.src = link.href;
  });
  image.addEventListener('load', () => {
    if (!dialog.open) return;
    image.hidden = false;
    status.hidden = true;
  });
  image.addEventListener('error', () => {
    if (!dialog.open) return;
    image.hidden = true;
    status.hidden = false;
    status.textContent = 'Не удалось загрузить снимок. Закрой превью и попробуй снова.';
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    image.removeAttribute('src');
    image.hidden = true;
    if (opener?.isConnected) opener.focus({preventScroll: true});
  });
})();
