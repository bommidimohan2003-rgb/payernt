import React, { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Search,
  Filter,
  RefreshCw,
  X,
  AlertCircle,
  MessageSquare,
  User,
  Package,
  Clock,
  Send,
  UserCheck,
  CheckCircle2,
  AlertTriangle,
  ShieldAlert,
  HelpCircle,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { Modal } from "../components/layout/Modal";
import {
  deliveryIssuesService,
  AgentIssueListItem,
  AgentIssueDetail,
  IssueStatus,
  IssuePriority,
} from "../services/deliveryIssues";

const STATUS_COLORS: Record<string, string> = {
  OPEN: "bg-blue-500/10 text-blue-400 border-blue-500/30",
  IN_PROGRESS: "bg-purple-500/10 text-purple-400 border-purple-500/30",
  RESOLVED: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  CLOSED: "bg-neutral-500/10 text-neutral-400 border-neutral-500/30",
};

const PRIORITY_COLORS: Record<string, string> = {
  URGENT: "bg-rose-500/15 text-rose-400 border-rose-500/40",
  HIGH: "bg-orange-500/15 text-orange-400 border-orange-500/40",
  MEDIUM: "bg-amber-500/15 text-amber-400 border-amber-500/40",
  LOW: "bg-neutral-500/15 text-neutral-400 border-neutral-500/30",
};

export default function DeliveryIssues() {
  const queryClient = useQueryClient();

  // Filters & Pagination State
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [priorityFilter, setPriorityFilter] = useState<string>("ALL");
  const [categoryFilter, setCategoryFilter] = useState<string>("ALL");
  const [assignedFilter, setAssignedFilter] = useState<string>("ALL");
  const [page, setPage] = useState(1);
  const pageSize = 15;

  // Selected Detail Modal / Drawer
  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null);

  // Reply State
  const [replyBody, setReplyBody] = useState("");

  // Status Change State
  const [newStatus, setNewStatus] = useState<IssueStatus | "">("");
  const [statusReason, setStatusReason] = useState("");
  const [isStatusDialogOpen, setIsStatusDialogOpen] = useState(false);

  // Assign State
  const [assignedAdminInput, setAssignedAdminInput] = useState("");
  const [assignNotes, setAssignNotes] = useState("");
  const [isAssignDialogOpen, setIsAssignDialogOpen] = useState(false);

  // Search Debounce Effect
  React.useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  // Query: List Issues
  const {
    data: issuesData,
    isLoading,
    isRefetching,
    refetch,
  } = useQuery({
    queryKey: [
      "admin-delivery-issues",
      statusFilter,
      priorityFilter,
      categoryFilter,
      assignedFilter,
      debouncedSearch,
      page,
    ],
    queryFn: () =>
      deliveryIssuesService.listAgentIssues({
        status: statusFilter,
        priority: priorityFilter,
        category: categoryFilter,
        assigned: assignedFilter,
        q: debouncedSearch,
        limit: pageSize,
        offset: (page - 1) * pageSize,
      }),
    refetchOnWindowFocus: false,
    staleTime: 10000,
  });

  // Query: Issue Detail
  const {
    data: selectedIssue,
    isLoading: isDetailLoading,
    refetch: refetchDetail,
  } = useQuery({
    queryKey: ["admin-delivery-issue-detail", selectedIssueId],
    queryFn: () => (selectedIssueId ? deliveryIssuesService.getAgentIssueDetail(selectedIssueId) : null),
    enabled: Boolean(selectedIssueId),
    refetchOnWindowFocus: false,
  });

  // Mutation: Reply
  const replyMutation = useMutation({
    mutationFn: ({ issueId, body }: { issueId: string; body: string }) =>
      deliveryIssuesService.replyToIssue(issueId, body),
    onSuccess: () => {
      toast.success("Reply submitted successfully");
      setReplyBody("");
      refetchDetail();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-issues"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to submit reply";
      toast.error(msg);
    },
  });

  // Mutation: Status
  const statusMutation = useMutation({
    mutationFn: ({
      issueId,
      status,
      reason,
    }: {
      issueId: string;
      status: string;
      reason?: string;
    }) => deliveryIssuesService.updateIssueStatus(issueId, status, reason),
    onSuccess: () => {
      toast.success("Issue status updated");
      setIsStatusDialogOpen(false);
      setStatusReason("");
      refetchDetail();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-issues"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to update status";
      toast.error(msg);
    },
  });

  // Mutation: Assign
  const assignMutation = useMutation({
    mutationFn: ({
      issueId,
      adminEmail,
      notes,
    }: {
      issueId: string;
      adminEmail?: string | null;
      notes?: string;
    }) => deliveryIssuesService.assignIssue(issueId, adminEmail, notes),
    onSuccess: () => {
      toast.success("Assignment updated");
      setIsAssignDialogOpen(false);
      setAssignedAdminInput("");
      setAssignNotes("");
      refetchDetail();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-issues"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to update assignment";
      toast.error(msg);
    },
  });

  // Table Columns
  const columns: Column<AgentIssueListItem>[] = useMemo(
    () => [
      {
        key: "id",
        label: "Issue",
        render: (row) => (
          <div className="flex flex-col gap-0.5">
            <span className="font-mono text-xs font-semibold text-[var(--admin-text-primary)]">
              {row.id}
            </span>
            <span className="text-xs text-[var(--admin-text-secondary)] line-clamp-1 max-w-[200px]">
              {row.subject}
            </span>
          </div>
        ),
      },
      {
        key: "partner",
        label: "Partner",
        render: (row) => (
          <div className="flex flex-col gap-0.5">
            <span className="text-xs font-medium text-[var(--admin-text-primary)]">
              {row.partnerName || "-"}
            </span>
            <span className="font-mono text-[11px] text-[var(--admin-text-secondary)]">
              {row.partnerId}
            </span>
          </div>
        ),
      },
      {
        key: "category",
        label: "Category",
        render: (row) => (
          <span className="inline-flex px-2 py-0.5 text-[11px] font-medium rounded-full bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] border border-[var(--admin-border)]">
            {row.category}
          </span>
        ),
      },
      {
        key: "priority",
        label: "Priority",
        render: (row) => {
          const colorClass = PRIORITY_COLORS[row.priority] || PRIORITY_COLORS.LOW;
          return (
            <span
              className={cn(
                "inline-flex items-center px-2 py-0.5 text-[11px] font-semibold rounded-md border",
                colorClass
              )}
            >
              {row.priority}
            </span>
          );
        },
      },
      {
        key: "status",
        label: "Status",
        render: (row) => {
          const colorClass = STATUS_COLORS[row.status] || STATUS_COLORS.OPEN;
          return (
            <span
              className={cn(
                "inline-flex items-center px-2 py-0.5 text-[11px] font-medium rounded-full border",
                colorClass
              )}
            >
              {row.status}
            </span>
          );
        },
      },
      {
        key: "assignedAdmin",
        label: "Assigned To",
        render: (row) => (
          <span className="text-xs text-[var(--admin-text-secondary)]">
            {row.assignedAdmin || <span className="text-neutral-500 italic">Unassigned</span>}
          </span>
        ),
      },
      {
        key: "messageCount",
        label: "Thread",
        render: (row) => (
          <span className="inline-flex items-center gap-1 text-xs text-[var(--admin-text-secondary)]">
            <MessageSquare className="w-3.5 h-3.5 text-neutral-400" />
            {row.messageCount}
          </span>
        ),
      },
      {
        key: "createdAt",
        label: "Created",
        render: (row) => (
          <span className="text-xs text-[var(--admin-text-secondary)]">
            {row.createdAt ? new Date(row.createdAt).toLocaleDateString() : "-"}
          </span>
        ),
      },
      {
        key: "actions",
        label: "Actions",
        align: "right",
        render: (row) => (
          <button
            onClick={() => setSelectedIssueId(row.id)}
            className="px-2.5 py-1 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] hover:bg-[var(--admin-border)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors inline-flex items-center gap-1.5"
          >
            Inspect
          </button>
        ),
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[var(--admin-text-primary)]">Agent Issues</h1>
          <p className="text-sm text-[var(--admin-text-secondary)] mt-1">
            Field support requests and escalation tickets from delivery agents.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => refetch()}
            disabled={isRefetching}
            className="p-2 text-xs font-medium rounded-lg bg-[var(--admin-card)] hover:bg-[var(--admin-elevated)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors inline-flex items-center gap-1.5 disabled:opacity-50"
            title="Refresh issues"
          >
            <RefreshCw className={cn("w-4 h-4", isRefetching && "animate-spin")} />
            <span className="hidden sm:inline">Refresh</span>
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center gap-3 p-4 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)]">
        {/* Search */}
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-neutral-400" />
          <input
            type="text"
            placeholder="Search by ID, partner, delivery, or keywords..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] placeholder-neutral-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-200"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Status Filter */}
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Statuses</option>
          <option value="OPEN">Open</option>
          <option value="IN_PROGRESS">In Progress</option>
          <option value="RESOLVED">Resolved</option>
          <option value="CLOSED">Closed</option>
        </select>

        {/* Priority Filter */}
        <select
          value={priorityFilter}
          onChange={(e) => {
            setPriorityFilter(e.target.value);
            setPage(1);
          }}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Priorities</option>
          <option value="URGENT">Urgent</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
        </select>

        {/* Category Filter */}
        <select
          value={categoryFilter}
          onChange={(e) => {
            setCategoryFilter(e.target.value);
            setPage(1);
          }}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Categories</option>
          <option value="PAYMENT">Payment</option>
          <option value="GEAR_DAMAGE">Gear Damage</option>
          <option value="APP_ISSUE">App Issue</option>
          <option value="CUSTOMER_DISPUTE">Customer Dispute</option>
          <option value="ACCIDENT">Accident</option>
          <option value="OTHER">Other</option>
        </select>

        {/* Assigned Filter */}
        <select
          value={assignedFilter}
          onChange={(e) => {
            setAssignedFilter(e.target.value);
            setPage(1);
          }}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Assignees</option>
          <option value="me">Assigned to Me</option>
          <option value="unassigned">Unassigned</option>
        </select>
      </div>

      {/* Issues Table */}
      <Table
        columns={columns}
        data={issuesData?.issues || []}
        loading={isLoading}
        emptyTitle="No agent issues found"
        emptyDescription="The agent inbox is currently empty until tickets are submitted or partner-side issue reporting is enabled."
      />

      {/* Pagination */}
      {issuesData && issuesData.total > pageSize && (
        <Pagination
          currentPage={page}
          totalPages={Math.ceil(issuesData.total / pageSize)}
          onPageChange={setPage}
          itemsPerPage={pageSize}
          totalItems={issuesData.total}
        />
      )}

      {/* Detail Modal / Drawer */}
      <Modal
        isOpen={Boolean(selectedIssueId)}
        onClose={() => {
          setSelectedIssueId(null);
          setReplyBody("");
        }}
        title="Agent Issue Details"
        size="xl"
      >
        {isDetailLoading || !selectedIssue ? (
          <div className="py-12 flex justify-center items-center">
            <RefreshCw className="w-6 h-6 animate-spin text-neutral-400" />
          </div>
        ) : (
          <div className="space-y-6">
            {/* Ticket Header & Status Pills */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)]">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-[var(--admin-text-primary)]">
                    {selectedIssue.id}
                  </span>
                  <span
                    className={cn(
                      "inline-flex px-2 py-0.5 text-xs font-semibold rounded-md border",
                      PRIORITY_COLORS[selectedIssue.priority] || PRIORITY_COLORS.LOW
                    )}
                  >
                    {selectedIssue.priority}
                  </span>
                  <span
                    className={cn(
                      "inline-flex px-2 py-0.5 text-xs font-medium rounded-full border",
                      STATUS_COLORS[selectedIssue.status] || STATUS_COLORS.OPEN
                    )}
                  >
                    {selectedIssue.status}
                  </span>
                </div>
                <h2 className="text-base font-semibold text-[var(--admin-text-primary)] mt-1">
                  {selectedIssue.subject}
                </h2>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    setNewStatus(selectedIssue.status as IssueStatus);
                    setIsStatusDialogOpen(true);
                  }}
                  className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-card)] hover:bg-[var(--admin-border)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors"
                >
                  Change Status
                </button>
                <button
                  onClick={() => {
                    setAssignedAdminInput(selectedIssue.assignedAdmin || "");
                    setIsAssignDialogOpen(true);
                  }}
                  className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-card)] hover:bg-[var(--admin-border)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors"
                >
                  Assign
                </button>
              </div>
            </div>

            {/* Context Cards: Partner & Delivery */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {/* Partner Card */}
              <div className="p-3.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-1.5">
                <span className="text-xs font-semibold text-[var(--admin-text-secondary)] uppercase tracking-wider flex items-center gap-1.5">
                  <User className="w-3.5 h-3.5" /> Reporting Agent
                </span>
                <p className="text-sm font-medium text-[var(--admin-text-primary)]">
                  {selectedIssue.partnerName || "-"}
                </p>
                <p className="text-xs font-mono text-[var(--admin-text-secondary)]">
                  ID: {selectedIssue.partnerId}
                </p>
              </div>

              {/* Linked Delivery Card */}
              <div className="p-3.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-1.5">
                <span className="text-xs font-semibold text-[var(--admin-text-secondary)] uppercase tracking-wider flex items-center gap-1.5">
                  <Package className="w-3.5 h-3.5" /> Linked Delivery
                </span>
                {selectedIssue.delivery ? (
                  <div>
                    <p className="text-xs font-mono font-medium text-[var(--admin-text-primary)]">
                      {selectedIssue.delivery.id}
                    </p>
                    <p className="text-xs text-[var(--admin-text-secondary)]">
                      Booking: {selectedIssue.delivery.bookingId} ({selectedIssue.delivery.status})
                    </p>
                  </div>
                ) : (
                  <p className="text-xs text-neutral-400 italic">No delivery linked to this ticket</p>
                )}
              </div>
            </div>

            {/* Original Issue Description */}
            <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-2">
              <span className="text-xs font-semibold text-[var(--admin-text-secondary)] uppercase tracking-wider">
                Initial Report Description
              </span>
              <div className="text-xs text-[var(--admin-text-primary)] whitespace-pre-wrap break-words leading-relaxed">
                {selectedIssue.description}
              </div>
            </div>

            {/* Message Thread */}
            <div className="space-y-3">
              <h3 className="text-xs font-semibold text-[var(--admin-text-secondary)] uppercase tracking-wider flex items-center gap-1.5">
                <MessageSquare className="w-3.5 h-3.5" /> Thread History ({selectedIssue.messages.length})
              </h3>

              {selectedIssue.messages.length === 0 ? (
                <div className="p-6 text-center text-xs text-neutral-400 bg-[var(--admin-elevated)] rounded-xl border border-[var(--admin-border)]">
                  No responses posted yet.
                </div>
              ) : (
                <div className="space-y-2.5 max-h-[300px] overflow-y-auto p-1">
                  {selectedIssue.messages.map((msg) => {
                    const isAdmin = msg.authorType === "ADMIN";
                    return (
                      <div
                        key={msg.id}
                        className={cn(
                          "p-3 rounded-lg border text-xs space-y-1",
                          isAdmin
                            ? "bg-blue-500/10 border-blue-500/20 ml-6"
                            : "bg-[var(--admin-elevated)] border-[var(--admin-border)] mr-6"
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[var(--admin-text-primary)]">
                            {msg.authorName} ({msg.authorType})
                          </span>
                          <span className="text-[10px] text-[var(--admin-text-secondary)]">
                            {msg.createdAt ? new Date(msg.createdAt).toLocaleString() : "-"}
                          </span>
                        </div>
                        {/* Plain text display strictly (never dangerouslySetInnerHTML) */}
                        <div className="text-[var(--admin-text-primary)] whitespace-pre-wrap break-words">
                          {msg.body}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Reply Input Box */}
            <div className="space-y-2 p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)]">
              {/* PII warning banner */}
              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs">
                <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5 text-amber-400" />
                <span>
                  Notice: Do not include sensitive customer PII (credit cards, full government IDs) or unnecessary personal details in responses.
                </span>
              </div>

              <textarea
                placeholder="Type your response to the delivery agent (plain text only)..."
                rows={3}
                value={replyBody}
                onChange={(e) => setReplyBody(e.target.value)}
                className="w-full p-2.5 text-xs bg-[var(--admin-card)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] placeholder-neutral-500 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
              />

              <div className="flex justify-end">
                <button
                  onClick={() => {
                    if (!replyBody.trim()) {
                      toast.error("Reply cannot be empty");
                      return;
                    }
                    replyMutation.mutate({ issueId: selectedIssue.id, body: replyBody });
                  }}
                  disabled={replyMutation.isPending || !replyBody.trim()}
                  className="px-4 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors inline-flex items-center gap-1.5 disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5" />
                  {replyMutation.isPending ? "Sending..." : "Send Reply"}
                </button>
              </div>
            </div>
          </div>
        )}
      </Modal>

      {/* Change Status Modal */}
      <Modal
        isOpen={isStatusDialogOpen}
        onClose={() => setIsStatusDialogOpen(false)}
        title="Update Issue Status"
        size="md"
      >
        <div className="space-y-4">
          {/* PII warning */}
          <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs">
            <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5 text-amber-400" />
            <span>Do not include sensitive customer PII in the status change reason.</span>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Target Status
            </label>
            <select
              value={newStatus}
              onChange={(e) => setNewStatus(e.target.value as IssueStatus)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              <option value="OPEN">OPEN</option>
              <option value="IN_PROGRESS">IN_PROGRESS</option>
              <option value="RESOLVED">RESOLVED</option>
              <option value="CLOSED">CLOSED</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Reason / Notes (Optional)
            </label>
            <input
              type="text"
              placeholder="e.g. Compensation credited to agent wallet"
              value={statusReason}
              onChange={(e) => setStatusReason(e.target.value)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => setIsStatusDialogOpen(false)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:bg-[var(--admin-border)]"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                if (!selectedIssueId || !newStatus) return;
                statusMutation.mutate({
                  issueId: selectedIssueId,
                  status: newStatus,
                  reason: statusReason,
                });
              }}
              disabled={statusMutation.isPending}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-50"
            >
              {statusMutation.isPending ? "Updating..." : "Confirm Status"}
            </button>
          </div>
        </div>
      </Modal>

      {/* Assign Modal */}
      <Modal
        isOpen={isAssignDialogOpen}
        onClose={() => setIsAssignDialogOpen(false)}
        title="Assign Agent Issue"
        size="md"
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Admin Email (leave blank to unassign)
            </label>
            <input
              type="text"
              placeholder="admin@payent.in"
              value={assignedAdminInput}
              onChange={(e) => setAssignedAdminInput(e.target.value)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Notes (Optional)
            </label>
            <input
              type="text"
              placeholder="e.g. Escalate to payment disputes team"
              value={assignNotes}
              onChange={(e) => setAssignNotes(e.target.value)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => setIsAssignDialogOpen(false)}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:bg-[var(--admin-border)]"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                if (!selectedIssueId) return;
                assignMutation.mutate({
                  issueId: selectedIssueId,
                  adminEmail: assignedAdminInput.trim() || null,
                  notes: assignNotes.trim() || undefined,
                });
              }}
              disabled={assignMutation.isPending}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-50"
            >
              {assignMutation.isPending ? "Saving..." : "Save Assignment"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
