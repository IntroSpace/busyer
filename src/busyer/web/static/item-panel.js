import {clearDraft} from './drafts.js';
import {formError, postForm, refreshWorkspace, responseError} from './workspace.js';

// Панель читает тот же серверный шаблон и обновляет список в его текущем контексте.
const panel = document.querySelector('#item-panel');
if (panel) {
  const layout = panel.closest('.workspace-layout');
  const workspace = layout.querySelector('.workspace');
  const content = panel.querySelector('[data-panel-content]');
  const permalink = panel.querySelector('[data-panel-permalink]');
  const closeButton = panel.querySelector('[data-close-panel]');
  const previous = panel.querySelector('[data-panel-previous]');
  const next = panel.querySelector('[data-panel-next]');
  const position = panel.querySelector('[data-panel-position]');
  const narrowScreen = window.matchMedia('(max-width: 1100px)');
  let pendingRequest;
  let selectedLink;
  let selectedUrl;
  let lastIndex = 0;

  function links() {
    const candidates = [...workspace.querySelectorAll('a[data-item-preview]')];
    return candidates.filter((link, index) => candidates.findIndex(other => other.href === link.href) === index);
  }
  function updateNavigation() {
    const items = links();
    const index = items.findIndex(link => link.href === selectedUrl);
    previous.disabled = index < 0 ? lastIndex <= 0 : index === 0;
    next.disabled = index < 0 ? !items.length : index === items.length - 1;
    position.textContent = index >= 0 ? `${index + 1} / ${items.length}` : '';
    if (index >= 0) lastIndex = index;
  }
  function clearSelection() {
    workspace.querySelectorAll('[data-item-preview][aria-expanded="true"]').forEach(link => {
      link.setAttribute('aria-expanded', 'false');
      link.closest('[data-item-row]')?.classList.remove('is-selected');
    });
  }
  function highlightSelection() {
    clearSelection();
    const link = links().find(item => item.href === selectedUrl);
    if (link) {
      selectedLink = link;
      link.setAttribute('aria-expanded', 'true');
      link.closest('[data-item-row]')?.classList.add('is-selected');
    }
    updateNavigation();
  }
  function closePanel() {
    if (!document.dispatchEvent(new Event('busyer:before-panel-change', {cancelable: true}))) return;
    pendingRequest?.abort();
    if (panel.open) panel.close();
  }
  async function loadRecord(url, {focus = false, edit = false} = {}) {
    if (!document.dispatchEvent(new Event('busyer:before-panel-change', {cancelable: true}))) return;
    pendingRequest?.abort();
    const controller = new AbortController();
    pendingRequest = controller;
    selectedUrl = url;
    highlightSelection();
    permalink.href = url;
    content.textContent = 'Загружаем запись…';
    content.scrollTop = 0;
    content.setAttribute('aria-busy', 'true');
    if (!panel.open) {
      if (narrowScreen.matches) panel.showModal();
      else panel.show();
      layout.classList.add('panel-open');
    }
    try {
      const response = await fetch(`${new URL(url).pathname}/panel${edit ? '/edit' : ''}`, {
        signal: controller.signal, credentials: 'same-origin', headers: {'Accept': 'text/html'}
      });
      if (response.redirected) { location.assign(response.url); return; }
      if (!response.ok || response.headers.get('X-Busyer-Panel') !== 'item') throw new Error(await responseError(response));
      const html = await response.text();
      if (controller.signal.aborted) return;
      content.innerHTML = html;
      content.scrollTop = 0;
      document.dispatchEvent(new Event('busyer:panel-loaded'));
      if (edit) content.querySelector('[name="title"]').focus();
      else if ((focus && narrowScreen.matches) || document.activeElement === document.body) closeButton.focus();
    } catch (error) {
      if (error.name !== 'AbortError') content.textContent = error.message || 'Не удалось загрузить запись. Открой её отдельно кнопкой вверху панели.';
    } finally {
      if (pendingRequest === controller) content.removeAttribute('aria-busy');
    }
  }
  function move(offset) {
    const items = links();
    const index = items.findIndex(link => link.href === selectedUrl);
    const target = index >= 0 ? index + offset : (offset > 0 ? Math.min(lastIndex, items.length - 1) : lastIndex - 1);
    const link = items[target];
    if (!link) return;
    selectedLink = link;
    loadRecord(link.href);
    if (!narrowScreen.matches) link.scrollIntoView({block: 'nearest'});
  }
  previous.addEventListener('click', () => move(-1));
  next.addEventListener('click', () => move(1));
  panel.addEventListener('close', () => {
    if (panel.open) return;
    pendingRequest?.abort();
    layout.classList.remove('panel-open');
    clearSelection();
    if (selectedLink?.isConnected) selectedLink.focus({preventScroll: true});
    else workspace.focus({preventScroll: true});
  });
  closeButton.addEventListener('click', closePanel);
  function syncPanelMode() {
    if (!panel.open) return;
    // Не переоткрываем нижнюю панель поверх уже открытого снимка.
    if (document.querySelector('dialog:modal:not(.item-panel)')) return;
    if (narrowScreen.matches === panel.matches(':modal')) return;
    const focused = panel.contains(document.activeElement) ? document.activeElement : null;
    panel.close();
    if (narrowScreen.matches) panel.showModal();
    else panel.show();
    focused?.focus({preventScroll: true});
  }
  narrowScreen.addEventListener('change', syncPanelMode);
  document.addEventListener('close', event => { if (event.target !== panel) syncPanelMode(); }, true);
  document.addEventListener('keydown', event => {
    if (event.defaultPrevented || event.isComposing || document.querySelector('dialog:modal:not(.item-panel)')) return;
    const editing = event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"], [role="separator"]');
    if (event.key === 'Escape' && panel.open) {
      event.preventDefault();
      if (event.repeat) return;
      if (panel.querySelector('[data-item-form]')) loadRecord(selectedUrl, {focus: true});
      else closePanel();
      return;
    }
    if ((panel.open && panel.querySelector('[data-item-form]')) || event.target.closest('[data-work-form]') || editing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    const delta = window.BusyerShortcuts.navigationDelta(event);
    if (!delta) return;
    if (!panel.open) {
      const focusedLink = event.target.closest('a[data-item-preview]');
      if (!focusedLink) return;
      selectedUrl = focusedLink.href;
    }
    event.preventDefault();
    move(delta);
  });
  document.addEventListener('click', event => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const editor = event.target.closest('[data-panel-edit], [data-panel-cancel]');
    if (editor && panel.contains(editor)) {
      event.preventDefault();
      loadRecord(selectedUrl, {edit: editor.hasAttribute('data-panel-edit')});
      return;
    }
    const link = event.target.closest('a[data-item-preview]');
    if (!link) return;
    event.preventDefault();
    selectedLink = link;
    loadRecord(link.href, {focus: true});
  });
  panel.addEventListener('submit', async event => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method.toLowerCase() !== 'post') return;
    if (form.closest('[data-checklist]')) return;
    if (form.action.endsWith('/state') || form.matches('[data-preview-refresh], [data-work-form]')) return;
    event.preventDefault();
    const recordUrl = selectedUrl;
    const editor = form.matches('[data-item-form]');
    try {
      const response = await postForm(form, editor);
      if (!response.ok) {
        if (editor && response.headers.get('X-Busyer-Panel') === 'item') {
          const html = await response.text();
          if (panel.open && selectedUrl === recordUrl && form.isConnected) {
            content.innerHTML = html;
            document.dispatchEvent(new Event('busyer:panel-loaded'));
            content.querySelector('[role="alert"]')?.scrollIntoView({block: 'nearest'});
          }
          return;
        }
        throw new Error(await responseError(response));
      }
      if (editor) clearDraft(form);
      await refreshWorkspace();
      if (panel.open && selectedUrl === recordUrl && form.isConnected) await loadRecord(recordUrl);
    } catch (error) {
      if (form.isConnected) formError(form, error.message);
    } finally {
      form.querySelectorAll('button').forEach(button => { button.disabled = false; });
    }
  });
  document.addEventListener('busyer:workspace-updated', highlightSelection);
  document.addEventListener('busyer:item-changed', event => {
    if (panel.open && selectedUrl === new URL(event.detail.item_url, location.origin).href) loadRecord(selectedUrl);
  });
}
