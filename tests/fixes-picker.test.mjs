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
  // The saved model stays represented by `Keep current`, whether or not it carries a
  // `:level` suffix, so the level can be changed without changing the model.
  const strip = value => value.replace(/:(off|minimal|low|medium|high|xhigh|max)$/, '');
  const modelRowsFor = (current) => [
    `Keep current: ${current}`,
    ...['inherit', ...specs].filter((spec) => spec !== strip(current)),
  ];
  // `default` names the level the agent files pin, and `run.py model` provisions those
  // files into the workspace, so assert the row's shape rather than one fixed value.
  const levelRows = ['off', 'minimal', 'low', 'medium', 'high', 'xhigh'];
  const levelTitle = spec => `${title} — thinking level for ${spec}`;
  const isLevel = selTitle => selTitle.startsWith(`${title} — thinking level for `);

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

  const choose = (model, level) => (selTitle, rows) => isLevel(selTitle)
    ? (level === undefined ? undefined
      : level === 'default' ? rows.find((row) => row.startsWith('default ')) ?? assert.fail('no default level row')
      : rows.find((row) => row === level) ?? assert.fail(`no level row: ${level}`))
    : (model === undefined ? undefined : rows.find((row) => row === model) ?? assert.fail(`no model row: ${model}`));

  const levelsOf = selects => selects.filter(({ title: sel }) => isLevel(sel)).map(({ rows }) => {
    assert.match(rows[0], /^default \(agent default: /);
    assert.deepEqual(rows.slice(1), levelRows);
    return rows[0];
  });

  // Out-of-scope inputs never touch the UI or the journal.
  assert.deepEqual(await dispatch(ordinary, () => assert.fail('no select expected')), []);
  assert.deepEqual(await dispatch(`${setup} extra`, () => assert.fail('no select expected')), []);
  assert.equal(notifications.length, 0);

  // A concrete model is followed by a thinking-level question; the level saves as a :level suffix.
  let selects = await dispatch(setup, choose('test/example', 'medium'));
  assert.deepEqual(selects.map(({ title: sel, rows }) => [sel, rows.slice(1)]), [[title, specs], [levelTitle('test/example'), levelRows]]);
  assert.equal(selects[0].rows[0], 'Keep current: inherit');
  assert.equal(levelsOf(selects).length, 1);
  assert.deepEqual(writes, ['test/example:medium']);
  assert.equal(saved(), 'test/example:medium');
  assert.match(notifications.at(-1).text, /model saved: test\/example:medium$/);

  // Keeping the current model now asks for a level too; `default` clears the suffix.
  selects = await dispatch(setup, choose('Keep current: test/example:medium', 'default'));
  assert.deepEqual(selects.map(({ title: sel, rows }) => [sel, rows.slice(1)]), [[title, ['inherit', ...specs.filter(s => s !== 'test/example')]], [levelTitle('test/example'), levelRows]]);
  assert.equal(selects[0].rows[0], 'Keep current: test/example:medium');
  assert.deepEqual(writes, ['test/example:medium', 'test/example']);
  assert.equal(saved(), 'test/example');
  assert.match(notifications.at(-1).text, /model saved: test\/example$/);

  // The point of the fix: change only the thinking level, on an unsuffixed model.
  selects = await dispatch(setup, choose('Keep current: test/example', 'low'));
  assert.deepEqual(selects.map(({ title: sel }) => sel), [title, levelTitle('test/example')]);
  assert.deepEqual(writes.at(-1), 'test/example:low');
  assert.equal(saved(), 'test/example:low');
  assert.match(notifications.at(-1).text, /model saved: test\/example:low$/);

  // Cancelling the level question saves nothing and keeps the previous choice.
  const before = notifications.length;
  selects = await dispatch(setup, choose('test/other', undefined));
  assert.equal(selects.length, 2);
  assert.equal(saved(), 'test/example:low');
  assert.equal(notifications.length, before + 1);
  assert.match(notifications.at(-1).text, /cancelled/);

  // A non-reasoning model is saved as-is: no level exists to choose.
  selects = await dispatch(setup, choose('test/plain'));
  assert.deepEqual(selects.map(({ title: sel }) => sel), [title]);
  assert.equal(saved(), 'test/plain');

  // inherit clears the override.
  selects = await dispatch(setup, choose('inherit'));
  assert.equal(selects.length, 1);
  assert.equal(saved(), null);
  assert.match(notifications.at(-1).text, /model saved: inherit$/);
  assert.deepEqual(writes, ['test/example:medium', 'test/example', 'test/example:low', 'test/plain', 'inherit']);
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
