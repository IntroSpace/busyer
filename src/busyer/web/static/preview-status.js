// Короткий опрос только открытой записи: снимок появляется после фоновой задачи.
(() => {
  const active = new WeakSet();
  function watchPreviews() {
    document.querySelectorAll('[data-preview-pending]').forEach(element => {
      if (active.has(element)) return;
      active.add(element);
      let attempts = 0;
      async function check() {
        if (!element.isConnected || (element.closest('dialog') && !element.closest('dialog').open) || ++attempts > 30) return;
        try {
          const response = await fetch(element.dataset.previewPending, {credentials: 'same-origin'});
          if (!response.ok || response.redirected) return;
          const status = await response.json();
          if (!element.isConnected) return;
          if (status.state === 'ready') {
            const existing = element.closest('.record-content')?.querySelector('.resource-cover');
            if (existing) {
              existing.src = status.image_url;
              existing.closest('a[data-image-preview]').href = status.image_url;
              element.remove();
              return;
            }
            const link = document.createElement('a');
            link.className = 'record-image-link';
            link.href = status.image_url;
            link.setAttribute('data-image-preview', '');
            link.setAttribute('aria-haspopup', 'dialog');
            link.setAttribute('aria-controls', 'image-preview');
            link.setAttribute('aria-label', 'Открыть снимок крупнее');
            const image = document.createElement('img');
            image.className = 'resource-cover';
            image.src = status.image_url;
            image.alt = 'Снимок страницы у заголовка';
            link.append(image);
            element.replaceWith(link);
            return;
          }
          if (status.state === 'idle') {
            element.textContent = 'Снимок ещё не создан. Нажми «Обновить превью» в подробностях.';
            return;
          }
          if (status.state === 'failed' || status.state === 'disabled') {
            element.textContent = status.error || 'Снимок недоступен. Его можно обновить в подробностях.';
            return;
          }
        } catch { /* Сохранённая запись доступна и при временном сбое сети. */ }
        if (attempts < 30) setTimeout(check, 1500);
        else element.textContent = 'Снимок пока не готов. Позже можно обновить превью в подробностях.';
      }
      setTimeout(check, 1200);
    });
  }
  watchPreviews();
  document.addEventListener('busyer:panel-loaded', watchPreviews);
})();
