import React from "react";
import { ArrowUpRight } from "lucide-react";

export interface SuggestedPromptsProps {
  suggestions: string[];
  onSelect: (prompt: string) => void;
  disabled?: boolean;
}

export function SuggestedPrompts({
  suggestions,
  onSelect,
  disabled = false,
}: SuggestedPromptsProps) {
  if (!suggestions || suggestions.length === 0) return null;

  return (
    <div className="px-3.5 py-2.5 bg-white/85 dark:bg-[#16181D]/90 backdrop-blur-md border-t border-neutral-200/70 dark:border-white/10 flex items-center gap-1.5 overflow-x-auto no-scrollbar scroll-smooth shrink-0">
      {suggestions.map((suggestion, sIdx) => {
        const isConfirm =
          suggestion.toLowerCase().includes("confirm") ||
          suggestion.toLowerCase().includes("yes") ||
          suggestion.toLowerCase().includes("proceed");

        return (
          <button
            key={sIdx}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(suggestion)}
            className={`group inline-flex items-center gap-1 text-[11.5px] px-3 py-1.5 rounded-full border transition-all text-left font-medium select-none cursor-pointer whitespace-nowrap shrink-0 disabled:opacity-40 disabled:cursor-not-allowed ${
              isConfirm
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/18 active:scale-[0.98] font-semibold"
                : "bg-neutral-50 dark:bg-[#1D2026] border-neutral-200/80 dark:border-white/10 text-neutral-700 dark:text-neutral-200 hover:text-neutral-950 dark:hover:text-white hover:border-neutral-300 dark:hover:border-white/25 hover:bg-neutral-100 dark:hover:bg-white/10 active:scale-[0.98]"
            }`}
          >
            <span>{suggestion}</span>
            <ArrowUpRight
              className={`h-2.5 w-2.5 opacity-45 group-hover:opacity-100 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-all ${
                isConfirm ? "text-emerald-600 dark:text-emerald-400" : "text-neutral-950 dark:text-white"
              }`}
            />
          </button>
        );
      })}
    </div>
  );
}

export default SuggestedPrompts;
