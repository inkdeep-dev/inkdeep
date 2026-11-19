const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');

const STORAGE_KEY = 'inkdeep.gameId';
const GAME_ID = '11111111-1111-4111-8111-111111111111';
const source = ts.transpileModule(
  readFileSync(`${__dirname}/../src/contexts/GameContext.tsx`, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React } }
).outputText;

function memoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => { values.set(key, String(value)); },
    removeItem: key => { values.delete(key); },
    clear: () => values.clear(),
    key: index => Array.from(values.keys())[index] ?? null,
    get length() { return values.size; },
  };
}

function provider({ initial = null, api, storedId = null, initialScreen = 'landing' }) {
  const storage = memoryStorage(storedId === null ? {} : { [STORAGE_KEY]: storedId });
  const states = [initial, 'fantasy', initialScreen];
  const notifications = [];
  const effects = [];
  let hook = 0;
  const react = {
    createContext: () => ({ Provider: 'provider' }),
    useState: () => {
      const index = hook++;
      return [states[index], value => { states[index] = value; }];
    },
    useRef: value => ({ current: value }),
    useCallback: callback => callback,
    useEffect: callback => { effects.push(callback); },
    createElement: (_type, props) => props.value,
  };
  const exports = {};
  vm.runInNewContext(source, {
    exports,
    console: { error() {} },
    window: { sessionStorage: storage },
    require: name => {
      if (name === 'react') return { ...react, default: react };
      if (name === '../utils/api') return { gameApi: api };
      if (name === '@/hooks/use-toast') return { toast: value => notifications.push(value) };
      throw new Error(`Unexpected import: ${name}`);
    },
  });
  return {
    callbacks: exports.GameProvider({ children: null }),
    states,
    notifications,
    effects,
    storage,
  };
}

async function runRestore(harness) {
  assert.equal(harness.effects.length, 1);
  harness.effects[0]();
  await new Promise(resolve => setTimeout(resolve, 0));
}

for (const [phase, snapshot, expectedScreen] of [
  ['scenario', { scenarios: ['A dark gate'] }, 'scenario'],
  ['character', { scenarioDescription: 'A dark gate', characters: ['A rogue'] }, 'character'],
  ['adventure', { characterDescription: 'A rogue', options: ['Advance'] }, 'adventure'],
  ['epilogue', { characterDescription: 'A rogue', isGameComplete: true }, 'adventure'],
]) {
  test(`reload restores the ${phase} screen without creating or acting`, async () => {
    const calls = [];
    const state = { ...snapshot, uuid: GAME_ID, mode: 'fun' };
    const harness = provider({
      storedId: GAME_ID,
      api: {
        getGame: async (...args) => { calls.push(['getGame', ...args]); return state; },
        createGame: async () => { calls.push(['createGame']); throw new Error('Unexpected create'); },
        makeChoice: async () => { calls.push(['makeChoice']); throw new Error('Unexpected action'); },
        nextFloor: async () => { calls.push(['nextFloor']); throw new Error('Unexpected advance'); },
      },
    });

    await runRestore(harness);

    assert.deepEqual(calls, [['getGame', GAME_ID, 5_000]]);
    assert.equal(harness.states[0], state);
    assert.equal(harness.states[1], 'fun');
    assert.equal(harness.states[2], expectedScreen);
    assert.equal(harness.storage.getItem(STORAGE_KEY), GAME_ID);
    assert.equal(harness.notifications.length, 0);
  });
}

test('missing saved game clears storage and returns to landing with a notice', async () => {
  const harness = provider({
    storedId: GAME_ID,
    api: {
      getGame: async () => {
        throw Object.assign(new Error('Game not found'), { status: 404 });
      },
    },
  });

  await runRestore(harness);

  assert.equal(harness.states[2], 'landing');
  assert.equal(harness.storage.getItem(STORAGE_KEY), null);
  assert.equal(harness.notifications.length, 1);
  assert.match(harness.notifications[0].title, /not found/i);
});

test('malformed saved game clears storage without calling the API', async () => {
  let calls = 0;
  const harness = provider({
    storedId: 'not-a-game-id',
    api: { getGame: async () => { calls++; } },
  });

  await runRestore(harness);

  assert.equal(calls, 0);
  assert.equal(harness.states[2], 'landing');
  assert.equal(harness.storage.getItem(STORAGE_KEY), null);
  assert.equal(harness.notifications.length, 1);
  assert.match(harness.notifications[0].title, /cleared/i);
});

test('transient restore failure keeps the saved id for a later reload', async () => {
  const harness = provider({
    storedId: GAME_ID,
    api: { getGame: async () => { throw new Error('Offline'); } },
  });

  await runRestore(harness);

  assert.equal(harness.states[2], 'landing');
  assert.equal(harness.storage.getItem(STORAGE_KEY), GAME_ID);
  assert.equal(harness.notifications.length, 1);
  assert.match(harness.notifications[0].title, /could not resume/i);
});

test('creating a game stores its id for reloads', async () => {
  const state = { uuid: GAME_ID, mode: 'fun', scenarios: ['A dark gate'] };
  const harness = provider({
    api: { createGame: async () => state },
  });

  await harness.callbacks.startGame({ mode: 'fun', heroName: 'Aria' });

  assert.equal(harness.states[0], state);
  assert.equal(harness.states[1], 'fun');
  assert.equal(harness.states[2], 'scenario');
  assert.equal(harness.storage.getItem(STORAGE_KEY), GAME_ID);
});

test('start over clears the saved game and returns to landing', () => {
  const state = { uuid: GAME_ID, mode: 'fantasy', characterDescription: 'A rogue' };
  const harness = provider({
    initial: state,
    initialScreen: 'adventure',
    storedId: GAME_ID,
    api: {},
  });

  harness.callbacks.startOver();

  assert.equal(harness.states[0], null);
  assert.equal(harness.states[2], 'landing');
  assert.equal(harness.storage.getItem(STORAGE_KEY), null);
});

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

const NEW_GAME = { uuid: '22222222-2222-4222-8222-222222222222', mode: 'fun' };
const flush = () => new Promise(resolve => setImmediate(resolve));

for (const action of ['startGame', 'startOver']) {
  for (const outcome of ['success', 'missing', 'offline']) {
    test(`${action} supersedes pending restore ${outcome}`, async () => {
      const pending = deferred();
      const harness = provider({ storedId: GAME_ID, api: {
        getGame: () => pending.promise,
        createGame: async () => NEW_GAME,
      } });
      harness.effects[0]();
      if (action === 'startGame') {
        await harness.callbacks.startGame({ mode: 'fun', heroName: 'Aria' });
      } else {
        harness.callbacks.startOver();
      }
      const notices = harness.notifications.length;
      if (outcome === 'success') pending.resolve({ uuid: GAME_ID, mode: 'fantasy' });
      else pending.reject(Object.assign(new Error(outcome), { status: outcome === 'missing' ? 404 : 503 }));
      await flush();
      assert.equal(harness.states[0], action === 'startGame' ? NEW_GAME : null);
      assert.equal(harness.states[1], action === 'startGame' ? 'fun' : 'fantasy');
      assert.equal(harness.states[2], action === 'startGame' ? 'scenario' : 'landing');
      assert.equal(harness.storage.getItem(STORAGE_KEY), action === 'startGame' ? NEW_GAME.uuid : null);
      assert.equal(harness.notifications.length, notices);
    });
  }
}

const activeGame = {
  uuid: GAME_ID, mode: 'fantasy', characterDescription: 'A rogue',
  scenarios: ['gate'], characters: ['rogue'], currentRerolls: 0, maxRerolls: 3,
};
for (const operation of ['makeChoice', 'nextFloor', 'selectScenario', 'selectCharacter', 'rerollScenarios', 'rerollCharacters']) {
  for (const outcome of ['success', 'failure']) {
    test(`reset invalidates pending ${operation} ${outcome}`, async () => {
      const pending = deferred();
      let reloads = 0;
      const harness = provider({ initial: activeGame, initialScreen: 'adventure', storedId: GAME_ID, api: {
        [operation]: () => pending.promise,
        getGame: async () => { reloads++; return activeGame; },
      } });
      const task = harness.callbacks[operation](operation === 'makeChoice' ? 'Advance' : 0);
      // This is the callback invoked by the dialog's confirmation action.
      harness.callbacks.startOver();
      if (outcome === 'success') pending.resolve(activeGame);
      else pending.reject(new Error('Response lost'));
      await task;
      assert.equal(reloads, 0);
      assert.equal(harness.states[0], null);
      assert.equal(harness.states[2], 'landing');
      assert.equal(harness.storage.getItem(STORAGE_KEY), null);
      assert.equal(harness.notifications.length, 0);
    });
  }
}

for (const action of ['startOver', 'startGame']) {
  for (const outcome of ['success', 'missing', 'offline']) {
    test(`${action} invalidates in-flight recovery ${outcome}`, async () => {
      const pending = deferred();
      const harness = provider({ initial: activeGame, initialScreen: 'adventure', storedId: GAME_ID, api: {
        makeChoice: async () => { throw new Error('Response lost'); },
        getGame: () => pending.promise,
        createGame: async () => NEW_GAME,
      } });
      const task = harness.callbacks.makeChoice('Advance');
      await flush();
      if (action === 'startGame') await harness.callbacks.startGame({ mode: 'fun', heroName: 'Aria' });
      else harness.callbacks.startOver();
      const notices = harness.notifications.length;
      if (outcome === 'success') pending.resolve(activeGame);
      else pending.reject(Object.assign(new Error(outcome), { status: outcome === 'missing' ? 404 : 503 }));
      await task;
      assert.equal(harness.states[0], action === 'startGame' ? NEW_GAME : null);
      assert.equal(harness.states[2], action === 'startGame' ? 'scenario' : 'landing');
      assert.equal(harness.storage.getItem(STORAGE_KEY), action === 'startGame' ? NEW_GAME.uuid : null);
      assert.equal(harness.notifications.length, notices);
    });
  }
}

for (const outcome of ['success', 'failure']) {
  test(`reset invalidates pending game creation ${outcome}`, async () => {
    const pending = deferred();
    const harness = provider({ api: { createGame: () => pending.promise } });
    const task = harness.callbacks.startGame({ mode: 'fun', heroName: 'Aria' });
    harness.callbacks.startOver();
    if (outcome === 'success') pending.resolve(NEW_GAME);
    else pending.reject(new Error('Offline'));
    await task;
    assert.equal(harness.states[0], null);
    assert.equal(harness.states[2], 'landing');
    assert.equal(harness.storage.getItem(STORAGE_KEY), null);
    assert.equal(harness.notifications.length, 0);
  });
}
