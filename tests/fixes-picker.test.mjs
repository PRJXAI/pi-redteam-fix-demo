import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import picker from '../.pi/extensions/fixes-picker.js';

const journal = '.pi/skills/fix-delivery/scripts/run.py';
const script = fileURLToPath(new URL(`../${journal}`, import.meta.url));

const runSetup = async (t, { name, command, setup, title, ordinary }) => {
  const cwd = await mkdtemp(join(tmpdir(), `picker-${name}-`));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const saved = () => JSON.parse(execFileSync('python3', [script, command], { cwd }))[name];
  const notifications = [];
  const writes = [];
  const specs = ['test/example', 'test/other', 'test/plain'];
  const models = [
    { provider: 'test', id: 'example' },
    { provider: 'test', id: 'other' },
    { provider: 'test', id: 'plain', reasoning: false },
  ];
  const modelRowsFor = (current) => [
    `Keep current: ${current}`,
    ...['inherit', ...specs].filter((spec) => spec !== current),
  ];
  const levelRows = ['default', 'off', 'minimal', 'low', 'medium', 'high', 'xhigh'];
  const levelTitle = `${title} — thinking level`;

  const dispatch = async (text, choose) => {
    let input;
    picker({
      on: (event, handler) => { assert.equal(event, 'input'); input = handler; },
      exec: async (bin, [path, action, ...args], opts) => {
        assert.equal(path, journal); assert.equal(action, command);
        if (args.length) writes.push(...args);
        return { code: 0, stdout: execFileSync(bin, [script, action, ...args], opts).toString() };
      },
    });
    const selects = [];
    await input({ source: 'interactive', text }, {
      cwd, mode: 'tui', isProjectTrusted: () => true, scopedModels: [],
      modelRegistry: { getAvailable: () => models },
      ui: {
        select: async (selTitle, rows) => { selects.push({ title: selTitle, rows }); return choose(selTitle, rows); },
        notify: (text, level) => notifications.push({ text, level }),
      },
    });
    return selects;
  };

  const chooseModel = (spec, level = 'default') => (selTitle, rows) =>
    selTitle === title ? spec : selTitle === levelTitle ? level : assert.fail(`unexpected select: ${selTitle}`);
  const choose = (spec, level) => (selTitle, rows) =>
    selTitle === title ? rows.find((row) => row === spec)
    : selTitle === levelTitle ? rows.find((row) => row === level)
    : assert.fail(`unexpected select: ${selTitle}`);

  // Out-of-scope inputs never touch the UI or the journal.
  assert.deepEqual(await dispatch(ordinary, () => assert.fail('no select expected')), []);
  assert.deepEqual(await dispatch(`${setup} extra`, () => assert.fail('no select expected')), []);
  assert.equal(notifications.length, 0);

  // A concrete model is followed by a thinking-level question; the level is saved as a :level suffix.
  let selects = await dispatch(setup, choose('test/example', 'medium'));
  assert.deepEqual(selects.map(({ title: sel, rows }) => [sel, rows]), [[title, modelRowsFor('inherit')], [levelTitle, levelRows]]);
  assert.deepEqual(writes, ['test/example:medium']);
  assert.equal(saved(), 'test/example:medium');
  assert.match(notifications.at(-1).text, /model saved: test\/example:medium$/);

  // Choosing the model's default keeps the saved model without a suffix.
  selects = await dispatch(setup, choose('test/example', 'default'));
  assert.deepEqual(selects.map(({ title: sel }) => sel), [title, levelTitle]);
  assert.deepEqual(writes, ['test/example:medium', 'test/example']);
  assert.equal(saved(), 'test/example');
  assert.match(notifications.at(-1).text, /model saved: test\/example$/);

  // Cancelling the level question saves nothing and keeps the previous choice.
  const before = notifications.length;
  selects = await dispatch(setup, (selTitle, rows) => (selTitle === title ? 'test/other' : undefined));
  assert.equal(selects.length, 2);
  assert.equal(saved(), 'test/example');
  assert.equal(notifications.length, before + 1);
  assert.match(notifications.at(-1).text, /cancelled/);

  // Keeping the saved choice never asks for a level.
  selects = await dispatch(setup, (selTitle, rows) => rows[0]);
  assert.deepEqual(selects.map(({ title: sel, rows }) => [sel, rows]), [[title, modelRowsFor('test/example')]]);
  assert.equal(saved(), 'test/example');
  assert.match(notifications.at(-1).text, /model unchanged: test\/example$/);

  // A non-reasoning model is saved as-is: no level exists to choose.
  selects = await dispatch(setup, choose('test/plain'));
  assert.deepEqual(selects.map(({ title: sel, rows }) => [sel, rows]), [[title, modelRowsFor('test/example')]]);
  assert.equal(saved(), 'test/plain');

  // inherit clears the override.
  selects = await dispatch(setup, choose('inherit'));
  assert.equal(selects.length, 1);
  assert.equal(saved(), null);
  assert.match(notifications.at(-1).text, /model saved: inherit$/);
  assert.deepEqual(writes, ['test/example:medium', 'test/example', 'test/plain', 'inherit']);
  assert.ok(notifications.every(({ level }) => level === 'info'));

  // Cancelling the model question writes nothing.
  selects = await dispatch(setup, () => undefined);
  assert.equal(saved(), null);
  assert.match(notifications.at(-1).text, /cancelled/);
};

test('fixes setup picker saves, keeps, levels and clears the delivery model', t => runSetup(t, {
  name: 'model', command: 'model', setup: '/fixes setup',
  title: 'Model for remediation and report-review workers', ordinary: '/fixes status',
}));

test('redteam setup picker saves, keeps, levels and clears the assessment model', t => runSetup(t, {
  name: 'redteam_model', command: 'redteam-model', setup: '/redteam setup',
  title: 'Model for offensive assessment workers', ordinary: '/redteam model',
}));
