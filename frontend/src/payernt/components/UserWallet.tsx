import React, { useState } from "react";
import {
  Wallet,
  ArrowUpRight,
  ArrowDownLeft,
  Clock,
  CheckCircle2,
  Building,
  Plus,
  AlertCircle,
  ShieldCheck,
  X,
  ArrowLeft,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { toast } from "sonner";
import { CountUpNumber } from "@/components/common/MicroMotion";
import type { UserWallet, BankAccount } from "../types";

interface UserWalletViewProps {
  wallet: UserWallet;
  onRequestWithdrawal: (amount: number, bankAccountId: string) => boolean;
  onAddBankAccount: (account: Omit<BankAccount, "id" | "userId">) => void;
  onSimulateCredit?: (amount: number, productName: string) => void;
  onResetWalletDemo?: () => void;
  onBack?: () => void;
}

export function UserWalletView({
  wallet,
  onRequestWithdrawal,
  onAddBankAccount,
  onBack,
}: UserWalletViewProps) {
  const [filterTab, setFilterTab] = useState<"all" | "credits" | "withdrawals" | "pending">("all");

  // Withdrawal Modal State
  const [isWithdrawModalOpen, setIsWithdrawModalOpen] = useState(false);
  const [withdrawStep, setWithdrawStep] = useState<"amount" | "bank" | "review">("amount");
  const [withdrawAmountInput, setWithdrawAmountInput] = useState<string>("");
  const [selectedBankId, setSelectedBankId] = useState<string>(
    wallet.bankAccounts.find((b) => b.isPrimary)?.id || wallet.bankAccounts[0]?.id || ""
  );
  const [withdrawError, setWithdrawError] = useState<string | null>(null);

  // Add Bank Modal State
  const [isAddBankModalOpen, setIsAddBankModalOpen] = useState(false);
  const [holderNameInput, setHolderNameInput] = useState("");
  const [bankNameInput, setBankNameInput] = useState("");
  const [accountNumberInput, setAccountNumberInput] = useState("");
  const [confirmAccountInput, setConfirmAccountInput] = useState("");
  const [ifscInput, setIfscInput] = useState("");
  const [bankFormError, setBankFormError] = useState<string | null>(null);

  const selectedBank =
    wallet.bankAccounts.find((b) => b.id === selectedBankId) || wallet.bankAccounts[0];

  const filteredTransactions = wallet.transactions.filter((tx) => {
    if (filterTab === "all") return true;
    if (filterTab === "credits") return tx.type === "CREDIT" || tx.type === "REFUND";
    if (filterTab === "withdrawals") return tx.type === "WITHDRAWAL";
    if (filterTab === "pending")
      return tx.type === "PENDING" || tx.status === "Pending" || tx.status === "Processing";
    return true;
  });

  const handleProceedToBank = (e: React.FormEvent) => {
    e.preventDefault();
    setWithdrawError(null);

    const amount = Number(withdrawAmountInput);
    if (!withdrawAmountInput.trim() || isNaN(amount)) {
      setWithdrawError("Enter a valid numeric amount");
      return;
    }
    if (amount <= 0) {
      setWithdrawError("Withdrawal amount must be greater than zero");
      return;
    }
    if (amount > wallet.availableBalance) {
      setWithdrawError("Insufficient wallet balance");
      return;
    }

    if (wallet.bankAccounts.length === 0) {
      setIsAddBankModalOpen(true);
      return;
    }

    setWithdrawStep("review");
  };

  const handleConfirmWithdrawal = () => {
    const amount = Number(withdrawAmountInput);
    if (!selectedBank) {
      toast.error("Select a valid bank account");
      return;
    }

    const success = onRequestWithdrawal(amount, selectedBank.id);
    if (success) {
      setIsWithdrawModalOpen(false);
      setWithdrawStep("amount");
      setWithdrawAmountInput("");
      setWithdrawError(null);
      toast.success(`Withdrawal request for ₹${amount.toLocaleString("en-IN")} submitted`);
    } else {
      setWithdrawError("Failed to process withdrawal. Check available balance");
    }
  };

  const handleSaveBankAccount = (e: React.FormEvent) => {
    e.preventDefault();
    setBankFormError(null);

    if (!holderNameInput.trim()) {
      setBankFormError("Account holder name is required");
      return;
    }
    if (!bankNameInput.trim()) {
      setBankFormError("Bank name is required");
      return;
    }
    if (!accountNumberInput.trim() || accountNumberInput.length < 8) {
      setBankFormError("Enter a valid bank account number (at least 8 digits)");
      return;
    }
    if (accountNumberInput.trim() !== confirmAccountInput.trim()) {
      setBankFormError("Account numbers do not match");
      return;
    }
    if (!ifscInput.trim() || ifscInput.length < 6) {
      setBankFormError("Enter a valid IFSC code");
      return;
    }

    const masked = `XXXX XXXX ${accountNumberInput.trim().slice(-4)}`;
    onAddBankAccount({
      accountHolderName: holderNameInput.trim(),
      bankName: bankNameInput.trim(),
      maskedAccountNumber: masked,
      ifsc: ifscInput.trim().toUpperCase(),
      isPrimary: wallet.bankAccounts.length === 0,
    });

    setIsAddBankModalOpen(false);
    setHolderNameInput("");
    setBankNameInput("");
    setAccountNumberInput("");
    setConfirmAccountInput("");
    setIfscInput("");
    toast.success("Bank account added");
  };

  const openWithdrawModal = () => {
    setWithdrawError(null);
    setWithdrawStep("amount");
    setWithdrawAmountInput("");
    setIsWithdrawModalOpen(true);
  };

  return (
    <div className="w-full space-y-4 text-left pb-6">
      {onBack && (
        <div>
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card hover:bg-secondary text-xs font-medium text-foreground transition-colors cursor-pointer"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back</span>
          </button>
        </div>
      )}

      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-center gap-2.5">
          <Wallet className="h-5 w-5 text-muted-foreground" />
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">
            Wallet
          </h1>
        </div>

        <button
          type="button"
          onClick={openWithdrawModal}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer"
        >
          <ArrowUpRight className="h-3.5 w-3.5" />
          <span>Withdraw money</span>
        </button>
      </header>

      {/* Primary Balance Banner */}
      <div className="rounded-2xl border border-border bg-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1.5 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-medium text-muted-foreground">
              Paye₹nt wallet
            </span>
            <span className="inline-flex items-center text-[11px] font-mono px-2 py-0.5 rounded-full bg-secondary text-foreground border border-border">
              {wallet.accountId || "PAYERNT_USER_001"}
            </span>
          </div>

          <div className="flex items-baseline gap-2.5 flex-wrap">
            <span className="text-3xl font-semibold text-foreground tracking-tight tabular-nums">
              ₹
              {wallet.availableBalance.toLocaleString("en-IN", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })}
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-[11px] font-medium">
              <CheckCircle2 className="h-3 w-3 shrink-0" />
              <span>Available</span>
            </span>
          </div>

          <p className="text-xs text-muted-foreground">
            Ready for withdrawal to linked bank accounts
          </p>
        </div>

        <button
          type="button"
          onClick={openWithdrawModal}
          className="w-full sm:w-auto px-4 py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer inline-flex items-center justify-center gap-1.5 shrink-0"
        >
          <ArrowUpRight className="h-3.5 w-3.5" />
          <span>Withdraw money</span>
        </button>
      </div>

      {/* 4-Stat Cards (Horizontal Row on Mobile, 4-col Grid on lg+) */}
      <div className="flex gap-3 overflow-x-auto snap-x snap-mandatory pb-1 scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] sm:grid sm:grid-cols-2 lg:grid-cols-4 sm:gap-4 sm:overflow-visible">
        <div className="min-w-[164px] shrink-0 snap-start sm:min-w-0 p-4 rounded-2xl border border-border bg-card space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-muted-foreground">
            <span className="text-xs font-medium truncate">Available balance</span>
            <div className="h-7 w-7 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
              <ArrowDownLeft className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-lg sm:text-xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={wallet.availableBalance} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground truncate">Ready to withdraw</p>
        </div>

        <div className="min-w-[164px] shrink-0 snap-start sm:min-w-0 p-4 rounded-2xl border border-border bg-card space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-muted-foreground">
            <span className="text-xs font-medium truncate">Pending amount</span>
            <div className="h-7 w-7 rounded-lg bg-amber-500/10 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0">
              <Clock className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-lg sm:text-xl font-semibold text-amber-600 dark:text-amber-400 tabular-nums">
            <CountUpNumber value={wallet.pendingBalance} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground truncate">Active rental escrow</p>
        </div>

        <div className="min-w-[164px] shrink-0 snap-start sm:min-w-0 p-4 rounded-2xl border border-border bg-card space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-muted-foreground">
            <span className="text-xs font-medium truncate">Total received</span>
            <div className="h-7 w-7 rounded-lg bg-secondary text-foreground flex items-center justify-center shrink-0">
              <ShieldCheck className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-lg sm:text-xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={wallet.totalReceived} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground truncate">Lifetime earnings</p>
        </div>

        <div className="min-w-[164px] shrink-0 snap-start sm:min-w-0 p-4 rounded-2xl border border-border bg-card space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-muted-foreground">
            <span className="text-xs font-medium truncate">Total withdrawn</span>
            <div className="h-7 w-7 rounded-lg bg-secondary text-muted-foreground flex items-center justify-center shrink-0">
              <ArrowUpRight className="h-3.5 w-3.5" />
            </div>
          </div>
          <div className="text-lg sm:text-xl font-semibold text-foreground tabular-nums">
            <CountUpNumber value={wallet.totalWithdrawn} prefix="₹" />
          </div>
          <p className="text-[11px] text-muted-foreground truncate">Sent to bank accounts</p>
        </div>
      </div>

      {/* Saved Bank Accounts */}
      <div className="rounded-2xl border border-border bg-card p-5 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-medium text-foreground flex items-center gap-2">
              <Building className="h-4 w-4 text-muted-foreground" />
              <span>Saved bank accounts</span>
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Destinations for receiving wallet withdrawal settlements
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setBankFormError(null);
              setIsAddBankModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-secondary text-xs font-medium text-foreground cursor-pointer transition-colors shrink-0"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add bank</span>
          </button>
        </div>

        {wallet.bankAccounts.length === 0 ? (
          <div className="p-6 text-center rounded-xl border border-dashed border-border bg-secondary/20 space-y-2">
            <p className="text-xs text-muted-foreground">No bank accounts added yet</p>
            <button
              type="button"
              onClick={() => setIsAddBankModalOpen(true)}
              className="text-xs text-foreground font-medium hover:underline cursor-pointer"
            >
              Add a bank account
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {wallet.bankAccounts.map((account) => (
              <div
                key={account.id}
                className={`p-4 rounded-xl border ${
                  account.isPrimary
                    ? "border-foreground/30 bg-secondary/30"
                    : "border-border bg-background"
                }`}
              >
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] font-medium text-muted-foreground">
                    {account.isPrimary ? "Primary account" : "Bank account"}
                  </span>
                  <Building className="h-3.5 w-3.5 text-muted-foreground" />
                </div>
                <div className="font-mono text-sm font-semibold text-foreground tabular-nums">
                  {account.maskedAccountNumber}
                </div>
                <div className="text-xs text-muted-foreground mt-1 truncate">
                  {account.bankName}
                </div>
                <div className="text-[11px] text-muted-foreground font-mono mt-0.5">
                  IFSC {account.ifsc}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Transaction History */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-3">
          <h2 className="text-sm font-medium text-foreground">Transaction history</h2>

          <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0">
            {[
              { id: "all", label: "All" },
              { id: "credits", label: "Credits" },
              { id: "withdrawals", label: "Withdrawals" },
              { id: "pending", label: "Pending" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilterTab(tab.id as any)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors cursor-pointer border ${
                  filterTab === tab.id
                    ? "bg-foreground text-background border-foreground"
                    : "bg-card hover:bg-secondary text-muted-foreground hover:text-foreground border-border"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {filteredTransactions.length === 0 ? (
          <div className="p-10 text-center rounded-2xl border border-dashed border-border bg-secondary/20">
            <p className="text-xs text-muted-foreground">
              No transactions found for this filter
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {filteredTransactions.map((tx) => {
              const isCredit = tx.type === "CREDIT" || tx.type === "REFUND";
              const isWithdrawal = tx.type === "WITHDRAWAL";

              return (
                <div
                  key={tx.id}
                  className="p-4 rounded-2xl border border-border bg-card flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:border-foreground/20 transition-colors"
                >
                  <div className="flex items-start gap-3">
                    <div
                      className={`h-9 w-9 rounded-xl flex items-center justify-center shrink-0 ${
                        isCredit
                          ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                          : isWithdrawal
                          ? "bg-secondary text-foreground"
                          : "bg-amber-500/10 text-amber-600 dark:text-amber-400"
                      }`}
                    >
                      {isCredit ? (
                        <ArrowDownLeft className="h-4 w-4" />
                      ) : (
                        <ArrowUpRight className="h-4 w-4" />
                      )}
                    </div>

                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-medium text-foreground">
                          {tx.description}
                        </span>
                        {tx.productName && (
                          <span className="text-[11px] text-muted-foreground bg-secondary px-2 py-0.5 rounded-md">
                            {tx.productName}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 text-[11px] text-muted-foreground mt-1 tabular-nums">
                        <span>
                          {new Date(tx.date).toLocaleDateString("en-IN", {
                            month: "short",
                            day: "numeric",
                            year: "numeric",
                          })}
                        </span>
                        {tx.bankAccountMasked && (
                          <>
                            <span>·</span>
                            <span className="font-mono">{tx.bankAccountMasked}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between sm:justify-end gap-3 sm:text-right">
                    <div className="tabular-nums">
                      <div
                        className={`text-sm font-semibold ${
                          isCredit
                            ? "text-emerald-600 dark:text-emerald-400"
                            : "text-foreground"
                        }`}
                      >
                        {isCredit ? "+" : "-"}₹{tx.amount.toLocaleString("en-IN")}
                      </div>
                      <div className="text-[10px] font-mono text-muted-foreground mt-0.5">
                        {tx.type}
                      </div>
                    </div>

                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                        tx.status === "Completed"
                          ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                          : tx.status === "Processing"
                          ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
                          : "bg-secondary text-muted-foreground border-border"
                      }`}
                    >
                      {tx.status}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Withdrawal Modal */}
      <AnimatePresence>
        {isWithdrawModalOpen && (
          <div className="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.97 }}
              className="bg-card border border-border rounded-2xl max-w-md w-full p-5 space-y-5 shadow-lg text-left"
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div className="flex items-center gap-2.5">
                  <div className="h-8 w-8 rounded-lg bg-foreground text-background flex items-center justify-center text-xs font-semibold">
                    ₹
                  </div>
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">Withdraw money</h3>
                    <p className="text-[11px] text-muted-foreground">
                      Transfer to a linked bank account
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setIsWithdrawModalOpen(false)}
                  className="p-1 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {withdrawStep === "amount" && (
                <form onSubmit={handleProceedToBank} className="space-y-4">
                  <div className="p-3 rounded-xl bg-secondary/40 border border-border flex items-center justify-between text-xs">
                    <span className="text-muted-foreground">Available balance</span>
                    <span className="font-semibold text-foreground font-mono tabular-nums">
                      ₹
                      {wallet.availableBalance.toLocaleString("en-IN", {
                        minimumFractionDigits: 2,
                      })}
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-foreground block">
                      Withdrawal amount (₹)
                    </label>
                    <div className="relative">
                      <span className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground text-sm">
                        ₹
                      </span>
                      <input
                        type="number"
                        min="1"
                        max={wallet.availableBalance}
                        value={withdrawAmountInput}
                        onChange={(e) => {
                          setWithdrawAmountInput(e.target.value);
                          setWithdrawError(null);
                        }}
                        placeholder="e.g. 5000"
                        className="w-full pl-7 pr-3 py-2 rounded-lg border border-border bg-background text-foreground text-sm font-mono tabular-nums focus:ring-2 focus:ring-ring focus:outline-none"
                        autoFocus
                      />
                    </div>
                  </div>

                  {wallet.bankAccounts.length > 0 && (
                    <div className="space-y-1.5">
                      <label className="text-xs font-medium text-foreground block">
                        Destination bank
                      </label>
                      <select
                        value={selectedBankId}
                        onChange={(e) => setSelectedBankId(e.target.value)}
                        className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-ring focus:outline-none cursor-pointer"
                      >
                        {wallet.bankAccounts.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.bankName} ({b.maskedAccountNumber}){" "}
                            {b.isPrimary ? "· Primary" : ""}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {withdrawError && (
                    <div className="p-3 rounded-xl bg-destructive/10 border border-destructive/20 text-destructive text-xs flex items-center gap-2">
                      <AlertCircle className="h-4 w-4 shrink-0" />
                      <span>{withdrawError}</span>
                    </div>
                  )}

                  <div className="flex items-center justify-end gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setIsWithdrawModalOpen(false)}
                      className="px-3.5 py-2 rounded-lg border border-border text-xs font-medium text-muted-foreground hover:bg-secondary cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-4 py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer"
                    >
                      Continue
                    </button>
                  </div>
                </form>
              )}

              {withdrawStep === "review" && (
                <div className="space-y-4">
                  <div className="p-4 rounded-xl border border-border bg-secondary/30 space-y-2 text-xs">
                    <span className="text-[11px] font-medium text-muted-foreground block">
                      Withdrawal summary
                    </span>
                    <div className="flex justify-between py-1 border-b border-border/60">
                      <span className="text-muted-foreground">Amount</span>
                      <span className="font-semibold text-foreground font-mono tabular-nums">
                        ₹
                        {Number(withdrawAmountInput).toLocaleString("en-IN", {
                          minimumFractionDigits: 2,
                        })}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-border/60">
                      <span className="text-muted-foreground">Bank</span>
                      <span className="font-medium text-foreground">
                        {selectedBank?.bankName}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-border/60">
                      <span className="text-muted-foreground">Account</span>
                      <span className="font-mono font-medium text-foreground">
                        {selectedBank?.maskedAccountNumber}
                      </span>
                    </div>
                    <div className="flex justify-between py-1">
                      <span className="text-muted-foreground">Status</span>
                      <span className="text-amber-600 dark:text-amber-400 font-medium">
                        Processing
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setWithdrawStep("amount")}
                      className="px-3.5 py-2 rounded-lg border border-border text-xs font-medium text-muted-foreground hover:bg-secondary cursor-pointer"
                    >
                      Back
                    </button>
                    <button
                      type="button"
                      onClick={handleConfirmWithdrawal}
                      className="px-4 py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer"
                    >
                      Confirm withdrawal
                    </button>
                  </div>
                </div>
              )}
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Add Bank Account Modal */}
      <AnimatePresence>
        {isAddBankModalOpen && (
          <div className="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.97 }}
              className="bg-card border border-border rounded-2xl max-w-md w-full p-5 space-y-4 shadow-lg text-left"
            >
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div className="flex items-center gap-2.5">
                  <Building className="h-4 w-4 text-muted-foreground" />
                  <div>
                    <h3 className="font-semibold text-sm text-foreground">
                      Add bank account
                    </h3>
                    <p className="text-[11px] text-muted-foreground">
                      Withdrawal destination details
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setIsAddBankModalOpen(false)}
                  className="p-1 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <form onSubmit={handleSaveBankAccount} className="space-y-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-foreground block">
                    Account holder name
                  </label>
                  <input
                    type="text"
                    value={holderNameInput}
                    onChange={(e) => setHolderNameInput(e.target.value)}
                    placeholder="e.g. Mohan Bommidi"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-ring focus:outline-none"
                    required
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-foreground block">
                    Bank name
                  </label>
                  <input
                    type="text"
                    value={bankNameInput}
                    onChange={(e) => setBankNameInput(e.target.value)}
                    placeholder="e.g. HDFC Bank"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-ring focus:outline-none"
                    required
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-foreground block">
                    Account number
                  </label>
                  <input
                    type="password"
                    value={accountNumberInput}
                    onChange={(e) => setAccountNumberInput(e.target.value)}
                    placeholder="Enter account number"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs font-mono focus:ring-2 focus:ring-ring focus:outline-none"
                    required
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-foreground block">
                    Confirm account number
                  </label>
                  <input
                    type="text"
                    value={confirmAccountInput}
                    onChange={(e) => setConfirmAccountInput(e.target.value)}
                    placeholder="Re-enter account number"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs font-mono focus:ring-2 focus:ring-ring focus:outline-none"
                    required
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-medium text-foreground block">
                    IFSC code
                  </label>
                  <input
                    type="text"
                    value={ifscInput}
                    onChange={(e) => setIfscInput(e.target.value.toUpperCase())}
                    placeholder="e.g. HDFC0001890"
                    className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs font-mono uppercase focus:ring-2 focus:ring-ring focus:outline-none"
                    required
                  />
                </div>

                {bankFormError && (
                  <div className="p-2.5 rounded-xl bg-destructive/10 border border-destructive/20 text-destructive text-xs flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>{bankFormError}</span>
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsAddBankModalOpen(false)}
                    className="px-3.5 py-2 rounded-lg border border-border text-xs font-medium text-muted-foreground hover:bg-secondary cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="px-4 py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer"
                  >
                    Save bank account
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

export default UserWalletView;
