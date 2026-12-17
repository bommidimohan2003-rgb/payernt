import React, { useRef, useEffect } from "react";
import { ArrowUp } from "lucide-react";

export interface ChatInputProps {
  input: string;
  setInput: (value: string) => void;
  onSend: (text: string) => void;
  disabled?: boolean;
  autoFocus?: boolean;
}

export function ChatInput({
  input,
  setInput,
  onSend,
  disabled = false,
  autoFocus = false,
}: ChatInputProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (autoFocus && !disabled) {
      const timer = setTimeout(() => inputRef.current?.focus(), 250);
      return () => clearTimeout(timer);
    }
  }, [autoFocus, disabled]);

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const canSend = Boolean(input.trim()) && !disabled;

  return (
    <form
      onSubmit={handleSubmit}
      className="p-3 sm:p-3.5 bg-white/95 dark:bg-[#16181D]/95 backdrop-blur-md border-t border-neutral-200/70 dark:border-white/10 shrink-0"
    >
      <div className="relative flex items-center rounded-2xl bg-neutral-100/90 dark:bg-[#1D2026] border border-neutral-200/80 dark:border-white/10 focus-within:border-neutral-950 dark:focus-within:border-white/30 focus-within:bg-white dark:focus-within:bg-[#22252C] focus-within:ring-2 focus-within:ring-neutral-950/6 dark:focus-within:ring-white/10 transition-all p-1">
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask in English or Telugu (T-English)..."
          disabled={disabled}
          maxLength={2000}
          className="flex-1 bg-transparent px-3 py-1.5 text-[13.5px] text-neutral-900 dark:text-white placeholder:text-neutral-400 dark:placeholder:text-neutral-500 focus:outline-none transition-colors"
          aria-label="Ask in English or Telugu (T-English)..."
        />

        <button
          type="submit"
          disabled={!canSend}
          className={`shrink-0 h-8 w-8 rounded-xl flex items-center justify-center transition-all ${
            canSend
              ? "bg-neutral-950 dark:bg-white text-white dark:text-neutral-950 hover:opacity-90 active:scale-95 cursor-pointer shadow-xs"
              : "bg-neutral-200 dark:bg-white/10 text-neutral-400 dark:text-white/30 cursor-not-allowed"
          }`}
          aria-label="Send message"
        >
          <ArrowUp className="h-4 w-4 stroke-[2.5]" />
        </button>
      </div>
    </form>
  );
}

export default ChatInput;
