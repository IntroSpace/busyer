export function updateItemFields(form) {
  const kind = form.querySelector('input[type="hidden"][name="kind"]')?.value || form.querySelector('input[name="kind"]:checked')?.value;
  const url = form.querySelector('[data-url-field]');
  const due = form.querySelector('[data-due-field]');
  url.hidden = kind !== 'resource';
  url.querySelector('input').disabled = kind !== 'resource';
  url.querySelector('input').required = kind === 'resource';
  due.hidden = kind !== 'task';
  due.querySelector('input').disabled = kind !== 'task';
  form.querySelector('[name="title"]').required = kind !== 'resource';
  form.querySelector('[data-url-hint]').hidden = kind !== 'resource';
}
const initialized = new WeakSet();
export function setupItemForms(root = document) {
  root.querySelectorAll('[data-item-form]').forEach(form => {
    if (initialized.has(form)) return;
    initialized.add(form);
    form.querySelectorAll('input[name="kind"]').forEach(input => input.addEventListener('change', () => updateItemFields(form)));
    updateItemFields(form);
  });
}
setupItemForms();
document.addEventListener('busyer:panel-loaded', () => setupItemForms());
