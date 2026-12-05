const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = name => readFileSync(resolve(__dirname, '../../src/busyer/web/static/' + name), 'utf8');

function page({editing = false, modal = false} = {}) {
  const events = new Map();
  const actions = [];
  const input = {value: '', focus() {}, removeAttribute() {}, addEventListener() {}};
  const list = {replaceChildren() {}, setAttribute() {}, removeAttribute() {}};
  const dialog = {
    open: false,
    querySelector(selector) { return selector === 'input' ? input : selector === '[role="listbox"]' ? list : {}; },
    showModal() { this.open = true; actions.push('open'); },
    close() { this.open = false; actions.push('close'); },
    addEventListener() {},
  };
  list.addEventListener = () => {};
  const document = {
    documentElement: {dataset: {}}, activeElement: {},
    querySelector(selector) { return selector === '#command-palette' ? dialog : modal ? {} : null; },
    querySelectorAll: () => [],
    addEventListener: (type, callback) => events.set(type, callback),
  };
  const context = {document, window: {}, URLSearchParams, AbortController, setTimeout, clearTimeout, fetch: () => new Promise(() => {})};
  runInNewContext(source('shortcuts.js'), context);
  runInNewContext(source('command-palette.js'), context);
  return {
    actions, dialog,
    press() {
      events.get('keydown')({key: 'k', code: 'KeyK', ctrlKey: true, target: {closest: () => editing ? {} : null}, preventDefault() {}});
    },
  };
}

test('palette shortcut opens and toggles the dialog', () => {
  const view = page();
  view.press(); view.press();
  assert.deepEqual(view.actions, ['open', 'close']);
});
test('palette shortcut leaves text editing and other modal dialogs alone', () => {
  const editor = page({editing: true});
  editor.press(); assert.deepEqual(editor.actions, []);
  const modal = page({modal: true});
  modal.press(); assert.deepEqual(modal.actions, []);
});
