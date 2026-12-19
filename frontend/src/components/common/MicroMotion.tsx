import React, { useEffect, useRef, useState } from "react";
import { motion, useInView, useReducedMotion, AnimatePresence } from "framer-motion";
import { Check, Heart, Loader2, Send } from "lucide-react";
import { cn } from "@/lib/utils";

/* ------------------------------------------------------------
 * 3) Basket fly — lightweight flying dot from button to cart icon
 * ------------------------------------------------------------ */
export function flyToBasket(
  sourceEl: HTMLElement | null,
  targetSelector = '[aria-label="Cart"], [data-cart-target="true"]',
) {
  if (typeof window === "undefined" || !sourceEl) return;
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;

  const targetEl = document.querySelector(targetSelector) as HTMLElement | null;
  const from = sourceEl.getBoundingClientRect();
  const to = targetEl
    ? targetEl.getBoundingClientRect()
    : { left: window.innerWidth / 2, top: window.innerHeight - 40, width: 0, height: 0 };

  const startX = from.left + from.width / 2;
  const startY = from.top + from.height / 2;
  const endX = to.left + to.width / 2;
  const endY = to.top + to.height / 2;

  const dot = document.createElement("span");
  dot.setAttribute("aria-hidden", "true");
  dot.style.cssText = [
    "position:fixed",
    `left:${startX}px`,
    `top:${startY}px`,
    "width:14px",
    "height:14px",
    "margin:-7px 0 0 -7px",
    "border-radius:9999px",
    "background:#111111",
    "box-shadow:0 4px 12px rgba(0,0,0,0.28)",
    "pointer-events:none",
    "z-index:9999",
    "transform:scale(1)",
  ].join(";");
  document.body.appendChild(dot);

  const midX = (startX + endX) / 2;
  const midY = Math.min(startY, endY) - 70;

  const anim = dot.animate(
    [
      { transform: "translate(0px, 0px) scale(1)", opacity: 1 },
      {
        transform: `translate(${midX - startX}px, ${midY - startY}px) scale(1.15)`,
        opacity: 0.95,
        offset: 0.45,
      },
      {
        transform: `translate(${endX - startX}px, ${endY - startY}px) scale(0.35)`,
        opacity: 0.2,
      },
    ],
    {
      duration: 520,
      easing: "cubic-bezier(0.22, 1, 0.36, 1)",
      fill: "forwards",
    },
  );

  anim.onfinish = () => {
    dot.remove();
    if (targetEl) {
      targetEl.classList.remove("animate-basket-bump");
      void targetEl.offsetWidth;
      targetEl.classList.add("animate-basket-bump");
      setTimeout(() => targetEl.classList.remove("animate-basket-bump"), 360);
    }
  };
}

/* ------------------------------------------------------------
 * 4) Sticky Book bar — mobile sticky bottom CTA bar
 * ------------------------------------------------------------ */
interface StickyBookBarProps {
  priceLabel: string;
  subLabel?: string;
  ctaLabel?: string;
  disabled?: boolean;
  onAction: () => void;
  className?: string;
}

export function StickyBookBar({
  priceLabel,
  subLabel = "/ day",
  ctaLabel = "Check availability",
  disabled = false,
  onAction,
  className,
}: StickyBookBarProps) {
  return (
    <div
      className={cn(
        "sm:hidden fixed inset-x-0 bottom-[calc(4.4rem+env(safe-area-inset-bottom,0px))] z-30 px-2.5 pointer-events-none",
        className,
      )}
    >
      <div className="pointer-events-auto rounded-2xl bg-card/95 backdrop-blur-xl border border-border shadow-lg px-3.5 py-2.5 flex items-center justify-between gap-3">
        <div className="min-w-0 leading-tight">
          <div className="flex items-baseline gap-1">
            <span className="text-base font-semibold text-foreground tabular-nums">
              {priceLabel}
            </span>
            <span className="text-[11px] text-muted-foreground">{subLabel}</span>
          </div>
        </div>
        <button
          type="button"
          disabled={disabled}
          onClick={onAction}
          className="btn-squeeze h-9 px-4 rounded-full bg-foreground text-background text-xs font-semibold whitespace-nowrap disabled:opacity-50 cursor-pointer"
        >
          {ctaLabel}
        </button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------
 * 5) Instant form tick — animated check for valid inputs
 * ------------------------------------------------------------ */
export function FormFieldTick({
  visible,
  className,
}: {
  visible: boolean;
  className?: string;
}) {
  if (!visible) return null;
  return (
    <span
      aria-label="Valid"
      className={cn(
        "animate-form-tick inline-flex size-4 items-center justify-center rounded-full bg-emerald-500 text-white shrink-0",
        className,
      )}
    >
      <Check className="size-2.5 stroke-[3]" />
    </span>
  );
}

/* ------------------------------------------------------------
 * 6) Sliding tabs — shared layoutId pill switcher
 * ------------------------------------------------------------ */
export interface SlidingTabItem<T extends string = string> {
  value: T;
  label: React.ReactNode;
  count?: number;
}

interface SlidingTabsProps<T extends string = string> {
  items: SlidingTabItem<T>[];
  value: T;
  onChange: (value: T) => void;
  layoutId?: string;
  className?: string;
}

export function SlidingTabs<T extends string = string>({
  items,
  value,
  onChange,
  layoutId = "sliding-tab-pill",
  className,
}: SlidingTabsProps<T>) {
  return (
    <div
      role="tablist"
      className={cn(
        "inline-flex items-center gap-1 p-1 rounded-full bg-secondary border border-border overflow-x-auto scrollbar-none max-w-full",
        className,
      )}
    >
      {items.map((item) => {
        const isActive = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(item.value)}
            className={cn(
              "relative px-3 py-1 rounded-full text-xs font-medium whitespace-nowrap cursor-pointer inline-flex items-center gap-1.5 transition-colors",
              isActive
                ? "text-background"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {isActive && (
              <motion.span
                layoutId={layoutId}
                transition={{ type: "spring", stiffness: 460, damping: 34 }}
                className="absolute inset-0 rounded-full bg-foreground"
                aria-hidden="true"
              />
            )}
            <span className="relative z-10">{item.label}</span>
            {item.count !== undefined && (
              <span
                className={cn(
                  "relative z-10 px-1.5 py-0.2 rounded-full text-[10px] tabular-nums",
                  isActive
                    ? "bg-background/20 text-background"
                    : "bg-muted text-muted-foreground",
                )}
              >
                {item.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------
 * 7) Count-up numbers — eased viewport-triggered numeric counter
 * ------------------------------------------------------------ */
interface CountUpNumberProps {
  value: number;
  durationMs?: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  className?: string;
  formatLocale?: boolean;
}

export function CountUpNumber({
  value,
  durationMs = 700,
  prefix = "",
  suffix = "",
  decimals = 0,
  className,
  formatLocale = true,
}: CountUpNumberProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.2 });
  const reduceMotion = useReducedMotion();
  const [display, setDisplay] = useState(reduceMotion ? value : 0);

  useEffect(() => {
    if (!inView) return;
    if (reduceMotion) {
      setDisplay(value);
      return;
    }

    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(value * eased);
      if (progress < 1) {
        frame = requestAnimationFrame(tick);
      } else {
        setDisplay(value);
      }
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [inView, value, durationMs, reduceMotion]);

  const formatted = formatLocale
    ? Number(display.toFixed(decimals)).toLocaleString("en-IN", {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })
    : display.toFixed(decimals);

  return (
    <span ref={ref} className={cn("tabular-nums", className)}>
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
}

/* ------------------------------------------------------------
 * 8) Scroll reveal — crisp fade + rise once on viewport enter
 * ------------------------------------------------------------ */
interface ScrollRevealProps {
  children: React.ReactNode;
  delay?: number;
  y?: number;
  className?: string;
}

export function ScrollReveal({
  children,
  delay = 0,
  y = 14,
  className,
}: ScrollRevealProps) {
  const reduceMotion = useReducedMotion();
  if (reduceMotion) {
    return <div className={className}>{children}</div>;
  }
  return (
    <motion.div
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.12 }}
      transition={{ duration: 0.36, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* ------------------------------------------------------------
 * 9) Send to sent — button morphing Send -> spinner -> Sent check
 * ------------------------------------------------------------ */
export type SendState = "idle" | "sending" | "sent";

interface SendToSentButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  state: SendState;
  idleLabel?: string;
  sendingLabel?: string;
  sentLabel?: string;
}

export function SendToSentButton({
  state,
  idleLabel = "Send",
  sendingLabel = "Sending...",
  sentLabel = "Sent",
  className,
  disabled,
  ...props
}: SendToSentButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || state === "sending"}
      className={cn(
        "btn-squeeze inline-flex h-9 items-center justify-center gap-1.5 px-4 rounded-full text-xs font-semibold cursor-pointer disabled:opacity-60 transition-colors",
        state === "sent"
          ? "bg-emerald-600 text-white"
          : "bg-foreground text-background hover:opacity-90",
        className,
      )}
      {...props}
    >
      <AnimatePresence mode="wait" initial={false}>
        {state === "idle" && (
          <motion.span
            key="idle"
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.14 }}
            className="inline-flex items-center gap-1.5"
          >
            <Send className="size-3.5" />
            <span>{idleLabel}</span>
          </motion.span>
        )}
        {state === "sending" && (
          <motion.span
            key="sending"
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.14 }}
            className="inline-flex items-center gap-1.5"
          >
            <Loader2 className="size-3.5 animate-spin" />
            <span>{sendingLabel}</span>
          </motion.span>
        )}
        {state === "sent" && (
          <motion.span
            key="sent"
            initial={{ opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.16 }}
            className="inline-flex items-center gap-1.5"
          >
            <Check className="size-3.5 stroke-[2.5]" />
            <span>{sentLabel}</span>
          </motion.span>
        )}
      </AnimatePresence>
    </button>
  );
}

/* ------------------------------------------------------------
 * 10) Filling heart — animated fill + pop toggle
 * ------------------------------------------------------------ */
interface FillingHeartButtonProps {
  active: boolean;
  onToggle: (e: React.MouseEvent<HTMLButtonElement>) => void;
  className?: string;
  size?: number;
  label?: string;
}

export function FillingHeartButton({
  active,
  onToggle,
  className,
  size = 18,
  label = "Toggle wishlist",
}: FillingHeartButtonProps) {
  const [popKey, setPopKey] = useState(0);

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    setPopKey((k) => k + 1);
    onToggle(e);
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label={label}
      aria-pressed={active}
      className={cn(
        "btn-squeeze inline-flex size-9 items-center justify-center rounded-full border border-border bg-card/90 backdrop-blur-sm cursor-pointer",
        active ? "text-rose-500 border-rose-500/30" : "text-muted-foreground hover:text-foreground",
        className,
      )}
    >
      <Heart
        key={popKey}
        size={size}
        className={cn(
          "transition-colors duration-150",
          active && "fill-rose-500 text-rose-500 animate-heart-pop",
        )}
      />
    </button>
  );
}
