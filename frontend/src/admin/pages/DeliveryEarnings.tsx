import React, { useState, useEffect, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Banknote,
  Search,
  RefreshCw,
  Clock,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Settings,
  Calculator,
  User,
  FileText,
  ShieldAlert,
  ChevronRight,
  X,
  Calendar,
  Layers,
  CheckSquare,
  Square,
  ArrowRight,
  Filter,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { Modal } from "../components/layout/Modal";
import { isSuperAdminUser } from "../services/deliveryPartners";
import {
  deliveryEarningsService,
  formatPaiseAsINR,
  parseRupeesToPaise,
  DeliveryEarningRow,
  PayoutSettingsItem,
  PartnerTotal,
} from "../services/deliveryEarnings";

export default function DeliveryEarnings() {
  const queryClient = useQueryClient();
  const isSuperAdmin = useMemo(() => isSuperAdminUser(), []);

  // Top Tabs: "ledger" | "partners" | "settings"
  const [activeTab, setActiveTab] = useState<"ledger" | "partners" | "settings">("ledger");

  // Ledger Filter States
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [typeFilter, setTypeFilter] = useState<string>("ALL");
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [partnerFilter, setPartnerFilter] = useState<string>("");

  // Ledger Pagination
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [itemsPerPage, setItemsPerPage] = useState<number>(50);

  // Checkbox Selection for Batch Actions
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  // Dialog States
  const [markPaidDialogOpen, setMarkPaidDialogOpen] = useState<boolean>(false);
  const [paidReference, setPaidReference] = useState<string>("");

  const [voidDialogOpen, setVoidDialogOpen] = useState<boolean>(false);
  const [voidReason, setVoidReason] = useState<string>("");

  // Partner Ledger Drawer
  const [selectedPartnerId, setSelectedPartnerId] = useState<string | null>(null);

  // Settings Edit State
  const [outboundRupees, setOutboundRupees] = useState<string>("");
  const [returnRupees, setReturnRupees] = useState<string>("");

  // Debounce search
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setCurrentPage(1);
    }, 300);
    return () => clearTimeout(handler);
  }, [searchInput]);

  // Clear selection when filters change
  useEffect(() => {
    setSelectedIds([]);
  }, [statusFilter, typeFilter, debouncedSearch, currentPage]);

  // 1. Fetch Settings
  const {
    data: settingsData,
    isLoading: settingsLoading,
    refetch: refetchSettings,
  } = useQuery({
    queryKey: ["admin-delivery-payout-settings"],
    queryFn: () => deliveryEarningsService.getPayoutSettings(),
    staleTime: 30000,
  });

  // Populate settings form when active settings load
  useEffect(() => {
    if (settingsData?.active) {
      setOutboundRupees((settingsData.active.outboundFeePaise / 100).toFixed(2));
      setReturnRupees((settingsData.active.returnFeePaise / 100).toFixed(2));
    }
  }, [settingsData?.active]);

  // 2. Fetch Earnings Summary (Totals)
  const {
    data: summaryData,
    isLoading: summaryLoading,
    refetch: refetchSummary,
  } = useQuery({
    queryKey: ["admin-delivery-earnings-summary"],
    queryFn: () => deliveryEarningsService.getEarningsSummary(),
    staleTime: 15000,
  });

  // 3. Fetch Earnings Ledger
  const {
    data: listData,
    isLoading: listLoading,
    isFetching: listFetching,
    isError: listError,
    refetch: refetchList,
  } = useQuery({
    queryKey: [
      "admin-delivery-earnings-list",
      currentPage,
      itemsPerPage,
      statusFilter,
      typeFilter,
      debouncedSearch,
      partnerFilter,
    ],
    queryFn: () =>
      deliveryEarningsService.listEarnings({
        limit: itemsPerPage,
        offset: (currentPage - 1) * itemsPerPage,
        status: statusFilter,
        delivery_type: typeFilter,
        q: debouncedSearch || undefined,
        partner_id: partnerFilter || undefined,
      }),
    staleTime: 15000,
  });

  // 4. Partner Ledger Query (When Drawer is Open)
  const {
    data: partnerLedgerData,
    isLoading: partnerLedgerLoading,
  } = useQuery({
    queryKey: ["admin-delivery-partner-ledger", selectedPartnerId],
    queryFn: () => deliveryEarningsService.getPartnerLedger(selectedPartnerId!, 50, 0),
    enabled: !!selectedPartnerId,
    staleTime: 15000,
  });

  const earnings = listData?.earnings || [];
  const totalCount = listData?.total || 0;
  const totalPages = Math.ceil(totalCount / itemsPerPage) || 1;

  // Accrue Mutation (Superadmin only)
  const accrueMutation = useMutation({
    mutationFn: () => deliveryEarningsService.accrueEarnings(),
    onSuccess: (res) => {
      toast.success(res.message || `${res.created_count} new earning row(s) created.`);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-list"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to calculate earnings.";
      toast.error(msg);
    },
  });

  // Update Settings Mutation (Superadmin only)
  const updateSettingsMutation = useMutation({
    mutationFn: (payload: { outbound_fee_paise: number; return_fee_paise: number }) =>
      deliveryEarningsService.updatePayoutSettings(payload),
    onSuccess: () => {
      toast.success("Payout rates updated successfully.");
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-payout-settings"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to update payout rates.";
      toast.error(msg);
    },
  });

  // Batch Approve Mutation
  const approveMutation = useMutation({
    mutationFn: (ids: string[]) => deliveryEarningsService.approveEarnings(ids),
    onSuccess: (res) => {
      toast.success(`${res.updated_count} earning row(s) approved.`);
      setSelectedIds([]);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-list"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to approve earnings.";
      toast.error(msg);
    },
  });

  // Batch Mark Paid Mutation (Superadmin only)
  const markPaidMutation = useMutation({
    mutationFn: ({ ids, ref }: { ids: string[]; ref: string }) =>
      deliveryEarningsService.markPaid(ids, ref),
    onSuccess: (res) => {
      toast.success(`${res.updated_count} earning row(s) marked as paid.`);
      setMarkPaidDialogOpen(false);
      setPaidReference("");
      setSelectedIds([]);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-list"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to mark earnings as paid.";
      toast.error(msg);
    },
  });

  // Batch Void Mutation (Superadmin only)
  const voidMutation = useMutation({
    mutationFn: ({ ids, reason }: { ids: string[]; reason: string }) =>
      deliveryEarningsService.voidEarnings(ids, reason),
    onSuccess: (res) => {
      toast.success(`${res.updated_count} earning row(s) voided.`);
      setVoidDialogOpen(false);
      setVoidReason("");
      setSelectedIds([]);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-earnings-list"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to void earnings.";
      toast.error(msg);
    },
  });

  // Handle Settings Save (String parsing to integer paise, max 2 decimals, no float math)
  const handleSaveSettings = (e: React.FormEvent) => {
    e.preventDefault();
    const maxFee = settingsData?.maxFeePaise;
    const outPaise = parseRupeesToPaise(outboundRupees, maxFee);
    const retPaise = parseRupeesToPaise(returnRupees, maxFee);

    if (outPaise === null) {
      toast.error(
        `Invalid outbound fee. Must be a positive number with max 2 decimal places${
          maxFee ? ` (up to ${formatPaiseAsINR(maxFee)})` : ""
        }.`
      );
      return;
    }
    if (retPaise === null) {
      toast.error(
        `Invalid return pickup fee. Must be a positive number with max 2 decimal places${
          maxFee ? ` (up to ${formatPaiseAsINR(maxFee)})` : ""
        }.`
      );
      return;
    }

    updateSettingsMutation.mutate({
      outbound_fee_paise: outPaise,
      return_fee_paise: retPaise,
    });
  };

  // Checkbox helpers
  const handleSelectAllOnPage = () => {
    if (selectedIds.length === earnings.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(earnings.map((e) => e.id));
    }
  };

  const handleToggleSelect = (id: string) => {
    if (selectedIds.includes(id)) {
      setSelectedIds(selectedIds.filter((item) => item !== id));
    } else {
      setSelectedIds([...selectedIds, id]);
    }
  };

  // Render Status Badge
  const renderStatusBadge = (status: string) => {
    const s = (status || "").toUpperCase();
    if (s === "PENDING") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/10 text-amber-500 border border-amber-500/20">
          <Clock className="h-3 w-3" /> PENDING
        </span>
      );
    }
    if (s === "APPROVED") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/10 text-blue-500 border border-blue-500/20">
          <CheckCircle2 className="h-3 w-3" /> APPROVED
        </span>
      );
    }
    if (s === "PAID") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
          <CheckCircle2 className="h-3 w-3" /> PAID
        </span>
      );
    }
    if (s === "VOID") {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-neutral-500/10 text-neutral-400 border border-neutral-500/20 line-through">
          VOID
        </span>
      );
    }
    return <span className="text-xs text-[var(--admin-text-muted)]">{status}</span>;
  };

  // Table Columns
  const columns: Column<DeliveryEarningRow>[] = [
    {
      header: (
        <div className="flex items-center">
          <button
            onClick={handleSelectAllOnPage}
            className="p-1 hover:text-primary transition-colors cursor-pointer"
          >
            {selectedIds.length > 0 && selectedIds.length === earnings.length ? (
              <CheckSquare className="h-4 w-4 text-primary" />
            ) : (
              <Square className="h-4 w-4 text-[var(--admin-text-muted)]" />
            )}
          </button>
        </div>
      ),
      key: "select",
      render: (row) => (
        <button
          onClick={(e) => {
            e.stopPropagation();
            handleToggleSelect(row.id);
          }}
          className="p-1 hover:text-primary transition-colors cursor-pointer"
        >
          {selectedIds.includes(row.id) ? (
            <CheckSquare className="h-4 w-4 text-primary" />
          ) : (
            <Square className="h-4 w-4 text-[var(--admin-text-muted)]" />
          )}
        </button>
      ),
    },
    {
      header: "Earning ID",
      key: "id",
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-[var(--admin-text)]">
          {row.id}
        </span>
      ),
    },
    {
      header: "Partner",
      key: "partner_id",
      render: (row) => (
        <div>
          <button
            onClick={(e) => {
              e.stopPropagation();
              setSelectedPartnerId(row.partnerId);
            }}
            className="text-xs font-medium text-primary hover:underline block text-left"
          >
            {row.partnerName || row.partnerId}
          </button>
          <span className="font-mono text-[10px] text-[var(--admin-text-muted)]">
            {row.partnerId}
          </span>
        </div>
      ),
    },
    {
      header: "Delivery",
      key: "delivery_id",
      render: (row) => (
        <div>
          <span className="font-mono text-xs text-[var(--admin-text)] block">
            {row.deliveryId}
          </span>
          <span className="text-[10px] text-[var(--admin-text-muted)] font-semibold">
            {row.deliveryType}
          </span>
        </div>
      ),
    },
    {
      header: "Amount",
      key: "amount_paise",
      render: (row) => (
        <span className="font-mono text-xs font-bold text-[var(--admin-text)]">
          {formatPaiseAsINR(row.amountPaise)}
        </span>
      ),
    },
    {
      header: "Status",
      key: "status",
      render: (row) => renderStatusBadge(row.status),
    },
    {
      header: "Accrued Date",
      key: "accrued_at",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-muted)]">
          {row.accruedAt ? new Date(row.accruedAt).toLocaleDateString() : "-"}
        </span>
      ),
    },
    {
      header: "Details / Ref",
      key: "ref",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-secondary)] truncate max-w-[150px] block font-mono text-[11px]">
          {row.paidReference || row.voidReason || "-"}
        </span>
      ),
    },
  ];

  // Partner Summary Table Columns
  const partnerColumns: Column<PartnerTotal>[] = [
    {
      header: "Partner Name",
      key: "partnerName",
      render: (row) => (
        <span className="text-xs font-medium text-[var(--admin-text)]">
          {row.partnerName}
        </span>
      ),
    },
    {
      header: "Partner ID",
      key: "partnerId",
      render: (row) => (
        <span className="font-mono text-xs text-[var(--admin-text-secondary)]">
          {row.partnerId}
        </span>
      ),
    },
    {
      header: "Completed Deliveries",
      key: "count",
      render: (row) => (
        <span className="font-mono text-xs text-[var(--admin-text)]">
          {row.count}
        </span>
      ),
    },
    {
      header: "Pending (₹)",
      key: "pendingPaise",
      render: (row) => (
        <span className="font-mono text-xs text-amber-500 font-semibold">
          {formatPaiseAsINR(row.pendingPaise)}
        </span>
      ),
    },
    {
      header: "Approved (₹)",
      key: "approvedPaise",
      render: (row) => (
        <span className="font-mono text-xs text-blue-500 font-semibold">
          {formatPaiseAsINR(row.approvedPaise)}
        </span>
      ),
    },
    {
      header: "Paid (₹)",
      key: "paidPaise",
      render: (row) => (
        <span className="font-mono text-xs text-emerald-500 font-bold">
          {formatPaiseAsINR(row.paidPaise)}
        </span>
      ),
    },
    {
      header: "Action",
      key: "action",
      render: (row) => (
        <button
          onClick={() => setSelectedPartnerId(row.partnerId)}
          className="px-2.5 py-1 rounded-md bg-[var(--admin-elevated)] hover:bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] transition-colors cursor-pointer inline-flex items-center gap-1"
        >
          View Ledger <ChevronRight className="h-3 w-3" />
        </button>
      ),
    },
  ];

  // Summary Card Totals
  const pendingTotalPaise = summaryData?.totals_by_status?.PENDING?.total_paise ?? 0;
  const approvedTotalPaise = summaryData?.totals_by_status?.APPROVED?.total_paise ?? 0;
  const paidTotalPaise = summaryData?.totals_by_status?.PAID?.total_paise ?? 0;

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      {/* Prominent Disclaimer Banner */}
      <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 text-xs flex items-center justify-between gap-3 shadow-xs">
        <div className="flex items-center gap-2.5">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span className="font-semibold">
            Payouts are recorded manually. No money is transferred.
          </span>
        </div>
        <span className="text-[11px] text-[var(--admin-text-muted)] hidden sm:inline">
          Ledger records only internal fleet settlement state
        </span>
      </div>

      {/* Payout Rates Not Configured Banner */}
      {settingsData && !settingsData.configured && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-destructive text-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-sm">Payout rates not configured</p>
              <p className="mt-0.5 leading-relaxed text-[var(--admin-text-secondary)]">
                Delivery fees must be configured before earnings can be accrued. Go to the Settings tab to set current delivery compensation rates.
              </p>
            </div>
          </div>
          {isSuperAdmin && (
            <button
              onClick={() => setActiveTab("settings")}
              className="px-3.5 py-2 rounded-lg bg-destructive text-destructive-foreground text-xs font-bold hover:opacity-90 transition-opacity cursor-pointer shrink-0"
            >
              Configure Rates
            </button>
          )}
        </div>
      )}

      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-primary/10 border border-primary/20 text-primary">
              <Banknote className="h-5 w-5" />
            </div>
            <h1 className="text-2xl font-bold text-[var(--admin-text)] tracking-tight">
              Delivery Fleet Earnings
            </h1>
          </div>
          <p className="text-sm text-[var(--admin-text-secondary)] mt-1">
            Track partner compensation per delivery, approve payouts, and manage settlement ledgers.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* Calculate Earnings Button (Superadmin only) */}
          {isSuperAdmin && (
            <button
              onClick={() => accrueMutation.mutate()}
              disabled={accrueMutation.isPending || !settingsData?.configured}
              title={!settingsData?.configured ? "Configure payout rates first" : "Accrue earnings for completed deliveries"}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-bold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
            >
              <Calculator className={cn("h-3.5 w-3.5", accrueMutation.isPending && "animate-spin")} />
              {accrueMutation.isPending ? "Calculating..." : "Calculate Earnings"}
            </button>
          )}

          <button
            onClick={() => {
              refetchSettings();
              refetchSummary();
              refetchList();
            }}
            disabled={listFetching}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] hover:bg-[var(--admin-elevated)] text-[var(--admin-text)] text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", listFetching && "animate-spin")} />
            Refresh
          </button>
        </div>
      </div>

      {/* Top Total Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Pending Approval</span>
            <Clock className="h-4 w-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2 font-mono">
            {summaryLoading ? "..." : formatPaiseAsINR(pendingTotalPaise)}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            {summaryData?.totals_by_status?.PENDING?.count ?? 0} deliveries accrued
          </div>
        </div>

        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Approved (Awaiting Payout)</span>
            <CheckCircle2 className="h-4 w-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2 font-mono">
            {summaryLoading ? "..." : formatPaiseAsINR(approvedTotalPaise)}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            {summaryData?.totals_by_status?.APPROVED?.count ?? 0} deliveries approved
          </div>
        </div>

        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Paid Out</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2 font-mono">
            {summaryLoading ? "..." : formatPaiseAsINR(paidTotalPaise)}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            {summaryData?.totals_by_status?.PAID?.count ?? 0} deliveries settled
          </div>
        </div>
      </div>

      {/* Main Tabs Navigation */}
      <div className="border-b border-[var(--admin-border)] flex items-center gap-2">
        <button
          onClick={() => setActiveTab("ledger")}
          className={cn(
            "px-4 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer flex items-center gap-1.5",
            activeTab === "ledger"
              ? "border-primary text-primary"
              : "border-transparent text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
          )}
        >
          <Layers className="h-3.5 w-3.5" />
          Earnings Ledger
        </button>

        <button
          onClick={() => setActiveTab("partners")}
          className={cn(
            "px-4 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer flex items-center gap-1.5",
            activeTab === "partners"
              ? "border-primary text-primary"
              : "border-transparent text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
          )}
        >
          <User className="h-3.5 w-3.5" />
          By Partner
        </button>

        <button
          onClick={() => setActiveTab("settings")}
          className={cn(
            "px-4 py-2 text-xs font-semibold border-b-2 transition-colors cursor-pointer flex items-center gap-1.5",
            activeTab === "settings"
              ? "border-primary text-primary"
              : "border-transparent text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
          )}
        >
          <Settings className="h-3.5 w-3.5" />
          Payout Rates & Settings
        </button>
      </div>

      {/* TAB 1: LEDGER */}
      {activeTab === "ledger" && (
        <div className="space-y-4">
          {/* Filter Bar & Batch Actions */}
          <div className="space-y-3 bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              {/* Status Chips */}
              <div className="flex flex-wrap items-center gap-1.5">
                {["ALL", "PENDING", "APPROVED", "PAID", "VOID"].map((st) => (
                  <button
                    key={st}
                    onClick={() => {
                      setStatusFilter(st);
                      setCurrentPage(1);
                    }}
                    className={cn(
                      "px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer",
                      statusFilter === st
                        ? "bg-primary text-primary-foreground font-semibold"
                        : "bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
                    )}
                  >
                    {st === "ALL" ? "All Statuses" : st}
                  </button>
                ))}
              </div>

              {/* Search */}
              <div className="relative w-full sm:w-72">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--admin-text-muted)]" />
                <input
                  type="text"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search Partner ID or Delivery ID..."
                  className="w-full h-9 pl-8 pr-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-primary transition-colors"
                />
              </div>
            </div>

            {/* Delivery Type Filter & Active Partner Filter */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[var(--admin-border)] text-xs">
              <div className="flex items-center gap-2">
                <span className="text-[var(--admin-text-muted)] text-[11px]">Type:</span>
                {["ALL", "OUTBOUND", "RETURN"].map((t) => (
                  <button
                    key={t}
                    onClick={() => {
                      setTypeFilter(t);
                      setCurrentPage(1);
                    }}
                    className={cn(
                      "px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors cursor-pointer",
                      typeFilter === t
                        ? "bg-[var(--admin-elevated)] text-primary font-bold border border-primary/30"
                        : "text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
                    )}
                  >
                    {t}
                  </button>
                ))}

                {partnerFilter && (
                  <div className="flex items-center gap-1.5 ml-3 px-2 py-0.5 rounded-md bg-primary/10 border border-primary/20 text-primary text-[11px]">
                    <span>Partner: {partnerFilter}</span>
                    <button
                      onClick={() => setPartnerFilter("")}
                      className="hover:opacity-70 cursor-pointer"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>

              {/* Batch Action Buttons (Active when checkboxes selected) */}
              {selectedIds.length > 0 && (
                <div className="flex items-center gap-2 animate-in fade-in">
                  <span className="text-[11px] font-semibold text-[var(--admin-text-secondary)]">
                    {selectedIds.length} selected
                  </span>

                  {/* Approve (Any Admin) */}
                  <button
                    onClick={() => approveMutation.mutate(selectedIds)}
                    disabled={approveMutation.isPending}
                    className="px-2.5 py-1 rounded-md bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 transition-colors cursor-pointer disabled:opacity-50"
                  >
                    {approveMutation.isPending ? "Approving..." : "Approve Selected"}
                  </button>

                  {/* Mark Paid (Superadmin only) */}
                  {isSuperAdmin && (
                    <button
                      onClick={() => setMarkPaidDialogOpen(true)}
                      className="px-2.5 py-1 rounded-md bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-colors cursor-pointer"
                    >
                      Mark Paid
                    </button>
                  )}

                  {/* Void (Superadmin only) */}
                  {isSuperAdmin && (
                    <button
                      onClick={() => setVoidDialogOpen(true)}
                      className="px-2.5 py-1 rounded-md bg-destructive/10 text-destructive border border-destructive/20 hover:bg-destructive/20 text-xs font-semibold transition-colors cursor-pointer"
                    >
                      Void
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Ledger Table */}
          <div className="bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)] shadow-xs overflow-hidden">
            {listLoading ? (
              <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] flex flex-col items-center justify-center gap-2">
                <RefreshCw className="h-6 w-6 animate-spin text-primary" />
                Loading earnings ledger...
              </div>
            ) : listError ? (
              <div className="p-12 text-center text-xs text-destructive space-y-3">
                <p>Failed to load earnings records.</p>
                <button
                  onClick={() => refetchList()}
                  className="px-3 py-1.5 rounded-md bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text)] hover:bg-[var(--admin-card)] text-xs font-medium cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : earnings.length === 0 ? (
              <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] space-y-2">
                <Banknote className="h-8 w-8 mx-auto opacity-50" />
                <p className="font-semibold text-sm text-[var(--admin-text)]">No earnings records found</p>
                <p className="text-[var(--admin-text-secondary)]">
                  {isSuperAdmin
                    ? 'Click "Calculate Earnings" above to process completed deliveries.'
                    : "No completed delivery earnings have been accrued yet."}
                </p>
              </div>
            ) : (
              <>
                <Table
                  data={earnings}
                  columns={columns}
                  keyField="id"
                  onRowClick={(row: DeliveryEarningRow) => setSelectedPartnerId(row.partnerId)}
                />
                <div className="p-4 border-t border-[var(--admin-border)]">
                  <Pagination
                    currentPage={currentPage}
                    totalPages={totalPages}
                    itemsPerPage={itemsPerPage}
                    totalItems={totalCount}
                    onPageChange={setCurrentPage}
                    onItemsPerPageChange={(num) => {
                      setItemsPerPage(num);
                      setCurrentPage(1);
                    }}
                  />
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: BY PARTNER */}
      {activeTab === "partners" && (
        <div className="bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)] shadow-xs overflow-hidden">
          {summaryLoading ? (
            <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] flex flex-col items-center justify-center gap-2">
              <RefreshCw className="h-6 w-6 animate-spin text-primary" />
              Loading partner totals...
            </div>
          ) : !summaryData?.per_partner || summaryData.per_partner.length === 0 ? (
            <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] space-y-2">
              <User className="h-8 w-8 mx-auto opacity-50" />
              <p className="font-semibold text-sm text-[var(--admin-text)]">No partner earnings yet</p>
              <p className="text-[var(--admin-text-secondary)]">Partner totals will appear after deliveries are completed and accrued.</p>
            </div>
          ) : (
            <Table
              data={summaryData.per_partner}
              columns={partnerColumns}
              keyField="partnerId"
              onRowClick={(row: PartnerTotal) => setSelectedPartnerId(row.partnerId)}
            />
          )}
        </div>
      )}

      {/* TAB 3: SETTINGS & HISTORICAL RATES */}
      {activeTab === "settings" && (
        <div className="space-y-6 max-w-3xl">
          {/* Active Rates Form */}
          <div className="p-6 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] shadow-xs space-y-5">
            <div>
              <h2 className="text-base font-bold text-[var(--admin-text)]">
                Active Delivery Compensation Rates
              </h2>
              <p className="text-xs text-[var(--admin-text-secondary)] mt-0.5">
                Set the fixed rate paid to delivery partners per completed delivery. Currency is strictly INR.
              </p>
            </div>

            <form onSubmit={handleSaveSettings} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-[var(--admin-text)] mb-1">
                    Outbound Delivery Fee (₹)
                  </label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-bold text-[var(--admin-text-muted)]">
                      ₹
                    </span>
                    <input
                      type="number"
                      step="0.01"
                      min="1"
                      disabled={!isSuperAdmin || updateSettingsMutation.isPending}
                      value={outboundRupees}
                      onChange={(e) => setOutboundRupees(e.target.value)}
                      placeholder="e.g. 50.00"
                      className="w-full h-10 pl-7 pr-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs font-mono font-bold text-[var(--admin-text)] focus:outline-hidden focus:border-primary disabled:opacity-50"
                      required
                    />
                  </div>
                  <span className="text-[10px] text-[var(--admin-text-muted)] mt-1 block">
                    Fee credited upon DELIVERED status
                  </span>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-[var(--admin-text)] mb-1">
                    Return Pickup Delivery Fee (₹)
                  </label>
                  <div className="relative">
                    <span className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-bold text-[var(--admin-text-muted)]">
                      ₹
                    </span>
                    <input
                      type="number"
                      step="0.01"
                      min="1"
                      disabled={!isSuperAdmin || updateSettingsMutation.isPending}
                      value={returnRupees}
                      onChange={(e) => setReturnRupees(e.target.value)}
                      placeholder="e.g. 40.00"
                      className="w-full h-10 pl-7 pr-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs font-mono font-bold text-[var(--admin-text)] focus:outline-hidden focus:border-primary disabled:opacity-50"
                      required
                    />
                  </div>
                  <span className="text-[10px] text-[var(--admin-text-muted)] mt-1 block">
                    Fee credited upon RETURN_COMPLETED status
                  </span>
                </div>
              </div>

              {isSuperAdmin ? (
                <div className="pt-2 flex items-center justify-end">
                  <button
                    type="submit"
                    disabled={updateSettingsMutation.isPending}
                    className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-bold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
                  >
                    {updateSettingsMutation.isPending ? "Saving..." : "Save Payout Rates"}
                  </button>
                </div>
              ) : (
                <p className="text-[11px] text-amber-500 font-medium">
                  Superadmin role required to modify delivery compensation rates.
                </p>
              )}
            </form>
          </div>

          {/* Settings Audit / History Table */}
          <div className="p-6 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] shadow-xs space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--admin-text-secondary)]">
              Rate History & Audit Log
            </h3>
            {settingsData?.settings && settingsData.settings.length > 0 ? (
              <div className="divide-y divide-[var(--admin-border)] border border-[var(--admin-border)] rounded-lg overflow-hidden text-xs">
                {settingsData.settings.map((s) => (
                  <div
                    key={s.id}
                    className="p-3 bg-[var(--admin-elevated)] flex items-center justify-between"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-[var(--admin-text)] font-mono">
                          Outbound: {formatPaiseAsINR(s.outboundFeePaise)} • Return: {formatPaiseAsINR(s.returnFeePaise)}
                        </span>
                        {s.isActive && (
                          <span className="px-1.5 py-0.2 rounded text-[10px] bg-emerald-500/10 text-emerald-500 font-bold border border-emerald-500/20">
                            ACTIVE
                          </span>
                        )}
                      </div>
                      <span className="text-[10px] text-[var(--admin-text-muted)]">
                        Configured by {s.createdBy || "System"} on {new Date(s.createdAt).toLocaleString()}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[var(--admin-text-muted)]">No historical settings recorded.</p>
            )}
          </div>
        </div>
      )}

      {/* PARTNER LEDGER DRAWER */}
      {selectedPartnerId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs transition-opacity animate-in fade-in">
          <div className="w-full max-w-xl bg-[var(--admin-card)] border-l border-[var(--admin-border)] h-full flex flex-col shadow-2xl overflow-hidden animate-in slide-in-from-right duration-200">
            {/* Drawer Header */}
            <div className="p-5 border-b border-[var(--admin-border)] flex items-center justify-between shrink-0 bg-[var(--admin-elevated)]">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary font-bold">
                  <User className="h-4 w-4" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--admin-text)] leading-tight">
                    Partner Settlement Ledger
                  </h2>
                  <span className="font-mono text-xs text-[var(--admin-text-secondary)]">
                    {selectedPartnerId}
                  </span>
                </div>
              </div>

              <button
                onClick={() => setSelectedPartnerId(null)}
                className="p-1.5 rounded-lg hover:bg-[var(--admin-card)] text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {partnerLedgerLoading ? (
                <div className="py-20 text-center text-xs text-[var(--admin-text-muted)] flex flex-col items-center justify-center gap-2">
                  <RefreshCw className="h-6 w-6 animate-spin text-primary" />
                  Loading partner ledger...
                </div>
              ) : !partnerLedgerData?.earnings || partnerLedgerData.earnings.length === 0 ? (
                <div className="py-20 text-center text-xs text-[var(--admin-text-muted)]">
                  No earning entries recorded for this partner.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {partnerLedgerData.earnings.map((e) => (
                    <div
                      key={e.id}
                      className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)] text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-[var(--admin-text)]">{e.id}</span>
                        {renderStatusBadge(e.status)}
                      </div>
                      <div className="flex items-center justify-between text-[var(--admin-text-secondary)]">
                        <span>Delivery: <strong className="font-mono">{e.deliveryId}</strong> ({e.deliveryType})</span>
                        <span className="font-mono font-bold text-sm text-[var(--admin-text)]">
                          {formatPaiseAsINR(e.amountPaise)}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-[var(--admin-text-muted)] pt-1 border-t border-[var(--admin-border)]">
                        <span>Accrued: {new Date(e.accruedAt).toLocaleString()}</span>
                        {e.paidReference && <span>Ref: {e.paidReference}</span>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Drawer Footer */}
            <div className="p-4 border-t border-[var(--admin-border)] shrink-0 bg-[var(--admin-elevated)] flex justify-between items-center">
              <button
                onClick={() => {
                  setPartnerFilter(selectedPartnerId);
                  setActiveTab("ledger");
                  setSelectedPartnerId(null);
                }}
                className="text-xs text-primary font-semibold hover:underline inline-flex items-center gap-1 cursor-pointer"
              >
                Filter main ledger by this partner <ArrowRight className="h-3 w-3" />
              </button>

              <button
                onClick={() => setSelectedPartnerId(null)}
                className="px-3.5 py-1.5 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MARK PAID MODAL (Superadmin only) */}
      {markPaidDialogOpen && (
        <Modal
          isOpen={markPaidDialogOpen}
          onClose={() => setMarkPaidDialogOpen(false)}
          title="Mark Earnings as Paid"
          size="md"
        >
          <div className="p-6 space-y-4 text-xs">
            <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Manual Settlement Record</p>
                <p className="mt-0.5">
                  Marking {selectedIds.length} approved earning rows as PAID. Ensure actual funds have been transferred through your offline payment pipeline before confirming.
                </p>
              </div>
            </div>

            <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-500">
              <strong>Warning:</strong> Do not type personal details, bank numbers, or PII into the payment reference.
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Payment Reference / Transaction ID (Required, No PII)
              </label>
              <input
                type="text"
                maxLength={100}
                value={paidReference}
                onChange={(e) => setPaidReference(e.target.value)}
                placeholder="e.g. BANK-BATCH-20261130-01"
                className="w-full h-9 px-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] font-mono text-xs text-[var(--admin-text)] focus:outline-hidden focus:border-primary"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={() => setMarkPaidDialogOpen(false)}
                disabled={markPaidMutation.isPending}
                className="px-3.5 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={() =>
                  markPaidMutation.mutate({ ids: selectedIds, ref: paidReference })
                }
                disabled={markPaidMutation.isPending || !paidReference.trim()}
                className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 transition-colors cursor-pointer disabled:opacity-50"
              >
                {markPaidMutation.isPending ? "Processing..." : "Confirm Settlement"}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* VOID MODAL (Superadmin only) */}
      {voidDialogOpen && (
        <Modal
          isOpen={voidDialogOpen}
          onClose={() => setVoidDialogOpen(false)}
          title="Void Selected Earnings"
          size="md"
        >
          <div className="p-6 space-y-4 text-xs">
            <div className="p-3 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Permanent Void Action</p>
                <p className="mt-0.5">
                  Voiding {selectedIds.length} rows will permanently cancel their compensation. Voided rows cannot be approved or paid.
                </p>
              </div>
            </div>

            <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-500">
              <strong>Warning:</strong> Do not type personal details or PII into the void reason.
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Void Reason (Required, No PII)
              </label>
              <textarea
                rows={3}
                maxLength={255}
                value={voidReason}
                onChange={(e) => setVoidReason(e.target.value)}
                placeholder="e.g. Duplicate delivery entry or cancelled order discrepancy."
                className="w-full p-2.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-destructive resize-none"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={() => setVoidDialogOpen(false)}
                disabled={voidMutation.isPending}
                className="px-3.5 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={() =>
                  voidMutation.mutate({ ids: selectedIds, reason: voidReason })
                }
                disabled={voidMutation.isPending || !voidReason.trim()}
                className="px-4 py-2 rounded-lg bg-destructive text-destructive-foreground text-xs font-bold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
              >
                {voidMutation.isPending ? "Voiding..." : "Confirm Void"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
