// Возврат из истории не должен включать недоступные действия страницы.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = readFileSync(resolve(__dirname, '../../src/busyer/web/static/app.js'), 'utf8');

function page() {
  const documentEvents = new Map();
  const windowEvents = new Map();
  const document = {
    documentElement: {},
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: (name, callback) => documentEvents.set(name, callback),
  };
  const window = {addEventListener: (name, callback) => windowEvents.set(name, callback)};
  runInNewContext(source, {document, window});
  return {
    submit(buttons, {method = 'post', defaultPrevented = false} = {}) {
      documentEvents.get('submit')({
        defaultPrevented,
        target: {method, querySelectorAll: () => buttons},
      });
    },
    show: () => windowEvents.get('pageshow')(),
  };
}

function button(disabled = false, disabledFieldset = false) {
  return {disabled, matches() { return this.disabled || disabledFieldset; }};
}

test('returning to a submitted page restores only its previously enabled buttons', () => {
  const view = page();
  const save = button();
  const unavailable = button(true);
  const inherited = button(false, true);
  view.submit([save, unavailable, inherited]);
  assert.equal(save.disabled, true);
  view.show();
  assert.equal(save.disabled, false);
  assert.equal(unavailable.disabled, true);
  assert.equal(inherited.disabled, false);
  // После восстановления кнопка может стать недоступна по другой причине.
  save.disabled = true;
  view.show();
  assert.equal(save.disabled, true);
});

test('cancelled submits and GET forms do not lock their buttons', () => {
  const view = page();
  const save = button();
  view.submit([save], {defaultPrevented: true});
  assert.equal(save.disabled, false);
  view.submit([save], {method: 'get'});
  assert.equal(save.disabled, false);
});
