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

function provider(initial, api) {
  const states = [initial, 'fantasy', 'scenario'];
  const notifications = [];
  let hook = 0;
  const react = {
    createContext: () => ({ Provider: 'provider' }),
    useState: () => {
      const index = hook++;
      return [states[index], value => { states[index] = value; }];
    },
    useCallback: callback => callback,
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
    let reloads = 0;
    const { callbacks, states, notifications } = provider(initial, {
      [operation]: async () => { throw new Error('Response lost'); },
      getGame: async uuid => { assert.equal(uuid, initial.uuid); reloads++; return updated; },
    });
    await callbacks[operation](0);
    assert.equal(reloads, 1);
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
  const { callbacks, states } = provider(initial, {
    selectScenario: async (...args) => {
      assert.deepEqual(args, [initial.uuid, 0, initial.scenarioOptionSetId]);
      return updated;
    },
    getGame: async () => { assert.fail('Unexpected reload'); },
  });
  await callbacks.selectScenario(0);
  assert.equal(states[0], updated);
  assert.equal(states[2], 'character');
});
