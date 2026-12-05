// Проверяем сохранение предпочтения и события браузера на настоящем theme.js.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = readFileSync(resolve(__dirname, '../../src/busyer/web/static/theme.js'), 'utf8');

function page({saved = null, dark = false, blocked = false} = {}) {
  const documentEvents = new Map();
  const windowEvents = new Map();
  const root = {dataset: {}};
  const controls = {disabled: true};
  const status = {textContent: ''};
  const options = ['system', 'light', 'dark'].map(value => ({value, checked: false}));
  const storage = {
    getItem: () => { if (blocked) throw Error('Storage disabled'); return saved; },
    setItem: (key, value) => { if (blocked) throw Error('Storage disabled'); saved = value; },
  };
  let onSystemChange;
  const system = {matches: dark, addEventListener: (type, callback) => { onSystemChange = callback; }};
  runInNewContext(source, {
    localStorage: storage,
    document: {
      documentElement: root,
      querySelector: selector => selector === '[data-theme-controls]' ? controls : status,
      querySelectorAll: () => options,
      addEventListener: (type, callback) => documentEvents.set(type, callback),
    },
    window: {
      matchMedia: () => system,
      addEventListener: (type, callback) => windowEvents.set(type, callback),
    },
  });
  return {
    root, options, status, controls,
    load() { documentEvents.get('DOMContentLoaded')(); },
    choose(value, relevant = true) {
      documentEvents.get('change')({target: {value, matches: () => relevant}});
    },
    systemChange(dark) { system.matches = dark; onSystemChange(); },
    storageChange(value, {key = 'busyer:theme', session = false} = {}) {
      saved = value;
      windowEvents.get('storage')({key, newValue: value, storageArea: session ? {} : storage});
    },
    restore() { windowEvents.get('pageshow')(); },
    saved: () => saved,
  };
}

test('stored choice is applied before the page loads and survives a new page', () => {
  const current = page({saved: 'dark'});
  assert.equal(current.root.dataset.theme, 'dark');
  current.load();
  assert.equal(current.controls.disabled, false);
  assert.equal(current.options.find(option => option.checked).value, 'dark');
  current.choose('light');
  assert.equal(page({saved: current.saved()}).root.dataset.theme, 'light');
});

test('missing or unknown preferences follow the system', () => {
  for (const saved of [null, '', 'sepia', 'DARK']) {
    const current = page({saved, dark: true});
    current.load();
    assert.equal(current.root.dataset.theme, 'system');
    assert.match(current.status.textContent, /Система выбрала тёмную/);
  }
});

test('system changes update the status without overriding an explicit choice', () => {
  const current = page();
  current.load();
  current.systemChange(true);
  assert.match(current.status.textContent, /Система выбрала тёмную/);
  current.choose('light');
  current.systemChange(true);
  assert.equal(current.root.dataset.theme, 'light');
  assert.match(current.status.textContent, /Выбрана светлая/);
  current.choose('system');
  assert.equal(current.saved(), 'system');
  assert.match(current.status.textContent, /Система выбрала тёмную/);
});

test('blocked storage still allows a temporary theme and explains the limitation', () => {
  const current = page({blocked: true});
  current.load();
  current.choose('dark');
  current.restore();
  assert.equal(current.root.dataset.theme, 'dark');
  assert.match(current.status.textContent, /до перезагрузки/);
});

test('other tabs and clearing storage update the choice, unrelated events do not', () => {
  const current = page();
  current.load();
  current.storageChange('dark');
  assert.equal(current.options.find(option => option.checked).value, 'dark');
  current.storageChange('light', {key: 'unrelated'});
  current.storageChange('light', {session: true});
  assert.equal(current.root.dataset.theme, 'dark');
  current.storageChange(null, {key: null});
  assert.equal(current.root.dataset.theme, 'system');
});

test('restoring a cached page reads the latest saved preference', () => {
  const current = page();
  current.choose('dark');
  current.storageChange('light', {key: 'unrelated'});
  current.restore();
  assert.equal(current.root.dataset.theme, 'light');
  current.choose('dark', false);
  assert.equal(current.root.dataset.theme, 'light');
});
