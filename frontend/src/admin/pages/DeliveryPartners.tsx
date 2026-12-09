import React, { useState, useEffect, useMemo, useCallback } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Truck,
  Search,
  Filter,
  RefreshCw,
  Eye,
  CheckCircle2,
  XCircle,
  Clock,
  ShieldAlert,
  AlertTriangle,
  X,
  Copy,
  ExternalLink,
  Trash2,
  FileText,
  User,
  Phone,
  Mail,
  MapPin,
  Calendar,
  Layers,
  ChevronRight,
  ShieldCheck,
  Check,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { Modal } from "../components/layout/Modal";
import {
  deliveryPartnersService,
  DeliveryPartnerListItem,
  DeliveryPartnerDetail,
  DeliveryPartnerDocument,
  isSuperAdminUser,
} from "../services/deliveryPartners";

export default function DeliveryPartners() {
  const queryClient = useQueryClient();

  // 1. Search & Filter States
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [kycStatusFilter, setKycStatusFilter] = useState<string>("ALL");

  // Pagination
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [itemsPerPage, setItemsPerPage] = useState<number>(20);

  // Detail Drawer State
  const [selectedPartnerId, setSelectedPartnerId] = useState<string | null>(null);
  const [drawerTab, setDrawerTab] = useState<"overview" | "kyc">("overview");

  // Document Blob Preview Modal State
  const [previewDoc, setPreviewDoc] = useState<{
    doc: DeliveryPartnerDocument;
    blobUrl: string;
  } | null>(null);
  const [previewLoading, setPreviewLoading] = useState<boolean>(false);

  // Delete Partner Dialog State (Superadmin only)
  const [deleteDialogOpen, setDeleteDialogOpen] = useState<boolean>(false);
  const [deleteReason, setDeleteReason] = useState<string>("");
  const [confirmIdInput, setConfirmIdInput] = useState<string>("");
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<boolean>(false);

  const isSuperAdmin = useMemo(() => isSuperAdminUser(), []);

  // Debounce search query by 300ms
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setCurrentPage(1);
    }, 300);
    return () => clearTimeout(handler);
  }, [searchInput]);

  // Reset page when filter chips change
  const handleStatusFilterChange = (st: string) => {
    setStatusFilter(st);
    setCurrentPage(1);
  };

  const handleKycFilterChange = (kst: string) => {
    setKycStatusFilter(kst);
    setCurrentPage(1);
  };

  // 2. Fetch Partners List Query
  const offset = (currentPage - 1) * itemsPerPage;
  const {
    data: listData,
    isLoading: listLoading,
    isFetching: listFetching,
    error: listError,
    refetch: refetchList,
  } = useQuery({
    queryKey: [
      "admin-delivery-partners",
      itemsPerPage,
      offset,
      debouncedSearch,
      statusFilter,
      kycStatusFilter,
    ],
    queryFn: () =>
      deliveryPartnersService.getDeliveryPartners({
        limit: itemsPerPage,
        offset,
        q: debouncedSearch || undefined,
        status: statusFilter,
        kyc_status: kycStatusFilter,
      }),
  });

  // 3. Fetch Single Partner Detail (ONLY once per drawer open; no refetch on window focus to avoid spamming audit records)
  const {
    data: detailData,
    isLoading: detailLoading,
    error: detailError,
    refetch: refetchDetail,
  } = useQuery({
    queryKey: ["admin-delivery-partner-detail", selectedPartnerId],
    queryFn: () => deliveryPartnersService.getDeliveryPartnerDetail(selectedPartnerId!),
    enabled: !!selectedPartnerId,
    staleTime: Infinity,
    gcTime: 1000 * 60 * 10,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    refetchOnMount: false,
  });

  const partners = useMemo(() => listData?.data || [], [listData]);
  const totalPartners = listData?.total || 0;
  const totalPages = Math.max(1, Math.ceil(totalPartners / itemsPerPage));

  // 4. Open Drawer
  const handleOpenDrawer = (partner: DeliveryPartnerListItem) => {
    setSelectedPartnerId(partner.id);
    setDrawerTab("overview");
  };

  const handleCloseDrawer = () => {
    setSelectedPartnerId(null);
  };

  // 5. Document Preview (Fetch as binary blob via adminApi, never leak token in URL)
  const handleViewDocument = async (doc: DeliveryPartnerDocument) => {
    if (!selectedPartnerId) return;
    try {
      setPreviewLoading(true);
      const blob = await deliveryPartnersService.previewKycDocumentBlob(selectedPartnerId, doc.id);
      const blobUrl = URL.createObjectURL(blob);
      setPreviewDoc({ doc, blobUrl });
    } catch (err: any) {
      const msg = err?.response?.data?.detail || "Failed to load document preview.";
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

  // Superadmin Soft Delete Handler
  const handleOpenDeleteDialog = () => {
    setDeleteReason("");
    setConfirmIdInput("");
    setDeleteError(null);
    setDeleteDialogOpen(true);
  };

  const handleConfirmDelete = async () => {
    if (!selectedPartnerId) return;
    if (!deleteReason.trim()) {
      setDeleteError("A deletion reason is required.");
      return;
    }
    if (confirmIdInput.trim() !== selectedPartnerId.trim()) {
      setDeleteError("Confirmation Partner ID does not match target Partner ID.");
      return;
    }
    try {
      setDeleting(true);
      setDeleteError(null);
      await deliveryPartnersService.deleteDeliveryPartner(
        selectedPartnerId,
        deleteReason.trim(),
        confirmIdInput.trim()
      );
      toast.success("Partner personal data permanently anonymized and marked DELETED.");
      setDeleteDialogOpen(false);
      handleCloseDrawer();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-partners"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-partner-detail", selectedPartnerId] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-kyc"] });
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      if (status === 409) {
        setDeleteError(detail || "Cannot delete partner: active delivery or assigned job is currently in progress.");
      } else {
        setDeleteError(detail || "An error occurred while deleting the partner.");
      }
    } finally {
      setDeleting(false);
    }
  };

  // Status and KYC Badge Renderers
  const renderStatusBadge = (status: string) => {
    const s = (status || "").toUpperCase();
    switch (s) {
      case "ACTIVE":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
            Active
          </span>
        );
      case "APPROVED_PENDING_CREDENTIALS":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/10 text-blue-500 border border-blue-500/20">
            Approved (Pending Activation)
          </span>
        );
      case "KYC_PENDING":
      case "REGISTERED":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/10 text-amber-500 border border-amber-500/20">
            {s === "KYC_PENDING" ? "KYC Pending" : "Registered"}
          </span>
        );
      case "SUSPENDED":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-destructive/10 text-destructive border border-destructive/20">
            Suspended
          </span>
        );
      case "DELETED":
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-zinc-500/10 text-zinc-400 border border-zinc-500/20">
            Deleted
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] border border-[var(--admin-border)]">
            {status || "-"}
          </span>
        );
    }
  };

  const renderKycBadge = (kycStatus: string) => {
    const k = (kycStatus || "").toUpperCase();
    switch (k) {
      case "APPROVED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
            <CheckCircle2 className="w-3 h-3" />
            Approved
          </span>
        );
      case "SUBMITTED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/10 text-amber-500 border border-amber-500/20">
            <Clock className="w-3 h-3" />
            Pending Review
          </span>
        );
      case "REJECTED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-destructive/10 text-destructive border border-destructive/20">
            <XCircle className="w-3 h-3" />
            Rejected
          </span>
        );
      case "DELETED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-zinc-500/10 text-zinc-400 border border-zinc-500/20">
            Deleted
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[var(--admin-elevated)] text-[var(--admin-text-muted)] border border-[var(--admin-border)]">
            Not Started
          </span>
        );
    }
  };

  // 10. Table Columns definition (ONLY 6 specified columns rendered)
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
      header: "Status",
      key: "status",
      render: (row) => renderStatusBadge(row.status),
    },
    {
      header: "KYC Status",
      key: "kyc_status",
      render: (row) => renderKycBadge(row.kyc_status),
    },
    {
      header: "Registered Date",
      key: "created_at",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-muted)]">
          {row.created_at ? new Date(row.created_at).toLocaleDateString() : "-"}
        </span>
      ),
    },
  ];

  const selectedPartner = detailData;
  const isDeletedPartner = selectedPartner?.status === "DELETED";

  return (
    <div className="p-6 space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-lg bg-primary/10 border border-primary/20 text-primary">
              <Truck className="h-5 w-5" />
            </div>
            <h1 className="text-2xl font-bold text-[var(--admin-text)] tracking-tight">
              Delivery Partners
            </h1>
          </div>
          <p className="text-sm text-[var(--admin-text-secondary)] mt-1">
            Manage delivery fleet partners, review KYC verification documents, and configure credentials.
          </p>
        </div>

        <button
          onClick={() => refetchList()}
          disabled={listFetching}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] hover:bg-[var(--admin-elevated)] text-[var(--admin-text)] text-xs font-medium transition-colors cursor-pointer self-start sm:self-auto disabled:opacity-50"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", listFetching && "animate-spin")} />
          Refresh
        </button>
      </div>

      {/* Filter Chips & Search Bar */}
      <div className="space-y-3 bg-[var(--admin-card)] p-4 rounded-xl border border-[var(--admin-border)] shadow-xs">
        {/* Search */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--admin-text-muted)]" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by Partner ID, name, phone, or email..."
            className="w-full h-10 pl-9 pr-4 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-primary transition-colors"
          />
        </div>

        {/* Filter Chips Row */}
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-[var(--admin-border)] text-xs">
          <span className="text-[var(--admin-text-muted)] font-medium text-[11px] mr-1">Status:</span>
          {[
            { label: "All", value: "ALL" },
            { label: "Active", value: "ACTIVE" },
            { label: "Approved (Pending Activation)", value: "APPROVED_PENDING_CREDENTIALS" },
            { label: "KYC Pending", value: "KYC_PENDING" },
            { label: "Registered", value: "REGISTERED" },
            { label: "Suspended", value: "SUSPENDED" },
            { label: "Deleted", value: "DELETED" },
          ].map((chip) => (
            <button
              key={chip.value}
              onClick={() => handleStatusFilterChange(chip.value)}
              className={cn(
                "px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer",
                statusFilter === chip.value
                  ? "bg-primary text-primary-foreground font-semibold"
                  : "bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)] border border-[var(--admin-border)]"
              )}
            >
              {chip.label}
            </button>
          ))}

          <span className="text-[var(--admin-text-muted)] font-medium text-[11px] ml-3 mr-1">KYC:</span>
          {[
            { label: "All KYC", value: "ALL" },
            { label: "Pending Review", value: "SUBMITTED" },
            { label: "Approved", value: "APPROVED" },
            { label: "Rejected", value: "REJECTED" },
            { label: "Not Started", value: "NOT_STARTED" },
          ].map((chip) => (
            <button
              key={chip.value}
              onClick={() => handleKycFilterChange(chip.value)}
              className={cn(
                "px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer",
                kycStatusFilter === chip.value
                  ? "bg-primary text-primary-foreground font-semibold"
                  : "bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)] border border-[var(--admin-border)]"
              )}
            >
              {chip.label}
            </button>
          ))}
        </div>
      </div>

      {/* Main Table / Error / Empty States */}
      {listError ? (
        <div className="p-8 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] text-center space-y-3">
          <div className="w-10 h-10 rounded-full bg-destructive/10 text-destructive flex items-center justify-center mx-auto">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <h3 className="text-sm font-semibold text-[var(--admin-text)]">
            Failed to load delivery partners
          </h3>
          <p className="text-xs text-[var(--admin-text-secondary)] max-w-md mx-auto">
            Unable to communicate with the administrative delivery service. Check your connection or verify backend service status.
          </p>
          <button
            onClick={() => refetchList()}
            className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-semibold hover:opacity-90 transition-opacity cursor-pointer inline-flex items-center gap-2"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      ) : partners.length === 0 && !listLoading ? (
        <div className="p-12 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] text-center space-y-2">
          <Truck className="h-10 w-10 text-[var(--admin-text-muted)] mx-auto" />
          <h3 className="text-sm font-semibold text-[var(--admin-text)]">
            No delivery partners yet
          </h3>
          <p className="text-xs text-[var(--admin-text-muted)] max-w-sm mx-auto">
            {debouncedSearch || statusFilter !== "ALL" || kycStatusFilter !== "ALL"
              ? "No delivery partners match the active search and filter criteria."
              : "Registered delivery partners will appear here once applications are submitted."}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)] shadow-xs overflow-hidden">
            <Table
              data={partners}
              columns={columns}
              keyField="id"
              loading={listLoading}
              onRowClick={handleOpenDrawer}
              emptyMessage="No delivery partners found"
            />
          </div>

          {/* Pagination */}
          {totalPartners > 0 && (
            <Pagination
              currentPage={currentPage}
              totalPages={totalPages}
              totalItems={totalPartners}
              itemsPerPage={itemsPerPage}
              onPageChange={setCurrentPage}
              onItemsPerPageChange={(val) => {
                setItemsPerPage(val);
                setCurrentPage(1);
              }}
            />
          )}
        </div>
      )}

      {/* DETAIL DRAWER (Slide-over from right) */}
      {selectedPartnerId && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/50 animate-in fade-in duration-200">
          <div className="w-full max-w-xl bg-[var(--admin-card)] border-l border-[var(--admin-border)] shadow-2xl h-full flex flex-col overflow-hidden animate-in slide-in-from-right duration-200">
            {/* Drawer Header */}
            <div className="p-5 border-b border-[var(--admin-border)] flex items-center justify-between bg-[var(--admin-elevated)]">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-9 h-9 rounded-lg bg-primary/10 border border-primary/20 flex items-center justify-center text-primary font-bold text-xs uppercase shrink-0">
                  {selectedPartner?.name ? selectedPartner.name.slice(0, 2) : "DP"}
                </div>
                <div className="min-w-0">
                  <h3 className="text-sm font-bold text-[var(--admin-text)] truncate">
                    {selectedPartner?.name || "Delivery Partner"}
                  </h3>
                  <p className="text-[11px] font-mono text-[var(--admin-text-muted)] truncate">
                    {selectedPartnerId}
                  </p>
                </div>
              </div>

              <button
                onClick={handleCloseDrawer}
                className="p-1.5 rounded-lg text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] hover:bg-[var(--admin-card)] transition-colors cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Drawer Tabs */}
            <div className="flex items-center border-b border-[var(--admin-border)] px-5 pt-2 gap-4 text-xs font-semibold">
              <button
                onClick={() => setDrawerTab("overview")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "overview"
                    ? "border-primary text-[var(--admin-text)] font-bold"
                    : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                Overview
              </button>

              <button
                onClick={() => setDrawerTab("kyc")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "kyc"
                    ? "border-primary text-[var(--admin-text)] font-bold"
                    : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                KYC & Documents
              </button>
            </div>

            {/* Drawer Body */}
            <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
              {detailLoading ? (
                <div className="h-64 flex flex-col items-center justify-center space-y-3">
                  <div className="h-7 w-7 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                  <p className="text-xs text-[var(--admin-text-muted)]">Loading partner details...</p>
                </div>
              ) : detailError || !selectedPartner ? (
                <div className="p-6 rounded-lg bg-destructive/10 border border-destructive/20 text-center space-y-2">
                  <AlertTriangle className="h-5 w-5 text-destructive mx-auto" />
                  <p className="text-xs text-destructive font-medium">
                    Failed to fetch partner record.
                  </p>
                  <button
                    onClick={() => refetchDetail()}
                    className="px-3 py-1.5 rounded-md bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] font-medium cursor-pointer"
                  >
                    Retry
                  </button>
                </div>
              ) : drawerTab === "overview" ? (
                /* TAB 1: OVERVIEW */
                <div className="space-y-5">
                  {/* Status Banner */}
                  <div className="p-3.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] flex items-center justify-between">
                    <div>
                      <span className="text-[11px] text-[var(--admin-text-muted)] font-medium block">
                        Account Status
                      </span>
                      <div className="mt-1 flex items-center gap-2">
                        {renderStatusBadge(selectedPartner.status)}
                        <span
                          className={cn(
                            "inline-flex items-center gap-1 text-[11px] font-medium",
                            selectedPartner.is_online ? "text-emerald-500" : "text-zinc-400"
                          )}
                        >
                          <span
                            className={cn(
                              "w-1.5 h-1.5 rounded-full",
                              selectedPartner.is_online ? "bg-emerald-500" : "bg-zinc-400"
                            )}
                          />
                          {selectedPartner.is_online ? "Online" : "Offline"}
                        </span>
                      </div>
                    </div>

                    <div className="text-right">
                      <span className="text-[11px] text-[var(--admin-text-muted)] font-medium block">
                        Completed Deliveries
                      </span>
                      <span className="text-sm font-bold text-[var(--admin-text)]">
                        {selectedPartner.completed_deliveries ?? 0}
                      </span>
                    </div>
                  </div>

                  {/* Personal & Contact Details */}
                  <div className="space-y-2.5">
                    <h4 className="text-[11px] uppercase tracking-wider font-bold text-[var(--admin-text-muted)]">
                      Identity & Contact
                    </h4>
                    <div className="grid grid-cols-2 gap-3 p-3.5 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)]">
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Full Name</span>
                        <p className="font-semibold text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.name || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Partner ID</span>
                        <p className="font-mono text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.id}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Email</span>
                        <p className="text-[var(--admin-text)] mt-0.5 truncate">
                          {selectedPartner.email || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Phone</span>
                        <p className="font-mono text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.phone || "-"}
                        </p>
                      </div>
                      <div className="col-span-2">
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Address</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.address || "-"}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Vehicle Information */}
                  <div className="space-y-2.5">
                    <h4 className="text-[11px] uppercase tracking-wider font-bold text-[var(--admin-text-muted)]">
                      Vehicle Information
                    </h4>
                    <div className="grid grid-cols-2 gap-3 p-3.5 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)]">
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Vehicle Type</span>
                        <p className="font-semibold text-[var(--admin-text)] mt-0.5 uppercase">
                          {selectedPartner.vehicle_type || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Registration Number</span>
                        <p className="font-mono text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.vehicle_registration_number || "-"}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Operational Metrics */}
                  <div className="space-y-2.5">
                    <h4 className="text-[11px] uppercase tracking-wider font-bold text-[var(--admin-text-muted)]">
                      Performance & Metrics
                    </h4>
                    <div className="grid grid-cols-2 gap-3 p-3.5 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)]">
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Rating</span>
                        <p className="font-semibold text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.rating != null ? selectedPartner.rating : "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[var(--admin-text-muted)]">Registered Date</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.created_at
                            ? new Date(selectedPartner.created_at).toLocaleString()
                            : "-"}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              ) : (
                /* TAB 2: KYC & DOCUMENTS */
                <div className="space-y-5">
                  {/* KYC Review Header */}
                  <div className="p-3.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] text-[var(--admin-text-muted)] font-medium">
                        KYC Review Status
                      </span>
                      {renderKycBadge(selectedPartner.kyc?.status || "NOT_STARTED")}
                    </div>
                    {selectedPartner.kyc?.rejection_reason && (
                      <div className="p-2.5 rounded-md bg-destructive/10 border border-destructive/20 text-destructive text-xs">
                        <span className="font-bold block text-[11px]">Rejection Reason:</span>
                        <p className="mt-0.5">{selectedPartner.kyc.rejection_reason}</p>
                      </div>
                    )}
                    <div className="grid grid-cols-2 gap-2 pt-2 border-t border-[var(--admin-border)] text-[11px]">
                      <div>
                        <span className="text-[var(--admin-text-muted)]">Reviewed By:</span>{" "}
                        <span className="text-[var(--admin-text)]">{selectedPartner.kyc?.reviewed_by || "-"}</span>
                      </div>
                      <div>
                        <span className="text-[var(--admin-text-muted)]">Reviewed At:</span>{" "}
                        <span className="text-[var(--admin-text)]">
                          {selectedPartner.kyc?.reviewed_at
                            ? new Date(selectedPartner.kyc.reviewed_at).toLocaleDateString()
                            : "-"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Masked IDs & Bank Details */}
                  <div className="space-y-2.5">
                    <h4 className="text-[11px] uppercase tracking-wider font-bold text-[var(--admin-text-muted)]">
                      Masked Government IDs & Banking
                    </h4>
                    <div className="grid grid-cols-2 gap-3 p-3.5 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] font-mono">
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">PAN Card</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.kyc?.pan_number_masked || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">Aadhaar Card</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.kyc?.aadhaar_number_masked || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">Driving License</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.kyc?.driving_license_number_masked || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">Bank Account</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.kyc?.bank_account_number_masked || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">IFSC Code</span>
                        <p className="text-[var(--admin-text)] mt-0.5">
                          {selectedPartner.kyc?.bank_ifsc_code || "-"}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] font-sans text-[var(--admin-text-muted)]">Account Holder</span>
                        <p className="text-[var(--admin-text)] font-sans mt-0.5">
                          {selectedPartner.kyc?.bank_account_holder_name || "-"}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Verification Documents List */}
                  <div className="space-y-2.5">
                    <h4 className="text-[11px] uppercase tracking-wider font-bold text-[var(--admin-text-muted)]">
                      Uploaded Documents ({selectedPartner.documents?.length || 0})
                    </h4>
                    {selectedPartner.documents?.length === 0 ? (
                      <div className="p-4 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-center text-[var(--admin-text-muted)]">
                        No documents available for this partner.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {selectedPartner.documents?.map((doc) => (
                          <div
                            key={doc.id}
                            className="p-3 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] flex items-center justify-between gap-3"
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              <FileText className="h-4 w-4 text-primary shrink-0" />
                              <div className="min-w-0">
                                <p className="font-semibold text-[var(--admin-text)] truncate">
                                  {doc.document_type.replace(/_/g, " ")}
                                </p>
                                <p className="text-[11px] text-[var(--admin-text-muted)] truncate">
                                  {doc.file_name} · {(doc.file_size / 1024).toFixed(0)} KB
                                </p>
                              </div>
                            </div>

                            <button
                              onClick={() => handleViewDocument(doc)}
                              disabled={previewLoading}
                              className="px-2.5 py-1.5 rounded-md bg-[var(--admin-elevated)] hover:bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] inline-flex items-center gap-1.5 transition-colors cursor-pointer shrink-0 disabled:opacity-50"
                            >
                              <Eye className="h-3 w-3" />
                              View
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Drawer Footer Actions */}
            <div className="p-4 border-t border-[var(--admin-border)] bg-[var(--admin-elevated)] flex items-center justify-between gap-3">
              {isDeletedPartner ? (
                <p className="text-[11px] text-[var(--admin-text-muted)] italic">
                  This delivery partner record has been permanently deleted and anonymized. All actions are disabled.
                </p>
              ) : (
                <>
                  <div className="flex items-center gap-2">
                    {/* Review in KYC Queue Link with partnerId search param */}
                    <Link
                      to="/admin/delivery-kyc"
                      search={{ partnerId: selectedPartner?.id }}
                      className="px-3.5 py-2 rounded-lg bg-primary/10 hover:bg-primary/20 border border-primary/20 text-primary text-xs font-semibold inline-flex items-center gap-1.5 transition-colors cursor-pointer"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" />
                      Review in KYC Queue
                    </Link>
                  </div>

                  {/* Superadmin Soft Delete Button */}
                  {isSuperAdmin && (
                    <button
                      onClick={handleOpenDeleteDialog}
                      className="px-3 py-2 rounded-lg bg-destructive/10 hover:bg-destructive/20 border border-destructive/30 text-destructive text-xs font-semibold inline-flex items-center gap-1.5 transition-colors cursor-pointer"
                      title="Superadmin permanent anonymization and deletion"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete Partner
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* DOCUMENT PREVIEW MODAL (Uses secure blob object URL, never appends token in URL) */}
      {previewDoc && (
        <Modal
          isOpen={!!previewDoc}
          onClose={handleCloseDocumentPreview}
          title={`Document Preview: ${previewDoc.doc.document_type.replace(/_/g, " ")}`}
          size="lg"
        >
          <div className="p-4 space-y-4">
            <div className="flex items-center justify-between text-xs text-[var(--admin-text-muted)] pb-2 border-b border-[var(--admin-border)]">
              <span>File: {previewDoc.doc.file_name}</span>
              <span>{(previewDoc.doc.file_size / 1024).toFixed(0)} KB</span>
            </div>

            <div className="w-full max-h-[70vh] overflow-auto flex items-center justify-center bg-black/10 rounded-lg p-2">
              {previewDoc.doc.mime_type.includes("pdf") ? (
                <iframe
                  src={previewDoc.blobUrl}
                  title={previewDoc.doc.file_name}
                  className="w-full h-[550px] rounded-lg border border-[var(--admin-border)]"
                />
              ) : (
                <img
                  src={previewDoc.blobUrl}
                  alt={previewDoc.doc.file_name}
                  className="max-h-[550px] max-w-full object-contain rounded-lg"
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

      {/* SUPERADMIN DELETE CONFIRMATION DIALOG */}
      {deleteDialogOpen && (
        <Modal
          isOpen={deleteDialogOpen}
          onClose={() => setDeleteDialogOpen(false)}
          title="Permanently Delete Delivery Partner"
          size="md"
        >
          <div className="p-6 space-y-4 text-xs">
            <div className="p-3.5 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive flex items-start gap-2.5">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold">Permanent Anonymization Warning</p>
                <p className="mt-1 leading-relaxed">
                  All personal data (name, email, phone, banking details, government IDs, uploaded KYC files) will be permanently purged and anonymized. Historical delivery logs will retain non-identifiable partner references.
                </p>
                <p className="mt-2 font-bold text-destructive underline">
                  Warning: Do NOT type personal details or PII into the reason field.
                </p>
              </div>
            </div>

            {deleteError && (
              <div className="p-3 rounded-md bg-destructive/15 border border-destructive/30 text-destructive text-xs font-medium">
                {deleteError}
              </div>
            )}

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Deletion Reason (Required, Non-PII)
              </label>
              <textarea
                value={deleteReason}
                onChange={(e) => setDeleteReason(e.target.value)}
                placeholder="e.g. Partner account closure requested via verified administrative process."
                rows={3}
                className="w-full p-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-hidden focus:border-destructive transition-colors resize-none"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[var(--admin-text)] mb-1">
                Type <span className="font-mono text-destructive select-all">{selectedPartnerId}</span> to confirm
              </label>
              <input
                type="text"
                value={confirmIdInput}
                onChange={(e) => setConfirmIdInput(e.target.value)}
                placeholder="Enter exact partner ID"
                className="w-full h-9 px-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] font-mono text-xs text-[var(--admin-text)] focus:outline-hidden focus:border-destructive transition-colors"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
              <button
                onClick={() => setDeleteDialogOpen(false)}
                disabled={deleting}
                className="px-3.5 py-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmDelete}
                disabled={
                  deleting ||
                  !deleteReason.trim() ||
                  confirmIdInput.trim() !== (selectedPartnerId || "").trim()
                }
                className="px-4 py-2 rounded-lg bg-destructive text-destructive-foreground text-xs font-bold hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-40"
              >
                {deleting ? "Deleting..." : "Permanently Delete Partner"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
