import React, { useState, useEffect } from "react";
import { Link } from "@tanstack/react-router";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  Menu,
  X,
  Plus,
  Sun,
  Moon,
  Calendar,
  Wallet,
  ShieldCheck,
  IndianRupee,
  Lock,
} from "lucide-react";
import { useTheme } from "@/hooks/useTheme";
import { useLanguage } from "@/i18n";
import "@/styles/lender-landing.css";

interface LenderLandingProps {
  hideNav?: boolean;
}

const NAV_LINKS = [
  { label: "Listings Process", to: "/payernt/list" },
  { label: "Products", to: "/payernt/products" },
  { label: "Bookings", to: "/payernt/bookings" },
  { label: "Wallets", to: "/payernt/wallet" },
  { label: "Analytics", to: "/payernt/analytics" },
  { label: "Aadhaar KYC", to: "/payernt/kyc" },
  { label: "Dashboard", to: "/payernt/dashboard" },
] as const;

const TRUST_ITEMS = [
  {
    icon: IndianRupee,
    title: "₹0 fee",
    sub: "You keep all your rental money",
  },
  {
    icon: ShieldCheck,
    title: "₹50,000 protection",
    sub: "Covers damage or lost items",
  },
  {
    icon: Lock,
    title: "ID checked",
    sub: "Aadhaar verified users only",
  },
  {
    icon: Wallet,
    title: "Safe payouts",
    sub: "Paid after your item comes back",
  },
] as const;

const FEATURE_CARDS = [
  {
    icon: ShieldCheck,
    title: "List & manage items",
    description:
      "Add photos, a 10-second video, prices, and deposit. Pause or edit anytime.",
    cta: "My products",
    to: "/payernt/products",
  },
  {
    icon: Calendar,
    title: "Calendar & safe handover",
    description:
      "Offer morning, afternoon, or full-day slots, block your dates, and confirm with a PIN/OTP.",
    cta: "Bookings",
    to: "/payernt/bookings",
  },
  {
    icon: Wallet,
    title: "Payouts & device safety",
    description:
      "Get paid to UPI within 60 minutes, protect gear with Security QR, and track updates in one inbox.",
    cta: "Open wallet",
    to: "/payernt/wallet",
  },
] as const;

const HOW_IT_WORKS = [
  {
    num: 1,
    title: "Verify your ID",
    description:
      "Complete Aadhaar KYC to unlock protection and get paid.",
  },
  {
    num: 2,
    title: "Add your gear",
    description:
      "Upload details, prices, pickup info, and a 10-second condition video.",
  },
  {
    num: 3,
    title: "Accept and hand over",
    description:
      "Approve bookings, pick your time slots, and share the handover PIN/OTP.",
  },
  {
    num: 4,
    title: "Get paid",
    description:
      "When your item returns, money moves to your UPI or bank with ₹0 fee.",
  },
] as const;

const BENEFITS = [
  {
    title: "Keep all you earn",
    description: "₹0 fee on every rental you complete.",
  },
  {
    title: "Your gear stays safe",
    description: "Up to ₹50,000 cover, deposits, and a 10s video check.",
  },
  {
    title: "Pick your dates",
    description: "Block days you need it and pause listings anytime.",
  },
  {
    title: "Checked handovers",
    description: "PIN/OTP, Aadhaar ID checks, and Security QR.",
  },
  {
    title: "Simple money tracking",
    description: "See what is ready, pending, received, and withdrawn.",
  },
] as const;

// TODO: Connect to live endpoint once verified lender case studies API is available.
const CASE_STUDIES = [
  {
    title: "Camera owner",
    slots: ["Items listed", "Days rented", "Monthly earnings", "Average trip"],
  },
  {
    title: "Laptop owner",
    slots: ["QR protected", "Rentals done", "Safe returns", "Fee paid"],
  },
  {
    title: "Drone & audio owner",
    slots: ["Half-day rentals", "Full-day rentals", "Gap between trips", "Payout method"],
  },
] as const;

// TODO: Connect to live endpoint once verified host testimonials API is available.
const TESTIMONIALS = [
  {
    topic: "Fast payouts & zero fee",
    note: "Space for a real host story about quick UPI payouts and keeping 100% of rent.",
  },
  {
    topic: "Safe rentals with KYC & video",
    note: "Space for a real host story about ID checks, condition video, and safe payments.",
  },
  {
    topic: "Easy calendar control",
    note: "Space for a real host story about blocking personal days and setting gaps.",
  },
] as const;

const FAQS = [
  {
    q: "How much does Payent charge owners?",
    a: "Nothing. ₹0 fee—you keep 100% of your rental price.",
  },
  {
    q: "How is my gear kept safe?",
    a: "You get up to ₹50,000 protection, Aadhaar ID checks, money held safely until return, security deposits, and a 10-second condition video.",
  },
  {
    q: "When do I get paid?",
    a: "Money is held during the rental and sent to your UPI within 60 minutes after return. You can also add a bank account as backup.",
  },
  {
    q: "Can I block dates when I need my item?",
    a: "Yes. Block single days, multiple days, or weekends on your calendar, and add a 30–120 minute gap between bookings.",
  },
  {
    q: "Can I rent for half a day?",
    a: "Yes. Turn on Morning (8 AM–12 PM) or Afternoon (1 PM–5 PM) slots and set your own rate (defaults to half the daily rate).",
  },
  {
    q: "Do I need Aadhaar KYC?",
    a: "Yes. Completing KYC unlocks your verified badge, protection cover, and payouts.",
  },
  {
    q: "How are laptops protected from theft?",
    a: "Go to Settings → Security & Device Identity to register your laptop, get a Security QR, report it lost or stolen, and transfer ownership.",
  },
] as const;

export function LenderLanding({ hideNav = false }: LenderLandingProps) {
  const shouldReduceMotion = useReducedMotion();
  const { theme, toggle: toggleTheme } = useTheme();
  const { language, setLanguage } = useLanguage();
  const [isDarkTheme, setIsDarkTheme] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  useEffect(() => {
    if (typeof document === "undefined") return;
    const root = document.documentElement;
    const sync = () => setIsDarkTheme(root.classList.contains("dark"));
    sync();
    const obs = new MutationObserver(sync);
    obs.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    if (hideNav || typeof window === "undefined") return;
    const onScroll = () => setIsScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [hideNav]);

  const reveal = shouldReduceMotion
    ? {}
    : {
        initial: { opacity: 0, y: 16 },
        whileInView: { opacity: 1, y: 0 },
        viewport: { once: true, amount: 0.15 },
        transition: { duration: 0.4, ease: "easeOut" as const },
      };

  const langOptions: Array<{ code: "en" | "te" | "hi"; label: string }> = [
    { code: "en", label: "EN" },
    { code: "te", label: "తెలుగు" },
    { code: "hi", label: "हिन्दी" },
  ];

  return (
    <div className="lender-landing min-h-screen w-full transition-colors duration-200">
      {/* 1. NAVBAR */}
      {!hideNav && (
        <header
          className={`sticky top-0 z-40 w-full border-b transition-colors duration-200 ${
            isScrolled
              ? "bg-[var(--bg)]/90 backdrop-blur-md border-[var(--line)]"
              : "bg-[var(--bg)] border-transparent"
          }`}
        >
          <div className="w-full px-3 sm:px-5 lg:px-6 h-16 flex items-center justify-between gap-4">
            <Link
              to="/payernt"
              className="inline-flex items-center gap-2.5 shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)] rounded-lg"
            >
              <span className="size-8 rounded-lg bg-[var(--ink)] text-[var(--bg)] inline-flex items-center justify-center font-bold text-base leading-none">
                p
              </span>
              <span className="text-lg font-bold tracking-tight text-[var(--ink)]">
                paye₹nt
              </span>
              <span className="hidden sm:inline-flex text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[var(--surface)] border border-[var(--line)] text-[var(--text-2)]">
                Host portal
              </span>
            </Link>

            <nav
              aria-label="Host portal navigation"
              className="hidden xl:flex items-center gap-1"
            >
              {NAV_LINKS.map((link) => (
                <Link
                  key={link.to}
                  to={link.to as any}
                  className="px-2.5 py-1.5 rounded-full text-[13px] font-medium text-[var(--text-2)] hover:text-[var(--ink)] hover:bg-[var(--surface)] transition-colors whitespace-nowrap"
                >
                  {link.label}
                </Link>
              ))}
            </nav>

            <div className="flex items-center gap-2 shrink-0">
              <div className="hidden md:inline-flex items-center rounded-full border border-[var(--line)] bg-[var(--surface)] p-0.5">
                {langOptions.map((opt) => (
                  <button
                    key={opt.code}
                    type="button"
                    onClick={() => setLanguage(opt.code)}
                    className={`px-2 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer ${
                      language === opt.code
                        ? "bg-[var(--ink)] text-[var(--bg)]"
                        : "text-[var(--text-2)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                className="size-9 rounded-full border border-[var(--line)] bg-[var(--bg)] hover:bg-[var(--surface)] text-[var(--ink)] inline-flex items-center justify-center transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)]"
              >
                {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
              </button>

              <Link
                to="/login"
                className="hidden sm:inline-flex px-3 py-1.5 text-[13px] font-medium text-[var(--text-2)] hover:text-[var(--ink)] transition-colors whitespace-nowrap"
              >
                Log in
              </Link>

              <Link
                to="/payernt/list"
                className="hidden sm:inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[var(--ink)] text-[var(--bg)] text-[13px] font-medium hover:opacity-90 transition-opacity whitespace-nowrap"
              >
                <span>List Your Gear</span>
              </Link>

              <button
                type="button"
                onClick={() => setMobileMenuOpen((v) => !v)}
                aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
                aria-expanded={mobileMenuOpen}
                className="xl:hidden size-9 rounded-full border border-[var(--line)] bg-[var(--bg)] text-[var(--ink)] inline-flex items-center justify-center cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)]"
              >
                {mobileMenuOpen ? <X className="size-4" /> : <Menu className="size-4" />}
              </button>
            </div>
          </div>

          {mobileMenuOpen && (
            <div className="xl:hidden border-t border-[var(--line)] bg-[var(--bg)] px-4 py-4 space-y-4">
              <nav aria-label="Mobile navigation" className="grid gap-1">
                {NAV_LINKS.map((link) => (
                  <Link
                    key={link.to}
                    to={link.to as any}
                    onClick={() => setMobileMenuOpen(false)}
                    className="px-3 py-2.5 rounded-xl text-sm font-medium text-[var(--ink)] hover:bg-[var(--surface)] transition-colors"
                  >
                    {link.label}
                  </Link>
                ))}
              </nav>

              <div className="flex items-center gap-1.5 pt-2 border-t border-[var(--line)]">
                {langOptions.map((opt) => (
                  <button
                    key={opt.code}
                    type="button"
                    onClick={() => setLanguage(opt.code)}
                    className={`px-3 py-1.5 rounded-full text-xs font-medium border cursor-pointer ${
                      language === opt.code
                        ? "bg-[var(--ink)] text-[var(--bg)] border-[var(--ink)]"
                        : "border-[var(--line)] text-[var(--text-2)]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-2 pt-2 border-t border-[var(--line)]">
                <Link
                  to="/login"
                  onClick={() => setMobileMenuOpen(false)}
                  className="inline-flex items-center justify-center px-4 py-2.5 rounded-full border border-[var(--ink)] text-[var(--ink)] text-xs font-medium"
                >
                  Log in
                </Link>
                <Link
                  to="/payernt/list"
                  onClick={() => setMobileMenuOpen(false)}
                  className="inline-flex items-center justify-center px-4 py-2.5 rounded-full bg-[var(--ink)] text-[var(--bg)] text-xs font-medium"
                >
                  List Your Gear
                </Link>
              </div>
            </div>
          )}
        </header>
      )}

      <main className={`w-full space-y-7 sm:space-y-10 pb-8 ${hideNav ? "px-1 sm:px-0" : "px-3 sm:px-5 lg:px-6"}`}>
        {/* 2. HERO (Matches renter-side Hero design rules: transparent floating trio, 2-col on mobile & desktop, pill CTA with arrow circle) */}
        <section
          aria-label="Hero"
          className="pt-0 sm:pt-1 lg:pt-2 grid grid-cols-[minmax(0,46fr)_minmax(0,54fr)] gap-2 sm:gap-4 lg:gap-6 items-center"
        >
          <motion.div {...reveal} className="space-y-3 sm:space-y-5 text-left min-w-0">
            <h1 className="font-semibold tracking-[-0.03em] leading-[1.02] text-[1.65rem] sm:text-[2.75rem] md:text-[3.5rem] lg:text-[4.5rem] text-[var(--ink)] text-balance">
              Turn{" "}
              <span className="lender-dot-matrix inline-block">Idle Gear</span>{" "}
              Into Income
            </h1>

            <div className="flex flex-wrap items-center gap-2 sm:gap-3 pt-1">
              <Link
                to="/payernt/list"
                className="group inline-flex items-center gap-2 sm:gap-3 pl-3.5 pr-1.5 py-1.5 sm:pl-6 sm:pr-2.5 sm:py-2.5 rounded-full bg-[var(--ink)] text-[var(--bg)] text-[11px] sm:text-sm font-medium hover:opacity-90 transition-opacity whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)] focus-visible:ring-offset-2"
              >
                <span>Start Listing</span>
                <span className="inline-flex size-5 sm:size-7 items-center justify-center rounded-full bg-[var(--bg)] text-[var(--ink)] shrink-0">
                  <ArrowRight
                    className="size-3 sm:size-3.5 transition-transform duration-150 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </span>
              </Link>
              <Link
                to="/payernt/dashboard"
                className="hidden sm:inline-flex items-center gap-2 px-5 py-2.5 rounded-full border border-[var(--ink)] text-[var(--ink)] text-sm font-medium hover:bg-[var(--surface)] transition-colors whitespace-nowrap focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)] focus-visible:ring-offset-2"
              >
                <span>Open Dashboard</span>
              </Link>
            </div>
          </motion.div>

          <motion.div {...reveal} className="min-w-0">
            <div className="relative w-full aspect-[16/8] sm:aspect-[16/8.5] max-h-[300px] lg:max-h-[330px] flex items-center justify-center select-none">
              <img
                src={isDarkTheme ? "/hero_laptop_dark.webp" : "/hero_laptop.webp"}
                alt="Brushed silver laptop"
                loading="eager"
                className="w-[45%] max-w-[295px] h-auto object-contain -mr-3 sm:-mr-6 -mt-2 sm:-mt-4 z-10 drop-shadow-[8px_16px_22px_rgba(0,0,0,0.16)] dark:drop-shadow-[0_20px_28px_rgba(0,0,0,0.9)]"
              />
              <img
                src="/hero_camera_front.png"
                alt="DSLR camera with zoom lens"
                loading="eager"
                className="w-[34%] max-w-[215px] h-auto object-contain z-30 mt-8 sm:mt-16 drop-shadow-[8px_14px_20px_rgba(0,0,0,0.24)] dark:drop-shadow-[0_22px_30px_rgba(0,0,0,0.92)]"
              />
              <img
                src={isDarkTheme ? "/hero_headphones_dark.webp" : "/hero_headphones.webp"}
                alt="Wireless studio headphones"
                loading="eager"
                className="w-[33%] max-w-[205px] h-auto object-contain rotate-[4deg] -ml-1 sm:-ml-2 z-20 drop-shadow-[8px_14px_18px_rgba(0,0,0,0.2)] dark:drop-shadow-[0_20px_28px_rgba(0,0,0,0.9)]"
              />
            </div>
          </motion.div>
        </section>

        {/* 3. TRUST BAR */}
        <motion.section {...reveal} aria-label="Trust guarantees">
          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory gap-3 pb-1 sm:pb-0 sm:grid sm:grid-cols-2 lg:grid-cols-4">
            {TRUST_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.title}
                  className="min-w-[235px] sm:min-w-0 shrink-0 snap-start rounded-xl bg-[var(--surface)] border border-[var(--line)] hover:border-[var(--ink)]/25 transition-colors duration-150 p-4 sm:p-5 flex items-center gap-3.5 text-left"
                >
                  <span className="size-10 rounded-xl bg-[var(--bg)] border border-[var(--line)] inline-flex items-center justify-center text-[var(--ink)] shrink-0">
                    <Icon className="size-[18px]" aria-hidden="true" />
                  </span>
                  <div className="space-y-0.5 min-w-0">
                    <div className="text-sm font-semibold text-[var(--ink)] tabular-nums">
                      {item.title}
                    </div>
                    <div className="text-xs text-[var(--text-2)] text-pretty">{item.sub}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </motion.section>

        {/* 6. PRODUCT AND FEATURES (Clean 3-Step Strip) */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="max-w-2xl space-y-1">
            <p className="text-xs font-medium text-[var(--text-3)]">Features</p>
            <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
              Simple tools to manage your gear
            </h2>
          </div>

          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory md:grid md:grid-cols-3 md:max-w-4xl gap-2.5 pb-1 md:pb-0">
            {FEATURE_CARDS.map((feat, idx) => {
              const Icon = feat.icon;
              return (
                <Link
                  key={feat.title}
                  to={feat.to as any}
                  className="group w-[225px] sm:w-[250px] md:w-auto shrink-0 snap-start p-3.5 sm:p-4 rounded-xl bg-[var(--surface)] border border-[var(--line)] hover:border-[var(--ink)]/35 transition-colors duration-150 flex flex-col justify-between gap-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)]"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="size-8 rounded-lg bg-[var(--bg)] border border-[var(--line)] inline-flex items-center justify-center text-[var(--ink)]">
                        <Icon className="size-4" aria-hidden="true" />
                      </span>
                      <span className="inline-flex h-5 px-2 items-center justify-center rounded-full bg-[var(--ink)] text-[var(--bg)] text-[10px] font-semibold tabular-nums">
                        0{idx + 1}
                      </span>
                    </div>
                    <div className="space-y-1">
                      <h3 className="text-sm font-semibold text-[var(--ink)] leading-tight">{feat.title}</h3>
                      <p className="text-xs text-[var(--text-2)] leading-snug text-pretty">
                        {feat.description}
                      </p>
                    </div>
                  </div>

                  <div className="pt-2 border-t border-[var(--line)] flex items-center justify-between text-[11px] font-medium text-[var(--ink)]">
                    <span>{feat.cta}</span>
                    <ArrowRight
                      className="size-3 text-[var(--text-3)] group-hover:text-[var(--ink)] group-hover:translate-x-0.5 transition-all duration-150"
                      aria-hidden="true"
                    />
                  </div>
                </Link>
              );
            })}
          </div>
        </motion.section>

        {/* 7. HOW IT WORKS */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="max-w-2xl space-y-1">
            <p className="text-xs font-medium text-[var(--text-3)]">How it works</p>
            <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
              4 easy steps to start earning
            </h2>
          </div>

          <div className="relative flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory sm:grid sm:grid-cols-2 lg:grid-cols-4 gap-4 pb-1 sm:pb-0">
            <div
              aria-hidden="true"
              className="hidden lg:block absolute top-9 left-8 right-8 h-px bg-[var(--line)]"
            />
            {HOW_IT_WORKS.map((step) => (
              <div
                key={step.num}
                className="relative z-10 min-w-[240px] sm:min-w-0 shrink-0 snap-start p-5 rounded-xl bg-[var(--bg)] border border-[var(--line)] space-y-4"
              >
                <span className="size-8 rounded-full bg-[var(--ink)] text-[var(--bg)] inline-flex items-center justify-center text-xs font-semibold tabular-nums">
                  {step.num}
                </span>
                <div className="space-y-1">
                  <h3 className="text-[15px] font-semibold text-[var(--ink)]">{step.title}</h3>
                  <p className="text-[13px] text-[var(--text-2)] leading-relaxed text-pretty">
                    {step.description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </motion.section>

        {/* 8. BENEFITS */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="max-w-2xl space-y-1">
            <p className="text-xs font-medium text-[var(--text-3)]">Why owners love it</p>
            <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
              Made for peace of mind
            </h2>
          </div>

          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory gap-3 pb-1 sm:pb-0 sm:grid sm:grid-cols-2 lg:grid-cols-5">
            {BENEFITS.map((b) => (
              <div
                key={b.title}
                className="w-[230px] sm:w-auto shrink-0 snap-start rounded-xl border border-[var(--line)] bg-[var(--surface)] hover:border-[var(--ink)]/25 transition-colors duration-150 p-4 sm:p-5 space-y-1.5"
              >
                <h3 className="text-sm font-semibold text-[var(--ink)]">{b.title}</h3>
                <p className="text-xs text-[var(--text-2)] leading-relaxed text-pretty">
                  {b.description}
                </p>
              </div>
            ))}
          </div>
        </motion.section>

        {/* 9. CASE STUDIES */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-1">
              <p className="text-xs font-medium text-[var(--text-3)]">Real results</p>
              <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
                Owner examples
              </h2>
            </div>
            <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-[var(--surface)] border border-[var(--line)] text-[var(--text-3)]">
              Awaiting verified data
            </span>
          </div>

          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory md:grid md:grid-cols-3 gap-4 pb-1 md:pb-0">
            {CASE_STUDIES.map((cs) => (
              <article
                key={cs.title}
                className="min-w-[265px] md:min-w-0 shrink-0 snap-start p-5 rounded-xl border border-dashed border-[var(--line)] bg-[var(--bg)] space-y-3"
              >
                <h3 className="text-sm font-semibold text-[var(--ink)]">{cs.title}</h3>
                <ul className="divide-y divide-[var(--line)] text-[13px] text-[var(--text-2)]">
                  {cs.slots.map((slot) => (
                    <li key={slot} className="flex items-center justify-between py-2">
                      <span>{slot}</span>
                      <span className="font-mono text-[var(--text-3)] tabular-nums">—</span>
                    </li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </motion.section>

        {/* 10. TESTIMONIALS */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-1">
              <p className="text-xs font-medium text-[var(--text-3)]">Reviews</p>
              <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
                What owners say
              </h2>
            </div>
            <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-[var(--surface)] border border-[var(--line)] text-[var(--text-3)]">
              Awaiting verified quote
            </span>
          </div>

          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory md:grid md:grid-cols-3 gap-4 pb-1 md:pb-0">
            {TESTIMONIALS.map((item) => (
              <article
                key={item.topic}
                className="min-w-[265px] md:min-w-0 shrink-0 snap-start p-5 rounded-xl border border-dashed border-[var(--line)] bg-[var(--bg)] space-y-2"
              >
                <h3 className="text-sm font-semibold text-[var(--ink)]">{item.topic}</h3>
                <p className="text-[13px] text-[var(--text-2)] leading-relaxed text-pretty">
                  {item.note}
                </p>
              </article>
            ))}
          </div>
        </motion.section>

        {/* 11. FAQ */}
        <motion.section {...reveal} className="space-y-4 text-left">
          <div className="max-w-2xl space-y-1">
            <p className="text-xs font-medium text-[var(--text-3)]">FAQ</p>
            <h2 className="text-2xl sm:text-4xl font-semibold tracking-[-0.03em] leading-[1.08] text-[var(--ink)] text-balance">
              Common questions
            </h2>
          </div>

          <div className="flex flex-nowrap overflow-x-auto scrollbar-none snap-x snap-mandatory gap-3 pb-1 items-start">
            {FAQS.map((faq, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={faq.q}
                  className="w-[270px] sm:w-[300px] lg:w-[320px] shrink-0 snap-start rounded-xl border border-[var(--line)] bg-[var(--surface)] hover:border-[var(--ink)]/25 transition-colors duration-150 px-4"
                >
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full py-4 flex items-center justify-between gap-4 text-left text-[15px] font-medium text-[var(--ink)] cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ink)] rounded-lg"
                  >
                    <span>{faq.q}</span>
                    <Plus
                      className={`size-4 shrink-0 text-[var(--text-3)] transition-transform duration-150 ${
                        isOpen ? "rotate-45 text-[var(--ink)]" : ""
                      }`}
                      aria-hidden="true"
                    />
                  </button>
                  {isOpen && (
                    <div className="pb-4 text-sm text-[var(--text-2)] leading-relaxed text-pretty">
                      {faq.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </motion.section>

      </main>

      {/* 13. FOOTER (5 columns) */}
      <footer className="border-t border-[var(--line)] bg-[var(--bg)] py-8 text-left">
        <div className={`w-full space-y-6 ${hideNav ? "px-1 sm:px-0" : "px-3 sm:px-5 lg:px-6"}`}>
          <div className="flex flex-nowrap overflow-x-auto scrollbar-none gap-8 pb-1 md:pb-0 md:grid md:grid-cols-5 items-start">
            <div className="shrink-0 w-[165px] md:w-auto space-y-2.5">
              <div className="inline-flex items-center gap-2">
                <span className="size-7 rounded-lg bg-[var(--ink)] text-[var(--bg)] inline-flex items-center justify-center font-bold text-sm">
                  p
                </span>
                <span className="text-base font-bold text-[var(--ink)]">paye₹nt</span>
              </div>
              <p className="text-[13px] text-[var(--text-2)] leading-relaxed">
                Safe peer-to-peer tech gear rentals.
              </p>
            </div>

            <div className="shrink-0 w-[130px] md:w-auto space-y-2.5">
              <h3 className="text-[13px] font-semibold text-[var(--ink)]">Host Portal</h3>
              <ul className="space-y-2 text-[13px] text-[var(--text-2)]">
                <li>
                  <Link to="/payernt/products" className="hover:text-[var(--ink)] transition-colors">
                    Products
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/list" className="hover:text-[var(--ink)] transition-colors">
                    Listing
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/bookings" className="hover:text-[var(--ink)] transition-colors">
                    Bookings
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/dashboard" className="hover:text-[var(--ink)] transition-colors">
                    Dashboard
                  </Link>
                </li>
              </ul>
            </div>

            <div className="shrink-0 w-[130px] md:w-auto space-y-2.5">
              <h3 className="text-[13px] font-semibold text-[var(--ink)]">Account</h3>
              <ul className="space-y-2 text-[13px] text-[var(--text-2)]">
                <li>
                  <Link to="/payernt/wallet" className="hover:text-[var(--ink)] transition-colors">
                    Wallet
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/analytics" className="hover:text-[var(--ink)] transition-colors">
                    Analytics
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/kyc" className="hover:text-[var(--ink)] transition-colors">
                    Aadhaar KYC
                  </Link>
                </li>
                <li>
                  <Link to="/support" className="hover:text-[var(--ink)] transition-colors">
                    Help
                  </Link>
                </li>
              </ul>
            </div>

            <div className="shrink-0 w-[130px] md:w-auto space-y-2.5">
              <h3 className="text-[13px] font-semibold text-[var(--ink)]">Trust &amp; Safety</h3>
              <ul className="space-y-2 text-[13px] text-[var(--text-2)]">
                <li>Security QR</li>
                <li>Device Registry</li>
                <li>₹50,000 Cover</li>
                <li>₹0 Fee</li>
              </ul>
            </div>

            <div className="shrink-0 w-[130px] md:w-auto space-y-2.5">
              <h3 className="text-[13px] font-semibold text-[var(--ink)]">Legal</h3>
              <ul className="space-y-2 text-[13px] text-[var(--text-2)]">
                <li>
                  <Link to="/payernt/terms" className="hover:text-[var(--ink)] transition-colors">
                    Terms
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/privacy" className="hover:text-[var(--ink)] transition-colors">
                    Privacy
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/refund" className="hover:text-[var(--ink)] transition-colors">
                    Refund
                  </Link>
                </li>
                <li>
                  <Link to="/payernt/cookies" className="hover:text-[var(--ink)] transition-colors">
                    Cookie
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="pt-4 border-t border-[var(--line)] flex flex-wrap items-center justify-between gap-3 text-[13px] text-[var(--text-3)]">
            <span>© 2026 paye₹nt.</span>
            <div className="inline-flex items-center gap-3">
              {langOptions.map((opt) => (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLanguage(opt.code)}
                  className={`cursor-pointer transition-colors ${
                    language === opt.code
                      ? "font-semibold text-[var(--ink)]"
                      : "hover:text-[var(--ink)]"
                  }`}
                >
                  {opt.code === "en" ? "English" : opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default LenderLanding;
