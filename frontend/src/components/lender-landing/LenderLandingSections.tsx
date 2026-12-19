import React, { useState, useMemo, useEffect } from "react";
import { Link } from "@tanstack/react-router";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  ShieldCheck,
  KeyRound,
  IndianRupee,
  Globe,
  X,
} from "lucide-react";
import { CATEGORIES } from "@/payernt/components/ListProductWizard";
import { useLanguage } from "@/i18n";
import {
  TRUST_BAR_ITEMS,
  PROBLEM_ITEMS,
  SOLUTION_PILLARS,
  LENDER_FEATURES,
  HOW_IT_WORKS_STEPS,
  BENEFIT_HIGHLIGHTS,
  CASE_STUDY_PLACEHOLDERS,
  TESTIMONIAL_PLACEHOLDERS,
  LENDER_FAQS,
  FOOTER_HOST_LINKS,
  FOOTER_SUPPORT_LINKS,
} from "./LenderLandingData";

/** Miniature UI previews inside each Bento tile (21st.dev-style, pure monochrome UI primitives) */
function FeatureMicroPreview({ id }: { id: string }) {
  switch (id) {
    case "wizard":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-medium text-foreground">Listing progress</span>
            <span className="px-2 py-0.5 rounded-full bg-secondary text-muted-foreground border border-border tabular-nums">
              Draft saved
            </span>
          </div>
          <div className="grid grid-cols-4 gap-1.5">
            {["Details", "Photos", "10s video", "Publish"].map((label, i) => (
              <div key={label} className="space-y-1">
                <div
                  className={`h-1 rounded-full ${
                    i < 3 ? "bg-foreground" : "bg-secondary"
                  }`}
                />
                <span className="text-[10px] text-muted-foreground block truncate">
                  {label}
                </span>
              </div>
            ))}
          </div>
        </div>
      );

    case "inventory":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2 tabular-nums">
          <div className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">Daily rate</span>
            <span className="font-semibold text-foreground">₹1,500</span>
          </div>
          <div className="flex items-center justify-between text-[11px] pt-2 border-t border-border/60">
            <span className="inline-flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400 font-medium">
              <span className="size-1.5 rounded-full bg-emerald-500" />
              Active
            </span>
            <span className="text-muted-foreground">Pause · Edit</span>
          </div>
        </div>
      );

    case "calendar":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2.5">
          <div className="grid grid-cols-7 gap-1 text-center text-[10px] tabular-nums">
            {["M", "T", "W", "T", "F", "S", "S"].map((d, i) => {
              const isBlocked = i === 5 || i === 6;
              return (
                <div
                  key={`${d}-${i}`}
                  className={`py-1.5 rounded-md border text-[10px] font-medium ${
                    isBlocked
                      ? "bg-secondary/60 border-dashed border-border text-muted-foreground line-through"
                      : "bg-card border-border text-foreground"
                  }`}
                >
                  {d}
                </div>
              );
            })}
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-[10px] tabular-nums">
            <span className="px-2 py-0.5 rounded-md bg-foreground text-background font-medium">
              8:00 AM–12:00 PM
            </span>
            <span className="px-2 py-0.5 rounded-md bg-secondary border border-border text-foreground font-medium">
              1:00 PM–5:00 PM
            </span>
            <span className="px-2 py-0.5 rounded-md border border-border text-muted-foreground">
              60m buffer
            </span>
          </div>
        </div>
      );

    case "bookings":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2">
          <span className="text-[10px] text-muted-foreground block">
            Handover PIN check
          </span>
          <div className="flex items-center gap-1.5">
            {["4", "8", "2", "9"].map((digit, i) => (
              <span
                key={i}
                className="size-8 rounded-lg border border-border bg-card flex items-center justify-center text-xs font-mono font-semibold text-foreground tabular-nums"
              >
                {digit}
              </span>
            ))}
          </div>
        </div>
      );

    case "wallet":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2 tabular-nums">
          <div className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">Settlement status</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-[10px] font-medium">
              UPI · ≤60 min
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2 pt-1.5 border-t border-border/60 text-[11px]">
            <div>
              <span className="text-muted-foreground block">Credits</span>
              <span className="font-semibold text-foreground">100%</span>
            </div>
            <div>
              <span className="text-muted-foreground block">Fee</span>
              <span className="font-semibold text-emerald-600 dark:text-emerald-400">₹0</span>
            </div>
            <div>
              <span className="text-muted-foreground block">Backup</span>
              <span className="font-semibold text-foreground">NEFT/IMPS</span>
            </div>
          </div>
        </div>
      );

    case "security":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 flex items-center justify-between gap-3">
          <div className="grid grid-cols-4 gap-1 shrink-0" aria-hidden="true">
            {[1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 1].map((on, i) => (
              <span
                key={i}
                className={`size-2 rounded-[2px] ${
                  on ? "bg-foreground" : "bg-secondary"
                }`}
              />
            ))}
          </div>
          <div className="text-right space-y-0.5 min-w-0">
            <span className="text-[11px] font-medium text-foreground block truncate">
              Security QR
            </span>
            <span className="text-[10px] text-muted-foreground block">
              Active · Lost · Stolen
            </span>
          </div>
        </div>
      );

    case "messages":
      return (
        <div className="rounded-xl border border-border bg-background p-3 space-y-1.5 text-[11px]">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-foreground font-medium truncate">
              <span className="size-1.5 rounded-full bg-emerald-500 shrink-0" />
              Listing approved
            </span>
            <span className="text-muted-foreground shrink-0">Review</span>
          </div>
          <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-border/60">
            <span className="inline-flex items-center gap-1.5 text-muted-foreground truncate">
              <span className="size-1.5 rounded-full bg-border shrink-0" />
              Revision notice
            </span>
            <span className="text-muted-foreground shrink-0">Linked</span>
          </div>
        </div>
      );

    case "profile":
      return (
        <div className="rounded-xl border border-border bg-background p-3.5 space-y-2 text-[11px]">
          <div className="flex items-center justify-between">
            <span className="text-foreground font-medium">Instant booking</span>
            <span className="inline-flex h-4 w-7 items-center rounded-full bg-foreground p-0.5 justify-end">
              <span className="size-3 rounded-full bg-background" />
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Weekend slots</span>
            <span className="inline-flex h-4 w-7 items-center rounded-full bg-foreground p-0.5 justify-end">
              <span className="size-3 rounded-full bg-background" />
            </span>
          </div>
          <div className="flex items-center justify-between pt-1.5 border-t border-border/60 text-[10px]">
            <span className="text-muted-foreground">Languages</span>
            <span className="font-medium text-foreground">EN · తె · हि</span>
          </div>
        </div>
      );

    default:
      return null;
  }
}

export function HeroSection() {
  const previewCategories = useMemo(() => CATEGORIES.slice(0, 6), []);
  const [activeCatId, setActiveCatId] = useState<string>(previewCategories[0]?.id || "cameras");
  const [isDarkTheme, setIsDarkTheme] = useState(false);

  useEffect(() => {
    if (typeof document === "undefined") return;
    const root = document.documentElement;
    const sync = () => setIsDarkTheme(root.classList.contains("dark"));
    sync();
    const obs = new MutationObserver(sync);
    obs.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => obs.disconnect();
  }, []);

  const activeCat =
    previewCategories.find((c) => c.id === activeCatId) || previewCategories[0];

  return (
    <section
      aria-label="Host portal overview"
      className="relative overflow-hidden border-b border-border bg-background py-10 sm:py-14 lg:py-20"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          {/* Left Copy */}
          <div className="lg:col-span-6 space-y-6 text-left">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-border bg-card text-[11px] font-medium text-muted-foreground">
              <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
              <span>paye₹nt Host Portal · ₹0 commission</span>
            </div>

            <h1 className="text-[2.35rem] sm:text-5xl lg:text-[3.5rem] font-sans leading-[1.03] text-balance">
              <span className="sr-only">Turn Idle Tech Gear Into Verified Rental Income</span>
              <span
                aria-hidden="true"
                className="block font-semibold text-transparent bg-clip-text bg-[radial-gradient(circle,#171717_1.15px,transparent_1.25px)] dark:bg-[radial-gradient(circle,#f5f5f5_1.15px,transparent_1.25px)] [background-size:3.2px_3.2px]"
              >
                <span className="block">Turn Idle Tech</span>
                <span className="block pb-0.5">Gear Into</span>
              </span>
              <span aria-hidden="true" className="block font-semibold text-foreground mt-0.5">
                Verified Income
              </span>
            </h1>

            <p className="text-sm sm:text-base text-muted-foreground leading-relaxed max-w-lg text-pretty">
              List cameras, laptops, drones, audio gear, and tools with Aadhaar-verified
              borrowers, escrow-backed payments, and up to ₹50,000 protection coverage.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/payernt/list"
                className="group inline-flex items-center gap-3 pl-5 pr-2 py-2 rounded-full bg-foreground text-background text-sm font-medium hover:opacity-90 transition-opacity duration-150 whitespace-nowrap"
              >
                <span>Start listing</span>
                <span className="inline-flex size-7 items-center justify-center rounded-full bg-background text-foreground shrink-0">
                  <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
                </span>
              </Link>
              <Link
                to="/payernt/dashboard"
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-border bg-card text-foreground text-sm font-medium hover:bg-secondary transition-colors duration-150 whitespace-nowrap"
              >
                <span>Open dashboard</span>
              </Link>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-4 border-t border-border text-xs text-muted-foreground tabular-nums">
              <div className="flex items-baseline gap-1.5">
                <span className="text-base font-semibold text-foreground">₹0</span>
                <span>commission</span>
              </div>
              <div className="flex items-baseline gap-1.5">
                <span className="text-base font-semibold text-foreground">₹50,000</span>
                <span>protection</span>
              </div>
              <div className="flex items-baseline gap-1.5">
                <span className="text-base font-semibold text-foreground">60 min</span>
                <span>UPI payout</span>
              </div>
            </div>
          </div>

          {/* Right: Studio Gear Trio + Interactive Host Preview */}
          <div className="lg:col-span-6 space-y-4">
            <div className="hidden sm:flex items-end justify-center gap-6 px-2 -mb-2 select-none">
              <img
                src={isDarkTheme ? "/hero_headphones_dark.webp" : "/hero_headphones.webp"}
                alt="Wireless studio headphones"
                className="h-20 w-auto object-contain -rotate-[4deg]"
                loading="eager"
              />
              <img
                src="/hero_camera_front.png"
                alt="DSLR camera"
                className="h-24 w-auto object-contain"
                loading="eager"
              />
              <img
                src={isDarkTheme ? "/hero_laptop_dark.webp" : "/hero_laptop.webp"}
                alt="Silver creator laptop"
                className="h-20 w-auto object-contain"
                loading="eager"
              />
            </div>

            <div className="rounded-2xl border border-border bg-card p-4 sm:p-5 space-y-4">
              <div className="grid grid-cols-3 gap-2">
                <div className="p-3 rounded-xl bg-background border border-border space-y-1 text-left">
                  <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <KeyRound className="size-3.5 shrink-0" />
                    <span className="truncate">Handover</span>
                  </div>
                  <div className="text-xs sm:text-sm font-semibold font-mono text-foreground tabular-nums truncate">
                    4-digit PIN
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-background border border-border space-y-1 text-left">
                  <div className="flex items-center gap-1.5 text-[11px] text-emerald-600 dark:text-emerald-400">
                    <ShieldCheck className="size-3.5 shrink-0" />
                    <span className="truncate">Aadhaar</span>
                  </div>
                  <div className="text-xs sm:text-sm font-semibold text-foreground truncate">
                    Verified
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-background border border-border space-y-1 text-left">
                  <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <IndianRupee className="size-3.5 shrink-0" />
                    <span className="truncate">Payout</span>
                  </div>
                  <div className="text-xs sm:text-sm font-semibold text-foreground tabular-nums truncate">
                    100% yours
                  </div>
                </div>
              </div>

              <div className="pt-3 border-t border-border space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-foreground">
                    Quick-list equipment presets
                  </span>
                  <Link
                    to="/payernt/list"
                    className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors duration-150"
                  >
                    <span>Open wizard</span>
                    <ArrowUpRight className="size-3.5" />
                  </Link>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {previewCategories.map((cat) => {
                    const isActive = cat.id === activeCatId;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => setActiveCatId(cat.id)}
                        className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors duration-150 cursor-pointer ${
                          isActive
                            ? "bg-foreground text-background border-foreground"
                            : "bg-background text-muted-foreground border-border hover:text-foreground"
                        }`}
                      >
                        {cat.label}
                      </button>
                    );
                  })}
                </div>

                {activeCat && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {activeCat.presets.slice(0, 4).map((preset) => (
                      <Link
                        key={preset.title}
                        to="/payernt/list"
                        className="group p-3 rounded-xl border border-border bg-background hover:border-foreground/30 transition-colors duration-150 flex flex-col justify-between gap-1 text-left"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-xs font-medium text-foreground line-clamp-1">
                            {preset.title}
                          </span>
                          <ArrowUpRight className="size-3 text-muted-foreground group-hover:text-foreground shrink-0 mt-0.5 transition-colors duration-150" />
                        </div>
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          ₹{activeCat.minPrice.toLocaleString("en-IN")}–₹
                          {activeCat.maxPrice.toLocaleString("en-IN")} / day
                        </span>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function TrustBarSection() {
  return (
    <section aria-label="Platform guarantees" className="border-b border-border bg-card">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-5 sm:gap-6">
          {TRUST_BAR_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="flex items-start gap-3 text-left">
                <Icon className="size-4 text-foreground shrink-0 mt-0.5" aria-hidden="true" />
                <div className="space-y-0.5 min-w-0">
                  <h2 className="text-xs sm:text-sm font-medium text-foreground leading-snug">
                    {item.title}
                  </h2>
                  <p className="text-[11px] text-muted-foreground leading-relaxed text-pretty">
                    {item.description}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** Combined Problem vs Solution comparison (mengto/landing-page conversion pattern) */
export function ProblemSection() {
  return (
    <section className="py-14 sm:py-20 border-b border-border bg-background">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-10">
        <div className="max-w-2xl space-y-2 text-left">
          <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance">
            Direct lending vs hosting on paye₹nt
          </h2>
          <p className="text-sm text-muted-foreground text-pretty">
            High-value equipment needs verification, condition proof, and escrow-backed payouts.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Problem Column */}
          <div className="rounded-2xl border border-border bg-card p-6 space-y-4 text-left">
            <div className="flex items-center justify-between pb-3 border-b border-border">
              <h3 className="text-sm font-medium text-muted-foreground">
                Without paye₹nt
              </h3>
              <span className="text-[11px] text-muted-foreground">Manual risk</span>
            </div>
            <ul className="space-y-4">
              {PROBLEM_ITEMS.map((item) => (
                <li key={item.title} className="flex items-start gap-3">
                  <span className="size-6 rounded-full border border-border bg-background flex items-center justify-center text-muted-foreground shrink-0 mt-0.5">
                    <X className="size-3.5" aria-hidden="true" />
                  </span>
                  <div className="space-y-0.5">
                    <h4 className="text-sm font-medium text-foreground">{item.title}</h4>
                    <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
                      {item.description}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          {/* Solution Column */}
          <div className="rounded-2xl border border-foreground/20 bg-card p-6 space-y-4 text-left">
            <div className="flex items-center justify-between pb-3 border-b border-border">
              <h3 className="text-sm font-medium text-foreground">
                With paye₹nt
              </h3>
              <span className="px-2 py-0.5 rounded-full bg-foreground text-background text-[10px] font-medium">
                Managed & insured
              </span>
            </div>
            <ul className="space-y-4">
              {SOLUTION_PILLARS.map((pillar) => (
                <li key={pillar.title} className="flex items-start gap-3">
                  <span className="size-6 rounded-full bg-foreground text-background flex items-center justify-center shrink-0 mt-0.5">
                    <Check className="size-3.5" aria-hidden="true" />
                  </span>
                  <div className="space-y-0.5">
                    <h4 className="text-sm font-medium text-foreground">{pillar.title}</h4>
                    <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
                      {pillar.description}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

/** Kept exported for page composition compatibility; renders compact solution pillars band */
export function SolutionSection() {
  return (
    <section aria-label="Core host guarantees" className="border-b border-border bg-card">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-10">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {SOLUTION_PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <div
                key={pillar.title}
                className="p-4 rounded-xl border border-border bg-background space-y-2 text-left"
              >
                <div className="size-8 rounded-lg bg-secondary border border-border flex items-center justify-center text-foreground">
                  <Icon className="size-4" aria-hidden="true" />
                </div>
                <h3 className="text-sm font-medium text-foreground">{pillar.title}</h3>
                <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
                  {pillar.description}
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export function FeaturesAndPresetsSection() {
  const [selectedCategoryId, setSelectedCategoryId] = useState<string>(
    CATEGORIES[0]?.id || "cameras"
  );
  const selectedCategory =
    CATEGORIES.find((c) => c.id === selectedCategoryId) || CATEGORIES[0];

  return (
    <section className="py-14 sm:py-20 border-b border-border bg-background">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-12">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div className="max-w-2xl space-y-2 text-left">
            <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance">
              Built around real lender workflows
            </h2>
            <p className="text-sm text-muted-foreground text-pretty">
              Every module maps directly to a live page inside the paye₹nt host portal.
            </p>
          </div>
          <Link
            to="/payernt/dashboard"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground hover:underline shrink-0"
          >
            <span>Explore host dashboard</span>
            <ArrowRight className="size-3.5" />
          </Link>
        </div>

        {/* 21st.dev-style Bento Grid with Miniature UI Previews */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {LENDER_FEATURES.map((feat, idx) => {
            const Icon = feat.icon;
            return (
              <article
                key={feat.id}
                className={`p-5 sm:p-6 rounded-2xl border border-border bg-card hover:border-foreground/25 transition-colors duration-150 flex flex-col justify-between gap-5 text-left ${feat.span}`}
              >
                <FeatureMicroPreview id={feat.id} />

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="inline-flex items-center gap-2 min-w-0">
                      <Icon className="size-4 text-muted-foreground shrink-0" aria-hidden="true" />
                      <h3 className="text-base font-medium text-foreground truncate">
                        {feat.title}
                      </h3>
                    </div>
                    <span className="text-[11px] font-mono text-muted-foreground tabular-nums shrink-0">
                      {String(idx + 1).padStart(2, "0")}
                    </span>
                  </div>
                  <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed text-pretty">
                    {feat.description}
                  </p>
                </div>
              </article>
            );
          })}
        </div>

        {/* Built-in Category Presets Strip */}
        <div className="rounded-2xl border border-border bg-card p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="text-left space-y-0.5">
              <h3 className="text-base font-medium text-foreground">
                Ready-to-list equipment presets
              </h3>
              <p className="text-xs text-muted-foreground">
                Pre-filled specs, dimensions, and suggested daily ranges inside the wizard
              </p>
            </div>
            <Link
              to="/payernt/list"
              className="group inline-flex items-center gap-2 px-4 py-2 rounded-full bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity duration-150"
            >
              <span>Launch wizard</span>
              <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
            </Link>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((cat) => {
              const Icon = cat.icon;
              const isSelected = cat.id === selectedCategoryId;
              return (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setSelectedCategoryId(cat.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition-colors duration-150 cursor-pointer ${
                    isSelected
                      ? "bg-foreground text-background border-foreground"
                      : "bg-background text-muted-foreground border-border hover:text-foreground"
                  }`}
                >
                  <Icon className="size-3.5" aria-hidden="true" />
                  <span>{cat.label}</span>
                </button>
              );
            })}
          </div>

          {selectedCategory && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
              {selectedCategory.presets.map((preset) => (
                <Link
                  key={preset.title}
                  to="/payernt/list"
                  className="group p-4 rounded-xl border border-border bg-background hover:border-foreground/30 transition-colors duration-150 flex flex-col justify-between gap-2 text-left"
                >
                  <div className="space-y-1">
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-xs font-medium text-foreground line-clamp-2">
                        {preset.title}
                      </span>
                      <ArrowUpRight className="size-3.5 text-muted-foreground group-hover:text-foreground shrink-0 mt-0.5 transition-colors duration-150" />
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {preset.brand} · {preset.model}
                    </div>
                  </div>
                  <div className="text-xs font-medium text-foreground tabular-nums pt-2 border-t border-border/60">
                    ₹{selectedCategory.minPrice.toLocaleString("en-IN")}–₹
                    {selectedCategory.maxPrice.toLocaleString("en-IN")}
                    <span className="text-muted-foreground font-normal"> / day</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

export function HowItWorksSection() {
  return (
    <section className="py-14 sm:py-20 border-b border-border bg-card">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-10">
        <div className="max-w-2xl space-y-2 text-left">
          <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance">
            Four steps from listing to payout
          </h2>
          <p className="text-sm text-muted-foreground text-pretty">
            Simple, verified handovers with zero platform commission.
          </p>
        </div>

        <div className="relative grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          <div
            aria-hidden="true"
            className="hidden lg:block absolute top-5 left-10 right-10 h-px bg-border"
          />

          {HOW_IT_WORKS_STEPS.map((item) => (
            <div key={item.step} className="relative space-y-4 text-left">
              <div className="relative z-10 inline-flex size-10 items-center justify-center rounded-full border border-border bg-background text-xs font-mono font-semibold text-foreground tabular-nums">
                {item.step}
              </div>
              <div className="space-y-1.5">
                <h3 className="text-sm font-medium text-foreground">{item.title}</h3>
                <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
                  {item.description}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function BenefitsSection() {
  const [dailyRate, setDailyRate] = useState(1500);
  const [daysPerMonth, setDaysPerMonth] = useState(10);
  const monthlyTakeHome = dailyRate * daysPerMonth;

  return (
    <section className="py-14 sm:py-20 border-b border-border bg-background">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-start">
          {/* Left 5 Outcomes */}
          <div className="lg:col-span-7 space-y-6 text-left">
            <div className="space-y-2">
              <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance">
                Designed to protect your gear and margin
              </h2>
              <p className="text-sm text-muted-foreground text-pretty">
                Every control you need for safe peer-to-peer hosting.
              </p>
            </div>

            <div className="divide-y divide-border rounded-2xl border border-border bg-card overflow-hidden">
              {BENEFIT_HIGHLIGHTS.map((b) => (
                <div key={b.title} className="p-4 sm:p-5 flex items-start gap-3.5">
                  <div className="size-6 rounded-full bg-foreground text-background flex items-center justify-center shrink-0 mt-0.5">
                    <Check className="size-3.5" aria-hidden="true" />
                  </div>
                  <div className="space-y-0.5">
                    <h3 className="text-sm font-medium text-foreground">{b.title}</h3>
                    <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
                      {b.description}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right Inverted Zero-Commission Earnings Estimator */}
          <div className="lg:col-span-5">
            <div className="p-6 sm:p-7 rounded-2xl bg-foreground text-background space-y-6 text-left">
              <div className="space-y-1">
                <span className="text-[11px] font-medium opacity-70 block">
                  Zero-commission estimator
                </span>
                <h3 className="text-lg font-semibold">Estimate your monthly take-home</h3>
              </div>

              <div className="space-y-5">
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor="est-daily-rate" className="opacity-75">
                      Daily rental rate
                    </label>
                    <span className="font-semibold tabular-nums">
                      ₹{dailyRate.toLocaleString("en-IN")} / day
                    </span>
                  </div>
                  <input
                    id="est-daily-rate"
                    type="range"
                    min={300}
                    max={5000}
                    step={100}
                    value={dailyRate}
                    onChange={(e) => setDailyRate(Number(e.target.value))}
                    className="w-full accent-background cursor-pointer"
                  />
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor="est-days" className="opacity-75">
                      Booked days per month
                    </label>
                    <span className="font-semibold tabular-nums">{daysPerMonth} days</span>
                  </div>
                  <input
                    id="est-days"
                    type="range"
                    min={1}
                    max={30}
                    step={1}
                    value={daysPerMonth}
                    onChange={(e) => setDaysPerMonth(Number(e.target.value))}
                    className="w-full accent-background cursor-pointer"
                  />
                </div>
              </div>

              <dl className="pt-5 border-t border-background/15 space-y-2.5 text-xs tabular-nums">
                <div className="flex items-center justify-between">
                  <dt className="opacity-70">Gross rental value</dt>
                  <dd className="font-medium">
                    ₹{monthlyTakeHome.toLocaleString("en-IN")}
                  </dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="opacity-70">Platform commission</dt>
                  <dd className="font-medium">₹0 (0%)</dd>
                </div>
                <div className="flex items-baseline justify-between pt-3 border-t border-background/15">
                  <dt className="text-xs font-medium opacity-80">You take home</dt>
                  <dd className="text-3xl font-semibold">
                    ₹{monthlyTakeHome.toLocaleString("en-IN")}
                  </dd>
                </div>
              </dl>

              <Link
                to="/payernt/list"
                className="group w-full inline-flex items-center justify-center gap-2 py-2.5 rounded-full bg-background text-foreground text-xs font-medium hover:opacity-90 transition-opacity duration-150"
              >
                <span>Start listing at ₹0 fee</span>
                <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function CaseStudiesSection() {
  // TODO: Connect to live endpoint once verified lender case studies API is available.
  return (
    <section className="py-14 sm:py-20 border-b border-border bg-card">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance text-left">
            Host case studies
          </h2>
          <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-secondary border border-border text-muted-foreground">
            Verified case studies coming soon
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {CASE_STUDY_PLACEHOLDERS.map((study) => (
            <article
              key={study.id}
              className="p-5 rounded-2xl border border-dashed border-border bg-background space-y-4 text-left"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-medium text-foreground">{study.role}</h3>
                <span className="text-[10px] font-mono text-muted-foreground">Placeholder</span>
              </div>
              <dl className="grid grid-cols-2 gap-2.5 text-xs tabular-nums">
                {study.metrics.map((m) => (
                  <div
                    key={m.label}
                    className="p-2.5 rounded-lg border border-border bg-card space-y-0.5"
                  >
                    <dt className="text-[11px] text-muted-foreground">{m.label}</dt>
                    <dd className="font-medium text-foreground">{m.value}</dd>
                  </div>
                ))}
              </dl>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

export function TestimonialsSection() {
  // TODO: Connect to live endpoint once verified host testimonials API is available.
  return (
    <section className="py-14 sm:py-20 border-b border-border bg-background">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance text-left">
            What hosts say
          </h2>
          <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-secondary border border-border text-muted-foreground">
            Coming soon
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {TESTIMONIAL_PLACEHOLDERS.map((item) => (
            <blockquote
              key={item.id}
              className="p-6 rounded-2xl border border-dashed border-border bg-card flex flex-col justify-between gap-5 text-left"
            >
              <div className="space-y-2">
                <span className="text-[11px] font-medium text-muted-foreground block">
                  {item.theme}
                </span>
                <p className="text-xs sm:text-sm text-foreground/85 leading-relaxed text-pretty">
                  “{item.quote}”
                </p>
              </div>
              <footer className="text-xs text-muted-foreground border-t border-border pt-3">
                <span className="font-medium text-foreground block">{item.author}</span>
                <span>{item.meta}</span>
              </footer>
            </blockquote>
          ))}
        </div>
      </div>
    </section>
  );
}

export function FaqsSection() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  return (
    <section className="py-14 sm:py-20 border-b border-border bg-card">
      <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 space-y-8">
        <h2 className="text-2xl sm:text-3xl font-semibold text-foreground text-balance text-left">
          Frequently asked questions
        </h2>

        <div className="divide-y divide-border rounded-2xl border border-border bg-background overflow-hidden">
          {LENDER_FAQS.map((faq, idx) => {
            const isOpen = openIndex === idx;
            return (
              <div key={faq.question}>
                <button
                  type="button"
                  aria-expanded={isOpen}
                  onClick={() => setOpenIndex(isOpen ? null : idx)}
                  className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left text-sm font-medium text-foreground hover:bg-secondary/40 transition-colors duration-150 cursor-pointer"
                >
                  <span>{faq.question}</span>
                  <ChevronDown
                    className={`size-4 text-muted-foreground shrink-0 transition-transform duration-150 ${
                      isOpen ? "rotate-180" : ""
                    }`}
                    aria-hidden="true"
                  />
                </button>
                {isOpen && (
                  <div className="px-5 pb-4 text-xs sm:text-sm text-muted-foreground leading-relaxed text-left text-pretty">
                    {faq.answer}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export function FinalCtaSection() {
  return (
    <section className="py-16 sm:py-20 bg-background">
      <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8">
        <div className="p-8 sm:p-12 rounded-2xl bg-foreground text-background text-center space-y-5">
          <h2 className="text-2xl sm:text-4xl font-semibold text-balance">
            Ready to put your idle gear to work?
          </h2>
          <p className="text-sm opacity-75 max-w-xl mx-auto text-pretty">
            Complete Aadhaar KYC, list your first item in minutes, and keep 100% of every
            rental.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link
              to="/payernt/list"
              className="group inline-flex items-center gap-2.5 pl-5 pr-2 py-2 rounded-full bg-background text-foreground text-sm font-medium hover:opacity-90 transition-opacity duration-150"
            >
              <span>List your gear</span>
              <span className="inline-flex size-7 items-center justify-center rounded-full bg-foreground text-background shrink-0">
                <ArrowRight className="size-3.5 transition-transform duration-150 group-hover:translate-x-0.5" />
              </span>
            </Link>
            <Link
              to="/payernt/dashboard"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-background/25 text-background text-sm font-medium hover:bg-background/10 transition-colors duration-150"
            >
              <span>Go to dashboard</span>
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

export function LenderLandingFooter() {
  const { language, setLanguage } = useLanguage();

  const langOptions: Array<{ code: "en" | "te" | "hi"; label: string }> = [
    { code: "en", label: "English" },
    { code: "te", label: "తెలుగు" },
    { code: "hi", label: "हिन्दी" },
  ];

  return (
    <footer className="border-t border-border bg-card py-12 text-left">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-10">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-8">
          <div className="col-span-2 md:col-span-1 space-y-3">
            <div className="text-lg font-semibold text-foreground">paye₹nt</div>
            <p className="text-xs text-muted-foreground leading-relaxed text-pretty">
              Peer-to-peer tech gear hosting with Aadhaar KYC, escrow protection, and zero
              lender commission.
            </p>
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-medium text-foreground">Host portal</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              {FOOTER_HOST_LINKS.map((item) => (
                <li key={item.to}>
                  <Link
                    to={item.to as any}
                    className="hover:text-foreground transition-colors duration-150"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-medium text-foreground">Trust and security</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              <li className="flex items-center gap-1.5">
                <Check className="size-3.5 shrink-0" />
                <span>Security QR</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Check className="size-3.5 shrink-0" />
                <span>Device registry</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Check className="size-3.5 shrink-0" />
                <span>₹50,000 protection guarantee</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Check className="size-3.5 shrink-0" />
                <span>Zero commission</span>
              </li>
            </ul>
          </div>

          <div className="space-y-3">
            <h3 className="text-xs font-medium text-foreground">Support and legal</h3>
            <ul className="space-y-2 text-xs text-muted-foreground">
              {FOOTER_SUPPORT_LINKS.map((item) => (
                <li key={item.to}>
                  <Link
                    to={item.to as any}
                    className="hover:text-foreground transition-colors duration-150"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="pt-6 border-t border-border flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs text-muted-foreground">
          <span>© {new Date().getFullYear()} paye₹nt. Host Portal.</span>

          <div className="flex items-center gap-2">
            <Globe className="size-3.5 shrink-0" aria-hidden="true" />
            <div className="inline-flex items-center gap-1">
              {langOptions.map((opt) => (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLanguage(opt.code)}
                  className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors duration-150 cursor-pointer ${
                    language === opt.code
                      ? "bg-foreground text-background"
                      : "hover:text-foreground"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
}
