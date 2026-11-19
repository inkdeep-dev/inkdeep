const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');

const source = ts.transpileModule(
  readFileSync(`${__dirname}/../src/utils/api.ts`, 'utf8')
    .replace('import.meta.env.VITE_API_URL', 'undefined'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS } }
).outputText;

function client(fetch) {
  const timers = [];
  const cleared = [];
  const exports = {};
  vm.runInNewContext(source, {
    exports, fetch, AbortController,
    setTimeout: (callback, delay) => { timers.push({ callback, delay }); return timers.length; },
    clearTimeout: id => cleared.push(id),
  });
  return { api: exports.gameApi, timers, cleared };
}

test('recovery GET aborts at its separate deadline and clears the timer', async () => {
  let signal;
  const { api, timers, cleared } = client((_url, init) => new Promise((_resolve, reject) => {
    signal = init.signal;
    signal.addEventListener('abort', () => reject(new Error('Aborted')));
  }));
  const pending = api.getGame('game-1', 5_000);
  assert.equal(timers[0].delay, 5_000);
  const rejected = assert.rejects(pending, /Aborted/);
  timers[0].callback();
  await rejected;
  assert.equal(signal.aborted, true);
  assert.deepEqual(cleared, [1]);
});

test('early recovery snapshot is returned and other requests retain 120-second default', async () => {
  const snapshot = { uuid: 'game-1', encounterResolved: true };
  const calls = [];
  const { api, timers, cleared } = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, json: async () => snapshot };
  });
  assert.equal(await api.getGame('game-1', 5_000), snapshot);
  await api.getGame('game-1');
  await api.makeChoice('game-1', 'Cross carefully');
  assert.deepEqual(timers.map(timer => timer.delay), [5_000, 120_000, 120_000]);
  assert.deepEqual(cleared, [1, 2, 3]);
  assert.equal(calls[0][0], '/api/games/game-1');
  assert.equal(calls[0][1].signal.aborted, false);
});

test('failed responses expose the status and API detail', async () => {
  const { api, cleared } = client(async () => ({
    ok: false,
    status: 404,
    json: async () => ({ detail: 'Game not found' }),
  }));

  await assert.rejects(api.getGame('missing'), error => {
    assert.equal(error.name, 'ApiError');
    assert.equal(error.status, 404);
    assert.equal(error.message, 'Game not found');
    return true;
  });
  assert.deepEqual(cleared, [1]);
});
