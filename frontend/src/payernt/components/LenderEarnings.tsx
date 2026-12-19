import React, { useState } from "react";
import {
  IndianRupee,
  TrendingUp,
  Clock,
  CheckCircle2,
  ShieldCheck,
  CreditCard,
  Edit3,
  X,
} from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { toast } from "sonner";
import { CountUpNumber } from "@/components/common/MicroMotion";
import type { EarningTransaction, LenderProfile } from "../types";

interface LenderEarningsProps {
  transactions: EarningTransaction[];
  profile: LenderProfile;
  onUpdateProfile: (updates: Partial<LenderProfile>) => void;
  onNavigateToProducts: () => void;
}

export function LenderEarnings({
  transactions,
  profile,
  onUpdateProfile,
}: LenderEarningsProps) {
  const [isEditingPayoutModal, setIsEditingPayoutModal] = useState(false);
  const [upiInput, setUpiInput] = useState(profile.payoutUpi || "");
  const [bankHolder, setBankHolder] = useState(profile.payoutBank?.accountHolder || "");
  const [bankNumber, setBankNumber] = useState(profile.payoutBank?.accountNumber || "");
  const [bankIfsc, setBankIfsc] = useState(profile.payoutBank?.ifsc || "");
  const [bankName, setBankName] = useState(profile.payoutBank?.bankName || "");

  const settledTransactions = transactions.filter((t) => t.payoutStatus === "settled");
  const pendingTransactions = transactions.filter(
    (t) => t.payoutStatus === "processing" || t.payoutStatus === "upcoming"
  );

  const totalSettledEarnings = settledTransactions.reduce((sum, t) => sum + (t.netPayout ?? 0), 0);
  const totalPendingEarnings = pendingTransactions.reduce((sum, t) => sum + (t.netPayout ?? 0), 0);
  const completedRentalsCount = settledTransactions.length;

  const handleSavePayoutSettings = (e: React.FormEvent) => {
    e.preventDefault();
    if (!upiInput.trim()) {
      toast.error("Enter a valid UPI ID");
      return;
    }
    onUpdateProfile({
      payoutUpi: upiInput.trim(),
      payoutBank: {
        accountHolder: bankHolder.trim(),
        accountNumber: bankNumber.trim(),
        ifsc: bankIfsc.trim(),
        bankName: bankName.trim(),
      },
    });
    setIsEditingPayoutModal(false);
    toast.success("Payout preferences updated");
  };

  return (
    <div className="w-full space-y-4 text-left pb-6">
      {/* Header Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">
          Earnings and payouts
        </h1>

        <button
          type="button"
          onClick={() => setIsEditingPayoutModal(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-border bg-card hover:bg-secondary text-foreground text-xs font-medium transition-colors cursor-pointer shrink-0"
        >
          <CreditCard className="h-3.5 w-3.5 text-muted-foreground" />
          <span>Payout settings</span>
        </button>
      </header>

      {/* Financial Metrics Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="p-4 rounded-2xl border border-border bg-card space-y-2">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Total earnings</span>
            <div className="h-7 w-7 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center">
              <IndianRupee className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-xl sm:text-2xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={totalSettledEarnings} prefix="₹" />
          </div>
          <p className="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium flex items-center gap-1">
            <CheckCircle2 className="h-3 w-3 shrink-0" />
            <span>Settled to UPI</span>
          </p>
        </div>

        <div className="p-4 rounded-2xl border border-border bg-card space-y-2">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">This month</span>
            <div className="h-7 w-7 rounded-lg bg-secondary text-foreground flex items-center justify-center">
              <TrendingUp className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-xl sm:text-2xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={Math.round(totalSettledEarnings * 0.45)} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground">Current cycle estimate</p>
        </div>

        <div className="p-4 rounded-2xl border border-border bg-card space-y-2">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Pending payout</span>
            <div className="h-7 w-7 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center">
              <Clock className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-xl sm:text-2xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={totalPendingEarnings} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground">Settles on return</p>
        </div>

        <div className="p-4 rounded-2xl border border-border bg-card space-y-2">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Completed rentals</span>
            <div className="h-7 w-7 rounded-lg bg-secondary text-foreground flex items-center justify-center">
              <ShieldCheck className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-xl sm:text-2xl font-semibold text-foreground tabular-nums">
            {completedRentalsCount}
          </div>
          <p className="text-[11px] text-muted-foreground">Verified handovers</p>
        </div>
      </div>

      {/* Payout Destination Banner */}
      <div className="p-4 sm:p-5 rounded-2xl border border-border bg-card flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5 min-w-0">
          <div className="h-10 w-10 rounded-xl bg-foreground text-background flex items-center justify-center font-semibold text-xs shrink-0">
            UPI
          </div>
          <div className="min-w-0">
            <span className="text-[11px] text-muted-foreground block">
              Default settlement account
            </span>
            <h2 className="font-medium text-sm text-foreground truncate">
              {profile.payoutUpi || "Not configured"}
            </h2>
            {(profile.payoutBank?.bankName || profile.payoutBank?.accountNumber) && (
              <p className="text-[11px] text-muted-foreground truncate tabular-nums">
                {[profile.payoutBank?.bankName, profile.payoutBank?.accountNumber]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={() => setIsEditingPayoutModal(true)}
          className="text-xs font-medium text-foreground hover:underline cursor-pointer inline-flex items-center gap-1.5 shrink-0"
        >
          <Edit3 className="h-3.5 w-3.5 text-muted-foreground" />
          <span>Change account</span>
        </button>
      </div>

      {/* Settlement Log */}
      <div className="rounded-2xl border border-border bg-card p-4 sm:p-5 space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-medium text-foreground">Settlement log</h2>
          <span className="text-xs text-muted-foreground font-medium px-2.5 py-0.5 rounded-full bg-secondary border border-border tabular-nums">
            {transactions.length} records
          </span>
        </div>

        {/* Desktop table */}
        <div className="hidden sm:block rounded-xl border border-border overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[740px] text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-border bg-secondary/40 text-[11px]">
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Gear / Order ID
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Borrower
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Duration
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Gross
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Fee
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Net payout
                  </th>
                  <th className="py-2.5 px-4 font-medium text-muted-foreground whitespace-nowrap">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {transactions.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-12 px-4 text-center">
                      <div className="flex flex-col items-center gap-2.5">
                        <div className="flex items-center justify-center h-11 w-11 rounded-xl bg-secondary border border-border text-muted-foreground">
                          <CheckCircle2 className="h-5 w-5" />
                        </div>
                        <div>
                          <p className="font-medium text-foreground text-sm">
                            No completed rentals yet
                          </p>
                          <p className="text-muted-foreground text-xs mt-0.5">
                            Settled payouts appear here once a rental cycle completes
                          </p>
                        </div>
                      </div>
                    </td>
                  </tr>
                ) : (
                  transactions.map((tx) => (
                    <tr key={tx.id} className="hover:bg-secondary/20 transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-3">
                          <img
                            src={tx.productImage}
                            alt={tx.productTitle}
                            className="h-9 w-9 rounded-lg object-cover bg-secondary shrink-0 border border-border"
                          />
                          <div className="min-w-0">
                            <p className="font-medium text-foreground line-clamp-1">
                              {tx.productTitle}
                            </p>
                            <span className="font-mono text-[10px] text-muted-foreground tabular-nums">
                              {tx.orderId}
                            </span>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-4 text-foreground">{tx.renterName}</td>
                      <td className="py-3 px-4 text-muted-foreground whitespace-nowrap tabular-nums">
                        {tx.rentalPeriod} ({tx.rentalDays}d)
                      </td>
                      <td className="py-3 px-4 text-foreground font-medium tabular-nums">
                        ₹{(tx.grossRental ?? 0).toLocaleString("en-IN")}
                      </td>
                      <td className="py-3 px-4 text-emerald-600 dark:text-emerald-400 font-medium tabular-nums">
                        ₹0
                      </td>
                      <td className="py-3 px-4 text-foreground font-semibold tabular-nums">
                        ₹{(tx.netPayout ?? 0).toLocaleString("en-IN")}
                      </td>
                      <td className="py-3 px-4">
                        {tx.payoutStatus === "settled" ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                            <CheckCircle2 className="h-3 w-3" />
                            <span>Settled</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
                            <Clock className="h-3 w-3" />
                            <span>In escrow</span>
                          </span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Mobile stacked list */}
        <div className="sm:hidden flex flex-col divide-y divide-border rounded-xl border border-border overflow-hidden">
          {transactions.length === 0 ? (
            <div className="flex flex-col items-center gap-2.5 py-12 px-4 text-center">
              <div className="flex items-center justify-center h-11 w-11 rounded-xl bg-secondary border border-border text-muted-foreground">
                <CheckCircle2 className="h-5 w-5" />
              </div>
              <div>
                <p className="font-medium text-foreground text-sm">No completed rentals yet</p>
                <p className="text-muted-foreground text-xs mt-0.5">
                  Settled payouts appear here once a rental cycle completes
                </p>
              </div>
            </div>
          ) : (
            transactions.map((tx) => (
              <div key={tx.id} className="flex flex-col gap-2.5 p-3.5">
                <div className="flex items-center gap-3">
                  <img
                    src={tx.productImage}
                    alt={tx.productTitle}
                    className="h-10 w-10 rounded-lg object-cover bg-secondary shrink-0 border border-border"
                  />
                  <div className="min-w-0">
                    <p className="font-medium text-foreground text-xs line-clamp-1">
                      {tx.productTitle}
                    </p>
                    <span className="font-mono text-[10px] text-muted-foreground tabular-nums">
                      {tx.orderId}
                    </span>
                  </div>
                  <div className="ml-auto shrink-0">
                    {tx.payoutStatus === "settled" ? (
                      <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                        Settled
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
                        In escrow
                      </span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs tabular-nums">
                  <div>
                    <span className="text-[11px] text-muted-foreground block">Borrower</span>
                    <p className="font-medium text-foreground">{tx.renterName}</p>
                  </div>
                  <div>
                    <span className="text-[11px] text-muted-foreground block">Duration</span>
                    <p className="text-foreground">
                      {tx.rentalPeriod} ({tx.rentalDays}d)
                    </p>
                  </div>
                  <div>
                    <span className="text-[11px] text-muted-foreground block">Gross rental</span>
                    <p className="font-medium text-foreground">
                      ₹{(tx.grossRental ?? 0).toLocaleString("en-IN")}
                    </p>
                  </div>
                  <div>
                    <span className="text-[11px] text-muted-foreground block">Net payout</span>
                    <p className="font-semibold text-foreground">
                      ₹{(tx.netPayout ?? 0).toLocaleString("en-IN")}
                    </p>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Payout Settings Modal */}
      <AnimatePresence>
        {isEditingPayoutModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/80 backdrop-blur-sm">
            <motion.div
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.97 }}
              className="relative w-full max-w-md rounded-2xl border border-border bg-card p-5 shadow-lg space-y-4 text-left"
            >
              <div className="flex items-center justify-between pb-3 border-b border-border">
                <h3 className="font-semibold text-sm text-foreground">
                  Payout account configuration
                </h3>
                <button
                  type="button"
                  onClick={() => setIsEditingPayoutModal(false)}
                  className="p-1 rounded-lg text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <form onSubmit={handleSavePayoutSettings} className="space-y-4 text-xs">
                <div className="space-y-1.5">
                  <label className="font-medium text-foreground block">
                    Primary UPI ID
                  </label>
                  <input
                    type="text"
                    value={upiInput}
                    onChange={(e) => setUpiInput(e.target.value)}
                    placeholder="e.g. yourname@okaxis"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring font-medium"
                    required
                  />
                  <span className="text-[11px] text-muted-foreground block">
                    Funds transfer within 60 minutes of rental completion
                  </span>
                </div>

                <div className="pt-3 border-t border-border space-y-3">
                  <span className="font-medium text-foreground block">
                    Bank account backup
                  </span>

                  <div className="space-y-1">
                    <label className="text-[11px] text-muted-foreground block">
                      Account holder name
                    </label>
                    <input
                      type="text"
                      value={bankHolder}
                      onChange={(e) => setBankHolder(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div className="space-y-1">
                      <label className="text-[11px] text-muted-foreground block">
                        Account number
                      </label>
                      <input
                        type="text"
                        value={bankNumber}
                        onChange={(e) => setBankNumber(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs text-foreground font-mono focus:outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-[11px] text-muted-foreground block">
                        IFSC code
                      </label>
                      <input
                        type="text"
                        value={bankIfsc}
                        onChange={(e) => setBankIfsc(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs text-foreground font-mono focus:outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                  </div>

                  <div className="space-y-1">
                    <label className="text-[11px] text-muted-foreground block">
                      Bank and branch
                    </label>
                    <input
                      type="text"
                      value={bankName}
                      onChange={(e) => setBankName(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                </div>

                <div className="pt-3 flex justify-end gap-2 border-t border-border">
                  <button
                    type="button"
                    onClick={() => setIsEditingPayoutModal(false)}
                    className="px-3.5 py-2 rounded-lg border border-border text-foreground hover:bg-secondary cursor-pointer font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 rounded-lg bg-foreground text-background font-medium hover:opacity-90 transition-opacity cursor-pointer"
                  >
                    Save settings
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
export default LenderEarnings;
