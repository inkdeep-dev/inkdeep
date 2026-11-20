import React from 'react';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import { useGame } from '../contexts/GameContext';

/**
 * Secondary control for abandoning the run.
 *
 * Uses an outline style drawn from the mode palette instead of the default
 * white pill, so it stays legible on the near-black fantasy gradient.
 */
export const StartOverButton: React.FC = () => {
  const { startOver, gameMode } = useGame();

  const triggerClassName =
    gameMode === 'fantasy'
      ? 'border-fantasy-primary/60 text-fantasy-text hover:bg-fantasy-primary/25 hover:text-white'
      : 'border-fun-primary/60 text-fun-text hover:bg-fun-primary/20 hover:text-fun-text';

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline" size="sm" className={triggerClassName}>
          Start over
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Start over?</AlertDialogTitle>
          <AlertDialogDescription>
            This clears the current game from this tab. You cannot resume this adventure after
            starting over.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Keep playing</AlertDialogCancel>
          <AlertDialogAction onClick={startOver}>Start over</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};
