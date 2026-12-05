// Проверяем настоящий обработчик без браузера, npm и сторонних зависимостей.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = readFileSync(resolve(__dirname, '../../src/busyer/web/static/app.js'), 'utf8');

function workspace({panelOpen = false, editor = false, modal = false, newShortcut = true, standaloneEditor = false, canLeaveNotes = true} = {}) {
  const listeners = new Map();
  const attributes = new Set();
  const actions = [];
  const panel = {
    querySelector: () => editor ? {} : null,
    close() { panelOpen = false; actions.push('close'); },
  };
  const document = {
    documentElement: {
      setAttribute: name => attributes.add(name),
      removeAttribute: name => attributes.delete(name),
    },
    querySelectorAll: () => [],
    querySelector(selector) {
      if (selector === 'dialog[open]') return panelOpen || modal ? {} : null;
      if (selector === '[data-editor-cancel]' && standaloneEditor) return {click: () => actions.push('cancel-edit')};
      if (selector === '#item-panel[open]') return panelOpen ? panel : null;
      if (selector === 'dialog[open]:not(#item-panel)') return modal ? {} : null;
      if (selector === '[data-new]' && newShortcut) return {click: () => actions.push('create')};
      return null;
    },
    dispatchEvent: () => canLeaveNotes,
    addEventListener: (type, callback) => listeners.set(type, callback),
  };
  const context = {document, window: {addEventListener() {}}, setTimeout, clearTimeout, Event};
  runInNewContext(readFileSync(resolve(__dirname, '../../src/busyer/web/static/shortcuts.js'), 'utf8'), context);
  runInNewContext(source, context);
  return {
    actions, attributes,
    press(options = {}, {editing = false, form = false, record = false} = {}) {
      const event = {
        key: 'n', code: 'KeyN',
        target: {
          closest(selector) {
            if (selector === 'form') return form ? {} : null;
            if (selector === 'a[data-item-preview]') return record ? {} : null;
            return editing ? {} : null;
          },
        },
        preventDefault() { this.defaultPrevented = true; },
        ...options,
      };
      listeners.get('keydown')(event);
      return event;
    },
    pointer: () => listeners.get('pointerdown')(),
  };
}

for (const key of ['n', 'N', 'т', 'Т']) {
  test(`${key} creates an item from the open reading panel`, () => {
    const page = workspace({panelOpen: true});
    assert.equal(page.press({key}).defaultPrevented, true);
    assert.deepEqual(page.actions, ['close', 'create']);
  });
}

test('Russian key works when the physical key code is unavailable', () => {
  const page = workspace();
  page.press({key: 'т', code: 'Unidentified'});
  assert.deepEqual(page.actions, ['create']);
});

test('an open editor blocks creation even when focus is on its header', () => {
  const page = workspace({panelOpen: true, editor: true});
  page.press();
  assert.deepEqual(page.actions, []);
});

test('a closed panel with a previous editor does not block creation', () => {
  const page = workspace({editor: true});
  page.press();
  assert.deepEqual(page.actions, ['create']);
});

test('help and image dialogs block creation', () => {
  const page = workspace({panelOpen: true, modal: true});
  page.press();
  assert.deepEqual(page.actions, []);
});

test('creation, editing and settings pages without a shortcut stay in place', () => {
  const page = workspace({newShortcut: false});
  page.press();
  assert.deepEqual(page.actions, []);
});

test('text controls and form buttons do not start creation', () => {
  const page = workspace({panelOpen: true});
  page.press({}, {editing: true});
  page.press({}, {form: true});
  assert.deepEqual(page.actions, []);
});

test('modifiers, composition, repeat and handled events do not start creation', () => {
  const page = workspace();
  for (const options of [{ctrlKey: true}, {metaKey: true}, {altKey: true},
    {isComposing: true}, {repeat: true}, {defaultPrevented: true}, {key: 'g', code: 'KeyG'}]) {
    page.press(options);
  }
  assert.deepEqual(page.actions, []);
});

test('only record navigation hides focus, and Tab or pointer restores it', () => {
  const page = workspace();
  page.press({key: 'ArrowDown', code: 'ArrowDown'});
  assert.equal(page.attributes.size, 0);
  page.press({key: 'ArrowDown', code: 'ArrowDown'}, {record: true});
  assert.equal(page.attributes.has('data-shortcut-navigation'), true);
  page.press({key: 'Tab', code: 'Tab'});
  assert.equal(page.attributes.size, 0);
  page.press({key: 'ArrowUp', code: 'ArrowUp'}, {record: true});
  page.pointer();
  assert.equal(page.attributes.size, 0);
});

test('arrows in an editor do not hide the visible control focus', () => {
  const page = workspace({panelOpen: true, editor: true});
  page.press({key: 'ArrowDown', code: 'ArrowDown'});
  assert.equal(page.attributes.size, 0);
});

test('Escape leaves a standalone editor even from a text field', () => {
  const page = workspace({newShortcut: false, standaloneEditor: true});
  assert.equal(page.press({key: 'Escape', code: 'Escape'}, {editing: true}).defaultPrevented, true);
  assert.deepEqual(page.actions, ['cancel-edit']);
});

test('Escape never leaves the standalone editor through a modal or composition', () => {
  const page = workspace({newShortcut: false, standaloneEditor: true, modal: true});
  page.press({key: 'Escape', code: 'Escape'});
  assert.deepEqual(page.actions, []);
  const composing = workspace({standaloneEditor: true});
  composing.press({key: 'Escape', code: 'Escape', isComposing: true});
  assert.deepEqual(composing.actions, []);
});


test('creation keeps the panel when unsaved notes reject leaving', () => {
  const page = workspace({panelOpen: true, canLeaveNotes: false});
  page.press();
  assert.deepEqual(page.actions, []);
});


test('arrows from a personal note form keep its visible focus', () => {
  const page = workspace({panelOpen: true});
  page.press({key: 'ArrowDown', code: 'ArrowDown'}, {form: true});
  assert.equal(page.attributes.size, 0);
});
