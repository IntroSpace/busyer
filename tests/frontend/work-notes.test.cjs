const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = readFileSync(resolve(__dirname, '../../src/busyer/web/static/work-notes.js'), 'utf8')
  .replace(/^import .*;\n/, '');
const prefix = 'busyer.work-draft.v1:owner:item:';

function storage() {
  const result = {};
  Object.defineProperties(result, {
    getItem: {value: key => result[key] ?? null},
    setItem: {value: (key, value) => { result[key] = value; }},
    removeItem: {value: key => { delete result[key]; }},
  });
  return result;
}

function draft(body) {
  return JSON.stringify({body, next_step: '', savedAt: Date.now() - 100, version: '0'});
}

function page(localStorage) {
  function control(extra = {}) {
    return {hidden: true, events: {}, addEventListener(name, callback) { this.events[name] = callback; }, ...extra};
  }
  const notice = control();
  const restore = control();
  const discard = control();
  const status = control();
  const message = control();
  const form = control({
    dataset: {workKey: 'item'},
    elements: {body: {value: '', focus() {}}, next_step: {value: ''}, next_step_minutes: {value: ''}, position: {value: ''}, expected_version: {value: '0'}},
    hasAttribute: () => false,
    querySelector(selector) {
      return {
        '[data-work-draft]': notice, '[data-work-restore]': restore,
        '[data-work-discard]': discard, '[data-work-status]': status,
        '[data-work-draft-message]': message,
      }[selector];
    },
  });
  runInNewContext(source, {
    document: {
      body: {dataset: {draftOwner: 'owner'}},
      querySelectorAll: () => [form],
      addEventListener() {},
    },
    window: {addEventListener() {}},
    localStorage,
    sessionStorage: {getItem: () => 'current-tab', setItem() {}},
  });
  return {notice, restore, discard, form};
}

test('discard removes the offered draft from another tab and it stays removed after reload', () => {
  const saved = storage();
  saved.setItem(prefix + 'other-tab', draft('Несохранённые заметки'));
  saved.setItem('busyer.work-draft.v1:owner:another-item:other-tab', draft('Другая запись'));
  const view = page(saved);
  assert.equal(view.restore.hidden, false);
  view.discard.events.click();
  assert.equal(saved.getItem(prefix + 'other-tab'), null);
  assert.equal(Object.keys(saved).length, 1);
  assert.equal(page(saved).notice.hidden, true);
});

test('discard preserves a newer draft written by the original tab', () => {
  const saved = storage();
  saved.setItem(prefix + 'other-tab', draft('Прежний текст'));
  const view = page(saved);
  const newer = draft('Новый текст из другой вкладки');
  saved.setItem(prefix + 'other-tab', newer);
  view.discard.events.click();
  assert.equal(saved.getItem(prefix + 'other-tab'), newer);
});

test('restoring and discarding removes both the offered draft and its local copy', () => {
  const saved = storage();
  saved.setItem(prefix + 'other-tab', draft('Восстановленный текст'));
  const view = page(saved);
  view.restore.events.click();
  assert.equal(view.form.elements.body.value, 'Восстановленный текст');
  assert.ok(saved.getItem(prefix + 'current-tab'));
  view.discard.events.click();
  assert.equal(Object.keys(saved).length, 0);
  assert.equal(view.form.elements.body.value, 'Восстановленный текст');
});


test('step duration is recovered with the draft and legacy drafts clear the optional estimate', () => {
  const saved = storage();
  const value = JSON.parse(draft('Короткий шаг'));
  value.next_step_minutes = '15';
  saved.setItem(prefix + 'other-tab', JSON.stringify(value));
  const view = page(saved);
  view.restore.events.click();
  assert.equal(view.form.elements.next_step_minutes.value, '15');
  assert.equal(JSON.parse(saved.getItem(prefix + 'current-tab')).next_step_minutes, '15');
  const legacy = storage();
  legacy.setItem(prefix + 'other-tab', draft('Прежние заметки'));
  const old = page(legacy);
  old.restore.events.click();
  assert.equal(old.form.elements.next_step_minutes.value, '');
});


test('personal reading position survives local draft restoration', () => {
  const saved = storage();
  const value = JSON.parse(draft('Заметки к статье'));
  value.position = '18:42 · пример 2';
  saved.setItem(prefix + 'other-tab', JSON.stringify(value));
  const view = page(saved);
  view.restore.events.click();
  assert.equal(view.form.elements.position.value, value.position);
  assert.equal(JSON.parse(saved.getItem(prefix + 'current-tab')).position, value.position);
});
