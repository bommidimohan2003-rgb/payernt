import { Bell, Check, CheckCheck, Package, Hash, ExternalLink, Filter, Calendar, Trash2 } from "lucide-react";
import { useEffect, useState, useCallback, useMemo } from "react";
import { useNavigate } from "@tanstack/react-router";
import { MainLayout } from "@/layouts/MainLayout";
import { BackButton } from "@/components/common/BackButton";
import { Button } from "@/components/common/Button";
import { SwipeRow } from "@/components/reactbits/SwipeRow";
import { SlidingTabs } from "@/components/common/MicroMotion";
import { STORAGE_KEYS, storage } from "@/utils/storage";
import { api } from "@/utils/api";
import { toast } from "sonner";
import type { Notification } from "@/types";

type FilterTab = "all" | "unread" | "bookings";

export default function Notifications() {
  const navigate = useNavigate();
  const [list, setList] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<FilterTab>("all");

  const loadNotifications = useCallback(async (silent = false) => {
    const currentToken = storage.get<string | null>(STORAGE_KEYS.token, null);
    if (!currentToken) {
      setLoading(false);
      return;
    }
    try {
      if (!silent) setLoading(true);
      const data = await api.getNotifications(currentToken, "PAYRENT");
      if (Array.isArray(data)) {
        setList(data);
        storage.set(STORAGE_KEYS.notifications, data);
      }
    } catch (err) {
      if (!silent) console.error("Failed to load notifications:", err);
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const cached = storage.get<Notification[]>(STORAGE_KEYS.notifications, []);
    if (cached.length > 0) {
      setList(cached);
      setLoading(false);
    }

    loadNotifications(cached.length > 0);

    const interval = setInterval(() => {
      loadNotifications(true);
    }, 12000);

    const onRefresh = () => loadNotifications(true);
    window.addEventListener("payent_orders_updated", onRefresh);
    window.addEventListener("payent_notifications_updated", onRefresh);

    return () => {
      clearInterval(interval);
      window.removeEventListener("payent_orders_updated", onRefresh);
      window.removeEventListener("payent_notifications_updated", onRefresh);
    };
  }, [loadNotifications]);

  const markSingleRead = async (id: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    const currentToken = storage.get<string | null>(STORAGE_KEYS.token, null);
    if (!currentToken) return;

    // Optimistic update
    setList((prev) => {
      const updated = prev.map((n) => (n.id === id ? { ...n, read: true } : n));
      storage.set(STORAGE_KEYS.notifications, updated);
      return updated;
    });

    try {
      await api.markNotificationRead(currentToken, id);
      window.dispatchEvent(new CustomEvent("payent_notifications_updated"));
    } catch (err: any) {
      console.warn("Failed to mark single notification as read:", err);
      toast.error(err.message || "Failed to mark notification as read.");
      loadNotifications(true);
    }
  };

  const markAll = async () => {
    const currentToken = storage.get<string | null>(STORAGE_KEYS.token, null);
    if (!currentToken) return;

    // Optimistic update
    setList((prev) => {
      const updated = prev.map((n) => ({ ...n, read: true }));
      storage.set(STORAGE_KEYS.notifications, updated);
      return updated;
    });

    try {
      await api.markNotificationsRead(currentToken, "PAYRENT");
      window.dispatchEvent(new CustomEvent("payent_notifications_updated"));
      toast.success("All notifications marked as read!");
    } catch (err: any) {
      toast.error(err.message || "Failed to mark notifications as read.");
      loadNotifications(true);
    }
  };

  const deleteSingleNotification = async (id: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    const currentToken = storage.get<string | null>(STORAGE_KEYS.token, null);
    if (!currentToken) return;

    setList((prev) => {
      const updated = prev.filter((n) => n.id !== id);
      storage.set(STORAGE_KEYS.notifications, updated);
      return updated;
    });

    try {
      await api.deleteNotification(currentToken, id);
      window.dispatchEvent(new CustomEvent("payent_notifications_updated"));
      toast.success("Notification removed.");
    } catch (err: any) {
      console.warn("Failed to delete notification:", err);
      toast.error("Failed to delete notification.");
      loadNotifications(true);
    }
  };

  const handleNotificationClick = (n: Notification) => {
    if (!n.read) {
      markSingleRead(n.id);
    }

    if (n.link) {
      navigate({ to: n.link as any });
      return;
    }

    if (n.bookingId) {
      navigate({ to: "/orders" as any });
    }
  };

  const formatTimestamp = (isoString?: string) => {
    if (!isoString) return "Recently";
    try {
      const d = new Date(isoString);
      if (isNaN(d.getTime())) return isoString;
      return d.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return isoString;
    }
  };

  const unreadCount = useMemo(() => list.filter((n) => !n.read).length, [list]);
  const bookingCount = useMemo(() => list.filter((n) => n.bookingId || n.productName).length, [list]);

  const filteredList = useMemo(() => {
    if (activeTab === "unread") {
      return list.filter((n) => !n.read);
    }
    if (activeTab === "bookings") {
      return list.filter((n) => n.bookingId || n.productName);
    }
    return list;
  }, [list, activeTab]);

  return (
    <MainLayout>
      <section className="w-full max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-10">
        {/* Top-left Back Navigation */}
        <div className="flex items-center justify-start mb-4">
          <BackButton fallback="/payent" />
        </div>

        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4">
          <div className="flex items-center gap-3">
            <div className="h-12 w-12 rounded-2xl bg-primary/10 text-primary border border-primary/20 flex items-center justify-center shrink-0">
              <Bell className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-2xl md:text-3xl font-semibold tracking-tight text-foreground">
                  Notifications
                </h1>
                {unreadCount > 0 && (
                  <span className="px-2.5 py-0.5 rounded-full bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20 text-xs font-bold">
                    {unreadCount} new
                  </span>
                )}
              </div>
              <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
                Payrent Renter Notifications — Real-time booking confirmations, gear lifecycle updates, and payment alerts
              </p>
            </div>
          </div>

          {unreadCount > 0 && (
            <Button
              variant="outline"
              size="sm"
              leftIcon={<CheckCheck className="h-4 w-4" />}
              onClick={markAll}
              className="self-start sm:self-auto cursor-pointer"
            >
              Mark all as read
            </Button>
          )}
        </div>

        {/* Filter Tabs (Sliding Pill) */}
        <div className="mt-5">
          <SlidingTabs<FilterTab>
            layoutId="renter-notif-tab-pill"
            value={activeTab}
            onChange={setActiveTab}
            items={[
              { value: "all", label: "All", count: list.length },
              { value: "unread", label: "Unread", count: unreadCount > 0 ? unreadCount : undefined },
              { value: "bookings", label: "Bookings", count: bookingCount },
            ]}
          />
        </div>

        {/* Notifications List */}
        <div className="mt-4 space-y-2">
          {filteredList.length === 0 ? (
            <div className="card-premium p-12 text-center border border-dashed border-border rounded-2xl bg-card/60">
              <Bell className="h-10 w-10 mx-auto text-muted-foreground/40 mb-3" />
              <p className="font-bold text-base text-foreground">
                {activeTab === "unread" ? "No unread renter notifications" : "No renter notifications found"}
              </p>
              <p className="text-xs sm:text-sm text-muted-foreground mt-1 max-w-sm mx-auto">
                {activeTab === "unread"
                  ? "You're all caught up! New reservation status updates will show here."
                  : "Updates regarding your equipment reservations, pickup milestones, and returns will appear here."}
              </p>
            </div>
          ) : (
            filteredList.map((n) => {
              const isUnread = !n.read;
              const hasAction = Boolean(n.link || n.bookingId);

              const swipeActions = [
                ...(isUnread
                  ? [
                      {
                        label: "Read",
                        icon: <Check className="h-4 w-4" />,
                        variant: "success" as const,
                        onClick: () => markSingleRead(n.id),
                      },
                    ]
                  : []),
                ...(hasAction
                  ? [
                      {
                        label: "Open",
                        icon: <ExternalLink className="h-4 w-4" />,
                        variant: "default" as const,
                        onClick: () => handleNotificationClick(n),
                      },
                    ]
                  : []),
                {
                  label: "Delete",
                  icon: <Trash2 className="h-4 w-4" />,
                  variant: "destructive" as const,
                  onClick: () => deleteSingleNotification(n.id),
                },
              ];

              return (
                <SwipeRow key={n.id} actions={swipeActions} className="rounded-xl">
                  <div
                    onClick={() => handleNotificationClick(n)}
                    className={`card-premium px-3 py-2.5 sm:px-3.5 rounded-xl border transition-colors select-none ${
                      hasAction ? "cursor-pointer hover:border-primary/50" : ""
                    } ${
                      isUnread
                        ? "border-primary/40 bg-primary/[0.03] dark:bg-primary/[0.04]"
                        : "border-border/70 bg-card/70 opacity-90"
                    }`}
                  >
                    <div className="flex items-start gap-2.5">
                      {/* Status Icon */}
                      <div
                        className={`h-8 w-8 rounded-lg border grid place-items-center shrink-0 mt-0.5 ${
                          n.type === "success"
                            ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                            : n.type === "warning"
                            ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
                            : "bg-primary/10 text-primary border-primary/20"
                        }`}
                      >
                        <Bell className="h-4 w-4" />
                      </div>

                      {/* Content */}
                      <div className="flex-1 min-w-0">
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <h3 className={`text-xs sm:text-sm leading-tight ${isUnread ? "font-semibold text-foreground" : "font-medium text-foreground/90"}`}>
                              {n.title}
                            </h3>
                            {isUnread && (
                              <span className="w-1.5 h-1.5 rounded-full bg-primary shrink-0" />
                            )}
                          </div>

                          <span className="text-[10px] text-muted-foreground shrink-0 font-medium whitespace-nowrap">
                            {formatTimestamp(n.createdAt)}
                          </span>
                        </div>

                        <p className="text-xs text-muted-foreground mt-0.5 leading-snug line-clamp-2">
                          {n.message}
                        </p>

                        {/* Metadata Badges */}
                        <div className="mt-1.5 flex items-center gap-1.5 flex-wrap text-xs">
                          {n.productName && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-secondary/80 border border-border text-foreground/90 font-medium text-[10px]">
                              <Package className="h-2.5 w-2.5 text-muted-foreground" />
                              <span className="truncate max-w-[160px]">{n.productName}</span>
                            </span>
                          )}

                          {n.bookingId && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-secondary/80 border border-border text-foreground/90 font-mono text-[10px]">
                              <Hash className="h-2.5 w-2.5 text-muted-foreground" />
                              <span>{n.bookingId}</span>
                            </span>
                          )}

                          {hasAction && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-bold text-primary hover:underline ml-auto">
                              <span>View booking</span>
                              <ExternalLink className="h-3 w-3" />
                            </span>
                          )}

                          {isUnread && (
                            <button
                              type="button"
                              onClick={(e) => markSingleRead(n.id, e)}
                              className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md hover:bg-secondary text-muted-foreground hover:text-foreground text-[11px] font-medium transition-colors cursor-pointer border border-transparent hover:border-border"
                              title="Mark as read"
                            >
                              <Check className="h-3 w-3" />
                              <span>Mark read</span>
                            </button>
                          )}

                          <button
                            type="button"
                            onClick={(e) => deleteSingleNotification(n.id, e)}
                            className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md hover:bg-red-500/10 text-muted-foreground hover:text-red-500 text-[11px] font-medium transition-colors cursor-pointer border border-transparent hover:border-red-500/20"
                            title="Delete notification"
                          >
                            <Trash2 className="h-3 w-3" />
                            <span>Delete</span>
                          </button>
                        </div>
                      </div>
                    </div>
                  </div>
                </SwipeRow>
              );
            })
          )}
        </div>
      </section>
    </MainLayout>
  );
}
