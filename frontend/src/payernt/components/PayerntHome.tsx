import React from "react";
import {
  Wallet,
  BarChart3,
  Package,
  Calendar,
  ChevronRight,
  Plus,
  MessageSquare,
  Zap,
  Clock,
  LogOut,
} from "lucide-react";
import { useLanguage } from "@/i18n";
import type {
  PayerntProduct,
  RentalRequest,
  EarningTransaction,
  UserWallet,
  LenderProfile,
  LenderNotification,
  PayerntAccount,
  DemoUser,
  PayerntMessage,
} from "../types";
import { resolveProductDailyRate } from "../productUtils";
import { KycStatusBanner } from "@/components/kyc/KycStatusBanner";

export interface PayerntHomeProps {
  stats: {
    totalProductsCount: number;
    activeProductsCount: number;
    underVerificationCount: number;
    activeRentalsCount: number;
    pendingRequestsCount: number;
    totalEarnings: number;
    pendingEarnings: number;
  };
  products: PayerntProduct[];
  rentalRequests: RentalRequest[];
  earningsTransactions: EarningTransaction[];
  wallet?: UserWallet;
  profile?: LenderProfile;
  notifications?: LenderNotification[];
  messages?: PayerntMessage[];
  unreadMessagesCount?: number;
  activeAccount?: PayerntAccount | null;
  activeUser?: DemoUser;
  recentActivities?: Array<{ id: string; title: string; timestamp: string; amount?: string }>;
  isLoading?: boolean;
  error?: string | null;
  onRefresh?: () => void;
  onNavigate: (
    tab: "home" | "products" | "requests" | "wallet" | "profile" | "list" | "messages" | "analytics"
  ) => void;
  onSelectProductForManage?: (productId: string) => void;
  onLogout?: () => void;
  onMarkNotificationRead?: (id: string) => void;
  onMarkAllNotificationsRead?: () => void;
  onMarkMessageRead?: (id: string) => void;
}

export function PayerntHome({
  stats,
  products = [],
  rentalRequests = [],
  earningsTransactions = [],
  wallet,
  profile,
  activeAccount,
  activeUser,
  recentActivities: propRecentActivities,
  isLoading = false,
  error = null,
  onRefresh,
  onNavigate,
  onSelectProductForManage,
  onLogout,
}: PayerntHomeProps) {
  const { tCommon, tPayernt } = useLanguage();
  const rawName =
    activeAccount?.name ||
    activeUser?.fullName ||
    activeUser?.name ||
    profile?.fullName ||
    "Mohan";
  const firstName = rawName.trim().split(" ")[0] || "Mohan";

  const currentHour = new Date().getHours();
  const greeting =
    currentHour < 12
      ? tPayernt.goodMorning
      : currentHour < 18
      ? tPayernt.goodAfternoon
      : tPayernt.goodEvening;

  const formattedDate = new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date());

  const availableBalance = wallet?.availableBalance ?? 0;
  const totalEarnings =
    stats?.totalEarnings ?? wallet?.totalReceived ?? wallet?.availableBalance ?? 0;
  const activeProducts =
    stats?.activeProductsCount ??
    products.filter((p) => p.status === "active" || p.status === "approved").length;
  const activeRentals =
    stats?.activeRentalsCount ??
    rentalRequests.filter((r) => r.status === "approved" || r.status === "active").length;

  const upcomingBookings = rentalRequests
    .filter((r) => r.status === "approved" || r.status === "pending" || r.status === "active")
    .slice(0, 3);

  const previewProducts = products.slice(0, 3);

  const recentActivities =
    propRecentActivities && propRecentActivities.length > 0
      ? propRecentActivities.slice(0, 4)
      : [
          ...earningsTransactions.map((tx) => ({
            id: `tx-${tx.id}`,
            title: tx.description || "Payment received",
            timestamp: tx.timestamp || "Recent",
            amount: tx.amount ? `+₹${tx.amount.toLocaleString("en-IN")}` : undefined,
          })),
          ...rentalRequests.map((req) => ({
            id: `req-${req.id}`,
            title: `Booking: ${req.productTitle || "Tech Gear"}`,
            timestamp: req.requestDate || req.startDate || "Recent",
            amount: req.netEarnings ? `₹${req.netEarnings.toLocaleString("en-IN")}` : undefined,
          })),
        ].slice(0, 4);

  const metricCards = [
    {
      id: "balance",
      label: tPayernt.availableBalance,
      sublabel: tPayernt.walletFunds,
      value: `₹${availableBalance.toLocaleString("en-IN")}`,
      icon: Wallet,
      tab: "wallet" as const,
      isCount: false,
    },
    {
      id: "earnings",
      label: tPayernt.totalEarnings,
      sublabel: tPayernt.totalIncomeEarned,
      value: `₹${totalEarnings.toLocaleString("en-IN")}`,
      icon: BarChart3,
      tab: "analytics" as const,
      isCount: false,
    },
    {
      id: "listings",
      label: tPayernt.listings,
      sublabel: tPayernt.gearListed,
      value: String(activeProducts).padStart(2, "0"),
      icon: Package,
      tab: "products" as const,
      isCount: true,
    },
    {
      id: "rentals",
      label: tPayernt.activeRentals,
      sublabel: tPayernt.activeBookings,
      value: String(activeRentals).padStart(2, "0"),
      icon: Calendar,
      tab: "requests" as const,
      isCount: true,
    },
  ];

  return (
    <div className="max-w-5xl mx-auto space-y-5 pb-12 text-left">
      {error && (
        <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-900 dark:text-amber-200 flex items-center justify-between gap-3 text-xs font-medium">
          <span>Unable to sync live server data</span>
          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              className="px-3 py-1 rounded-lg bg-foreground text-background font-medium text-[11px] hover:opacity-90 transition-opacity cursor-pointer shrink-0"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <KycStatusBanner role="vendor" />

      {/* Header */}
      <header className="flex items-start justify-between gap-4 border-b border-border pb-4">
        <div>
          <p className="text-xs font-medium text-muted-foreground">{greeting}</p>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-foreground mt-0.5">
            {firstName}
          </h1>
        </div>

        <div className="flex items-center gap-3">
          <span className="hidden sm:inline text-xs text-muted-foreground tabular-nums">
            {formattedDate}
          </span>
          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-destructive/30 bg-destructive/10 hover:bg-destructive/15 text-destructive text-xs font-medium cursor-pointer transition-colors"
              title={tCommon.logout}
              aria-label={tCommon.logout}
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>{tCommon.logout}</span>
            </button>
          )}
        </div>
      </header>

      {/* 4 Horizontal Metric Cards */}
      <div className="flex gap-3 overflow-x-auto snap-x snap-mandatory pb-1 scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] sm:grid sm:grid-cols-2 lg:grid-cols-4 sm:gap-4 sm:overflow-visible">
        {metricCards.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.id}
              type="button"
              onClick={() => onNavigate(card.tab)}
              className="group min-w-[152px] shrink-0 snap-start sm:min-w-0 p-4 rounded-2xl border border-border bg-card hover:bg-secondary/40 flex flex-col justify-between text-left transition-colors cursor-pointer"
            >
              <div className="flex items-center justify-between w-full gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="h-7 w-7 rounded-lg bg-secondary border border-border flex items-center justify-center text-muted-foreground group-hover:text-foreground transition-colors shrink-0">
                    <Icon className="h-3.5 w-3.5" />
                  </div>
                  <span className="text-xs font-medium text-muted-foreground truncate">
                    {card.label}
                  </span>
                </div>
                <ChevronRight className="h-3.5 w-3.5 text-muted-foreground group-hover:text-foreground transition-colors shrink-0" />
              </div>

              <div className="mt-3">
                {isLoading ? (
                  <div className="h-7 w-20 bg-secondary rounded" />
                ) : (
                  <p className="text-xl sm:text-2xl font-semibold text-foreground tracking-tight tabular-nums">
                    {card.value}
                  </p>
                )}
                <p className="text-[11px] text-muted-foreground mt-0.5 truncate">
                  {card.sublabel}
                </p>
              </div>
            </button>
          );
        })}
      </div>

      {/* Middle Row: Upcoming Bookings & Your Products */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Upcoming Bookings */}
        <section className="lg:col-span-7 p-5 rounded-2xl border border-border bg-card flex flex-col justify-between min-h-[220px]">
          <div className="flex items-center justify-between gap-2 pb-3 border-b border-border/70">
            <div className="flex items-center gap-2">
              <Calendar className="h-4 w-4 text-muted-foreground" />
              <h2 className="text-sm font-medium text-foreground">Upcoming bookings</h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("requests")}
              className="inline-flex items-center gap-0.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
            >
              <span>View all</span>
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {isLoading ? (
            <div className="space-y-2.5 my-auto py-3">
              <div className="p-3 rounded-xl bg-secondary/40 space-y-2 border border-border/60">
                <div className="h-3.5 w-48 bg-secondary rounded" />
                <div className="h-2.5 w-28 bg-secondary rounded" />
              </div>
              <div className="p-3 rounded-xl bg-secondary/40 space-y-2 border border-border/60">
                <div className="h-3.5 w-40 bg-secondary rounded" />
                <div className="h-2.5 w-24 bg-secondary rounded" />
              </div>
            </div>
          ) : upcomingBookings.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center py-8 text-center">
              <Calendar className="h-7 w-7 text-muted-foreground/60 mb-2" />
              <p className="text-xs font-medium text-muted-foreground">
                No upcoming bookings
              </p>
            </div>
          ) : (
            <div className="space-y-2 pt-3 my-auto">
              {upcomingBookings.map((b) => (
                <div
                  key={b.id}
                  onClick={() => onNavigate("requests")}
                  className="p-3 rounded-xl bg-secondary/35 hover:bg-secondary/60 border border-border/70 flex items-center justify-between gap-3 transition-colors cursor-pointer"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-foreground truncate">
                      {b.productTitle}
                    </p>
                    <p className="text-[11px] text-muted-foreground mt-0.5 tabular-nums">
                      {b.startDate} → {b.endDate}
                    </p>
                  </div>
                  <span className="text-xs font-semibold text-foreground shrink-0 tabular-nums">
                    ₹
                    {(
                      b.totalPrice ??
                      (b as any).total ??
                      (b as any).amount ??
                      b.dailyRate * 3
                    )?.toLocaleString("en-IN")}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Your Products */}
        <section className="lg:col-span-5 p-5 rounded-2xl border border-border bg-card flex flex-col justify-between min-h-[220px]">
          <div className="flex items-center justify-between gap-2 pb-3 border-b border-border/70">
            <div className="flex items-center gap-2">
              <Package className="h-4 w-4 text-muted-foreground" />
              <h2 className="text-sm font-medium text-foreground">Your products</h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("products")}
              className="inline-flex items-center gap-0.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
            >
              <span>View all</span>
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>

          {isLoading ? (
            <div className="space-y-2 py-3 flex-1">
              <div className="p-3 rounded-xl bg-secondary/40 border border-border/60">
                <div className="h-3.5 w-32 bg-secondary rounded" />
              </div>
              <div className="p-3 rounded-xl bg-secondary/40 border border-border/60">
                <div className="h-3.5 w-36 bg-secondary rounded" />
              </div>
            </div>
          ) : previewProducts.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center py-6 text-center gap-3">
              <Package className="h-7 w-7 text-muted-foreground/60" />
              <p className="text-xs font-medium text-muted-foreground">No listings yet</p>
              <button
                type="button"
                onClick={() => onNavigate("list")}
                className="px-4 py-2 rounded-lg bg-foreground text-background font-medium text-xs inline-flex items-center gap-1.5 hover:opacity-90 transition-opacity cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add product</span>
              </button>
            </div>
          ) : (
            <div className="flex flex-col justify-between flex-1 pt-3 gap-3">
              <div className="space-y-2">
                {previewProducts.map((p) => (
                  <div
                    key={p.id}
                    onClick={() =>
                      onSelectProductForManage
                        ? onSelectProductForManage(p.id)
                        : onNavigate("products")
                    }
                    className="p-2.5 rounded-xl bg-secondary/35 hover:bg-secondary/60 border border-border/70 flex items-center justify-between gap-2 transition-colors cursor-pointer"
                  >
                    <span className="text-xs font-medium text-foreground truncate">
                      {p.title}
                    </span>
                    <span className="text-xs font-medium text-muted-foreground shrink-0 tabular-nums">
                      ₹{resolveProductDailyRate(p, 0).toLocaleString("en-IN")}/d
                    </span>
                  </div>
                ))}
              </div>
              <button
                type="button"
                onClick={() => onNavigate("list")}
                className="w-full py-2 rounded-lg bg-foreground text-background font-medium text-xs flex items-center justify-center gap-1.5 hover:opacity-90 transition-opacity cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add product</span>
              </button>
            </div>
          )}
        </section>
      </div>

      {/* Quick Actions & Wallet */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 space-y-2.5">
          <h2 className="text-xs font-medium text-muted-foreground">
            {tPayernt.quickActions}
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            <button
              type="button"
              onClick={() => onNavigate("list")}
              className="flex items-center gap-2.5 p-3 rounded-xl border border-border bg-card hover:bg-secondary/50 text-left transition-colors cursor-pointer"
            >
              <div className="p-1.5 rounded-lg bg-foreground text-background shrink-0">
                <Plus className="h-3.5 w-3.5" />
              </div>
              <span className="text-xs font-medium text-foreground truncate">
                {tPayernt.addProduct}
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("requests")}
              className="flex items-center gap-2.5 p-3 rounded-xl border border-border bg-card hover:bg-secondary/50 text-left transition-colors cursor-pointer"
            >
              <div className="p-1.5 rounded-lg bg-secondary text-foreground shrink-0">
                <Calendar className="h-3.5 w-3.5" />
              </div>
              <span className="text-xs font-medium text-foreground truncate">
                {tCommon.bookings}
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("wallet")}
              className="flex items-center gap-2.5 p-3 rounded-xl border border-border bg-card hover:bg-secondary/50 text-left transition-colors cursor-pointer"
            >
              <div className="p-1.5 rounded-lg bg-secondary text-foreground shrink-0">
                <Wallet className="h-3.5 w-3.5" />
              </div>
              <span className="text-xs font-medium text-foreground truncate">
                {tCommon.wallet}
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("messages")}
              className="flex items-center gap-2.5 p-3 rounded-xl border border-border bg-card hover:bg-secondary/50 text-left transition-colors cursor-pointer"
            >
              <div className="p-1.5 rounded-lg bg-secondary text-foreground shrink-0">
                <MessageSquare className="h-3.5 w-3.5" />
              </div>
              <span className="text-xs font-medium text-foreground truncate">
                {tCommon.messages}
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("analytics")}
              className="col-span-2 sm:col-span-1 flex items-center gap-2.5 p-3 rounded-xl border border-border bg-card hover:bg-secondary/50 text-left transition-colors cursor-pointer"
            >
              <div className="p-1.5 rounded-lg bg-secondary text-foreground shrink-0">
                <BarChart3 className="h-3.5 w-3.5" />
              </div>
              <span className="text-xs font-medium text-foreground truncate">
                {tCommon.analytics}
              </span>
            </button>
          </div>
        </div>

        <button
          type="button"
          onClick={() => onNavigate("wallet")}
          className="lg:col-span-4 p-4 rounded-2xl border border-border bg-card hover:bg-secondary/40 flex items-center justify-between text-left transition-colors cursor-pointer group"
        >
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-secondary border border-border text-foreground">
              <Wallet className="h-4 w-4" />
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Wallet balance</p>
              <p className="text-xl font-semibold text-foreground tracking-tight tabular-nums">
                ₹{availableBalance.toLocaleString("en-IN")}
              </p>
            </div>
          </div>
          <ChevronRight className="h-4 w-4 text-muted-foreground group-hover:text-foreground transition-colors" />
        </button>
      </div>

      {/* Recent Activity */}
      <section className="p-5 rounded-2xl border border-border bg-card">
        <div className="flex items-center justify-between pb-3 border-b border-border/70">
          <div className="flex items-center gap-2">
            <Zap className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium text-foreground">
              {tPayernt.recentActivity}
            </h2>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("analytics")}
            className="inline-flex items-center gap-0.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
          >
            <span>View all</span>
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>

        {recentActivities.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-8 text-center">
            <Clock className="h-7 w-7 text-muted-foreground/60 mb-2" />
            <p className="text-xs font-medium text-muted-foreground">
              {tPayernt.noRecentActivity}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-border/60 mt-1">
            {recentActivities.map((act) => (
              <div
                key={act.id}
                className="py-2.5 flex items-center justify-between gap-3 text-xs"
              >
                <span className="font-medium text-foreground truncate">
                  {act.title}
                </span>
                <div className="flex items-center gap-3 shrink-0 tabular-nums">
                  {act.amount && (
                    <span className="font-semibold text-foreground">{act.amount}</span>
                  )}
                  <span className="text-[11px] text-muted-foreground">
                    {act.timestamp}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default PayerntHome;
