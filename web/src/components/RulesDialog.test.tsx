import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { RulesDialog } from './RulesDialog';
import { gameTheme } from '../theme/gameTheme';

const theme = gameTheme('fantasy');

describe('RulesDialog', () => {
  it('opens the brief rules and closes with Escape, restoring focus', async () => {
    render(<RulesDialog theme={theme} />);
    const trigger = screen.getByRole('button', { name: 'How checks work' });

    fireEvent.click(trigger);
    const dialog = screen.getByRole('alertdialog', { name: 'How checks work' });
    expect(dialog).toBeVisible();
    expect(dialog).toHaveTextContent('Ability scores');
    expect(dialog).toHaveTextContent('d20');
    expect(dialog).toHaveTextContent(/natural 20 always succeeds/i);
    expect(dialog).toHaveTextContent('floor 8');
    expect(dialog).toHaveTextContent('10 to 100 coins');

    fireEvent.keyDown(dialog, { key: 'Escape' });
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    await waitFor(() => expect(trigger).toHaveFocus());
  });

  it('closes from the Close button', () => {
    render(<RulesDialog theme={theme} />);
    fireEvent.click(screen.getByRole('button', { name: 'How checks work' }));
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });
});
