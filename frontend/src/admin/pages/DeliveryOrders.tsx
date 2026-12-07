import React, { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Search,
  Filter,
  RefreshCw,
  X,
  AlertTriangle,
  Clock,
  MapPin,
  Eye,
  Truck,
  Lock,
  Unlock,
  AlertCircle,
  Package,
  Layers,
  ArrowRight,
  ShieldAlert,
  Calendar,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { Modal } from "../components/layout/Modal";
import {
  deliveryDispatchService,
  DispatchQueueItem,
  DeliveryJobDetail,
  DeliveryLeg,
  StatusHistoryItem,
  DeliveryOffer,
} from "../services/deliveryDispatch";
import { isSuperAdminUser } from "../services/deliveryPartners";

export default function DeliveryOrders() {
  const queryClient = useQueryClient();

  // 1. Search & Filter States
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [stuckFilter, setStuckFilter] = useState<boolean>(false);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  // 2. Selected Delivery Drawer State
  const [selectedDeliveryId, setSelectedDeliveryId] = useState<string | null>(null);
  const [drawerTab, setDrawerTab] = useState<"overview" | "legs" | "offers" | "timeline">("overview");

  // 3. Action Modals State
  // Assign Dialog
  const [isAssignDialogOpen, setIsAssignDialogOpen] = useState(false);
  const [assignPartnerId, setAssignPartnerId] = useState("");
  const [assignNotes, setAssignNotes] = useState("");

  // Reassign Dialog (Superadmin only)
  const [isReassignDialogOpen, setIsReassignDialogOpen] = useState(false);
  const [reassignNewPartnerId, setReassignNewPartnerId] = useState("");
  const [reassignReason, setReassignReason] = useState("");

  // Cancel Dialog (Superadmin only)
  const [isCancelDialogOpen, setIsCancelDialogOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  // Superadmin detection
  const isSuperAdmin = useMemo(() => isSuperAdminUser(), []);

  // Search Debounce Effect
  React.useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  // 4. Fetch Dispatch Queue Query
  const {
    data: queueData,
    isLoading: isQueueLoading,
    isFetching: isQueueFetching,
    error: queueError,
    refetch: refetchQueue,
  } = useQuery({
    queryKey: [
      "admin-delivery-dispatch-queue",
      page,
      debouncedSearch,
      statusFilter,
      stuckFilter,
    ],
    queryFn: () =>
      deliveryDispatchService.getDispatchQueue({
        limit: pageSize,
        offset: (page - 1) * pageSize,
        q: debouncedSearch || undefined,
        status: statusFilter === "ALL" ? undefined : statusFilter,
        stuck: stuckFilter,
      }),
  });

  const queueItems = useMemo(() => queueData?.queue || [], [queueData]);
  const totalCount = queueData?.count ?? queueItems.length;

  // 5. Fetch Delivery Job Detail Query (Fetched once per drawer open)
  const {
    data: selectedJob,
    isLoading: isJobDetailLoading,
    error: jobDetailError,
    refetch: refetchJobDetail,
  } = useQuery({
    queryKey: ["admin-delivery-job-detail", selectedDeliveryId],
    queryFn: () => deliveryDispatchService.getDeliveryJobDetail(selectedDeliveryId!),
    enabled: Boolean(selectedDeliveryId),
    refetchOnWindowFocus: false,
    staleTime: 60 * 1000,
  });

  // 6. Action Mutations
  const assignMutation = useMutation({
    mutationFn: ({ id, partnerId, notes }: { id: string; partnerId: string; notes: string }) =>
      deliveryDispatchService.assignDeliveryJob(id, partnerId, notes),
    onSuccess: () => {
      toast.success("Delivery job assigned successfully.");
      setIsAssignDialogOpen(false);
      setAssignPartnerId("");
      setAssignNotes("");
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-dispatch-queue"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-job-detail", selectedDeliveryId] });
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail || "Failed to assign delivery job.";
      toast.error(msg);
    },
  });

  const reassignMutation = useMutation({
    mutationFn: ({ id, newPartnerId, reason }: { id: string; newPartnerId: string; reason: string }) =>
      deliveryDispatchService.reassignDeliveryJob(id, newPartnerId, reason),
    onSuccess: () => {
      toast.success("Delivery job reassigned successfully.");
      setIsReassignDialogOpen(false);
      setReassignNewPartnerId("");
      setReassignReason("");
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-dispatch-queue"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-job-detail", selectedDeliveryId] });
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail || "Failed to reassign delivery job.";
      toast.error(msg);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      deliveryDispatchService.cancelDeliveryJob(id, reason),
    onSuccess: () => {
      toast.success("Delivery job cancelled successfully.");
      setIsCancelDialogOpen(false);
      setCancelReason("");
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-dispatch-queue"] });
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-job-detail", selectedDeliveryId] });
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail || "Failed to cancel delivery job.";
      toast.error(msg);
    },
  });

  const handleOpenAssign = () => {
    setAssignPartnerId("");
    setAssignNotes("");
    setIsAssignDialogOpen(true);
  };

  const handleOpenReassign = () => {
    setReassignNewPartnerId("");
    setReassignReason("");
    setIsReassignDialogOpen(true);
  };

  const handleOpenCancel = () => {
    setCancelReason("");
    setIsCancelDialogOpen(true);
  };

  const handleExecuteAssign = () => {
    if (!selectedDeliveryId) return;
    if (!assignPartnerId.trim()) {
      toast.error("Please enter a valid Delivery Partner ID.");
      return;
    }
    if (!assignNotes.trim()) {
      toast.error("Assignment notes/reason cannot be empty.");
      return;
    }
    assignMutation.mutate({
      id: selectedDeliveryId,
      partnerId: assignPartnerId.trim(),
      notes: assignNotes.trim(),
    });
  };

  const handleExecuteReassign = () => {
    if (!selectedDeliveryId) return;
    if (!reassignNewPartnerId.trim()) {
      toast.error("Please enter the new Delivery Partner ID.");
      return;
    }
    if (!reassignReason.trim()) {
      toast.error("Reassignment reason is required.");
      return;
    }
    reassignMutation.mutate({
      id: selectedDeliveryId,
      newPartnerId: reassignNewPartnerId.trim(),
      reason: reassignReason.trim(),
    });
  };

  const handleExecuteCancel = () => {
    if (!selectedDeliveryId) return;
    if (!cancelReason.trim()) {
      toast.error("Cancellation reason is required.");
      return;
    }
    cancelMutation.mutate({
      id: selectedDeliveryId,
      reason: cancelReason.trim(),
    });
  };

  // 7. Status Badge Renderers
  const renderStatusBadge = (st: string) => {
    const s = (st || "").toUpperCase();
    switch (s) {
      case "QUEUED":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-500/10 text-blue-500 border border-blue-500/20">
            <Clock className="w-3 h-3" />
            Queued
          </span>
        );
      case "SEARCHING":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-amber-500/10 text-amber-500 border border-amber-500/20 animate-pulse">
            <RefreshCw className="w-3 h-3 animate-spin" />
            Searching
          </span>
        );
      case "CLAIMED":
      case "ASSIGNED":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
            <CheckCircle2 className="w-3 h-3" />
            {s === "CLAIMED" ? "Claimed" : "Assigned"}
          </span>
        );
      case "EXHAUSTED":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-rose-500/10 text-rose-500 border border-rose-500/20">
            <AlertCircle className="w-3 h-3" />
            Exhausted
          </span>
        );
      case "CANCELLED":
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-zinc-500/10 text-zinc-400 border border-zinc-500/20">
            <XCircle className="w-3 h-3" />
            Cancelled
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium bg-muted text-muted-foreground">
            {s || "-"}
          </span>
        );
    }
  };

  const renderTypeBadge = (t?: string) => {
    const isReturn = (t || "").toUpperCase() === "RETURN";
    return (
      <span
        className={cn(
          "inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold tracking-wider uppercase",
          isReturn
            ? "bg-purple-500/10 text-purple-400 border border-purple-500/20"
            : "bg-blue-500/10 text-blue-400 border border-blue-500/20"
        )}
      >
        {isReturn ? "Return" : "Outbound"}
      </span>
    );
  };

  // 8. Table Columns
  const columns: Column<DispatchQueueItem>[] = [
    {
      header: "Booking ID",
      key: "booking_id",
      render: (row) => (
        <span className="font-mono text-xs text-[var(--admin-text)] font-semibold">
          {row.booking_id || "-"}
        </span>
      ),
    },
    {
      header: "Delivery ID",
      key: "delivery_id",
      render: (row) => (
        <span className="font-mono text-[11px] text-[var(--admin-text-secondary)]">
          {row.delivery_id || "-"}
        </span>
      ),
    },
    {
      header: "Type",
      key: "delivery_type",
      render: (row) => renderTypeBadge(row.delivery_type),
    },
    {
      header: "Queue Status",
      key: "status",
      render: (row) => renderStatusBadge(row.status),
    },
    {
      header: "Round",
      key: "current_round",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-secondary)]">
          {row.current_round !== undefined && row.max_rounds !== undefined
            ? `Round ${row.current_round} / ${row.max_rounds}`
            : "-"}
        </span>
      ),
    },
    {
      header: "Scheduled Dispatch",
      key: "scheduled_dispatch_at",
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-muted)]">
          {row.scheduled_dispatch_at
            ? new Date(row.scheduled_dispatch_at).toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
              })
            : "-"}
        </span>
      ),
    },
    {
      header: "Priority",
      key: "priority_score",
      render: (row) => (
        <span className="text-xs font-mono font-medium text-[var(--admin-text-secondary)]">
          {row.priority_score ?? "-"}
        </span>
      ),
    },
    {
      header: "Actions",
      key: "actions",
      render: (row) => (
        <button
          onClick={() => {
            setSelectedDeliveryId(row.delivery_id);
            setDrawerTab("overview");
          }}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[var(--admin-elevated)] hover:bg-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] transition-colors cursor-pointer border border-[var(--admin-border)]"
        >
          <Eye className="w-3.5 h-3.5" />
          Details
        </button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--admin-text)] flex items-center gap-2.5">
            <Truck className="w-6 h-6 text-primary" />
            Orders & Dispatch Queue
          </h1>
          <p className="text-sm text-[var(--admin-text-muted)] mt-1">
            Real-time delivery dispatch queue, algorithmic offer rounds, partner reassignment, and leg correlation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => refetchQueue()}
            disabled={isQueueFetching}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-[var(--admin-card)] hover:bg-[var(--admin-elevated)] text-xs font-medium text-[var(--admin-text)] border border-[var(--admin-border)] transition-colors cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={cn("w-3.5 h-3.5", isQueueFetching && "animate-spin")} />
            Refresh Queue
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)]">
        {/* Search Input */}
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--admin-text-muted)]" />
          <input
            type="text"
            placeholder="Search by Booking ID or Delivery ID..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-sm text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-none focus:ring-1 focus:ring-primary"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery("")}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Filter Chips */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[var(--admin-text-muted)] font-medium text-xs mr-1">Status:</span>
          {[
            { label: "Active Queue", value: "ALL" },
            { label: "Searching", value: "SEARCHING" },
            { label: "Queued", value: "QUEUED" },
            { label: "Claimed", value: "CLAIMED" },
            { label: "Exhausted", value: "EXHAUSTED" },
            { label: "Cancelled", value: "CANCELLED" },
          ].map((chip) => (
            <button
              key={chip.value}
              onClick={() => {
                setStatusFilter(chip.value);
                setStuckFilter(false);
                setPage(1);
              }}
              className={cn(
                "px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer",
                statusFilter === chip.value && !stuckFilter
                  ? "bg-primary text-primary-foreground font-semibold"
                  : "bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:text-[var(--admin-text)] border border-[var(--admin-border)]"
              )}
            >
              {chip.label}
            </button>
          ))}

          {/* Quick Stuck Filter Button */}
          <button
            onClick={() => {
              setStuckFilter(!stuckFilter);
              setStatusFilter("ALL");
              setPage(1);
            }}
            className={cn(
              "inline-flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ml-1",
              stuckFilter
                ? "bg-amber-500 text-black font-semibold shadow-sm"
                : "bg-amber-500/10 text-amber-500 hover:bg-amber-500/20 border border-amber-500/30"
            )}
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            Stuck Jobs
          </button>
        </div>
      </div>

      {/* Main Table */}
      <div className="rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] overflow-hidden">
        {queueError ? (
          <div className="p-8 text-center space-y-3">
            <AlertCircle className="w-8 h-8 text-rose-500 mx-auto" />
            <p className="text-sm text-rose-500 font-medium">
              Failed to load delivery dispatch queue from backend.
            </p>
            <button
              onClick={() => refetchQueue()}
              className="px-3 py-1.5 rounded-lg bg-[var(--admin-elevated)] text-xs text-[var(--admin-text)] hover:bg-[var(--admin-border)] cursor-pointer"
            >
              Try Again
            </button>
          </div>
        ) : (
          <>
            <Table
              columns={columns}
              data={queueItems}
              keyField="id"
              loading={isQueueLoading}
              emptyMessage={
                stuckFilter
                  ? "No stuck or exhausted dispatch jobs found."
                  : debouncedSearch
                  ? `No dispatch jobs matching "${debouncedSearch}".`
                  : "No delivery jobs currently in the dispatch queue."
              }
            />

            {/* Pagination */}
            {totalCount > pageSize && (
              <div className="p-4 border-t border-[var(--admin-border)] flex items-center justify-between">
                <span className="text-xs text-[var(--admin-text-muted)]">
                  Showing {(page - 1) * pageSize + 1} -{" "}
                  {Math.min(page * pageSize, totalCount)} of {totalCount} jobs
                </span>
                <Pagination
                  currentPage={page}
                  totalPages={Math.ceil(totalCount / pageSize)}
                  totalItems={totalCount}
                  itemsPerPage={pageSize}
                  onPageChange={(p) => setPage(p)}
                />
              </div>
            )}
          </>
        )}
      </div>

      {/* Slide-out Job Details Drawer */}
      {selectedDeliveryId && (
        <div className="fixed inset-0 z-50 overflow-hidden bg-black/60 backdrop-blur-xs flex justify-end transition-opacity">
          <div className="w-full max-w-2xl bg-[var(--admin-card)] h-full shadow-2xl flex flex-col border-l border-[var(--admin-border)] animate-in slide-in-from-right duration-250">
            {/* Drawer Header */}
            <div className="p-5 border-b border-[var(--admin-border)] flex items-center justify-between bg-[var(--admin-elevated)]">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-sm text-[var(--admin-text)]">
                    {selectedDeliveryId}
                  </span>
                  {selectedJob && renderStatusBadge(selectedJob.status)}
                </div>
                <p className="text-xs text-[var(--admin-text-muted)] mt-0.5">
                  Booking ID:{" "}
                  <span className="font-mono text-[var(--admin-text)]">
                    {selectedJob?.booking_id || "-"}
                  </span>
                </p>
              </div>
              <button
                onClick={() => setSelectedDeliveryId(null)}
                className="p-1.5 rounded-lg text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] hover:bg-[var(--admin-border)] transition-colors cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Drawer Tabs */}
            <div className="flex border-b border-[var(--admin-border)] px-5 gap-4 bg-[var(--admin-card)]">
              {[
                { id: "overview", label: "Overview & PII" },
                { id: "legs", label: "Booking Legs" },
                { id: "offers", label: "Offers & Rounds" },
                { id: "timeline", label: "Status History" },
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setDrawerTab(tab.id as any)}
                  className={cn(
                    "py-3 text-xs font-medium border-b-2 transition-colors cursor-pointer",
                    drawerTab === tab.id
                      ? "border-primary text-primary font-semibold"
                      : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {/* Drawer Content Body */}
            <div className="flex-1 overflow-y-auto p-5 space-y-6">
              {isJobDetailLoading ? (
                <div className="flex flex-col items-center justify-center h-48 space-y-3">
                  <RefreshCw className="w-6 h-6 animate-spin text-primary" />
                  <p className="text-xs text-[var(--admin-text-muted)]">Loading job details...</p>
                </div>
              ) : jobDetailError ? (
                <div className="p-4 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-500 text-xs space-y-2">
                  <p className="font-medium">
                    {(jobDetailError as any)?.response?.data?.detail || "Failed to load delivery job details."}
                  </p>
                  <button
                    onClick={() => refetchJobDetail()}
                    className="px-2.5 py-1 rounded bg-rose-500/15 hover:bg-rose-500/25 text-rose-400 text-[11px] font-medium cursor-pointer"
                  >
                    Retry
                  </button>
                </div>
              ) : selectedJob ? (
                <>
                  {/* TAB 1: OVERVIEW */}
                  {drawerTab === "overview" && (
                    <div className="space-y-5">
                      {/* Customer Info Card */}
                      <div className="p-4 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-3">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-[var(--admin-text)] flex items-center gap-1.5">
                            <MapPin className="w-3.5 h-3.5 text-primary" />
                            Customer & Delivery Destination
                          </span>
                          {selectedJob.is_customer_masked ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-500 bg-amber-500/10 px-2 py-0.5 rounded border border-amber-500/20">
                              <Lock className="w-3 h-3" />
                              Masked until item verified
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-500 bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/20">
                              <Unlock className="w-3 h-3" />
                              Unmasked
                            </span>
                          )}
                        </div>

                        <div className="grid grid-cols-2 gap-3 text-xs pt-1">
                          <div>
                            <span className="text-[var(--admin-text-muted)] block text-[11px]">Customer Name</span>
                            <span className="font-medium text-[var(--admin-text)]">{selectedJob.customer_name || "-"}</span>
                          </div>
                          <div>
                            <span className="text-[var(--admin-text-muted)] block text-[11px]">Contact Phone</span>
                            <span className="font-mono font-medium text-[var(--admin-text)]">{selectedJob.customer_phone || "-"}</span>
                          </div>
                          <div className="col-span-2">
                            <span className="text-[var(--admin-text-muted)] block text-[11px]">Delivery Address</span>
                            <span className="text-[var(--admin-text)]">{selectedJob.delivery_address || "-"}</span>
                          </div>
                          <div className="col-span-2">
                            <span className="text-[var(--admin-text-muted)] block text-[11px]">Vendor Pickup Address</span>
                            <span className="text-[var(--admin-text)]">{selectedJob.pickup_address || "-"}</span>
                          </div>
                        </div>
                      </div>

                      {/* Assigned Partner Card */}
                      <div className="p-4 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-3">
                        <span className="text-xs font-semibold text-[var(--admin-text)] flex items-center gap-1.5">
                          <Truck className="w-3.5 h-3.5 text-primary" />
                          Assigned Delivery Fleet Partner
                        </span>
                        {selectedJob.assigned_partner ? (
                          <div className="grid grid-cols-2 gap-3 text-xs pt-1">
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Partner ID</span>
                              <span className="font-mono font-semibold text-[var(--admin-text)]">
                                {selectedJob.assigned_partner.id}
                              </span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Partner Name</span>
                              <span className="font-medium text-[var(--admin-text)]">
                                {selectedJob.assigned_partner.name}
                              </span>
                            </div>
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--admin-text-muted)]">
                            No delivery partner currently assigned to this order.
                          </p>
                        )}
                      </div>

                      {/* Action Controls */}
                      <div className="p-4 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-3">
                        <span className="text-xs font-semibold text-[var(--admin-text)] block">
                          Administrative Dispatch Controls
                        </span>
                        <div className="flex flex-wrap gap-2.5">
                          {/* Direct Assign (Any Admin) */}
                          <button
                            onClick={handleOpenAssign}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary text-primary-foreground text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer"
                          >
                            <Truck className="w-3.5 h-3.5" />
                            Direct Assign
                          </button>

                          {/* Reassign (Superadmin only) */}
                          {isSuperAdmin && (
                            <button
                              onClick={handleOpenReassign}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/10 text-amber-500 border border-amber-500/20 hover:bg-amber-500/20 text-xs font-medium transition-colors cursor-pointer"
                              title="Superadmin role required"
                            >
                              <RefreshCw className="w-3.5 h-3.5" />
                              Reassign Job
                            </button>
                          )}

                          {/* Cancel Job (Superadmin only) */}
                          {isSuperAdmin && (
                            <button
                              onClick={handleOpenCancel}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/10 text-rose-500 border border-rose-500/20 hover:bg-rose-500/20 text-xs font-medium transition-colors cursor-pointer"
                              title="Superadmin role required"
                            >
                              <XCircle className="w-3.5 h-3.5" />
                              Cancel Job
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* TAB 2: BOOKING LEGS */}
                  {drawerTab === "legs" && (
                    <div className="space-y-4">
                      <p className="text-xs text-[var(--admin-text-muted)]">
                        Correlated delivery legs for booking{" "}
                        <span className="font-mono text-[var(--admin-text)]">{selectedJob.booking_id}</span>:
                      </p>
                      {selectedJob.legs.length === 0 ? (
                        <p className="text-xs text-[var(--admin-text-muted)]">No legs recorded.</p>
                      ) : (
                        <div className="space-y-3">
                          {selectedJob.legs.map((leg) => (
                            <div
                              key={leg.id}
                              className={cn(
                                "p-3.5 rounded-lg border text-xs space-y-2",
                                leg.id === selectedDeliveryId
                                  ? "bg-primary/5 border-primary/30"
                                  : "bg-[var(--admin-elevated)] border-[var(--admin-border)]"
                              )}
                            >
                              <div className="flex items-center justify-between">
                                <div className="flex items-center gap-2">
                                  {renderTypeBadge(leg.delivery_type)}
                                  <span className="font-mono font-medium text-[var(--admin-text)]">
                                    {leg.id}
                                  </span>
                                  {leg.id === selectedDeliveryId && (
                                    <span className="text-[10px] bg-primary text-primary-foreground px-1.5 py-0.2 rounded font-semibold">
                                      CURRENT
                                    </span>
                                  )}
                                </div>
                                {renderStatusBadge(leg.status)}
                              </div>

                              <div className="flex items-center justify-between text-[11px] text-[var(--admin-text-muted)] pt-1">
                                <span>
                                  Partner:{" "}
                                  <span className="text-[var(--admin-text)] font-medium">
                                    {leg.delivery_boy_name || leg.delivery_boy_id || "-"}
                                  </span>
                                </span>
                                <span>
                                  {leg.created_at ? new Date(leg.created_at).toLocaleDateString() : "-"}
                                </span>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* TAB 3: OFFERS & ROUNDS */}
                  {drawerTab === "offers" && (
                    <div className="space-y-4">
                      <p className="text-xs text-[var(--admin-text-muted)]">
                        Dispatch assignment offers dispatched across algorithmic rounds:
                      </p>
                      {selectedJob.offers.length === 0 ? (
                        <p className="text-xs text-[var(--admin-text-muted)]">No offers recorded yet.</p>
                      ) : (
                        <div className="space-y-2.5">
                          {selectedJob.offers.map((offer) => (
                            <div
                              key={offer.id}
                              className="p-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs space-y-1.5"
                            >
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-[var(--admin-text)]">
                                  Round {offer.round_number} — Partner:{" "}
                                  <span className="font-mono">{offer.partner_id}</span>
                                </span>
                                <span
                                  className={cn(
                                    "px-2 py-0.5 rounded text-[11px] font-semibold uppercase",
                                    offer.status === "ACCEPTED"
                                      ? "bg-emerald-500/10 text-emerald-500"
                                      : offer.status === "REJECTED"
                                      ? "bg-rose-500/10 text-rose-500"
                                      : "bg-amber-500/10 text-amber-500"
                                  )}
                                >
                                  {offer.status}
                                </span>
                              </div>
                              <div className="flex items-center justify-between text-[11px] text-[var(--admin-text-muted)]">
                                <span>Offer Type: {offer.offer_type}</span>
                                <span>
                                  Offered:{" "}
                                  {offer.offered_at
                                    ? new Date(offer.offered_at).toLocaleTimeString()
                                    : "-"}
                                </span>
                              </div>
                              {offer.rejection_reason && (
                                <p className="text-[11px] text-rose-400 bg-rose-500/5 p-1.5 rounded">
                                  Rejection: {offer.rejection_reason}
                                </p>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* TAB 4: TIMELINE */}
                  {drawerTab === "timeline" && (
                    <div className="space-y-4">
                      <p className="text-xs text-[var(--admin-text-muted)]">
                        Immutable audit log of all status transitions for this delivery:
                      </p>
                      {selectedJob.timeline.length === 0 ? (
                        <p className="text-xs text-[var(--admin-text-muted)]">No timeline events recorded.</p>
                      ) : (
                        <div className="space-y-3 relative before:absolute before:left-3.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-[var(--admin-border)]">
                          {selectedJob.timeline.map((event) => (
                            <div key={event.id} className="relative pl-8 text-xs space-y-1">
                              <div className="absolute left-2.5 top-1.5 w-2.5 h-2.5 rounded-full bg-primary -translate-x-1/2 ring-4 ring-[var(--admin-card)]" />
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-[var(--admin-text)]">
                                  {event.from_status ? `${event.from_status} → ` : ""}
                                  {event.to_status}
                                </span>
                                <span className="text-[11px] text-[var(--admin-text-muted)]">
                                  {event.created_at ? new Date(event.created_at).toLocaleString() : "-"}
                                </span>
                              </div>
                              <div className="text-[11px] text-[var(--admin-text-secondary)]">
                                Actor: <span className="font-medium">{event.actor_id}</span> ({event.actor_type})
                              </div>
                              {event.reason && (
                                <div className="text-[11px] text-[var(--admin-text-muted)] bg-[var(--admin-elevated)] p-1.5 rounded">
                                  {event.reason}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </>
              ) : null}
            </div>
          </div>
        </div>
      )}

      {/* 9. ASSIGN DIALOG */}
      <Modal
        isOpen={isAssignDialogOpen}
        onClose={() => setIsAssignDialogOpen(false)}
        title="Direct Administrative Job Assignment"
      >
        <div className="space-y-4 pt-2">
          <p className="text-xs text-[var(--admin-text-muted)]">
            Assign delivery job <span className="font-mono text-[var(--admin-text)]">{selectedDeliveryId}</span> directly to an active, KYC-verified delivery partner.
          </p>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--admin-text)]">
              Delivery Partner ID <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              placeholder="e.g. PAY-DEL-ADMIN-1"
              value={assignPartnerId}
              onChange={(e) => setAssignPartnerId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none focus:ring-1 focus:ring-primary font-mono"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--admin-text)]">
              Assignment Notes / Reason <span className="text-rose-500">*</span>
            </label>
            <textarea
              rows={3}
              placeholder="Reason for direct administrative assignment..."
              value={assignNotes}
              onChange={(e) => setAssignNotes(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => setIsAssignDialogOpen(false)}
              className="px-3.5 py-1.5 rounded-lg border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={handleExecuteAssign}
              disabled={assignMutation.isPending}
              className="px-3.5 py-1.5 rounded-lg bg-primary text-primary-foreground text-xs font-medium hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {assignMutation.isPending ? "Assigning..." : "Confirm Assignment"}
            </button>
          </div>
        </div>
      </Modal>

      {/* 10. REASSIGN DIALOG (SUPERADMIN ONLY) */}
      <Modal
        isOpen={isReassignDialogOpen}
        onClose={() => setIsReassignDialogOpen(false)}
        title="Superadmin Reassign Delivery Job"
      >
        <div className="space-y-4 pt-2">
          {/* PII WARNING */}
          <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-500 flex items-start gap-2 text-xs">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold block">Audit Integrity & PII Warning:</span>
              Do not enter personal or identifiable customer/partner details into the reason field. This reason is logged permanently in audit history.
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--admin-text)]">
              New Delivery Partner ID <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              placeholder="e.g. PAY-DEL-ADMIN-2"
              value={reassignNewPartnerId}
              onChange={(e) => setReassignNewPartnerId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none focus:ring-1 focus:ring-primary font-mono"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--admin-text)]">
              Reassignment Reason <span className="text-rose-500">*</span>
            </label>
            <textarea
              rows={3}
              placeholder="e.g. Previous rider vehicle breakdown, customer dispatch SLA escalation"
              value={reassignReason}
              onChange={(e) => setReassignReason(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => setIsReassignDialogOpen(false)}
              className="px-3.5 py-1.5 rounded-lg border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={handleExecuteReassign}
              disabled={reassignMutation.isPending}
              className="px-3.5 py-1.5 rounded-lg bg-amber-500 text-black font-semibold text-xs hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {reassignMutation.isPending ? "Reassigning..." : "Confirm Reassignment"}
            </button>
          </div>
        </div>
      </Modal>

      {/* 11. CANCEL DIALOG (SUPERADMIN ONLY) */}
      <Modal
        isOpen={isCancelDialogOpen}
        onClose={() => setIsCancelDialogOpen(false)}
        title="Superadmin Cancel Delivery Job"
      >
        <div className="space-y-4 pt-2">
          {/* PII WARNING */}
          <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-500 flex items-start gap-2 text-xs">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold block">Destructive Action & PII Warning:</span>
              Cancelling this delivery will release any assigned partner back to available pool. Do not enter personal customer or partner details into the cancellation reason.
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--admin-text)]">
              Cancellation Reason <span className="text-rose-500">*</span>
            </label>
            <textarea
              rows={3}
              placeholder="e.g. Order cancelled by customer, equipment unavailable at lender store"
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => setIsCancelDialogOpen(false)}
              className="px-3.5 py-1.5 rounded-lg border border-[var(--admin-border)] text-xs font-medium text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer"
            >
              Close
            </button>
            <button
              onClick={handleExecuteCancel}
              disabled={cancelMutation.isPending}
              className="px-3.5 py-1.5 rounded-lg bg-rose-500 text-white font-semibold text-xs hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {cancelMutation.isPending ? "Cancelling..." : "Confirm Cancellation"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
