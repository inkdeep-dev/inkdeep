import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { ItemAutocompleteInput } from './ItemAutocompleteInput';
import type { Item } from '../types/game';

const ITEMS: Item[] = [
  {
    id: 'item-1',
    name: 'Rusted Key',
    description: 'Cold iron.',
    rarity: 'rare',
    kind: 'tool',
  },
  {
    id: 'item-2',
    name: 'Sun Charm',
    description: 'Warm to the touch.',
    rarity: 'epic',
    kind: 'scroll',
  },
];

interface HarnessProps {
  items?: Item[];
  initialValue?: string;
  onSubmit?: () => void;
}

const Harness = ({ items = ITEMS, initialValue = '', onSubmit = () => {} }: HarnessProps) => {
  const [value, setValue] = useState(initialValue);
  return (
    <ItemAutocompleteInput
      value={value}
      onChange={setValue}
      onSubmit={onSubmit}
      items={items}
    />
  );
};

const setup = (props: HarnessProps = {}) => {
  const onSubmit = props.onSubmit ?? vi.fn();
  render(<Harness {...props} onSubmit={onSubmit} />);
  const input = screen.getByRole('combobox') as HTMLInputElement;
  return { input, onSubmit };
};

const type = (input: HTMLInputElement, value: string, cursor?: number) => {
  if (cursor !== undefined) {
    Object.defineProperty(input, 'selectionStart', {
      configurable: true,
      value: cursor,
    });
  }
  fireEvent.change(input, { target: { value } });
};

describe('ItemAutocompleteInput', () => {
  it('suggests owned items matching the current word prefix', () => {
    const { input } = setup();

    type(input, 'Unlock the rus');

    expect(screen.getByRole('listbox', { name: 'Owned items' })).toBeVisible();
    expect(screen.getByRole('option', { name: /Rusted Key/ })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: /Sun Charm/ })).not.toBeInTheDocument();
  });

  it('matches any word in the item name, case-insensitively', () => {
    const { input } = setup();

    type(input, 'Raise the KEY');

    expect(screen.getByRole('option', { name: /Rusted Key/ })).toBeInTheDocument();
  });

  it('closes the list when nothing matches', () => {
    const { input } = setup();

    type(input, 'Unlock the bubble');

    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('never suggests items the player does not own', () => {
    const { input } = setup({ items: [] });

    type(input, 'Unlock the rus');

    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('moves the active option with the arrow keys', () => {
    const items: Item[] = [
      { id: 'item-1', name: 'Sun Charm', description: '', rarity: 'epic', kind: 'scroll' },
      { id: 'item-2', name: 'Silver Ring', description: '', rarity: 'rare', kind: 'treasure' },
    ];
    const { input } = setup({ items });

    type(input, 'Use the s');
    const options = screen.getAllByRole('option');
    expect(options).toHaveLength(2);
    expect(options[0]).toHaveAttribute('aria-selected', 'true');

    fireEvent.keyDown(input, { key: 'ArrowDown' });
    expect(screen.getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true');

    fireEvent.keyDown(input, { key: 'ArrowUp' });
    expect(screen.getAllByRole('option')[0]).toHaveAttribute('aria-selected', 'true');

    fireEvent.keyDown(input, { key: 'ArrowUp' });
    expect(screen.getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true');
  });

  it('inserts the full item name on Enter without submitting', () => {
    const { input, onSubmit } = setup();

    type(input, 'Unlock the rus');
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(input).toHaveValue('Unlock the Rusted Key');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('replaces only the current word at the caret', () => {
    const { input } = setup();

    type(input, 'unlock rus door', 10);
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(input).toHaveValue('unlock Rusted Key door');
  });

  it('inserts the highlighted option on click', () => {
    const { input } = setup();

    type(input, 'Use the s');
    fireEvent.click(screen.getByRole('option', { name: /Sun Charm/ }));

    expect(input).toHaveValue('Use the Sun Charm');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });

  it('closes on Escape without submitting', () => {
    const { input, onSubmit } = setup();

    type(input, 'Unlock the rus');
    fireEvent.keyDown(input, { key: 'Escape' });

    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(input).toHaveValue('Unlock the rus');
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('submits on Enter when no suggestion is open', () => {
    const { input, onSubmit } = setup();

    type(input, 'Listen at the door');
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it('closes the list on blur', () => {
    const { input } = setup();

    type(input, 'Unlock the rus');
    fireEvent.blur(input);

    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
  });
});
