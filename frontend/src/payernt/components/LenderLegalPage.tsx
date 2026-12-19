import { Link } from "@tanstack/react-router";
import { ArrowLeft, FileText, Shield, RotateCcw, Cookie } from "lucide-react";

export type LenderLegalDocKey = "terms" | "privacy" | "refund" | "cookies";

interface LegalSection {
  heading: string;
  body: string;
  points?: string[];
}

interface LegalDoc {
  title: string;
  updated: string;
  summary: string;
  icon: typeof FileText;
  sections: LegalSection[];
}

const LEGAL_TABS: Array<{ key: LenderLegalDocKey; label: string; to: string }> = [
  { key: "terms", label: "Terms", to: "/payernt/terms" },
  { key: "privacy", label: "Privacy", to: "/payernt/privacy" },
  { key: "refund", label: "Refund", to: "/payernt/refund" },
  { key: "cookies", label: "Cookie", to: "/payernt/cookies" },
];

const LEGAL_DOCS: Record<LenderLegalDocKey, LegalDoc> = {
  terms: {
    title: "Host Terms of Service",
    updated: "Updated 2026",
    summary:
      "Rules for listing, pricing, handing over, and earning from your gear on paye₹nt.",
    icon: FileText,
    sections: [
      {
        heading: "1. Your Account & Aadhaar KYC",
        body: "To list items and receive payouts, you must complete Aadhaar KYC under /payernt/kyc. Once approved, verified KYC details are locked for safety and compliance.",
        points: [
          "You must own the gear you list or have written permission to rent it.",
          "Share accurate photos, specifications, and any visible wear before booking.",
          "One verified identity per host account.",
        ],
      },
      {
        heading: "2. Pricing, Zero Fee & Payouts",
        body: "Hosts keep 100% of their rental fee (₹0 platform commission). Rental money is held safely in escrow during the trip and released after safe return.",
        points: [
          "Set daily, weekly, monthly, or half-day rates directly in your listing.",
          "UPI payouts auto-settle within 60 minutes of a completed return.",
          "Add a bank account (NEFT/IMPS) as a backup payout method in Wallet settings.",
        ],
      },
      {
        heading: "3. Handover, Video Check & Protection",
        body: "Every listing requires a 10-second condition video before pickup. Handovers and returns must be confirmed with the booking PIN/OTP.",
        points: [
          "Eligible bookings include up to ₹50,000 protection for damage or non-return.",
          "Register laptops under Settings → Security & Device Identity for a Security QR.",
          "Never hand over gear without verifying the handover PIN/OTP inside the app.",
        ],
      },
      {
        heading: "4. Scheduling & Cancellations",
        body: "Keep your availability calendar up to date. You can block personal dates, weekends, or add a 30–120 minute gap between bookings anytime.",
      },
    ],
  },
  privacy: {
    title: "Host Privacy Policy",
    updated: "Updated 2026",
    summary:
      "How paye₹nt collects, protects, and uses your identity, listing, and payout information.",
    icon: Shield,
    sections: [
      {
        heading: "1. What We Collect",
        body: "We collect only the details needed to run safe peer-to-peer rentals and send your payouts.",
        points: [
          "Account details: name, email, phone number, and preferred language (English, తెలుగు, हिन्दी).",
          "Verification data: Aadhaar KYC records used strictly for identity verification.",
          "Listing & media data: product specs, photos, and 10-second condition videos.",
          "Payout details: UPI ID or backup bank details for settlement.",
        ],
      },
      {
        heading: "2. How Your Data Is Protected",
        body: "Access to verification records is restricted and encrypted in transit. KYC documents are locked after review and never shown publicly on your listings.",
      },
      {
        heading: "3. What Renters See",
        body: "Renters only see your display name, trust score, verified badge, pickup area, and listing details. Your private ID documents and payout accounts are never shared.",
      },
      {
        heading: "4. Your Controls",
        body: "You can update profile details, manage notification settings, or request account support anytime from Settings or Help.",
      },
    ],
  },
  refund: {
    title: "Refund & Cancellation Policy",
    updated: "Updated 2026",
    summary:
      "How cancellations, escrow holds, security deposits, and damage claims work for hosts.",
    icon: RotateCcw,
    sections: [
      {
        heading: "1. Escrow & Security Deposits",
        body: "When a booking is confirmed, the rental fee and security deposit are held in escrow until the item is returned and checked.",
        points: [
          "If the item returns in the same condition as the 10-second video, the deposit is released back to the renter.",
          "Your rental payout moves to your wallet and settles to your UPI within 60 minutes.",
        ],
      },
      {
        heading: "2. Cancellations",
        body: "Renters can cancel before pickup according to the booking cancellation window. If a host cancels a confirmed booking, the renter receives a full refund.",
      },
      {
        heading: "3. Damage, Late Return or Missing Items",
        body: "Report any issue immediately with photos and your pre-pickup 10-second condition video before completing the return confirmation.",
        points: [
          "Approved claims can deduct repair or replacement costs from the security deposit.",
          "Eligible losses are covered under the ₹50,000 protection policy after review.",
        ],
      },
      {
        heading: "4. Dispute Support",
        body: "If you and a renter disagree on condition or charges, open a support request from /payernt/help with your booking ID and handover video evidence.",
      },
    ],
  },
  cookies: {
    title: "Cookie & Storage Policy",
    updated: "Updated 2026",
    summary:
      "How paye₹nt uses browser cookies and local storage inside the host portal.",
    icon: Cookie,
    sections: [
      {
        heading: "1. Essential Storage",
        body: "We use browser storage to keep you signed in securely and remember your portal session across page refreshes.",
        points: [
          "Authentication tokens for accessing your listings, bookings, and wallet.",
          "Session safety checks to prevent unauthorized access.",
        ],
      },
      {
        heading: "2. Preferences",
        body: "We store your chosen light/dark theme and language preference (English, తెలుగు, हिन्दी) locally so the portal loads the way you prefer.",
      },
      {
        heading: "3. Drafts & Performance",
        body: "Listing drafts and recent UI caches may be stored temporarily on your device so you do not lose progress while adding equipment.",
      },
      {
        heading: "4. Managing Cookies",
        body: "You can clear cookies or local storage from your browser settings at any time. Clearing essential storage will sign you out of your host account.",
      },
    ],
  },
};

interface LenderLegalPageProps {
  docKey: LenderLegalDocKey;
}

export function LenderLegalPage({ docKey }: LenderLegalPageProps) {
  const doc = LEGAL_DOCS[docKey];
  const Icon = doc.icon;

  return (
    <div className="w-full space-y-4 pb-6 text-left">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/payernt"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to Host Home</span>
        </Link>

        <nav
          aria-label="Legal pages"
          className="inline-flex items-center gap-1 p-1 rounded-full bg-secondary border border-border overflow-x-auto scrollbar-none"
        >
          {LEGAL_TABS.map((tab) => {
            const active = tab.key === docKey;
            return (
              <Link
                key={tab.key}
                to={tab.to as any}
                className={`px-3 py-1 rounded-full text-xs font-medium transition-colors whitespace-nowrap ${
                  active
                    ? "bg-foreground text-background"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {tab.label}
              </Link>
            );
          })}
        </nav>
      </div>

      <header className="rounded-2xl border border-border bg-card p-5 sm:p-6 flex items-start gap-3.5">
        <span className="h-10 w-10 rounded-xl bg-secondary border border-border grid place-items-center shrink-0 text-foreground">
          <Icon className="h-5 w-5" />
        </span>
        <div className="space-y-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-foreground">
              {doc.title}
            </h1>
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-secondary text-muted-foreground border border-border">
              {doc.updated}
            </span>
          </div>
          <p className="text-sm text-muted-foreground text-pretty">
            {doc.summary}
          </p>
        </div>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {doc.sections.map((section) => (
          <section
            key={section.heading}
            className="rounded-xl border border-border bg-card p-4 sm:p-5 space-y-2.5"
          >
            <h2 className="text-sm sm:text-base font-semibold text-foreground">
              {section.heading}
            </h2>
            <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed text-pretty">
              {section.body}
            </p>
            {section.points && (
              <ul className="space-y-1.5 pt-1">
                {section.points.map((point) => (
                  <li
                    key={point}
                    className="flex items-start gap-2 text-xs sm:text-sm text-foreground/90 leading-snug"
                  >
                    <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-foreground/60 shrink-0" />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>

      <footer className="rounded-xl border border-border bg-secondary/40 p-4 flex flex-wrap items-center justify-between gap-2 text-xs sm:text-sm text-muted-foreground">
        <span>Have a question about these policies?</span>
        <Link
          to="/payernt/help"
          className="font-medium text-foreground underline underline-offset-4 hover:opacity-80 transition-opacity"
        >
          Contact Host Support
        </Link>
      </footer>
    </div>
  );
}
