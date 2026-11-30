import React, { useState, useEffect, useMemo, useCallback } from "react";
import { useSearch } from "@tanstack/react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ShieldCheck,
  Search,
  RefreshCw,
  Eye,
  CheckCircle2,
  XCircle,
  Clock,
  ShieldAlert,
  AlertTriangle,
  X,
  Copy,
  Check,
  ChevronLeft,
  ChevronRight,
  FileText,
  User,
  Phone,
  Truck,
  CreditCard,
  Building,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { Modal } from "../components/layout/Modal";
import {
  deliveryKycService,
  KYC_REJECTION_REASONS,
  KycRejectionReasonCode,
  DeliveryPartnerListItem,
  DeliveryPartnerDetail,
  DeliveryPartnerDocument,
} from "../services/deliveryKyc";

function formatWaitingTime(isoString: string | null | undefined): string {
  if (!isoString) return "-";
  const diffMs = Date.now() - new Date(isoString).getTime();
  if (diffMs < 0) return "Just now";
  const hours = Math.floor(diffMs / (1000 * 60 * 60));
  if (hours < 1) return "< 1 hr";
  if (hours < 24) return `${hours} hr${hours === 1 ? "" : "s"}`;
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? "" : "s"}`;
}

export default function DeliveryKyc() {
  const queryClient = useQueryClient();

  // Active Tab: PENDING (default), APPROVED, REJECTED
  const [activeTab, setActiveTab] = useState<"PENDING" | "APPROVED" | "REJECTED">("PENDING");
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");

  // Pagination
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [itemsPerPage, setItemsPerPage] = useState<number>(20);

  // Review Drawer State
  const [selectedPartnerId, setSelectedPartnerId] = useState<string | null>(null);

  // Document Blob Preview
  const [previewDoc, setPreviewDoc] = useState<{
    doc: DeliveryPartnerDocument;
    blobUrl: string;
  } | null>(null);
  const [previewLoading, setPreviewLoading] = useState<boolean>(false);

  // Approve State
  const [approveDialogOpen, setApproveDialogOpen] = useState<boolean>(false);

  // One-time Setup Token (Held ONLY in local state, cleared on close)
  const [oneTimeSetupToken, setOneTimeSetupToken] = useState<string | null>(null);
  const [tokenCopied, setTokenCopied] = useState<boolean>(false);

  // Reject State
  const [rejectDialogOpen, setRejectDialogOpen] = useState<boolean>(false);
  const [rejectReasonCode, setRejectReasonCode] = useState<KycRejectionReasonCode>("blurry_or_unreadable_photo");
  const [rejectNote, setRejectNote] = useState<string>("");

  // Read partnerId through router search (validated by route validateSearch)
  const routerSearch = useSearch({ strict: false }) as { partnerId?: string };
  const searchPartnerId = routerSearch?.partnerId;

  useEffect(() => {
    if (searchPartnerId && /^[A-Za-z0-9_-]{1,64}$/.test(searchPartnerId)) {
      setSelectedPartnerId(searchPartnerId);
    }
  }, [searchPartnerId]);

  // Search debounce
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setCurrentPage(1);
    }, 300);
    return () => clearTimeout(handler);
  }, [searchInput]);

  // Tab change
  const handleTabChange = (tab: "PENDING" | "APPROVED" | "REJECTED") => {
    setActiveTab(tab);
    setCurrentPage(1);
  };

  // 1. Fetch Summary
  const { data: summaryData, isLoading: summaryLoading, refetch: refetchSummary } = useQuery({
    queryKey: ["admin-kyc-summary"],
    queryFn: () => deliveryKycService.getKycSummary(),
    staleTime: 30000,
  });

  // Map activeTab to backend kyc_status filter
  // Backend statuses: SUBMITTED, APPROVED, REJECTED
  const currentKycStatusFilter = useMemo(() => {
    if (activeTab === "PENDING") return "SUBMITTED";
    if (activeTab === "APPROVED") return "APPROVED";
    return "REJECTED";
  }, [activeTab]);

  // 2. Fetch Queue List
  const {
    data: listData,
    isLoading: listLoading,
    isFetching: listFetching,
    isError: listError,
    refetch: refetchList,
  } = useQuery({
    queryKey: ["admin-kyc-list", currentKycStatusFilter, currentPage, itemsPerPage, debouncedSearch],
    queryFn: () =>
      deliveryKycService.listKycApplications({
        kyc_status: currentKycStatusFilter,
        offset: (currentPage - 1) * itemsPerPage,
        limit: itemsPerPage,
        q: debouncedSearch || undefined,
      }),
    staleTime: 15000,
  });

  const partners = listData?.data || [];
  const totalCount = listData?.total || 0;
  const totalPages = Math.ceil(totalCount / itemsPerPage) || 1;

  // 3. Partner Detail Query (Fetched ONCE per drawer open, no focus refetch because view writes audit log)
  const {
    data: detailData,
    isLoading: detailLoading,
    isError: detailError,
  } = useQuery({
    queryKey: ["admin-delivery-partner-detail", selectedPartnerId],
    queryFn: () => deliveryKycService.getPartnerDetail(selectedPartnerId!),
    enabled: !!selectedPartnerId,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });

  // Queue navigation (Previous / Next)
  const currentPartnerIndex = useMemo(() => {
    if (!selectedPartnerId || !partners.length) return -1;
    return partners.findIndex((p) => p.id === selectedPartnerId);
  }, [selectedPartnerId, partners]);

  const handlePrevPartner = () => {
    if (currentPartnerIndex > 0) {
      setSelectedPartnerId(partners[currentPartnerIndex - 1].id);
    }
  };

  const handleNextPartner = () => {
    if (currentPartnerIndex >= 0 && currentPartnerIndex < partners.length - 1) {
      setSelectedPartnerId(partners[currentPartnerIndex + 1].id);
    }
  };

  // 4. Mutations
  const approveMutation = useMutation({
    mutationFn: (partnerId: string) => deliveryKycService.approveKyc(partnerId),
    onSuccess: (res) => {
      setApproveDialogOpen(false);
      queryClient.invalidateQueries({ queryKey: ["admin-kyc-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-kyc-list"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-partners"] });
      if (selectedPartnerId) {
        queryClient.invalidateQueries({ queryKey: ["admin-delivery-partner-detail", selectedPartnerId] });
      }

      if (res.data?.setup_token) {
        setOneTimeSetupToken(res.data.setup_token);
        setTokenCopied(false);
      } else {
        toast.success("Partner KYC approved successfully.");
      }
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to approve partner KYC.";
      toast.error(msg);
    },
  });

  const rejectMutation = useMutation({
    mutationFn: ({ partnerId, reasonCode, note }: { partnerId: string; reasonCode: KycRejectionReasonCode; note?: string }) =>
      deliveryKycService.rejectKyc(partnerId, reasonCode, note),
    onSuccess: () => {
      toast.success("Partner KYC submission rejected.");
      setRejectDialogOpen(false);
      setRejectNote("");
      queryClient.invalidateQueries({ queryKey: ["admin-kyc-summary"] });
      queryClient.invalidateQueries({ queryKey: ["admin-kyc-list"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-partners"] });
      if (selectedPartnerId) {
        queryClient.invalidateQueries({ queryKey: ["admin-delivery-partner-detail", selectedPartnerId] });
      }
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || err.message || "Failed to reject partner KYC.";
      toast.error(msg);
    },
  });

  // Document Blob Preview handler
  const handleOpenDocumentPreview = async (doc: DeliveryPartnerDocument) => {
    if (!selectedPartnerId) return;
    try {
      setPreviewLoading(true);
      const blob = await deliveryKycService.previewDocumentBlob(selectedPartnerId, doc.id);
      const blobUrl = URL.createObjectURL(blob);
      setPreviewDoc({ doc, blobUrl });
    } catch (err: any) {
      const msg = err.response?.data?.detail || "Could not load document preview.";
      toast.error(msg);
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleCloseDocumentPreview = () => {
    if (previewDoc?.blobUrl) {
      URL.revokeObjectURL(previewDoc.blobUrl);
    }
    setPreviewDoc(null);
  };

  // Close Setup Token Dialog: clear state and reset mutation
  const handleCloseSetupTokenDialog = () => {
    setOneTimeSetupToken(null);
    setTokenCopied(false);
    approveMutation.reset();
  };

  const handleCopyToken = async () => {
    if (!oneTimeSetupToken) return;
    try {
      await navigator.clipboard.writeText(oneTimeSetupToken);
      setTokenCopied(true);
      toast.success("Setup token copied to clipboard.");
      setTimeout(() => setTokenCopied(false), 2500);
    } catch {
      toast.error("Failed to copy token.");
    }
  };

  const columns: Column<DeliveryPartnerListItem>[] = [
    {
      header: "Partner ID",
      key: "id",
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-[var(--admin-text)]">
          {row.id}
        </span>
      ),
    },
    {
      header: "Name",
      key: "name",
      render: (row) => (
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-full bg-[var(--admin-elevated)] border border-[var(--admin-border)] flex items-center justify-center text-[var(--admin-text-secondary)] text-xs font-bold uppercase shrink-0">
            {row.name ? row.name.slice(0, 2) : "DP"}
          </div>
          <span className="text-xs font-medium text-[var(--admin-text)] truncate max-w-[180px]">
            {row.name || "-"}
          </span>
        </div>
      ),
    },
    {
      header: "Phone",
      key: "phone",
      render: (row) => (
        <span className="font-mono text-xs text-[var(--admin-text-secondary)]">
          {row.phone || "-"}
        </span>
      ),
    },
    {
      header: "Vehicle",
      key: "vehicle_type",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-secondary)] capitalize">
          {row.vehicle_type?.toLowerCase() || "-"}
        </span>
      ),
    },
    {
      header: "Submitted / Reg. Date",
      key: "created_at",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-muted)]">
          {row.created_at ? new Date(row.created_at).toLocaleDateString() : "-"}
        </span>
      ),
    },
    {
      header: "Waiting Time",
      key: "waiting_time",
      render: (row) => (
        <span className={cn(
          "text-xs font-medium px-2 py-0.5 rounded-full",
          activeTab === "PENDING"
            ? "bg-amber-500/10 text-amber-500 border border-amber-500/20"
            : "text-[var(--admin-text-muted)]"
        )}>
          {formatWaitingTime(row.created_at)}
        </span>
      ),
    },
    {
      header: "Action",
      key: "action",
      render: (row) => (
        <button
          onClick={() => setSelectedPartnerId(row.id)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[var(--admin-elevated)] hover:bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] transition-colors cursor-pointer"
        >
          <Eye className="h-3.5 w-3.5" />
          Review
        </button>
      ),
    },
  ];

  const pendingCount = summaryData?.by_status?.SUBMITTED ?? 0;
  const approvedCount = summaryData?.by_status?.APPROVED ?? 0;
  const rejectedCount = summaryData?.by_status?.REJECTED ?? 0;
  const oldestPendingTime = summaryData?.oldest_pending_submitted_at;

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-primary/10 border border-primary/20 text-primary">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h1 className="text-2xl font-bold text-[var(--admin-text)] tracking-tight">
              KYC Review Queue
            </h1>
          </div>
          <p className="text-sm text-[var(--admin-text-secondary)] mt-1">
            Review identity proofs, vehicle registrations, and verify delivery partner credentials.
          </p>
        </div>

        <button
          onClick={() => {
            refetchSummary();
            refetchList();
          }}
          disabled={listFetching}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] hover:bg-[var(--admin-elevated)] text-[var(--admin-text)] text-xs font-medium transition-colors cursor-pointer self-start sm:self-auto disabled:opacity-50"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", listFetching && "animate-spin")} />
          Refresh
        </button>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Pending Review</span>
            <Clock className="h-4 w-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2">
            {summaryLoading ? "..." : pendingCount}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            Awaiting verification
          </div>
        </div>

        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Approved Partners</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2">
            {summaryLoading ? "..." : approvedCount}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            Verified credentials
          </div>
        </div>

        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Rejected Submissions</span>
            <XCircle className="h-4 w-4 text-rose-500" />
          </div>
          <div className="text-2xl font-bold text-[var(--admin-text)] mt-2">
            {summaryLoading ? "..." : rejectedCount}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            Requires partner correction
          </div>
        </div>

        <div className="bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
          <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)]">
            <span className="font-medium">Oldest Pending</span>
            <AlertTriangle className="h-4 w-4 text-amber-500" />
          </div>
          <div className="text-lg font-bold text-[var(--admin-text)] mt-2 truncate">
            {summaryLoading ? "..." : (oldestPendingTime ? formatWaitingTime(oldestPendingTime) : "None")}
          </div>
          <div className="text-[11px] text-[var(--admin-text-muted)] mt-1">
            Queue waiting time
          </div>
        </div>
      </div>

      {/* Tabs & Search */}
      <div className="space-y-3 bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          {/* Status Tabs */}
          <div className="flex items-center gap-1.5 p-1 bg-[var(--admin-elevated)] rounded-lg border border-[var(--admin-border)]">
            <button
              onClick={() => handleTabChange("PENDING")}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5",
                activeTab === "PENDING"
                  ? "bg-[var(--admin-card)] text-primary shadow-xs font-semibold"
                  : "text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
              )}
            >
              <span>Pending</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-amber-500/10 text-amber-500 font-bold">
                {pendingCount}
              </span>
            </button>
            <button
              onClick={() => handleTabChange("APPROVED")}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5",
                activeTab === "APPROVED"
                  ? "bg-[var(--admin-card)] text-primary shadow-xs font-semibold"
                  : "text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
              )}
            >
              <span>Approved</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-emerald-500/10 text-emerald-500 font-bold">
                {approvedCount}
              </span>
            </button>
            <button
              onClick={() => handleTabChange("REJECTED")}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer flex items-center gap-1.5",
                activeTab === "REJECTED"
                  ? "bg-[var(--admin-card)] text-primary shadow-xs font-semibold"
                  : "text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)]"
              )}
            >
              <span>Rejected</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-rose-500/10 text-rose-500 font-bold">
                {rejectedCount}
              </span>
            </button>
          </div>

          {/* Search input */}
          <div className="relative w-full sm:w-72">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--admin-text-muted)]" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search partner ID, name, phone..."
              className="w-full h-9 pl-8 pr-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-primary transition-colors"
            />
          </div>
        </div>
      </div>

      {/* Main Table */}
      <div className="bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)] shadow-xs overflow-hidden">
        {listLoading ? (
          <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] flex flex-col items-center justify-center gap-2">
            <RefreshCw className="h-6 w-6 animate-spin text-primary" />
            Loading KYC queue...
          </div>
        ) : listError ? (
          <div className="p-12 text-center text-xs text-destructive space-y-3">
            <p>Failed to load KYC applications.</p>
            <button
              onClick={() => refetchList()}
              className="px-3 py-1.5 rounded-md bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text)] hover:bg-[var(--admin-card)] text-xs font-medium transition-colors cursor-pointer"
            >
              Retry
            </button>
          </div>
        ) : partners.length === 0 ? (
          <div className="p-12 text-center text-xs text-[var(--admin-text-muted)] space-y-2">
            <ShieldCheck className="h-8 w-8 mx-auto text-[var(--admin-text-muted)] opacity-60" />
            <p className="font-semibold text-sm text-[var(--admin-text)]">No KYC applications waiting</p>
            <p className="text-[var(--admin-text-secondary)]">
              {activeTab === "PENDING"
                ? "All pending delivery partner KYC submissions have been processed."
                : `No partners found with status ${activeTab.toLowerCase()}.`}
            </p>
          </div>
        ) : (
          <>
            <Table
              data={partners}
              columns={columns}
              keyField="id"
              onRowClick={(row: DeliveryPartnerListItem) => setSelectedPartnerId(row.id)}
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

      {/* REVIEW DRAWER / DETAIL PANEL */}
      {selectedPartnerId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs transition-opacity animate-in fade-in">
          <div className="w-full max-w-2xl bg-[var(--admin-card)] border-l border-[var(--admin-border)] h-full flex flex-col shadow-2xl overflow-hidden animate-in slide-in-from-right duration-200">
            {/* Drawer Header */}
            <div className="p-5 border-b border-[var(--admin-border)] flex items-center justify-between shrink-0 bg-[var(--admin-elevated)]">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary font-bold">
                  {detailData?.name ? detailData.name.slice(0, 2).toUpperCase() : "DP"}
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--admin-text)] leading-tight">
                    {detailData?.name || "Partner Review"}
                  </h2>
                  <div className="flex items-center gap-2 mt-0.5 text-xs text-[var(--admin-text-secondary)] font-mono">
                    <span>{selectedPartnerId}</span>
                    <span>•</span>
                    <span className="capitalize">{detailData?.vehicle_type?.toLowerCase() || "Vehicle -"}</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {/* Previous / Next buttons */}
                <div className="flex items-center rounded-lg border border-[var(--admin-border)] bg-[var(--admin-card)]">
                  <button
                    onClick={handlePrevPartner}
                    disabled={currentPartnerIndex <= 0}
                    title="Previous partner in queue"
                    className="p-1.5 hover:bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)] disabled:opacity-30 cursor-pointer"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <div className="w-px h-4 bg-[var(--admin-border)]" />
                  <button
                    onClick={handleNextPartner}
                    disabled={currentPartnerIndex < 0 || currentPartnerIndex >= partners.length - 1}
                    title="Next partner in queue"
                    className="p-1.5 hover:bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)] disabled:opacity-30 cursor-pointer"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>

                <button
                  onClick={() => setSelectedPartnerId(null)}
                  className="p-1.5 rounded-lg hover:bg-[var(--admin-elevated)] text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] transition-colors cursor-pointer"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {detailLoading ? (
                <div className="py-20 text-center text-xs text-[var(--admin-text-muted)] flex flex-col items-center justify-center gap-2">
                  <RefreshCw className="h-6 w-6 animate-spin text-primary" />
                  Loading partner verification details...
                </div>
              ) : detailError || !detailData ? (
                <div className="py-20 text-center text-xs text-destructive">
                  Failed to load partner details.
                </div>
              ) : (
                <>
                  {/* Status Banner */}
                  <div className="p-4 rounded-xl border border-[var(--admin-border)] bg-[var(--admin-elevated)] flex items-center justify-between text-xs">
                    <div>
                      <span className="text-[var(--admin-text-muted)] block text-[11px]">Current KYC Status</span>
                      <span className="font-bold text-sm text-[var(--admin-text)] mt-0.5 block">
                        {detailData.kyc?.status || "NOT_STARTED"}
                      </span>
                    </div>
                    {detailData.kyc?.submitted_at && (
                      <div className="text-right">
                        <span className="text-[var(--admin-text-muted)] block text-[11px]">Submitted</span>
                        <span className="text-[var(--admin-text)] font-medium">
                          {new Date(detailData.kyc.submitted_at).toLocaleString()}
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Identity Verification Fields (Masked) */}
                  <div className="space-y-3">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--admin-text-secondary)] flex items-center gap-1.5">
                      <CreditCard className="h-3.5 w-3.5 text-primary" />
                      Identity & Government IDs (Masked)
                    </h3>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)]">
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">Aadhaar Card</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-1 block">
                          {detailData.kyc?.aadhaar_number_masked || "-"}
                        </span>
                      </div>
                      <div className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)]">
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">PAN Card</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-1 block">
                          {detailData.kyc?.pan_number_masked || "-"}
                        </span>
                      </div>
                      <div className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)]">
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">Driving License</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-1 block">
                          {detailData.kyc?.driving_license_number_masked || "-"}
                        </span>
                      </div>
                      <div className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)]">
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">Vehicle Registration</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-1 block">
                          {detailData.vehicle_registration_number || "-"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Bank Details (Masked) */}
                  <div className="space-y-3">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--admin-text-secondary)] flex items-center gap-1.5">
                      <Building className="h-3.5 w-3.5 text-primary" />
                      Settlement Bank Account
                    </h3>
                    <div className="p-4 rounded-xl border border-[var(--admin-border)] bg-[var(--admin-elevated)] grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">Account Holder</span>
                        <span className="font-medium text-[var(--admin-text)] mt-0.5 block">
                          {detailData.kyc?.bank_account_holder_name || "-"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">Account Number</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-0.5 block">
                          {detailData.kyc?.bank_account_number_masked || "-"}
                        </span>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)] block">IFSC Code</span>
                        <span className="font-mono font-medium text-[var(--admin-text)] mt-0.5 block">
                          {detailData.kyc?.bank_ifsc_code || "-"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Uploaded Documents List */}
                  <div className="space-y-3">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--admin-text-secondary)] flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-primary" />
                      Uploaded Verification Documents ({detailData.documents?.length || 0})
                    </h3>
                    {detailData.documents && detailData.documents.length > 0 ? (
                      <div className="space-y-2">
                        {detailData.documents.map((doc) => (
                          <div
                            key={doc.id}
                            className="p-3 rounded-lg border border-[var(--admin-border)] bg-[var(--admin-elevated)] flex items-center justify-between text-xs"
                          >
                            <div className="flex items-center gap-2.5 truncate max-w-[70%]">
                              <FileText className="h-4 w-4 text-primary shrink-0" />
                              <div className="truncate">
                                <span className="font-medium text-[var(--admin-text)] block truncate">
                                  {doc.file_name}
                                </span>
                                <span className="text-[10px] text-[var(--admin-text-muted)]">
                                  {doc.document_type} • {(doc.file_size / 1024).toFixed(1)} KB
                                </span>
                              </div>
                            </div>

                            <button
                              onClick={() => handleOpenDocumentPreview(doc)}
                              disabled={previewLoading}
                              className="px-2.5 py-1.5 rounded-md bg-[var(--admin-card)] hover:bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] transition-colors cursor-pointer inline-flex items-center gap-1"
                            >
                              <Eye className="h-3.5 w-3.5" />
                              View Blob
                            </button>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="p-4 rounded-lg border border-dashed border-[var(--admin-border)] text-center text-xs text-[var(--admin-text-muted)]">
                        No documents uploaded by this partner.
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>

            {/* Drawer Action Footer */}
            {detailData && (
              <div className="p-4 border-t border-[var(--admin-border)] shrink-0 bg-[var(--admin-elevated)] flex items-center justify-between gap-3">
                <button
                  onClick={() => setSelectedPartnerId(null)}
                  className="px-4 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer"
                >
                  Close
                </button>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setRejectDialogOpen(true)}
                    className="px-4 py-2 rounded-lg bg-destructive/10 text-destructive border border-destructive/20 hover:bg-destructive/20 text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5"
                  >
                    <XCircle className="h-4 w-4" />
                    Reject KYC
                  </button>

                  <button
                    onClick={() => setApproveDialogOpen(true)}
                    className="px-4 py-2 rounded-lg bg-emerald-600 text-white hover:bg-emerald-700 text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5 shadow-sm"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    Approve KYC
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* DOCUMENT PREVIEW MODAL (Blob URL revoked on close) */}
      {previewDoc && (
        <Modal
          isOpen={!!previewDoc}
          onClose={handleCloseDocumentPreview}
          title={`Document Preview: ${previewDoc.doc.file_name}`}
          size="lg"
        >
          <div className="p-4 space-y-4">
            <div className="max-h-[70vh] overflow-auto rounded-lg border border-[var(--admin-border)] bg-black/40 flex items-center justify-center p-2">
              {previewDoc.doc.mime_type?.startsWith("image/") ? (
                <img
                  src={previewDoc.blobUrl}
                  alt={previewDoc.doc.file_name}
                  className="max-h-[65vh] w-auto object-contain rounded"
                />
              ) : (
                <iframe
                  src={previewDoc.blobUrl}
                  title={previewDoc.doc.file_name}
                  className="w-full h-[65vh] rounded"
                />
              )}
            </div>
            <div className="flex justify-end pt-2">
              <button
                onClick={handleCloseDocumentPreview}
                className="px-4 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-card)] transition-colors cursor-pointer"
              >
                Close Preview
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* APPROVE CONFIRMATION DIALOG */}
      {approveDialogOpen && (
        <Modal
          isOpen={approveDialogOpen}
          onClose={() => setApproveDialogOpen(false)}
          title="Approve Delivery Partner KYC"
          size="md"
        >
          <div className="p-6 space-y-4 text-xs">
            <div className="p-3.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 flex items-start gap-2.5">
              <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Credential Generation Notice</p>
                <p className="mt-1 leading-relaxed">
                  Approving this partner will generate a single-use setup token. You will be shown the token once so the partner can activate their mobile delivery app.
                </p>
              </div>
            </div>

            <p className="text-[var(--admin-text-secondary)]">
              Are you sure you want to approve KYC verification for partner <span className="font-mono font-bold text-[var(--admin-text)]">{selectedPartnerId}</span>?
            </p>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={() => setApproveDialogOpen(false)}
                disabled={approveMutation.isPending}
                className="px-3.5 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={() => selectedPartnerId && approveMutation.mutate(selectedPartnerId)}
                disabled={approveMutation.isPending}
                className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 transition-colors cursor-pointer disabled:opacity-50"
              >
                {approveMutation.isPending ? "Approving..." : "Confirm Approval"}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* ONE-TIME SETUP TOKEN DIALOG (Never stored in localStorage, sessionStorage, or logs) */}
      {oneTimeSetupToken && (
        <Modal
          isOpen={!!oneTimeSetupToken}
          onClose={handleCloseSetupTokenDialog}
          title="Single-Use Credential Setup Token"
          size="md"
        >
          <div className="p-6 space-y-4">
            <div className="p-3.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-500 text-xs flex items-start gap-2.5">
              <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Important: Single-Use Activation Token</p>
                <p className="mt-1 leading-relaxed">
                  Provide this token to the partner so they can activate their delivery account and configure their password. This token cannot be retrieved again after closing this window.
                </p>
              </div>
            </div>

            <div>
              <span className="text-[11px] font-semibold text-[var(--admin-text-muted)] block mb-1.5">
                Setup Token
              </span>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  readOnly
                  value={oneTimeSetupToken}
                  className="flex-1 font-mono text-xs px-3 py-2.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text)] select-all focus:outline-hidden"
                />
                <button
                  onClick={handleCopyToken}
                  className="px-3.5 py-2.5 rounded-lg bg-primary text-primary-foreground text-xs font-semibold inline-flex items-center gap-1.5 hover:opacity-90 transition-opacity cursor-pointer shrink-0"
                >
                  {tokenCopied ? (
                    <>
                      <Check className="h-3.5 w-3.5" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" /> Copy
                    </>
                  )}
                </button>
              </div>
            </div>

            <div className="flex justify-end pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={handleCloseSetupTokenDialog}
                className="px-4 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-semibold text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] transition-colors cursor-pointer"
              >
                Done / Close Window
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* KYC REJECT DIALOG */}
      {rejectDialogOpen && (
        <Modal
          isOpen={rejectDialogOpen}
          onClose={() => setRejectDialogOpen(false)}
          title="Reject Delivery Partner KYC"
          size="md"
        >
          <div className="p-6 space-y-4 text-xs">
            <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-500 space-y-1">
              <div className="flex items-center gap-2 font-semibold">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>Partner Visibility Notice</span>
              </div>
              <p className="text-[11px] leading-relaxed text-[var(--admin-text-secondary)]">
                The reason sentence and note will be <strong>directly visible to the delivery partner</strong> in their mobile application so they can correct and resubmit their documents.
              </p>
              <p className="text-[11px] font-bold text-destructive">
                Warning: Do NOT type personal details, bank information, or sensitive PII into the note.
              </p>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Rejection Reason Code (Required)
              </label>
              <select
                value={rejectReasonCode}
                onChange={(e) => setRejectReasonCode(e.target.value as KycRejectionReasonCode)}
                className="w-full h-9 px-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-hidden focus:border-primary transition-colors cursor-pointer"
              >
                {KYC_REJECTION_REASONS.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Optional Admin Note (Max 300 characters, No PII)
              </label>
              <textarea
                value={rejectNote}
                maxLength={300}
                onChange={(e) => setRejectNote(e.target.value)}
                placeholder="e.g. Backside of driving license is cut off in photo."
                rows={3}
                className="w-full p-2.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-primary transition-colors resize-none"
              />
              <div className="text-right text-[10px] text-[var(--admin-text-muted)] mt-1">
                {rejectNote.length} / 300
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={() => setRejectDialogOpen(false)}
                disabled={rejectMutation.isPending}
                className="px-3.5 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  if (selectedPartnerId) {
                    rejectMutation.mutate({
                      partnerId: selectedPartnerId,
                      reasonCode: rejectReasonCode,
                      note: rejectNote,
                    });
                  }
                }}
                disabled={rejectMutation.isPending}
                className="px-3.5 py-2 rounded-lg bg-destructive text-destructive-foreground text-xs font-semibold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
              >
                {rejectMutation.isPending ? "Rejecting..." : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
