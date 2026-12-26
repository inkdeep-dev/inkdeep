import React from 'react';
import { SlidersHorizontal } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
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
import type { ContentOptOut, ContentTone } from '../types/game';

const OPT_OUT_OPTIONS: { id: ContentOptOut; label: string }[] = [
  { id: 'graphic-violence', label: 'Graphic violence' },
  { id: 'horror', label: 'Horror' },
  { id: 'romance', label: 'Romance' },
];
const MAX_BOUNDARY_NOTE_LENGTH = 200;

interface ContentSettingsDialogProps {
  theme: GameTheme;
  tone: ContentTone;
  optOuts: ContentOptOut[];
  custom: string;
  onToneChange: (tone: ContentTone) => void;
  onOptOutsChange: (optOuts: ContentOptOut[]) => void;
  onCustomChange: (custom: string) => void;
}

/**
 * Optional content-boundary settings, kept behind a quiet dialog on setup so
 * the main form stays focused on mode, hero name, and connection settings.
 */
export const ContentSettingsDialog: React.FC<ContentSettingsDialogProps> = ({
  theme,
  tone,
  optOuts,
  custom,
  onToneChange,
  onOptOutsChange,
  onCustomChange,
}) => {
  const toggleOptOut = (id: ContentOptOut) => {
    onOptOutsChange(
      optOuts.includes(id)
        ? optOuts.filter((entry) => entry !== id)
        : [...optOuts, id]
    );
  };

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className={`h-auto rounded-sm px-2 py-1 text-[11px] ${theme.link}`}
        >
          <SlidersHorizontal aria-hidden="true" strokeWidth={1.5} className="h-3.5 w-3.5" />
          Content settings
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent
        data-testid="content-settings-dialog"
        className={`max-h-[85vh] overflow-y-auto rounded-sm ${theme.panel} ${theme.text} ${theme.sans}`}
      >
        <AlertDialogHeader>
          <AlertDialogTitle className={`text-xl font-medium ${theme.display}`}>
            Content settings
          </AlertDialogTitle>
          <AlertDialogDescription className={`leading-relaxed ${theme.muted}`}>
            Set the tone and anything to keep out of this adventure.
          </AlertDialogDescription>
        </AlertDialogHeader>

        <div className="space-y-4">
          <div className="space-y-1.5">
            <label
              htmlFor="content-tone"
              className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}
            >
              Tone
            </label>
            <select
              id="content-tone"
              value={tone}
              onChange={(event) => onToneChange(event.target.value as ContentTone)}
              className={`h-10 w-full rounded-sm border-2 px-3 text-sm focus:outline-none focus:ring-2 ${theme.field}`}
            >
              <option value="family-friendly">Family-friendly</option>
              <option value="standard">Standard</option>
              <option value="dark">Dark</option>
            </select>
          </div>

          <fieldset>
            <legend className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}>
              Keep out
            </legend>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
              {OPT_OUT_OPTIONS.map((option) => (
                <label
                  key={option.id}
                  className={`flex items-center gap-2 text-xs ${theme.text}`}
                >
                  <input
                    type="checkbox"
                    checked={optOuts.includes(option.id)}
                    onChange={() => toggleOptOut(option.id)}
                    className="h-3.5 w-3.5 accent-current"
                  />
                  <span>{option.label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="space-y-1.5">
            <label
              htmlFor="boundary-note"
              className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}
            >
              Boundary note (optional)
            </label>
            <Input
              id="boundary-note"
              type="text"
              placeholder="Anything to keep off-limits..."
              value={custom}
              onChange={(event) => onCustomChange(event.target.value)}
              maxLength={MAX_BOUNDARY_NOTE_LENGTH}
              className={`h-10 rounded-sm border-2 focus:ring-2 ${theme.field}`}
            />
          </div>
        </div>

        <AlertDialogFooter>
          <AlertDialogCancel className={`mt-2 rounded-sm sm:mt-0 ${theme.secondary}`}>
            Close
          </AlertDialogCancel>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};
