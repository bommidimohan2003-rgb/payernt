import {
  ShieldCheck,
  IndianRupee,
  Lock,
  Wallet,
  CalendarClock,
  TrendingDown,
  ShieldAlert,
  MessageSquareWarning,
  FileCheck2,
  Video,
  CalendarDays,
  Layers,
  KeyRound,
  QrCode,
  Bell,
  SlidersHorizontal,
  Package,
} from "lucide-react";

export const LENDER_NAV_LINKS = [
  { label: "Home", to: "/payernt" },
  { label: "Listings Process", to: "/payernt/list" },
  { label: "Products", to: "/payernt/products" },
  { label: "Bookings", to: "/payernt/bookings" },
  { label: "Wallets", to: "/payernt/wallet" },
  { label: "Analytics", to: "/payernt/analytics" },
  { label: "Aadhaar KYC", to: "/payernt/kyc" },
  { label: "Dashboard", to: "/payernt/dashboard" },
] as const;

export const TRUST_BAR_ITEMS = [
  {
    icon: IndianRupee,
    title: "Zero commission",
    description: "Keep 100% of rental fees (₹0 platform fee)",
  },
  {
    icon: ShieldCheck,
    title: "₹50,000 protection guarantee",
    description: "Physical damage, mechanical failure, or non-return",
  },
  {
    icon: Lock,
    title: "Aadhaar KYC verified",
    description: "Host and borrower checks with screen protection",
  },
  {
    icon: Wallet,
    title: "Escrow-backed payouts",
    description: "Held until safe return, settled to UPI or bank",
  },
] as const;

export const PROBLEM_ITEMS = [
  {
    icon: TrendingDown,
    title: "Idle hardware loses value",
    description:
      "Cameras, laptops, drones, and audio rigs depreciate while sitting unused between projects.",
  },
  {
    icon: ShieldAlert,
    title: "Unverified peer lending is risky",
    description:
      "Direct social or local lending risks theft, undocumented damage, cancellations, and late payments.",
  },
  {
    icon: MessageSquareWarning,
    title: "Manual scheduling doesn't scale",
    description:
      "Tracking dates, pickups, deposits, and payouts over chat causes double bookings and missed handovers.",
  },
] as const;

export const SOLUTION_PILLARS = [
  {
    icon: ShieldCheck,
    title: "Verified borrowers before pickup",
    description: "Aadhaar KYC verification gates every rental before handover happens.",
  },
  {
    icon: Video,
    title: "10-second condition video",
    description: "Record live inspection evidence stored on Cloud CDN with every listing.",
  },
  {
    icon: Wallet,
    title: "Escrow fees and deposits",
    description: "Rental payments stay protected in escrow alongside configurable security deposits.",
  },
  {
    icon: Layers,
    title: "One unified workspace",
    description: "Manage listings, bookings, availability, messages, and payouts in one place.",
  },
] as const;

export const LENDER_FEATURES = [
  {
    id: "wizard",
    icon: FileCheck2,
    module: "ListProductWizard.tsx",
    title: "Multi-step listing wizard",
    description:
      "Draft saving, multi-angle photos, 10s live inspection video, specs, accessories, cosmetic wear disclosure, and pickup instructions.",
    span: "md:col-span-2",
  },
  {
    id: "inventory",
    icon: Package,
    module: "MyProducts.tsx · LenderProductDetails.tsx",
    title: "Inventory and listing management",
    description:
      "Inline daily rates, weekly/monthly pricing, security deposit and replacement value, plus pause, resume, edit, and delete controls.",
    span: "md:col-span-1",
  },
  {
    id: "calendar",
    icon: CalendarDays,
    module: "VendorAvailabilityCalendar.tsx",
    title: "Time slots and availability calendar",
    description:
      "Morning (8:00 AM–12:00 PM) and afternoon (1:00 PM–5:00 PM) half-day slots, custom half-day rates, full-day rentals, 30–120 min turnaround buffer, and single/range or weekend blocking.",
    span: "md:col-span-2",
  },
  {
    id: "bookings",
    icon: KeyRound,
    module: "RentalRequests.tsx",
    title: "Booking and handover control",
    description:
      "Approve or reject requests, handle location-change approvals, and enforce handover PIN/OTP verification before release.",
    span: "md:col-span-1",
  },
  {
    id: "wallet",
    icon: Wallet,
    module: "LenderEarnings.tsx · UserWallet.tsx",
    title: "Earnings, settlement log, and wallet",
    description:
      "Track total earnings, pending escrow, UPI auto-settlement within 60 min of return, NEFT/IMPS bank backup, and a filtered ledger (All, Credits, Withdrawals, Pending).",
    span: "md:col-span-2",
  },
  {
    id: "security",
    icon: QrCode,
    module: "LenderSettings.tsx",
    title: "Hardware security and device identity",
    description:
      "Cryptographic My Security QR, laptop registry (Active, Reported Lost, Reported Stolen), Security History, and Ownership Transfer.",
    span: "md:col-span-1",
  },
  {
    id: "messages",
    icon: Bell,
    module: "PayerntMessages.tsx",
    title: "Admin review and notifications",
    description:
      "Dedicated inbox for approvals, revision requests, rejections, price updates, and account notices linked directly to listings.",
    span: "md:col-span-1",
  },
  {
    id: "profile",
    icon: SlidersHorizontal,
    module: "LenderProfile.tsx · LenderSettings.tsx",
    title: "Host profile and multilingual settings",
    description:
      "Host Trust Score, Aadhaar KYC (/payernt/kyc), light/dark theme toggle, booking/payout alerts, instant booking toggles, and English / తెలుగు / हिन्दी.",
    span: "md:col-span-2",
  },
] as const;

export const HOW_IT_WORKS_STEPS = [
  {
    step: "01",
    title: "Verify your identity",
    description:
      "Complete Aadhaar KYC (/payernt/kyc) to unlock verified host status, coverage, and payouts.",
  },
  {
    step: "02",
    title: "List and record condition",
    description:
      "Add specs, daily/weekly/monthly rates, accessories, pickup instructions, and a 10s inspection video.",
  },
  {
    step: "03",
    title: "Approve and hand over",
    description:
      "Manage requests, half-day or full-day slots, blocked dates, location changes, and handover PIN/OTP.",
  },
  {
    step: "04",
    title: "Get paid on return",
    description:
      "Escrow moves to your wallet and auto-settles to UPI (NEFT/IMPS backup) at ₹0 lender commission.",
  },
] as const;

export const BENEFIT_HIGHLIGHTS = [
  {
    icon: IndianRupee,
    title: "Keep 100% of your rate",
    description: "Zero lender commission (₹0 platform fee) on every completed booking.",
  },
  {
    icon: ShieldCheck,
    title: "Protected gear",
    description: "Up to ₹50,000 coverage, configurable security deposits, and 10s condition video.",
  },
  {
    icon: CalendarClock,
    title: "Total schedule control",
    description: "Block personal dates, set turnaround buffers, and pause listings anytime.",
  },
  {
    icon: QrCode,
    title: "Tamper-resistant handovers",
    description: "Enforced handover PIN, Aadhaar KYC checks, and cryptographic Security QR.",
  },
  {
    icon: Wallet,
    title: "Clear financial tracking",
    description: "Live separation of available wallet, pending escrow, total received, and withdrawn.",
  },
] as const;

// TODO: Connect to live endpoint once verified lender case studies API is available.
export const CASE_STUDY_PLACEHOLDERS = [
  {
    id: "camera-kit-host",
    role: "Camera kit host",
    metrics: [
      { label: "Equipment listed", value: "—" },
      { label: "Utilization rate", value: "—" },
      { label: "Monthly payout", value: "—" },
      { label: "Avg duration", value: "—" },
    ],
  },
  {
    id: "laptop-workstation-lender",
    role: "Laptop / workstation lender",
    metrics: [
      { label: "Security QR units", value: "—" },
      { label: "Completed bookings", value: "—" },
      { label: "Return record", value: "—" },
      { label: "Commission paid", value: "₹0" },
    ],
  },
  {
    id: "drone-audio-creator",
    role: "Drone / audio creator",
    metrics: [
      { label: "Half-day slots", value: "—" },
      { label: "Full-day slots", value: "—" },
      { label: "Turnaround buffer", value: "60m" },
      { label: "Escrow settlement", value: "UPI" },
    ],
  },
] as const;

// TODO: Connect to live endpoint once verified host testimonials API is available.
export const TESTIMONIAL_PLACEHOLDERS = [
  {
    id: "payout-speed",
    theme: "Payout speed and zero commission",
    quote:
      "Placeholder for verified host feedback on UPI auto-settlement speed and keeping 100% of rental fees.",
    author: "Verified host",
    meta: "Payout review slot",
  },
  {
    id: "verification-trust",
    theme: "Confidence from KYC, video, and escrow",
    quote:
      "Placeholder for verified host feedback on Aadhaar KYC checks, 10s inspection videos, and escrow protection.",
    author: "Verified host",
    meta: "Security review slot",
  },
  {
    id: "schedule-control",
    theme: "Blocking personal-use dates",
    quote:
      "Placeholder for verified host feedback on using the availability calendar and turnaround buffers between shoots.",
    author: "Verified host",
    meta: "Scheduling review slot",
  },
] as const;

export const LENDER_FAQS = [
  {
    question: "How much does Payent charge lenders?",
    answer:
      "₹0 commission. Lenders keep 100% of their rental fees on every completed booking.",
  },
  {
    question: "How is my equipment protected?",
    answer:
      "Every listing is backed by up to ₹50,000 protection coverage, borrower Aadhaar KYC, escrow-held payments, configurable security deposits, and your 10-second condition inspection video.",
  },
  {
    question: "How and when do I get paid?",
    answer:
      "Rental funds stay in escrow during the active booking and auto-settle to your primary UPI ID within 60 minutes of completion. You can also configure a backup bank account for NEFT/IMPS withdrawals.",
  },
  {
    question: "Can I block dates when I need my gear?",
    answer:
      "Yes. Use the interactive availability calendar to block single dates, date ranges, or upcoming weekends, and set a 30–120 minute turnaround buffer between bookings.",
  },
  {
    question: "Can I offer half-day rentals?",
    answer:
      "Yes. Enable Morning (8:00 AM–12:00 PM) and/or Afternoon (1:00 PM–5:00 PM) slots with an optional custom half-day rate. Leaving the custom rate blank defaults to 50% of your daily rate.",
  },
  {
    question: "Is Aadhaar KYC required?",
    answer:
      "Yes. Host Aadhaar KYC (/payernt/kyc) is required to unlock verified host status, full protection coverage, and payouts. Approved KYC documents are locked after compliance review.",
  },
  {
    question: "Can I protect laptops from theft or unauthorized resale?",
    answer:
      "Yes. In Settings → Security & Device Identity, you can register devices, generate a cryptographic Security QR, mark devices as Reported Lost or Reported Stolen, review Security History, and transfer ownership.",
  },
] as const;

export const FOOTER_HOST_LINKS = [
  { label: "Home", to: "/payernt" },
  { label: "Listings process", to: "/payernt/list" },
  { label: "My products", to: "/payernt/products" },
  { label: "Bookings", to: "/payernt/bookings" },
  { label: "Wallets", to: "/payernt/wallet" },
  { label: "Analytics", to: "/payernt/analytics" },
  { label: "Aadhaar KYC", to: "/payernt/kyc" },
  { label: "Settings", to: "/payernt/settings" },
] as const;

export const FOOTER_SUPPORT_LINKS = [
  { label: "Help / support", to: "/support" },
  { label: "Terms of service", to: "/terms" },
  { label: "Privacy policy", to: "/privacy" },
  { label: "Refund policy", to: "/refund" },
  { label: "Cookie policy", to: "/cookies" },
] as const;
