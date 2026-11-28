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

const runSetup = async (t, { name, command, setup, ordinary }) => {
  const cwd = await mkdtemp(join(tmpdir(), `picker-${name}-`));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const saved = () => JSON.parse(execFileSync('python3', [script, command], { cwd }))[name];
  const notifications = [];
  const writes = [];
  const dispatch = async (text, select) => {
    let input;
    picker({
      on: (event, handler) => { assert.equal(event, 'input'); input = handler; },
      exec: async (bin, [path, action, ...args], opts) => {
        assert.equal(path, journal); assert.equal(action, command);
        if (args.length) writes.push(...args);
        return { code: 0, stdout: execFileSync(bin, [script, action, ...args], opts).toString() };
      },
    });
    return input({ source: 'interactive', text }, {
      cwd, mode: 'tui', isProjectTrusted: () => true, scopedModels: [],
      modelRegistry: { getAvailable: () => [{ provider: 'test', id: 'example' }] },
      ui: { select, notify: (text, level) => notifications.push({ text, level }) },
    });
  };
  const slash = setup.split(' ')[0];
  const handled = { action: 'handled' };
  assert.equal(await dispatch(ordinary, assert.fail), undefined);
  assert.equal(await dispatch(`${setup} extra`, assert.fail), undefined);
  assert.deepEqual(await dispatch(setup, (_, rows) => {
    assert.deepEqual(rows, ['Keep current: inherit', 'test/example']); return rows[1];
  }), handled);
  assert.equal(saved(), 'test/example');
  assert.deepEqual(await dispatch(`${slash}  setup`, (_, rows) => rows[0]), handled);
  assert.deepEqual(await dispatch(setup, () => undefined), handled);
  assert.equal(saved(), 'test/example');
  assert.deepEqual(await dispatch(setup, (_, rows) => rows.find(row => row === 'inherit')), handled);
  assert.equal(saved(), null);
  assert.deepEqual(writes, ['test/example', 'inherit']);
  assert.deepEqual(notifications.map(({ level }) => level), ['info', 'info', 'info', 'info']);
  assert.match(notifications[0].text, /saved: test\/example/);
  assert.match(notifications[1].text, /unchanged: test\/example/);
  assert.match(notifications[2].text, /cancelled/);
  assert.match(notifications[3].text, /saved: inherit/);
};

test('fixes setup picker saves, keeps and clears the delivery model', t => runSetup(t, {
  name: 'model', command: 'model', setup: '/fixes setup', ordinary: '/fixes status',
}));

test('redteam setup picker saves, keeps and clears the assessment model', t => runSetup(t, {
  name: 'redteam_model', command: 'redteam-model', setup: '/redteam setup', ordinary: '/redteam model',
}));
