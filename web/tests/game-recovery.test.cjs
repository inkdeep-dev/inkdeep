const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');

// Exercise provider callbacks with deterministic hook state and a lost HTTP response.
const source = ts.transpileModule(
  readFileSync(`${__dirname}/../src/contexts/GameContext.tsx`, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React } }
).outputText;

function provider(initial, api, rateLimitedUntil = undefined) {
  const states = [initial, 'fantasy', 'scenario', rateLimitedUntil];
  const notifications = [];
  let hook = 0;
  const react = {
    createContext: () => ({ Provider: 'provider' }),
    useState: () => {
      const index = hook++;
      return [states[index], value => { states[index] = value; }];
    },
    useRef: value => ({ current: value }),
    useCallback: callback => callback,
    useEffect: () => {},
    createElement: (_type, props) => props.value,
  };
  const exports = {};
  vm.runInNewContext(source, {
    exports,
    console: { error() {} },
    require: name => {
      if (name === 'react') return { ...react, default: react };
      if (name === '../utils/api') return { gameApi: api };
      if (name === '@/hooks/use-toast') return { toast: value => notifications.push(value) };
      throw new Error(`Unexpected import: ${name}`);
    },
  });
  return { callbacks: exports.GameProvider({ children: null }), states, notifications };
}

const initial = {
  uuid: 'game-1', scenarios: ['old scenario'], characters: ['old character'],
  scenarioOptionSetId: 'scenarios-1', characterOptionSetId: 'characters-1',
  currentRerolls: 0, maxRerolls: 3,
};

for (const [operation, snapshot, screen] of [
  ['selectScenario', { scenarioDescription: 'selected', characters: ['new'] }, 'character'],
  ['selectCharacter', { scenarioDescription: 'selected', characterDescription: 'hero' }, 'adventure'],
  ['nextFloor', { characterDescription: 'hero', currentFloor: 2 }, 'adventure'],
  ['nextFloor', { characterDescription: 'hero', isGameComplete: true }, 'adventure'],
  ['makeChoice', { characterDescription: 'hero', encounterResolved: true }, 'adventure'],
  ['rerollScenarios', { scenarios: ['new'], scenarioOptionSetId: 'scenarios-2' }, 'scenario'],
  ['rerollCharacters', { scenarioDescription: 'selected', characters: ['new'] }, 'character'],
]) {
  test(`${operation} recovers committed state (${JSON.stringify(snapshot)})`, async () => {
    const updated = { ...snapshot, uuid: initial.uuid };
    const calls = [];
    const { callbacks, states, notifications } = provider(initial, {
      [operation]: async (...args) => {
        calls.push([operation, ...args]);
        throw new Error('Response lost');
      },
      getGame: async (...args) => { calls.push(['getGame', ...args]); return updated; },
    });
    const argument = operation === 'makeChoice' ? 'Cross carefully' : 0;
    await callbacks[operation](argument);
    const mutationArgs = operation === 'makeChoice' ? [initial.uuid, argument] :
      operation === 'selectScenario' ? [initial.uuid, 0, initial.scenarioOptionSetId] :
        operation === 'selectCharacter' ? [initial.uuid, 0, initial.characterOptionSetId] :
          [initial.uuid];
    assert.deepEqual(calls, [[operation, ...mutationArgs], ['getGame', initial.uuid, 5_000]]);
    assert.equal(states[0], updated);
    assert.equal(states[2], screen);
    if (['makeChoice', 'nextFloor'].includes(operation)) {
      assert.equal(notifications[0].variant, 'destructive');
    }
  });
}

for (const [operation, screen] of [
  ['selectScenario', 'scenario'], ['selectCharacter', 'character'], ['nextFloor', 'adventure'],
]) {
  test(`${operation} exits loading when recovery also fails`, async () => {
    const fail = async () => { throw new Error('Offline'); };
    const { callbacks, states } = provider(initial, { [operation]: fail, getGame: fail });
    await callbacks[operation](0);
    assert.equal(states[0], initial);
    assert.equal(states[2], screen);
  });
}

test('successful selection uses the returned snapshot without reloading', async () => {
  const updated = { uuid: initial.uuid, scenarioDescription: 'selected' };
  let reloads = 0;
  const calls = [];
  const { callbacks, states } = provider(initial, {
    selectScenario: async (...args) => {
      calls.push(args);
      return updated;
    },
    getGame: async () => { reloads++; return updated; },
  });
  await callbacks.selectScenario(0);
  assert.equal(reloads, 0);
  assert.deepEqual(calls, [[initial.uuid, 0, initial.scenarioOptionSetId]]);
  assert.equal(states[0], updated);
  assert.equal(states[2], 'character');
});

test('rate-limited choices keep recovery off and start the retry window', async () => {
  let reloads = 0;
  const limited = Object.assign(new Error('Too many requests.'), { status: 429, retryAfter: 7 });
  const { callbacks, states, notifications } = provider(initial, {
    makeChoice: async () => { throw limited; },
    getGame: async () => { reloads++; return initial; },
  });

  const before = Date.now();
  const result = await callbacks.makeChoice('Cross carefully');
  const after = Date.now();

  assert.equal(result, false);
  assert.equal(reloads, 0);
  assert.equal(states[2], 'adventure');
  assert.ok(states[3] >= before + 7_000 && states[3] <= after + 7_000);
  assert.equal(notifications.length, 1);
  assert.equal(notifications[0].title, 'Slow Down');
  assert.equal(notifications[0].variant, 'destructive');
});

test('nextFloor reports failure when the request is rate limited', async () => {
  const { callbacks, states } = provider(initial, {
    nextFloor: async () => { throw { status: 429, retryAfter: 2 }; },
    getGame: async () => { throw new Error('should not reload'); },
  });

  assert.equal(await callbacks.nextFloor(), false);
  assert.equal(states[2], 'adventure');
  assert.ok(states[3] > Date.now());
});

test('model actions are blocked while the retry window is active', async () => {
  const calls = [];
  const { callbacks, states } = provider(initial, {
    makeChoice: async (...args) => { calls.push(['makeChoice', ...args]); return initial; },
    nextFloor: async (...args) => { calls.push(['nextFloor', ...args]); return initial; },
    getGame: async () => { throw new Error('should not reload'); },
  }, Date.now() + 5_000);

  assert.equal(await callbacks.makeChoice('Cross carefully'), false);
  assert.equal(await callbacks.nextFloor(), false);
  assert.deepEqual(calls, []);
  assert.ok(states[3] > Date.now());
});
