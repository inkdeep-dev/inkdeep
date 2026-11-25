import React from 'react';
import { RotateCcw } from 'lucide-react';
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
import { gameTheme } from '../theme/gameTheme';

interface StartOverButtonProps {
  /**
   * `minimal` drops the pill for a quiet text control that can sit inside a
   * screen header. The default outline style remains for the adventure screen.
   */
  appearance?: 'outline' | 'minimal';
}

/**
 * Secondary control for abandoning the run.
 *
 * Uses the shared outlined-gold treatment instead of the default white pill, so
 * it stays legible over the committed art in either mode.
 */
export const StartOverButton: React.FC<StartOverButtonProps> = ({
  appearance = 'outline',
}) => {
  const { startOver, gameMode } = useGame();
  const classes = gameTheme(gameMode);

  const outlineClassName = classes.secondary;

  const minimalClassName =
    gameMode === 'fantasy'
      ? 'h-8 gap-1.5 rounded-sm px-2 text-[10px] font-medium uppercase tracking-[0.18em] text-[#a8a2b8] hover:bg-white/[0.04] hover:text-[#f1e9dc] focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0'
      : 'h-8 gap-1.5 rounded-sm px-2 text-[10px] font-medium uppercase tracking-[0.18em] text-[#6b6255] hover:bg-black/[0.04] hover:text-[#3b342c] focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0';

  const isMinimal = appearance === 'minimal';

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button
          variant={isMinimal ? 'ghost' : 'outline'}
          size="sm"
          className={isMinimal ? minimalClassName : outlineClassName}
        >
          {isMinimal && <RotateCcw aria-hidden="true" className="h-3 w-3" />}
          Start over
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent
        className={`rounded-sm ${classes.panel} ${classes.text} ${classes.sans}`}
      >
        <AlertDialogHeader>
          <AlertDialogTitle className={`text-xl font-medium ${classes.display}`}>
            Start over?
          </AlertDialogTitle>
          <AlertDialogDescription className={`leading-relaxed ${classes.muted}`}>
            This clears the current game from this tab. You cannot resume this adventure after
            starting over.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel className={`mt-2 rounded-sm sm:mt-0 ${classes.secondary}`}>
            Keep playing
          </AlertDialogCancel>
          <AlertDialogAction
            onClick={startOver}
            className={`rounded-sm border bg-transparent ${classes.cta}`}
          >
            Start over
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};
