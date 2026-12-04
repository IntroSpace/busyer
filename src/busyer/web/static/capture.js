// Фрагмент URL не отправляется серверу. Черновик переживает вход в той же вкладке.
(() => {
  const key = 'busyer.capture';
  const form = document.querySelector('[data-capture-form]');
  const login = document.querySelector('[data-capture-login]');
  try {
    if (new URLSearchParams(location.search).get('capture') === 'saved') {
      sessionStorage.removeItem(key);
    }
    if (!form && !login) return;
    if (location.hash) {
      const params = new URLSearchParams(location.hash.slice(1));
      const draft = {
        url: (params.get('url') || '').slice(0, 2048),
        title: (params.get('title') || '').slice(0, 300),
        note: (params.get('text') || '').slice(0, 2000),
        savedAt: Date.now(),
      };
      if (/^https?:\/\//i.test(draft.url)) sessionStorage.setItem(key, JSON.stringify(draft));
      history.replaceState(null, '', location.pathname);
    }
    const draft = JSON.parse(sessionStorage.getItem(key) || 'null');
    if (!draft) return;
    if (!Number.isFinite(draft.savedAt) || Date.now() - draft.savedAt > 3600000) {
      sessionStorage.removeItem(key);
      return;
    }
    if (form && !form.hasAttribute('data-preserve-form')) {
      for (const name of ['url', 'title', 'note']) {
        if (typeof draft[name] === 'string') form.elements.namedItem(name).value = draft[name];
      }
    }
    // Сохраняем дополненный контекст и при неудачном сохранении или повторном входе.
    form?.addEventListener('input', () => {
      const value = {savedAt: Date.now()};
      for (const name of ['url', 'title', 'note']) value[name] = form.elements.namedItem(name).value;
      sessionStorage.setItem(key, JSON.stringify(value));
    });
  } catch {
    // При запрете sessionStorage остаётся обычная ручная форма.
  }
})();
