// Общие сочетания для списка, панели и заметок. Проверки контекста остаются у обработчиков.
(() => {
  let preferences = {};
  try { preferences = JSON.parse(document.documentElement.dataset?.preferences || '{}'); } catch { /* Стандартные клавиши. */ }
  const letters = {n: ['KeyN', 'n', 'т'], a: ['KeyA', 'a', 'ф'], b: ['KeyB', 'b', 'и'], j: ['KeyJ', 'j', 'о'], k: ['KeyK', 'k', 'л']};
  function letter(event, key) {
    const binding = letters[key];
    return !!binding && (event.code === binding[0] || binding.slice(1).includes(event.key.toLowerCase()));
  }
  function navigationDelta(event) {
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return 0;
    switch (preferences.shortcut_navigation || 'vertical') {
      case 'vertical': return event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0;
      case 'horizontal': return event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      case 'vim': return letter(event, 'j') ? 1 : letter(event, 'k') ? -1 : 0;
      default: return 0;
    }
  }
  window.BusyerShortcuts = Object.freeze({
    navigationDelta,
    opensPalette(event) {
      return !!(event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey &&
        !event.isComposing && !event.repeat && letter(event, 'k');
    },
    creates(event) { return letter(event, preferences.shortcut_create || 'n'); },
    savesNotes(event) {
      return preferences.shortcut_save !== false && (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey &&
        event.key === 'Enter' && !event.isComposing && !event.repeat;
    },
  });
})();
