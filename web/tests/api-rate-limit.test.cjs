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

function client(fetch, storage = new Map()) {
  const exports = {};
  const sessionStorage = {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
  };
  vm.runInNewContext(source, {
    exports,
    fetch,
    AbortController,
    sessionStorage,
    crypto: { randomUUID: () => 'session-123' },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  return { api: exports.gameApi, apiError: exports.ApiError, storage };
}

test('429 errors expose the status and Retry-After seconds', async () => {
  const { api } = client(async () => ({
    ok: false,
    status: 429,
    headers: { get: name => name === 'Retry-After' ? '7' : null },
    json: async () => ({ detail: 'Too many requests.' }),
  }));

  await assert.rejects(api.makeChoice('game-1', 'Run'), error => {
    assert.equal(error.name, 'ApiError');
    assert.equal(error.message, 'Too many requests.');
    assert.equal(error.status, 429);
    assert.equal(error.retryAfter, 7);
    return true;
  });
});

test('missing or invalid Retry-After headers become null', async () => {
  for (const headers of [undefined, { get: () => 'later' }]) {
    const { api } = client(async () => ({
      ok: false,
      status: 429,
      headers,
      json: async () => ({ detail: 'Slow down.' }),
    }));
    await assert.rejects(api.makeChoice('game-1', 'Run'), error => {
      assert.equal(error.status, 429);
      assert.equal(error.retryAfter, null);
      return true;
    });
  }
});

test('the session id is persisted and sent with requests', async () => {
  const calls = [];
  const { api, storage } = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, status: 200, json: async () => ({ uuid: 'game-1' }) };
  });

  await api.getGame('game-1');
  await api.nextFloor('game-1');

  assert.equal(storage.get('inkdeep-session-id'), 'session-123');
  assert.equal(calls[0][1].headers['X-Session-ID'], 'session-123');
  assert.equal(calls[1][1].headers['X-Session-ID'], 'session-123');
});
