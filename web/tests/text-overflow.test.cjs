const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

const root = path.resolve(__dirname, '..');

function transpile(file) {
  return ts.transpileModule(readFileSync(file, 'utf8'), {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      jsx: ts.JsxEmit.React,
      esModuleInterop: true,
    },
  }).outputText;
}

function load(file, mocks) {
  const module = { exports: {} };
  const localRequire = name => {
    if (Object.hasOwn(mocks, name)) return mocks[name];
    return require(name);
  };
  vm.runInNewContext(transpile(file), {
    exports: module.exports,
    module,
    require: localRequire,
    __dirname: path.dirname(file),
    __filename: file,
    console,
  });
  return module.exports;
}

const cn = (...classes) => classes.flat().filter(Boolean).join(' ');
const utilities = {
  '@/lib/utils': { cn },
  'class-variance-authority': require('class-variance-authority'),
  '@radix-ui/react-slot': {
    Slot: ({ children, ...props }) => React.cloneElement(children, props),
  },
};

const card = load(path.join(root, 'src/components/ui/card.tsx'), utilities);
const button = load(path.join(root, 'src/components/ui/button.tsx'), utilities);
const uiMocks = {
  'react': React,
  '@/components/ui/card': card,
  '@/components/ui/button': button,
  '@/components/ui/input': {
    Input: props => React.createElement('input', props),
  },
  '@/components/ui/progress': {
    Progress: props => React.createElement('progress', props),
  },
  'lucide-react': { Dice1: () => null },
};

function renderScreen(name, gameState, context = {}) {
  const Screen = load(path.join(root, `src/components/screens/${name}.tsx`), {
    ...uiMocks,
    '../StartOverButton': { StartOverButton: () => null },
    '../../contexts/GameContext': {
      useGame: () => ({
        gameState,
        gameMode: 'fantasy',
        selectScenario: () => {},
        selectCharacter: () => {},
        rerollScenarios: () => {},
        rerollCharacters: () => {},
        makeChoice: () => {},
        nextFloor: () => {},
        startOver: () => {},
        ...context,
      }),
    },
  })[name];
  return renderToStaticMarkup(React.createElement(Screen));
}

const longText = 'unbroken'.repeat(30);

test('character cards wrap a long prebuilt description', () => {
  const markup = renderScreen('CharacterScreen', {
    heroName: 'Mira',
    characters: [longText],
    scenarioDescription: longText,
    currentRerolls: 0,
    maxRerolls: 3,
  });
  assert.match(markup, new RegExp(longText));
  assert.match(markup, /class="[^"]*min-w-0[^"]*"/);
  assert.match(markup, /<p class="[^"]*break-words[^"]*">/);
});

test('scenario cards wrap a long option', () => {
  const markup = renderScreen('ScenarioScreen', {
    heroName: 'Mira',
    scenarios: [longText],
    currentRerolls: 0,
    maxRerolls: 3,
  });
  assert.match(markup, new RegExp(longText));
  assert.match(markup, /class="[^"]*min-w-0[^"]*"/);
  assert.match(markup, /<p class="[^"]*break-words[^"]*">/);
});

test('suggested actions wrap instead of inheriting nowrap button text', () => {
  const markup = renderScreen('AdventureScreen', {
    heroName: 'Mira',
    characterDescription: longText,
    currentFloor: 1,
    maxFloors: 3,
    encounterType: 'combat',
    adventureText: longText,
    options: [longText],
    encounterResolved: false,
    isGameComplete: false,
  });
  assert.match(markup, new RegExp(longText));
  assert.match(markup, /<button class="[^"]*whitespace-normal[^"]*\[overflow-wrap:anywhere\][^"]*"/);
  assert.match(markup, /class="[^"]*min-w-0[^"]*"/);
  assert.match(markup, /<p class="[^"]*break-words[^"]*">/);
});

test('setup screen shows the retry window and disables starting', () => {
  const markup = renderScreen('SetupScreen', null, {
    rateLimitedUntil: Date.now() + 60_000,
  });

  assert.match(markup, /role="status"/);
  assert.match(markup, /Too many requests\. Try again in \d+s\./);
  assert.match(markup, /<button[^>]*disabled=""[^>]*>Please wait\.\.\.<\/button>/);
});

test('scenario screen shows the retry window and disables model actions', () => {
  const markup = renderScreen('ScenarioScreen', {
    heroName: 'Mira',
    scenarios: ['A fork in the road.'],
    currentRerolls: 0,
    maxRerolls: 3,
  }, { rateLimitedUntil: Date.now() + 60_000 });

  assert.match(markup, /role="status"/);
  assert.match(markup, /<button[^>]*disabled=""[^>]*>Reroll Scenarios<\/button>/);
  assert.match(markup, /<button[^>]*disabled=""[^>]*>Choose This Path<\/button>/);
});

test('adventure screen shows the retry window and disables actions', () => {
  const markup = renderScreen('AdventureScreen', {
    heroName: 'Mira',
    characterDescription: 'A hero',
    currentFloor: 1,
    maxFloors: 3,
    encounterType: 'combat',
    adventureText: 'A fork in the road.',
    options: ['Go left'],
    encounterResolved: false,
    isGameComplete: false,
  }, { rateLimitedUntil: Date.now() + 60_000 });

  assert.match(markup, /role="status"/);
  assert.match(markup, /Too many requests\. Try again in \d+s\./);
  assert.match(markup, /<input[^>]*disabled=""/);
  assert.match(markup, /<button[^>]*disabled=""[^>]*>Please wait\.\.\.<\/button>/);
});
