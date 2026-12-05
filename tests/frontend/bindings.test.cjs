const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');
const {test} = require('node:test');
const {runInNewContext} = require('node:vm');
const source = readFileSync(resolve(__dirname, '../../src/busyer/web/static/shortcuts.js'), 'utf8');
function bindings(preferences = {}) {
  const context = {window: {}, document: {documentElement: {dataset: {preferences: JSON.stringify(preferences)}}}};
  runInNewContext(source, context);
  return context.window.BusyerShortcuts;
}
const event = (key, extra = {}) => ({key, code: 'Unidentified', ...extra});

test('creation can be moved to another physical key with Russian fallback or disabled', () => {
  const keys = bindings({shortcut_create: 'a'});
  assert.equal(keys.creates(event('ф')), true);
  assert.equal(keys.creates(event('A')), true);
  assert.equal(keys.creates(event('x', {code: 'KeyA'})), true);
  assert.equal(keys.creates(event('n', {code: 'KeyN'})), false);
  assert.equal(bindings({shortcut_create: 'off'}).creates(event('n', {code: 'KeyN'})), false);
});
test('navigation supports horizontal arrows and J/K in both layouts', () => {
  const horizontal = bindings({shortcut_navigation: 'horizontal'});
  assert.equal(horizontal.navigationDelta(event('ArrowRight')), 1);
  assert.equal(horizontal.navigationDelta(event('ArrowLeft')), -1);
  assert.equal(horizontal.navigationDelta(event('ArrowDown')), 0);
  const vim = bindings({shortcut_navigation: 'vim'});
  for (const key of ['j', 'J', 'о', 'О']) assert.equal(vim.navigationDelta(event(key)), 1);
  for (const key of ['k', 'K', 'л', 'Л']) assert.equal(vim.navigationDelta(event(key)), -1);
  assert.equal(vim.navigationDelta(event('unknown', {code: 'KeyJ'})), 1);
  assert.equal(bindings({shortcut_navigation: 'off'}).navigationDelta(event('ArrowDown')), 0);
});
test('navigation ignores modifiers and composing text', () => {
  for (const flag of ['ctrlKey', 'metaKey', 'altKey', 'shiftKey', 'isComposing']) {
    assert.equal(bindings().navigationDelta(event('ArrowDown', {[flag]: true})), 0);
  }
});
test('saving notes can be disabled and never consumes plain Enter or an unrelated combination', () => {
  assert.equal(bindings().savesNotes(event('Enter', {ctrlKey: true})), true);
  assert.equal(bindings().savesNotes(event('Enter', {metaKey: true})), true);
  assert.equal(bindings({shortcut_save: false}).savesNotes(event('Enter', {ctrlKey: true})), false);
  assert.equal(Boolean(bindings().savesNotes(event('Enter'))), false);
  for (const flag of ['isComposing', 'repeat', 'altKey', 'shiftKey']) {
    assert.equal(bindings().savesNotes(event('Enter', {ctrlKey: true, [flag]: true})), false);
  }
});


test('command palette accepts Ctrl/Cmd K in both layouts and ignores unsafe combinations', () => {
  const keys = bindings();
  for (const key of ['k', 'K', 'л', 'Л']) {
    assert.equal(keys.opensPalette(event(key, {ctrlKey: true})), true);
    assert.equal(keys.opensPalette(event(key, {metaKey: true})), true);
  }
  assert.equal(keys.opensPalette(event('unknown', {code: 'KeyK', ctrlKey: true})), true);
  for (const extra of [{}, {ctrlKey: true, shiftKey: true}, {ctrlKey: true, altKey: true}, {ctrlKey: true, isComposing: true}, {ctrlKey: true, repeat: true}]) {
    assert.equal(keys.opensPalette(event('k', extra)), false);
  }
});
