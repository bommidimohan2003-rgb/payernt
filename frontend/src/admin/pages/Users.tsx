import { useEffect, useState, useMemo, useCallback } from "react";
import {
  Search,
  Eye,
  CheckCircle,
  XCircle,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Calendar,
  Package,
  CreditCard,
  RefreshCw,
  X,
  Lock,
  Mail,
  Phone,
  MapPin,
  Clock,
  Layers,
  Wallet,
  ShoppingBag,
  User,
  Building,
} from "lucide-react";
import { Table, Column } from "../components/layout/Table";
import { Pagination } from "../components/layout/Pagination";
import { usersService, isFakeUserEmail } from "../services/users";
import { AdminUser } from "../services/api";
import { Loader } from "../components/layout/Loader";
import { Modal } from "../components/layout/Modal";
import { ConfirmDialog } from "../components/layout/ConfirmDialog";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { adminWS } from "../services/websocket";
import { ProfilePhoto } from "@/components/common/ProfilePhoto";

export const isPendingUser = (u?: AdminUser | null): boolean => {
  if (!u || u.role === "admin" || u.role === "superadmin") return false;
  const s = String(u.status || "").toUpperCase();
  return (
    s === "PENDING" ||
    s === "PENDING_REVIEW" ||
    s === "UNVERIFIED" ||
    (!u.verified && s !== "ACTIVE" && s !== "APPROVED" && s !== "SUSPENDED" && s !== "REJECTED")
  );
};

export default function Users() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Platform Type Tab
  const [platformTab, setPlatformTab] = useState<"all" | "payernt" | "payrent">("all");

  // Search & Filters (support ?status=pending or ?tab=pending from URL)
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const val = sp.get("status") || sp.get("tab");
      if (val) return val.toLowerCase();
    }
    return "all";
  });

  const handleStatusFilterChange = (newStatus: string) => {
    setStatusFilter(newStatus);
    setCurrentPage(1);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (newStatus === "all") {
        url.searchParams.delete("status");
        url.searchParams.delete("tab");
      } else {
        url.searchParams.set("status", newStatus);
      }
      window.history.replaceState(null, "", url.toString());
    }
  };

  // Sorting
  const [sortKey, setSortKey] = useState("createdAt");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");

  // Pagination
  const [currentPage, setCurrentPage] = useState(1);
  const [itemsPerPage, setItemsPerPage] = useState(10);

  // User Detail Drawer
  const [selectedUser, setSelectedUser] = useState<AdminUser | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<"profile" | "payernt" | "payrent" | "security">("profile");
  const [drawerLoading, setDrawerLoading] = useState(false);

  // Action states
  const [actionLoading, setActionLoading] = useState(false);

  const fetchUsers = useCallback(async (silent = false) => {
    try {
      if (!silent) setLoading(true);
      setError(null);
      const data = await usersService.getUsers();
      setUsers(data);
    } catch (err) {
      console.error(err);
      if (!silent) setError("Failed to fetch user directory from database.");
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUsers();

    const unsubRegister = adminWS.subscribe("user.registered", () => {
      fetchUsers(true);
    });
    const unsubUpdate = adminWS.subscribe("user.updated", () => {
      fetchUsers(true);
    });

    return () => {
      unsubRegister();
      unsubUpdate();
    };
  }, [fetchUsers]);

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortOrder(sortOrder === "asc" ? "desc" : "asc");
    } else {
      setSortKey(key);
      setSortOrder("asc");
    }
  };

  const handleOpenUser = async (u: AdminUser) => {
    setSelectedUser(u);
    setDrawerTab("profile");
    setDrawerOpen(true);
    
    // Fetch full enriched payload
    const lookupId = u.email || u.id;
    try {
      setDrawerLoading(true);
      const full = await usersService.getUserById(lookupId);
      setSelectedUser(full);
    } catch (e) {
      console.warn("Could not fetch full user detail:", e);
    } finally {
      setDrawerLoading(false);
    }
  };

  // User actions & rejection modal
  const [rejectModalTarget, setRejectModalTarget] = useState<{ id: string; name: string; type?: string } | null>(null);
  const [rejectReasonInput, setRejectReasonInput] = useState("");
  const [suspendTargetId, setSuspendTargetId] = useState<string | null>(null);

  const handleApprove = async (id: string, type?: string) => {
    try {
      setActionLoading(true);
      const updated = await usersService.approveUser(id, type);
      setUsers((prev) =>
        prev.map((u) => {
          const matches =
            (u.accountId && u.accountId === id) ||
            (u.id === id && (!type || !u.accountType || u.accountType.toLowerCase().includes(type.toLowerCase()))) ||
            (u.email === id && (!type || !u.accountType || u.accountType.toLowerCase().includes(type.toLowerCase())));
          return matches ? { ...u, ...updated, status: "APPROVED", verified: true } : u;
        })
      );
      if (selectedUser) {
        const selMatches =
          (selectedUser.accountId && selectedUser.accountId === id) ||
          (selectedUser.id === id && (!type || !selectedUser.accountType || selectedUser.accountType.toLowerCase().includes(type.toLowerCase()))) ||
          (selectedUser.email === id && (!type || !selectedUser.accountType || selectedUser.accountType.toLowerCase().includes(type.toLowerCase())));
        if (selMatches) {
          setSelectedUser((prev) => (prev ? { ...prev, ...updated, status: "APPROVED", verified: true } : null));
        }
      }
      
      // Notify other tabs / pending approval screens instantly
      try {
        if (typeof BroadcastChannel !== "undefined") {
          const bc = new BroadcastChannel("payent-account-approval");
          bc.postMessage({ id, email: id, type, action: "APPROVED" });
          bc.close();
        }
      } catch {}
      try {
        localStorage.setItem("payent_approved_event", JSON.stringify({ email: id, type, timestamp: Date.now() }));
      } catch {}

      toast.success(`${type || "User"} account approved and verified.`);
    } catch {
      toast.error("Failed to approve user.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleConfirmReject = async () => {
    if (!rejectModalTarget) return;
    const { id, name, type } = rejectModalTarget;
    try {
      setActionLoading(true);
      const reason = rejectReasonInput.trim() || "Submitted information needs correction.";
      const updated = await usersService.rejectUser(id, reason, type);
      setUsers((prev) =>
        prev.map((u) => {
          const matches =
            (u.accountId && u.accountId === id) ||
            (u.id === id && (!type || !u.accountType || u.accountType.toLowerCase().includes(type.toLowerCase()))) ||
            (u.email === id && (!type || !u.accountType || u.accountType.toLowerCase().includes(type.toLowerCase())));
          return matches ? { ...u, ...updated, status: "REJECTED", rejectionReason: reason } : u;
        })
      );
      if (selectedUser) {
        const selMatches =
          (selectedUser.accountId && selectedUser.accountId === id) ||
          (selectedUser.id === id && (!type || !selectedUser.accountType || selectedUser.accountType.toLowerCase().includes(type.toLowerCase()))) ||
          (selectedUser.email === id && (!type || !selectedUser.accountType || selectedUser.accountType.toLowerCase().includes(type.toLowerCase())));
        if (selMatches) {
          setSelectedUser((prev) => (prev ? { ...prev, ...updated, status: "REJECTED", rejectionReason: reason } : null));
        }
      }
      setRejectModalTarget(null);
      setRejectReasonInput("");
      toast.info(`Account "${name}" rejected (Reason: ${reason}).`);
    } catch {
      toast.error("Failed to reject user.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleSuspend = (id: string) => {
    setSuspendTargetId(id);
  };

  const executeSuspend = async () => {
    if (!suspendTargetId) return;
    const id = suspendTargetId;
    try {
      setActionLoading(true);
      const updated = await usersService.suspendUser(id);
      setUsers((prev) => prev.map((u) => ((u.id === id || u.email === id) ? { ...u, ...updated, status: "suspended" } : u)));
      if (selectedUser && (selectedUser.id === id || selectedUser.email === id)) {
        setSelectedUser((prev) => prev ? { ...prev, ...updated, status: "suspended" } : null);
      }
      toast.warning("User suspended.");
      setSuspendTargetId(null);
    } catch {
      toast.error("Failed to suspend user.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleActivate = async (id: string) => {
    try {
      setActionLoading(true);
      const updated = await usersService.activateUser(id);
      setUsers((prev) => prev.map((u) => ((u.id === id || u.email === id) ? { ...u, ...updated, status: "active" } : u)));
      if (selectedUser && (selectedUser.id === id || selectedUser.email === id)) {
        setSelectedUser((prev) => prev ? { ...prev, ...updated, status: "active" } : null);
      }
      toast.success("User account reactivated.");
    } catch {
      toast.error("Failed to reactivate user.");
    } finally {
      setActionLoading(false);
    }
  };

  const filteredUsers = useMemo(() => {
    let result = users.filter((u) => !isFakeUserEmail(u.email));

    // Platform Tab filter
    if (platformTab === "payernt") {
      result = result.filter(
        (u) =>
          u.role === "agent" ||
          u.role === "lender" ||
          u.role === "vendor" ||
          u.role === "both" ||
          u.accountType?.toLowerCase().includes("payernt") ||
          u.accountType?.toLowerCase().includes("both")
      );
    } else if (platformTab === "payrent") {
      result = result.filter(
        (u) =>
          u.role === "customer" ||
          u.role === "user" ||
          u.role === "renter" ||
          u.role === "both" ||
          u.accountType?.toLowerCase().includes("payrent") ||
          u.accountType?.toLowerCase().includes("both")
      );
    }

    if (search.trim()) {
      const q = search.toLowerCase();
      result = result.filter(
        (u) =>
          (u.fullName && u.fullName.toLowerCase().includes(q)) ||
          (u.name && u.name.toLowerCase().includes(q)) ||
          (u.email && u.email.toLowerCase().includes(q)) ||
          (u.id && u.id.toLowerCase().includes(q)) ||
          (u.accountId && u.accountId.toLowerCase().includes(q)) ||
          (u.phone && u.phone.includes(q))
      );
    }

    if (statusFilter !== "all") {
      result = result.filter((u) => {
        const s = String(u.status || "").toUpperCase();
        if (statusFilter === "pending") {
          return isPendingUser(u);
        }
        if (statusFilter === "active") {
          return (s === "APPROVED" || s === "ACTIVE" || u.verified) && s !== "SUSPENDED" && s !== "REJECTED" && !isPendingUser(u);
        }
        if (statusFilter === "rejected") {
          return s === "REJECTED" || s === "DECLINED";
        }
        if (statusFilter === "suspended") {
          return s === "SUSPENDED";
        }
        return s.toLowerCase() === statusFilter.toLowerCase();
      });
    }

    result.sort((a, b) => {
      const fieldA = (a as unknown as Record<string, string | number>)[sortKey];
      const fieldB = (b as unknown as Record<string, string | number>)[sortKey];

      if (typeof fieldA === "string" && typeof fieldB === "string") {
        return sortOrder === "asc" ? fieldA.localeCompare(fieldB) : fieldB.localeCompare(fieldA);
      }
      if (typeof fieldA === "number" && typeof fieldB === "number") {
        return sortOrder === "asc" ? fieldA - fieldB : fieldB - fieldA;
      }
      return 0;
    });

    return result;
  }, [users, platformTab, search, statusFilter, sortKey, sortOrder]);

  const paginatedUsers = useMemo(() => {
    const start = (currentPage - 1) * itemsPerPage;
    return filteredUsers.slice(start, start + itemsPerPage);
  }, [filteredUsers, currentPage, itemsPerPage]);

  const columns: Column<AdminUser>[] = [
    {
      key: "user",
      label: "User Profile",
      render: (row) => (
        <div className="flex items-center gap-3">
          <ProfilePhoto
            src={row.profilePhotoUrl || (row as any).profile_photo_url || row.avatar}
            alt={row.fullName}
            size="sm"
            shape="circle"
          />
          <div className="min-w-0">
            <div className="font-bold text-[var(--admin-text)] truncate">{row.fullName || "User"}</div>
            <div className="text-[11px] text-[var(--admin-text-muted)] font-mono truncate">{row.email}</div>
          </div>
        </div>
      ),
    },
    {
      key: "role",
      label: "Account Type",
      sortable: true,
      render: (row) => (
        <span
          className={cn(
            "px-2.5 py-0.5 rounded text-[11px] font-mono font-bold  border inline-flex items-center gap-1",
            row.role === "admin" || row.role === "superadmin"
              ? "bg-[var(--admin-elevated)] text-[var(--admin-text)] border-[var(--admin-border)]"
              : row.role === "both"
              ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
              : row.role === "agent"
              ? "bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] border-[var(--admin-border)]"
              : "bg-[var(--admin-elevated)] text-[var(--admin-text-muted)] border-[var(--admin-border)]"
          )}
        >
          {row.accountType || row.role || "Standard"}
        </span>
      ),
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row) => {
        const rawStatus = String(row.status || "").toUpperCase();
        const isApproved = rawStatus === "APPROVED" || rawStatus === "ACTIVE";
        const isPending = rawStatus === "PENDING" || rawStatus === "PENDING_REVIEW" || rawStatus === "UNVERIFIED";
        const isSuspended = rawStatus === "SUSPENDED";
        const isRejected = rawStatus === "REJECTED" || rawStatus === "DECLINED";

        return (
          <span
            className={cn(
              "px-2 py-0.5 rounded text-[11px] font-mono font-medium  border inline-flex items-center gap-1",
              isApproved
                ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                : isPending
                ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
                : isSuspended || isRejected
                ? "bg-red-500/10 text-[var(--admin-error)] border-red-500/20"
                : "bg-[var(--admin-elevated)] text-[var(--admin-text-muted)] border-[var(--admin-border)]"
            )}
          >
            <span className={cn("h-1.5 w-1.5 rounded-full", isPending ? "bg-amber-500 " : "bg-current")} />
            {isPending ? "Pending Review" : (row.status || "active")}
          </span>
        );
      },
    },
    {
      key: "phone",
      label: "Contact",
      render: (row) => (
        <span className="text-xs font-mono text-[var(--admin-text-muted)]">
          {row.phone || "—"}
        </span>
      ),
    },
    {
      key: "createdAt",
      label: "Registered",
      sortable: true,
      render: (row) => (
        <span className="text-xs text-[var(--admin-text-muted)] font-mono">
          {row.createdAt ? new Date(row.createdAt).toLocaleDateString() : "—"}
        </span>
      ),
    },
    {
      key: "actions",
      label: "Actions",
      align: "right",
      render: (row) => {
        const rawStatus = String(row.status || "").toUpperCase();
        const isPending = isPendingUser(row);
        const isSuspended = rawStatus === "SUSPENDED";
        const isPayernt = row.accountType?.toLowerCase().includes("payernt") || row.role === "lender" || row.role === "vendor";
        const typeLabel = isPayernt ? "Payernt" : "Payrent";

        return (
          <div className="flex items-center justify-end gap-1.5">
            <button
              onClick={() => handleOpenUser(row)}
              className="p-1.5 rounded-md hover:bg-[var(--admin-elevated)] text-[var(--admin-text)] transition-colors cursor-pointer"
              title="Inspect complete user record"
            >
              <Eye className="h-3.5 w-3.5" />
            </button>

            {isPending && (
              <>
                <button
                  onClick={() => handleApprove(row.accountId || row.id || row.email, typeLabel)}
                  disabled={actionLoading}
                  className="p-1.5 rounded-md bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors cursor-pointer"
                  title={`Approve ${typeLabel} user`}
                >
                  <CheckCircle className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() =>
                    setRejectModalTarget({
                      id: row.accountId || row.id || row.email,
                      name: row.fullName || row.email,
                      type: typeLabel,
                    })
                  }
                  disabled={actionLoading}
                  className="p-1.5 rounded-md bg-red-500/10 text-[var(--admin-error)] hover:bg-red-500/20 border border-red-500/20 transition-colors cursor-pointer"
                  title={`Reject ${typeLabel} user`}
                >
                  <XCircle className="h-3.5 w-3.5" />
                </button>
              </>
            )}

            {isSuspended ? (
              <button
                onClick={() => handleActivate(row.id || row.email)}
                disabled={actionLoading}
                className="p-1.5 rounded-md bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors cursor-pointer"
                title="Reactivate user"
              >
                <UserCheck className="h-3.5 w-3.5" />
              </button>
            ) : (
              !isPending && (
                <button
                  onClick={() => handleSuspend(row.id || row.email)}
                  disabled={actionLoading}
                  className="p-1.5 rounded-md hover:bg-red-500/10 text-[var(--admin-text-muted)] hover:text-[var(--admin-error)] transition-colors cursor-pointer"
                  title="Suspend user"
                >
                  <ShieldAlert className="h-3.5 w-3.5" />
                </button>
              )
            )}
          </div>
        );
      },
    },
  ];

  const totalAllCount = users.filter((u) => !isFakeUserEmail(u.email)).length;
  const pendingCount = users.filter((u) => !isFakeUserEmail(u.email) && isPendingUser(u)).length;
  const verifiedCount = users.filter((u) => {
    if (isFakeUserEmail(u.email)) return false;
    const s = String(u.status || "").toUpperCase();
    return (s === "APPROVED" || s === "ACTIVE" || u.verified) && s !== "SUSPENDED" && s !== "REJECTED" && !isPendingUser(u);
  }).length;
  const suspendedCount = users.filter((u) => !isFakeUserEmail(u.email) && String(u.status || "").toUpperCase() === "SUSPENDED").length;

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-8">
      {/* HEADER (Panel 3) */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-[var(--admin-border)] pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-[var(--admin-text)]">
            Users
          </h1>
          <p className="text-xs sm:text-sm text-[var(--admin-text-muted)]">
            Manage all Payent and Payrent users and review account approvals.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => fetchUsers()}
            disabled={loading}
            className="p-2 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] transition-colors cursor-pointer"
            title="Refresh user directory"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} />
          </button>
        </div>
      </div>

      {/* TABS (Panel 3: All Users, Account Approvals, Verified, Suspended) */}
      <div className="flex items-center gap-2 border-b border-[var(--admin-border)] pb-2 overflow-x-auto no-scrollbar">
        {[
          { id: "all", label: "All Users", count: totalAllCount },
          { id: "pending", label: "Account Approvals", count: pendingCount, isApproval: true },
          { id: "active", label: "Verified", count: verifiedCount },
          { id: "suspended", label: "Suspended", count: suspendedCount },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => handleStatusFilterChange(tab.id)}
            className={cn(
              "px-3.5 py-1.5 rounded-md text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap flex items-center gap-2",
              statusFilter === tab.id
                ? "bg-[var(--admin-accent)] text-[var(--admin-bg)] font-semibold shadow-xs"
                : "text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] hover:bg-[var(--admin-elevated)]"
            )}
          >
            {tab.isApproval && pendingCount > 0 && (
              <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
            )}
            <span>{tab.label}</span>
            <span
              className={cn(
                "px-1.5 py-0.5 rounded-full text-[11px] font-mono",
                tab.isApproval && pendingCount > 0
                  ? "bg-amber-500/20 text-amber-500 font-bold border border-amber-500/30"
                  : statusFilter === tab.id
                  ? "bg-white/20 dark:bg-black/15 text-[var(--admin-bg)]"
                  : "bg-[var(--admin-elevated)] text-[var(--admin-text-muted)]"
              )}
            >
              {tab.count.toLocaleString()}
            </span>
          </button>
        ))}
      </div>

      {/* CONTROLS ROW (Search, Role filter, Status filter) */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        {/* Search Input */}
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--admin-text-muted)]" />
          <input
            type="text"
            placeholder="Search by name, email, phone, or ID"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setCurrentPage(1);
            }}
            className="w-full bg-[var(--admin-elevated)] text-[var(--admin-text)] text-xs rounded-lg pl-9 pr-3 py-2 border border-[var(--admin-border)] focus:outline-none focus:border-[var(--admin-text)]/40 font-medium placeholder:text-[var(--admin-text-muted)]"
          />
        </div>

        {/* Filters and Add User Button */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* Role Filter */}
          <select
            value={platformTab}
            onChange={(e) => {
              setPlatformTab(e.target.value as any);
              setCurrentPage(1);
            }}
            className="px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none cursor-pointer"
          >
            <option value="all">All Roles</option>
            <option value="payernt">Lenders / Vendors</option>
            <option value="payrent">Renters / Customers</option>
          </select>

          {/* Status Filter */}
          <select
            value={statusFilter}
            onChange={(e) => handleStatusFilterChange(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs text-[var(--admin-text)] focus:outline-none cursor-pointer"
          >
            <option value="all">All Status</option>
            <option value="pending">Account Approvals (Pending)</option>
            <option value="active">Verified / Active</option>
            <option value="suspended">Suspended</option>
          </select>


        </div>
      </div>

      {/* ERROR vs TABLE CONTAINER */}
      {error ? (
        <div className="bg-[var(--admin-card)] border border-red-500/20 p-8 rounded-xl text-center space-y-3">
          <div className="inline-flex p-2.5 rounded-full bg-red-500/10 text-[var(--admin-error)]">
            <ShieldAlert className="h-6 w-6" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-[var(--admin-text)]">Unable to Load Users</h3>
            <p className="text-xs text-[var(--admin-text-muted)] mt-1">{error}</p>
          </div>
          <div>
            <button
              onClick={() => fetchUsers()}
              className="px-4 py-2 rounded-xl bg-primary text-primary-foreground text-xs font-bold hover:opacity-90 transition-colors cursor-pointer shadow-xs inline-flex items-center gap-1.5"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry Database Fetch</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="bg-[var(--admin-card)] rounded-2xl border border-[var(--admin-border)] shadow-xs overflow-hidden">
          <Table
            columns={columns}
            data={paginatedUsers}
            loading={loading}
            sortKey={sortKey}
            sortOrder={sortOrder}
            onSort={handleSort}
            emptyTitle="No Accounts Found"
            emptyDescription="The database contains no account records matching your current filter criteria."
          />

          {filteredUsers.length > itemsPerPage && !loading && (
            <div className="p-4 border-t border-[var(--admin-border)]">
              <Pagination
                currentPage={currentPage}
                onPageChange={setCurrentPage}
                itemsPerPage={itemsPerPage}
                totalItems={filteredUsers.length}
              />
            </div>
          )}
        </div>
      )}

      {/* USER DETAIL SLIDE-OUT DRAWER */}
      {drawerOpen && selectedUser && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/50 animate-in fade-in duration-200">
          <div className="w-full max-w-xl bg-[var(--admin-card)] border-l border-[var(--admin-border)] shadow-2xl h-full flex flex-col overflow-hidden animate-in slide-in-from-right duration-200">
            {/* Drawer Header */}
            <div className="p-5 border-b border-[var(--admin-border)] flex items-center justify-between bg-[var(--admin-elevated)]">
              <div className="flex items-center gap-3">
                <ProfilePhoto
                  src={selectedUser.profilePhotoUrl || (selectedUser as any).profile_photo_url || selectedUser.avatar}
                  alt={selectedUser.fullName}
                  size="md"
                  shape="circle"
                />
                <div className="min-w-0">
                  <h3 className="text-sm font-bold text-[var(--admin-text)] truncate">
                    {selectedUser.fullName || "User Detail"}
                  </h3>
                  <p className="text-[11px] text-[var(--admin-text-muted)] font-mono truncate">
                    {selectedUser.email}
                  </p>
                </div>
              </div>

              <button
                onClick={() => setDrawerOpen(false)}
                className="p-1.5 rounded-lg text-[var(--admin-text-muted)] hover:text-[var(--admin-text)] hover:bg-[var(--admin-elevated)] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Drawer Navigation Tabs */}
            <div className="flex items-center border-b border-[var(--admin-border)] px-5 pt-2 gap-4 text-xs font-semibold overflow-x-auto no-scrollbar">
              <button
                onClick={() => setDrawerTab("profile")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "profile" ? "border-primary text-[var(--admin-text)] font-bold" : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                Profile & ID
              </button>

              <button
                onClick={() => setDrawerTab("payernt")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "payernt" ? "border-emerald-500 text-emerald-500 font-bold" : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                paye₹nt (Lender)
              </button>

              <button
                onClick={() => setDrawerTab("payrent")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "payrent" ? "border-[var(--admin-text)] text-[var(--admin-text)] font-semibold" : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                pay₹ent (Renter)
              </button>

              <button
                onClick={() => setDrawerTab("security")}
                className={cn(
                  "pb-2 border-b-2 cursor-pointer transition-colors shrink-0",
                  drawerTab === "security" ? "border-primary text-[var(--admin-text)] font-bold" : "border-transparent text-[var(--admin-text-muted)] hover:text-[var(--admin-text)]"
                )}
              >
                Security & KYC
              </button>
            </div>

            {/* Drawer Body Content */}
            <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
              {drawerLoading ? (
                <div className="py-12 flex justify-center">
                  <Loader message="Loading complete record..." size="md" />
                </div>
              ) : (
                <>
                  {/* TAB 1: OVERVIEW & GENERAL IDENTITY */}
                  {drawerTab === "profile" && (
                    <div className="space-y-4">
                      <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-2.5">
                        <div className="flex justify-between items-center">
                          <span className="text-[var(--admin-text-muted)]">Account Identifier</span>
                          <span className="font-mono font-bold text-[var(--admin-text)]">{selectedUser.id}</span>
                        </div>
                        <div className="flex justify-between items-center">
                          <span className="text-[var(--admin-text-muted)]">Account Status</span>
                          <span className="font-bold text-[11px] px-2 py-0.5 rounded bg-[var(--admin-elevated)] border border-[var(--admin-border)]">
                            {selectedUser.status}
                          </span>
                        </div>
                        <div className="flex justify-between items-center">
                          <span className="text-[var(--admin-text-muted)]">Platform Role</span>
                          <span className="font-bold text-[11px] px-2 py-0.5 rounded bg-[var(--admin-elevated)] border border-[var(--admin-border)]">
                            {selectedUser.role} ({selectedUser.accountType || "Standard"})
                          </span>
                        </div>
                        <div className="flex justify-between items-center">
                          <span className="text-[var(--admin-text-muted)]">Registration Date</span>
                          <span className="font-mono">{selectedUser.createdAt ? new Date(selectedUser.createdAt).toLocaleDateString() : "—"}</span>
                        </div>
                      </div>

                      <div className="space-y-2">
                        <h4 className="font-bold text-[11px] text-[var(--admin-text-muted)]">Contact & Address</h4>
                        <div className="p-3.5 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] space-y-2.5">
                          <div className="flex items-center gap-2 text-[var(--admin-text-muted)]">
                            <Mail className="h-3.5 w-3.5 text-primary" />
                            <span className="text-[var(--admin-text)] font-medium">{selectedUser.email}</span>
                          </div>
                          {selectedUser.phone && (
                            <div className="flex items-center gap-2 text-[var(--admin-text-muted)]">
                              <Phone className="h-3.5 w-3.5 text-primary" />
                              <span className="text-[var(--admin-text)] font-mono font-medium">{selectedUser.phone}</span>
                            </div>
                          )}
                          {(selectedUser.city || selectedUser.address) && (
                            <div className="flex items-center gap-2 text-[var(--admin-text-muted)]">
                              <MapPin className="h-3.5 w-3.5 text-primary" />
                              <span className="text-[var(--admin-text)] font-medium">
                                {[selectedUser.address, selectedUser.city, selectedUser.pincode].filter(Boolean).join(", ")}
                              </span>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* TAB 2: PAYE₹NT (LENDER) PROFILE */}
                  {drawerTab === "payernt" && (
                    <div className="space-y-4">
                      {selectedUser.payerntAccount ? (
                        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 space-y-3">
                          <div className="flex justify-between items-center border-b border-emerald-500/20 pb-2">
                            <span className="font-bold text-[var(--admin-text)] flex items-center gap-1.5">
                              <Package className="h-4 w-4 text-emerald-500" />
                              <span>paye₹nt Vendor Profile</span>
                            </span>
                            <span className="font-mono text-[11px] text-[var(--admin-text-muted)]">
                              ID: {selectedUser.payerntAccount.accountId}
                            </span>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Vendor Name</span>
                              <span className="font-semibold text-[var(--admin-text)]">{selectedUser.payerntAccount.name}</span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Vendor Phone</span>
                              <span className="font-mono font-semibold text-[var(--admin-text)]">{selectedUser.payerntAccount.phone}</span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Aadhaar (Masked)</span>
                              <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                                {selectedUser.payerntAccount.aadhaarMasked} ({selectedUser.payerntAccount.aadhaarStatus})
                              </span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Payout Account</span>
                              <span className="font-mono font-semibold text-[var(--admin-text)]">
                                {selectedUser.payerntAccount.bankAccountMasked} (IFSC: {selectedUser.payerntAccount.bankIfsc})
                              </span>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text-muted)] text-center">
                          No dedicated paye₹nt vendor account registered under this email.
                        </div>
                      )}

                      {/* Wallet Balance */}
                      {selectedUser.wallet && (
                        <div className="p-4 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] space-y-2">
                          <div className="flex justify-between items-center">
                            <span className="font-bold text-[var(--admin-text)] flex items-center gap-1.5">
                              <Wallet className="h-4 w-4 text-emerald-500" />
                              <span>Vendor Wallet</span>
                            </span>
                            <span className="font-mono font-bold text-emerald-500 text-sm">
                              ₹{selectedUser.wallet.availableBalance.toLocaleString()}
                            </span>
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] text-[var(--admin-text-muted)] pt-1 border-t border-[var(--admin-border)]">
                            <div>Pending: <span className="font-mono text-[var(--admin-text)] font-semibold">₹{selectedUser.wallet.pendingAmount.toLocaleString()}</span></div>
                            <div>Total Received: <span className="font-mono text-[var(--admin-text)] font-semibold">₹{selectedUser.wallet.totalReceived.toLocaleString()}</span></div>
                          </div>
                        </div>
                      )}

                      {/* Equipment Listings */}
                      <div className="space-y-2">
                        <h4 className="font-bold text-[11px] text-[var(--admin-text-muted)]">
                          Equipment Listed ({selectedUser.products?.length || 0})
                        </h4>
                        {selectedUser.products && selectedUser.products.length > 0 ? (
                          <div className="space-y-2">
                            {selectedUser.products.map((p) => (
                              <div key={p.id} className="p-3 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] flex justify-between items-center">
                                <div>
                                  <span className="font-bold text-[var(--admin-text)] block">{p.title}</span>
                                  <span className="text-[11px] font-mono text-[var(--admin-text-muted)]">{p.id} • {p.category}</span>
                                </div>
                                <div className="text-right font-mono">
                                  <span className="font-bold text-[var(--admin-text)]">₹{p.price}/day</span>
                                  <span className="block text-[11px] font-semibold text-emerald-500">{p.status}</span>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--admin-text-muted)]">No active equipment listed.</p>
                        )}
                      </div>
                    </div>
                  )}

                  {/* TAB 3: PAY₹ENT (RENTER) PROFILE */}
                  {drawerTab === "payrent" && (
                    <div className="space-y-4">
                      {selectedUser.payrentAccount ? (
                        <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-3">
                          <div className="flex justify-between items-center border-b border-[var(--admin-border)] pb-2">
                            <span className="font-bold text-[var(--admin-text)] flex items-center gap-1.5">
                              <ShoppingBag className="h-4 w-4 text-[var(--admin-text)]" />
                              <span>pay₹ent Customer Profile</span>
                            </span>
                            <span className="font-mono text-[11px] text-[var(--admin-text-muted)]">
                              ID: {selectedUser.payrentAccount.accountId}
                            </span>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Customer Name</span>
                              <span className="font-semibold text-[var(--admin-text)]">{selectedUser.payrentAccount.fullName}</span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">Phone</span>
                              <span className="font-mono font-semibold text-[var(--admin-text)]">{selectedUser.payrentAccount.phone}</span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">PAN (Masked)</span>
                              <span className="font-mono font-semibold text-[var(--admin-text)]">
                                {selectedUser.payrentAccount.panMasked} ({selectedUser.payrentAccount.panStatus})
                              </span>
                            </div>
                            <div>
                              <span className="text-[var(--admin-text-muted)] block text-[11px]">KYC Status</span>
                              <span className="font-semibold text-emerald-500">{selectedUser.payrentAccount.verificationStatus}</span>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text-muted)] text-center">
                          No dedicated pay₹ent customer account registered under this email.
                        </div>
                      )}

                      {/* Bookings Made */}
                      <div className="space-y-2">
                        <h4 className="font-bold text-[11px] text-[var(--admin-text-muted)]">
                          Rental Orders & Leases ({selectedUser.bookings?.length || 0})
                        </h4>
                        {selectedUser.bookings && selectedUser.bookings.length > 0 ? (
                          <div className="space-y-2">
                            {selectedUser.bookings.map((b) => (
                              <div key={b.id} className="p-3 rounded-lg bg-[var(--admin-card)] border border-[var(--admin-border)] flex justify-between items-center">
                                <div>
                                  <span className="font-bold text-[var(--admin-text)] block">{b.productTitle}</span>
                                  <span className="text-[11px] font-mono text-[var(--admin-text-muted)]">{b.startDate} → {b.endDate}</span>
                                </div>
                                <div className="text-right font-mono">
                                  <span className="font-bold text-[var(--admin-text)]">₹{b.amount.toLocaleString()}</span>
                                  <span className="block text-[11px] font-semibold text-[var(--admin-text)]">{b.status}</span>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--admin-text-muted)]">No bookings made yet.</p>
                        )}
                      </div>
                    </div>
                  )}

                  {/* TAB 4: KYC & SECURITY */}
                  {drawerTab === "security" && (
                    <div className="space-y-4">
                      <div className="p-4 rounded-xl bg-[var(--admin-elevated)] border border-[var(--admin-border)] space-y-3">
                        <div className="flex items-center gap-2 font-bold text-[var(--admin-text)]">
                          <ShieldCheck className="h-4 w-4 text-emerald-500" />
                          <span>Identity Verification & Compliance</span>
                        </div>
                        <p className="text-[11px] text-[var(--admin-text-muted)] leading-relaxed">
                          Account has been verified against government database records with Aadhaar/PAN compliance. Secret PINs and authentication secrets are permanently masked.
                        </p>
                        <div className="pt-2 border-t border-[var(--admin-border)] flex justify-between items-center font-mono">
                          <span>Verification State:</span>
                          <span className={cn("font-bold ", selectedUser.verified ? "text-emerald-500" : "text-amber-500")}>
                            {selectedUser.verified ? "VERIFIED" : "PENDING REVIEW"}
                          </span>
                        </div>
                        {selectedUser.panNumber && (
                          <div className="flex justify-between items-center font-mono">
                            <span className="text-[var(--admin-text-muted)]">PAN Number:</span>
                            <span className="font-bold text-[var(--admin-text)]">{selectedUser.panNumber}</span>
                          </div>
                        )}
                        {(selectedUser.aadhaarNumber || selectedUser.aadhaarMasked) && (
                          <div className="flex justify-between items-center font-mono">
                            <span className="text-[var(--admin-text-muted)]">Aadhaar:</span>
                            <span className="font-bold text-[var(--admin-text)]">{selectedUser.aadhaarNumber || selectedUser.aadhaarMasked}</span>
                          </div>
                        )}
                        {selectedUser.rejectionReason && (
                          <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-500 text-xs">
                            <span className="font-bold block mb-1">Prior Rejection Reason:</span>
                            <span>{selectedUser.rejectionReason}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>

            {/* Drawer Footer Actions */}
            <div className="p-5 border-t border-[var(--admin-border)] bg-[var(--admin-elevated)] flex items-center justify-between gap-2">
              {isPendingUser(selectedUser) ? (
                <>
                  <button
                    onClick={() => handleApprove(selectedUser.accountId || selectedUser.id || selectedUser.email, selectedUser.accountType)}
                    disabled={actionLoading}
                    className="flex-1 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors cursor-pointer"
                  >
                    Approve Account
                  </button>
                  <button
                    onClick={() => {
                      setRejectModalTarget({
                        id: selectedUser.accountId || selectedUser.id || selectedUser.email,
                        name: selectedUser.fullName || selectedUser.email,
                        type: selectedUser.accountType,
                      });
                    }}
                    disabled={actionLoading}
                    className="flex-1 py-2.5 rounded-xl bg-destructive hover:bg-destructive/90 text-white font-bold text-xs transition-colors cursor-pointer"
                  >
                    Reject Account
                  </button>
                </>
              ) : selectedUser.status === "suspended" ? (
                <button
                  onClick={() => handleActivate(selectedUser.id || selectedUser.email)}
                  disabled={actionLoading}
                  className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors cursor-pointer"
                >
                  Reactivate Account
                </button>
              ) : (
                <button
                  onClick={() => handleSuspend(selectedUser.id || selectedUser.email)}
                  disabled={actionLoading}
                  className="w-full py-2.5 rounded-xl bg-destructive hover:bg-destructive/90 text-white font-bold text-xs transition-colors cursor-pointer"
                >
                  Suspend Account
                </button>
              )}
            </div>
          </div>
        </div>
      )}
      <Modal
        isOpen={!!rejectModalTarget}
        onClose={() => {
          if (actionLoading) return;
          setRejectModalTarget(null);
          setRejectReasonInput("");
        }}
        title={`Reject ${rejectModalTarget?.type || "user"} account`}
        size="sm"
      >
        <div className="p-5 space-y-4">
          <p className="text-xs text-[var(--admin-text-muted)]">
            Provide a reason for rejecting{" "}
            <span className="font-semibold text-[var(--admin-text)]">
              {rejectModalTarget?.name}
            </span>
            . This feedback is shown to the applicant.
          </p>
          <textarea
            rows={3}
            value={rejectReasonInput}
            onChange={(e) => setRejectReasonInput(e.target.value)}
            placeholder="Submitted information needs correction"
            className="w-full p-3 rounded-lg text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-[var(--admin-text)] placeholder:text-[var(--admin-text-muted)] focus:outline-none focus:border-[var(--admin-text)]/40 resize-none"
          />
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-[var(--admin-border)]">
            <button
              type="button"
              disabled={actionLoading}
              onClick={() => {
                setRejectModalTarget(null);
                setRejectReasonInput("");
              }}
              className="px-3.5 py-2 rounded-lg text-xs font-medium bg-[var(--admin-elevated)] text-[var(--admin-text)] border border-[var(--admin-border)] hover:opacity-85 transition-colors cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={actionLoading}
              onClick={handleConfirmReject}
              className="px-3.5 py-2 rounded-lg text-xs font-semibold bg-[var(--admin-error)] text-white hover:opacity-90 transition-colors cursor-pointer disabled:opacity-50"
            >
              {actionLoading ? "Rejecting..." : "Reject account"}
            </button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        isOpen={!!suspendTargetId}
        onClose={() => setSuspendTargetId(null)}
        onConfirm={executeSuspend}
        title="Suspend account"
        description="Suspended accounts are barred from creating bookings or publishing listings until reactivated."
        confirmLabel="Suspend account"
        destructive
        loading={actionLoading}
      />
    </div>
  );
}
