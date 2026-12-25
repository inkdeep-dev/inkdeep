import React from 'react';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import type { GameTheme } from '../theme/gameTheme';

interface RulesDialogProps {
  theme: GameTheme;
  className?: string;
}

const SECTIONS: { title: string; body: string }[] = [
  {
    title: 'Ability scores',
    body: 'Each ability score gives a modifier from −1 to +3. A higher score makes that kind of check easier.',
  },
  {
    title: 'Checks',
    body: "Roll a d20 and add the ability modifier. Meet or beat the encounter's DC. Rarer encounters and deeper floors raise the DC. A natural 20 always succeeds, and a natural 1 always fails.",
  },
  {
    title: 'Free text and Flair',
    body: 'A typed action that fits the scene earns a small improvisation bonus, coins, and Flair. Every 5 Flair earns a Flourish; spending one rolls 2d20 and keeps the better die.',
  },
  {
    title: 'Health',
    body: 'A failed check costs health: 1 point, or 2 on a critical failure. From floor 8 those costs rise by 1. A full-health hero always survives a single blow.',
  },
  {
    title: 'Shop and rerolls',
    body: 'Shop prices rise with rarity, from 10 to 100 coins. You have 3 rerolls: a failed check can be rolled once more, and the second result stands. A Healing Draught restores 2 health.',
  },
];

/**
 * The player's brief rules reference, opened from setup and the hero sheet.
 * Uses the shared alert-dialog primitive for focus trapping, Escape, and focus
 * restoration.
 */
export const RulesDialog: React.FC<RulesDialogProps> = ({ theme, className = '' }) => (
  <AlertDialog>
    <AlertDialogTrigger asChild>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className={`h-auto rounded-sm px-2 py-1 text-[11px] ${theme.link} ${className}`.trim()}
      >
        How checks work
      </Button>
    </AlertDialogTrigger>
    <AlertDialogContent
      data-testid="rules-dialog"
      className={`max-h-[85vh] overflow-y-auto rounded-sm ${theme.panel} ${theme.text} ${theme.sans}`}
    >
      <AlertDialogHeader>
        <AlertDialogTitle className={`text-xl font-medium ${theme.display}`}>
          How checks work
        </AlertDialogTitle>
        <AlertDialogDescription className={`leading-relaxed ${theme.muted}`}>
          The rules behind the numbers, in brief.
        </AlertDialogDescription>
      </AlertDialogHeader>
      <div className="space-y-3.5 text-sm leading-relaxed">
        {SECTIONS.map((section) => (
          <section key={section.title} className="space-y-1">
            <h3 className={`text-[10px] font-medium uppercase tracking-[0.22em] ${theme.accent}`}>
              {section.title}
            </h3>
            <p className={`break-words ${theme.text}`}>{section.body}</p>
          </section>
        ))}
      </div>
      <AlertDialogFooter>
        <AlertDialogCancel className={`mt-2 rounded-sm sm:mt-0 ${theme.secondary}`}>
          Close
        </AlertDialogCancel>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
);
