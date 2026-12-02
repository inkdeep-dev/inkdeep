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
  const exports = {};
  const storage = new Map();
  vm.runInNewContext(source, {
    exports,
    fetch,
    AbortController,
    sessionStorage: {
      getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
    },
    crypto: { randomUUID: () => 'session-123' },
    setTimeout: () => 1,
    clearTimeout: () => {},
  });
  return exports.gameApi;
}

const BYOK = {
  provider: 'groq',
  supplied: 'synthetic-value',
  model: 'llama-3.3-70b-versatile',
};

test('a personal key rides in headers on game requests', async () => {
  const calls = [];
  const api = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, status: 200, json: async () => ({ uuid: 'game-1' }) };
  });

  await api.createGame({ mode: 'fantasy', heroName: 'Mira' }, BYOK);

  const [url, init] = calls[0];
  assert.equal(init.headers['X-Provider'], 'groq');
  assert.equal(init.headers['X-Provider-Key'], 'synthetic-value');
  assert.equal(init.headers['X-Provider-Model'], 'llama-3.3-70b-versatile');
  // The secret never appears in the URL or the JSON body.
  assert.ok(!url.includes('synthetic-value'));
  assert.ok(!String(init.body).includes('synthetic-value'));
});

test('the model header is optional', async () => {
  const calls = [];
  const api = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, status: 200, json: async () => ({}) };
  });

  await api.getGame('game-1', 5_000, { ...BYOK, model: '' });

  assert.equal(calls[0][1].headers['X-Provider-Key'], 'synthetic-value');
  assert.equal(calls[0][1].headers['X-Provider-Model'], undefined);
});

test('the shared budget read never receives the key', async () => {
  const calls = [];
  const api = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, status: 200, json: async () => ({}) };
  });

  await api.getBudget();

  assert.equal(calls[0][1].headers['X-Provider'], undefined);
  assert.equal(calls[0][1].headers['X-Provider-Key'], undefined);
});

test('requests without a key send no provider headers', async () => {
  const calls = [];
  const api = client(async (url, init) => {
    calls.push([url, init]);
    return { ok: true, status: 200, json: async () => ({}) };
  });

  await api.makeChoice('game-1', 'Run');

  assert.equal(calls[0][1].headers['X-Provider'], undefined);
  assert.equal(calls[0][1].headers['X-Provider-Key'], undefined);
});
