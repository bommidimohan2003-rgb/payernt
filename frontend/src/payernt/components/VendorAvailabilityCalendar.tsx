import React, { useState, useMemo } from "react";
import {
  ChevronLeft,
  ChevronRight,
  CalendarOff,
  Check,
  RotateCcw,
  Plus,
  AlertCircle,
  CalendarDays,
  X,
} from "lucide-react";
import { toast } from "sonner";

export interface VendorAvailabilityCalendarProps {
  productId?: string | number;
  initialBlockedDates?: string[];
  bookedDates?: string[];
  onDatesChange?: (blockedDates: string[]) => void;
  standalone?: boolean;
  onSave?: (blockedDates: string[]) => Promise<boolean | void>;
  onCancel?: () => void;
  isSaving?: boolean;
  className?: string;
  title?: string;
  subtitle?: string;
}

export function formatDateKey(year: number, month: number, day: number): string {
  const m = String(month).padStart(2, "0");
  const d = String(day).padStart(2, "0");
  return `${year}-${m}-${d}`;
}

export function parseDateKey(dateStr: string): { year: number; month: number; day: number } | null {
  if (!dateStr || typeof dateStr !== "string") return null;
  const parts = dateStr.split("-").map(Number);
  if (parts.length < 3 || isNaN(parts[0]) || isNaN(parts[1]) || isNaN(parts[2])) return null;
  return { year: parts[0], month: parts[1], day: parts[2] };
}

export const VendorAvailabilityCalendar: React.FC<VendorAvailabilityCalendarProps> = ({
  initialBlockedDates = [],
  bookedDates = [],
  onDatesChange,
  standalone = false,
  onSave,
  isSaving = false,
  className = "",
  title = "Manage availability",
  subtitle = "Block dates or ranges when equipment is unavailable for rent",
}) => {
  const savedDatesSet = useMemo(() => {
    const s = new Set<string>();
    initialBlockedDates.forEach((d) => {
      if (d && typeof d === "string") s.add(d.trim());
    });
    return s;
  }, [initialBlockedDates]);

  const [currentBlockedDates, setCurrentBlockedDates] = useState<string[]>(() =>
    Array.from(savedDatesSet).sort()
  );

  React.useEffect(() => {
    setCurrentBlockedDates(Array.from(savedDatesSet).sort());
  }, [savedDatesSet]);

  const bookedDatesSet = useMemo(() => {
    const s = new Set<string>();
    bookedDates.forEach((d) => {
      if (d && typeof d === "string") s.add(d.trim());
    });
    return s;
  }, [bookedDates]);

  const today = useMemo(() => new Date(), []);
  const todayKey = useMemo(() => {
    return formatDateKey(today.getFullYear(), today.getMonth() + 1, today.getDate());
  }, [today]);

  const [viewYear, setViewYear] = useState<number>(today.getFullYear());
  const [viewMonth, setViewMonth] = useState<number>(today.getMonth() + 1);
  const [selectionMode, setSelectionMode] = useState<"single" | "range">("single");
  const [rangeStart, setRangeStart] = useState<string | null>(null);
  const [hoverDate, setHoverDate] = useState<string | null>(null);

  const hasUnsavedChanges = useMemo(() => {
    if (!standalone) return false;
    const currentSet = new Set(currentBlockedDates);
    if (currentSet.size !== savedDatesSet.size) return true;
    for (const d of currentSet) {
      if (!savedDatesSet.has(d)) return true;
    }
    return false;
  }, [standalone, currentBlockedDates, savedDatesSet]);

  const handlePrevMonth = () => {
    if (viewYear === today.getFullYear() && viewMonth <= today.getMonth() + 1) return;
    if (viewMonth === 1) {
      setViewYear((y) => y - 1);
      setViewMonth(12);
    } else {
      setViewMonth((m) => m - 1);
    }
  };

  const handleNextMonth = () => {
    if (viewMonth === 12) {
      setViewYear((y) => y + 1);
      setViewMonth(1);
    } else {
      setViewMonth((m) => m + 1);
    }
  };

  const handleJumpToToday = () => {
    setViewYear(today.getFullYear());
    setViewMonth(today.getMonth() + 1);
  };

  const isCurrentOrPastMonth = useMemo(() => {
    return viewYear === today.getFullYear() && viewMonth <= today.getMonth() + 1;
  }, [viewYear, viewMonth, today]);

  const daysInMonth = useMemo(() => new Date(viewYear, viewMonth, 0).getDate(), [viewYear, viewMonth]);
  const firstDayOfWeek = useMemo(
    () => new Date(viewYear, viewMonth - 1, 1).getDay(),
    [viewYear, viewMonth]
  );
  const monthName = useMemo(
    () => new Date(viewYear, viewMonth - 1, 1).toLocaleString("default", { month: "long" }),
    [viewYear, viewMonth]
  );

  const updateBlockedList = (newList: string[]) => {
    const sorted = Array.from(new Set(newList)).sort();
    setCurrentBlockedDates(sorted);
    if (onDatesChange) onDatesChange(sorted);
  };

  const handleDateClick = (dateKey: string) => {
    if (dateKey < todayKey) {
      toast.info("Past dates cannot be blocked");
      return;
    }

    if (bookedDatesSet.has(dateKey)) {
      toast.error(`Date ${dateKey} is already booked by a renter`);
      return;
    }

    if (selectionMode === "single") {
      if (currentBlockedDates.includes(dateKey)) {
        updateBlockedList(currentBlockedDates.filter((d) => d !== dateKey));
        toast.info(`Unblocked ${dateKey}`);
      } else {
        updateBlockedList([...currentBlockedDates, dateKey]);
        toast.success(`Blocked ${dateKey}`);
      }
    } else {
      if (!rangeStart) {
        setRangeStart(dateKey);
        toast.info(`Range start: ${dateKey}. Select an end date`);
      } else {
        const [start, end] = [rangeStart, dateKey].sort();
        const startDateObj = new Date(start);
        const endDateObj = new Date(end);
        const datesToBlock: string[] = [];
        const curr = new Date(startDateObj);
        let conflictFound = false;

        while (curr <= endDateObj) {
          const k = formatDateKey(curr.getFullYear(), curr.getMonth() + 1, curr.getDate());
          if (bookedDatesSet.has(k)) {
            conflictFound = true;
          } else {
            datesToBlock.push(k);
          }
          curr.setDate(curr.getDate() + 1);
        }

        if (conflictFound) {
          toast.warning("Booked dates inside range were skipped");
        }

        const combined = Array.from(new Set([...currentBlockedDates, ...datesToBlock])).sort();
        updateBlockedList(combined);
        setRangeStart(null);
        setHoverDate(null);
        toast.success(`Blocked ${datesToBlock.length} dates (${start} to ${end})`);
      }
    }
  };

  const handleRemoveDate = (dateKey: string) => {
    updateBlockedList(currentBlockedDates.filter((d) => d !== dateKey));
    toast.info(`Unblocked ${dateKey}`);
  };

  const handleBlockUpcomingWeekend = () => {
    const nextSaturday = new Date();
    const daysUntilSaturday = (6 - nextSaturday.getDay() + 7) % 7 || 7;
    nextSaturday.setDate(nextSaturday.getDate() + daysUntilSaturday);

    const nextSunday = new Date(nextSaturday);
    nextSunday.setDate(nextSunday.getDate() + 1);

    const satKey = formatDateKey(
      nextSaturday.getFullYear(),
      nextSaturday.getMonth() + 1,
      nextSaturday.getDate()
    );
    const sunKey = formatDateKey(
      nextSunday.getFullYear(),
      nextSunday.getMonth() + 1,
      nextSunday.getDate()
    );

    const toAdd = [satKey, sunKey].filter((k) => !bookedDatesSet.has(k));
    if (toAdd.length === 0) {
      toast.error("Upcoming weekend is already booked");
      return;
    }
    updateBlockedList([...currentBlockedDates, ...toAdd]);
    toast.success(`Blocked weekend (${satKey} – ${sunKey})`);
  };

  const handleReset = () => {
    const original = Array.from(savedDatesSet).sort();
    setCurrentBlockedDates(original);
    setRangeStart(null);
    setHoverDate(null);
    if (onDatesChange) onDatesChange(original);
    toast.info("Reset to saved availability");
  };

  const handleSaveClick = async () => {
    if (!onSave) return;
    try {
      await onSave(currentBlockedDates);
    } catch (e: any) {
      toast.error(e?.message || "Failed to save availability");
    }
  };

  const isDateInPreviewRange = (dateKey: string) => {
    if (!rangeStart || !hoverDate) return false;
    const [start, end] = [rangeStart, hoverDate].sort();
    return dateKey >= start && dateKey <= end;
  };

  return (
    <div className={`rounded-2xl border border-border bg-card p-4 sm:p-5 space-y-5 ${className}`}>
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-border">
        <div>
          <div className="flex items-center gap-2">
            <CalendarOff className="w-4 h-4 text-muted-foreground" />
            <h3 className="text-sm font-medium text-foreground">{title}</h3>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-secondary text-foreground border border-border tabular-nums">
              {currentBlockedDates.length} blocked
            </span>
          </div>
          {subtitle && <p className="text-xs text-muted-foreground mt-1 max-w-xl">{subtitle}</p>}
        </div>

        <div className="flex items-center gap-1 p-1 bg-secondary/60 rounded-lg border border-border">
          <button
            type="button"
            onClick={() => {
              setSelectionMode("single");
              setRangeStart(null);
            }}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
              selectionMode === "single"
                ? "bg-background text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Single dates
          </button>
          <button
            type="button"
            onClick={() => {
              setSelectionMode("range");
              setRangeStart(null);
            }}
            className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
              selectionMode === "range"
                ? "bg-background text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Date range
          </button>
        </div>
      </div>

      {/* Month Toolbar */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h4 className="text-sm font-semibold text-foreground">
            {monthName} {viewYear}
          </h4>
          <button
            type="button"
            onClick={handleJumpToToday}
            className="text-xs font-medium text-muted-foreground hover:text-foreground underline cursor-pointer"
          >
            Today
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handlePrevMonth}
            disabled={isCurrentOrPastMonth}
            aria-label="Previous Month"
            className="p-1.5 rounded-lg border border-border bg-background hover:bg-secondary text-foreground disabled:opacity-30 disabled:pointer-events-none transition-colors cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={handleNextMonth}
            aria-label="Next Month"
            className="p-1.5 rounded-lg border border-border bg-background hover:bg-secondary text-foreground transition-colors cursor-pointer"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Range Banner */}
      {selectionMode === "range" && rangeStart && (
        <div className="p-2.5 rounded-xl bg-secondary border border-border flex items-center justify-between text-xs text-foreground">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-foreground" />
            <span>
              Start: <strong className="font-mono font-medium">{rangeStart}</strong> — click an end
              date
            </span>
          </div>
          <button
            type="button"
            onClick={() => setRangeStart(null)}
            className="text-xs text-muted-foreground hover:text-destructive font-medium underline cursor-pointer"
          >
            Cancel
          </button>
        </div>
      )}

      {/* Calendar Grid */}
      <div className="space-y-1.5">
        <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-medium text-muted-foreground pb-1">
          <span>Sun</span>
          <span>Mon</span>
          <span>Tue</span>
          <span>Wed</span>
          <span>Thu</span>
          <span>Fri</span>
          <span>Sat</span>
        </div>

        <div className="grid grid-cols-7 gap-1 sm:gap-1.5 tabular-nums">
          {Array.from({ length: firstDayOfWeek }).map((_, idx) => (
            <div key={`empty-${idx}`} className="aspect-square rounded-xl" />
          ))}

          {Array.from({ length: daysInMonth }).map((_, idx) => {
            const dayNum = idx + 1;
            const dateKey = formatDateKey(viewYear, viewMonth, dayNum);
            const isPast = dateKey < todayKey;
            const isToday = dateKey === todayKey;
            const isBooked = bookedDatesSet.has(dateKey);
            const isBlocked = currentBlockedDates.includes(dateKey);
            const isSaved = savedDatesSet.has(dateKey);
            const isUnsavedBlock = isBlocked && !isSaved;
            const isUnsavedUnblock = !isBlocked && isSaved;
            const isRangeSelected = rangeStart === dateKey;
            const isInPreview = isDateInPreviewRange(dateKey);

            return (
              <button
                key={dateKey}
                type="button"
                disabled={isPast || isBooked}
                onClick={() => handleDateClick(dateKey)}
                onMouseEnter={() => {
                  if (rangeStart) setHoverDate(dateKey);
                }}
                className={`relative aspect-square rounded-xl text-xs font-medium flex flex-col items-center justify-center transition-colors cursor-pointer select-none ${
                  isPast
                    ? "opacity-25 bg-muted/20 text-muted-foreground cursor-not-allowed border border-transparent"
                    : isBooked
                    ? "bg-red-500/15 text-red-600 dark:text-red-400 border border-red-500/30 line-through cursor-not-allowed"
                    : isRangeSelected
                    ? "bg-foreground text-background border border-foreground"
                    : isBlocked
                    ? isUnsavedBlock
                      ? "bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-dashed border-amber-500"
                      : "bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/30 hover:bg-red-500/20"
                    : isInPreview
                    ? "bg-secondary text-foreground border border-foreground/30"
                    : isUnsavedUnblock
                    ? "bg-secondary/40 text-muted-foreground border border-dashed border-destructive/40"
                    : "bg-background hover:bg-secondary/70 text-foreground border border-border"
                }`}
                title={
                  isBooked
                    ? "Booked by a renter"
                    : isBlocked
                    ? isUnsavedBlock
                      ? "Unsaved blocked date"
                      : "Blocked for personal use"
                    : isPast
                    ? "Past date"
                    : "Available — click to block"
                }
              >
                <span className={isBooked || isBlocked ? "line-through" : ""}>{dayNum}</span>

                {isToday && !isRangeSelected && (
                  <span className="absolute inset-0 rounded-xl border border-foreground pointer-events-none" />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Legend + Quick Weekend */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-border text-[11px] text-muted-foreground">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-background border border-border" />
            <span>Available</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-red-500/15 border border-red-500/30" />
            <span className="text-foreground">Blocked</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-muted border border-border line-through" />
            <span>Reserved</span>
          </div>
          {hasUnsavedChanges && (
            <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400">
              <span className="w-3 h-3 rounded border border-dashed border-amber-500 bg-amber-500/15" />
              <span>Unsaved</span>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={handleBlockUpcomingWeekend}
          className="text-xs font-medium text-foreground hover:underline cursor-pointer inline-flex items-center gap-1"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Block weekend</span>
        </button>
      </div>

      {/* Blocked Dates List */}
      <div className="space-y-2 pt-2 border-t border-border">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-foreground tabular-nums">
            Blocked dates ({currentBlockedDates.length})
          </span>
          {currentBlockedDates.length > 0 && (
            <button
              type="button"
              onClick={() => updateBlockedList([])}
              className="text-[11px] text-destructive hover:underline font-medium cursor-pointer"
            >
              Clear all
            </button>
          )}
        </div>

        {currentBlockedDates.length === 0 ? (
          <div className="p-4 rounded-xl border border-dashed border-border bg-secondary/20 text-center">
            <CalendarDays className="w-5 h-5 text-muted-foreground mx-auto mb-1" />
            <p className="text-xs font-medium text-foreground">No dates blocked</p>
            <p className="text-[11px] text-muted-foreground mt-0.5">
              Equipment is open on all scheduled days
            </p>
          </div>
        ) : (
          <div className="max-h-36 overflow-y-auto flex flex-wrap gap-1.5 p-2 rounded-xl border border-border bg-background">
            {currentBlockedDates.map((dateKey) => {
              const isUnsaved = !savedDatesSet.has(dateKey);
              return (
                <span
                  key={dateKey}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-mono font-medium tabular-nums ${
                    isUnsaved
                      ? "bg-amber-500/15 border border-amber-500/30 text-amber-800 dark:text-amber-300"
                      : "bg-destructive/10 border border-destructive/20 text-destructive"
                  }`}
                >
                  <span>{dateKey}</span>
                  <button
                    type="button"
                    onClick={() => handleRemoveDate(dateKey)}
                    className="ml-0.5 p-0.5 hover:bg-black/10 dark:hover:bg-white/10 rounded-full cursor-pointer transition-colors"
                    title={`Unblock ${dateKey}`}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              );
            })}
          </div>
        )}
      </div>

      {/* Standalone Save Controls */}
      {standalone && (
        <div className="pt-3 border-t border-border flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            {hasUnsavedChanges ? (
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-600 dark:text-amber-400">
                <AlertCircle className="w-3.5 h-3.5" />
                <span>Unsaved changes</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                <Check className="w-3.5 h-3.5 text-emerald-500" />
                <span>Synced</span>
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {hasUnsavedChanges && (
              <button
                type="button"
                onClick={handleReset}
                className="px-3 py-1.5 rounded-lg text-xs font-medium border border-border bg-background hover:bg-secondary text-foreground transition-colors cursor-pointer inline-flex items-center gap-1.5"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset</span>
              </button>
            )}

            <button
              type="button"
              disabled={isSaving || !hasUnsavedChanges}
              onClick={handleSaveClick}
              className="px-4 py-1.5 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 disabled:opacity-40 transition-opacity cursor-pointer inline-flex items-center gap-1.5"
            >
              {isSaving ? (
                <span>Saving…</span>
              ) : (
                <>
                  <Check className="w-3.5 h-3.5" />
                  <span>Save dates</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default VendorAvailabilityCalendar;
