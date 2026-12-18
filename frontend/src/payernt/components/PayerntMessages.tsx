import React, { useState, useMemo } from "react";
import {
  ArrowLeft,
  MessageSquare,
  Search,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  ExternalLink,
  ShieldCheck,
  Tag,
  Camera,
  Laptop,
  Radio,
  Mic,
  Gamepad2,
  Bike,
  Wrench,
  Monitor,
  Package,
  Inbox,
  Check,
} from "lucide-react";
import type { PayerntMessage, PayerntProduct } from "../types";

interface PayerntMessagesProps {
  messages: PayerntMessage[];
  products: PayerntProduct[];
  unreadCount?: number;
  onBack: () => void;
  onMarkAsRead: (messageId: string) => void;
  onNavigateToProduct?: (productId: string) => void;
  onNavigateTab?: (
    tab: "home" | "products" | "requests" | "wallet" | "profile" | "list" | "messages"
  ) => void;
}

function getCategoryIcon(category?: string, title?: string) {
  const cat = (category || "").toLowerCase();
  const t = (title || "").toLowerCase();

  if (
    cat.includes("camera") ||
    cat.includes("photo") ||
    cat.includes("lens") ||
    t.includes("camera") ||
    t.includes("sony") ||
    t.includes("canon") ||
    t.includes("nikon")
  ) {
    return Camera;
  }
  if (
    cat.includes("laptop") ||
    cat.includes("computer") ||
    cat.includes("pc") ||
    t.includes("macbook") ||
    t.includes("laptop") ||
    t.includes("dell") ||
    t.includes("asus")
  ) {
    return Laptop;
  }
  if (cat.includes("drone") || cat.includes("aerial") || t.includes("drone") || t.includes("dji")) {
    return Radio;
  }
  if (
    cat.includes("audio") ||
    cat.includes("sound") ||
    cat.includes("mic") ||
    t.includes("mic") ||
    t.includes("rode")
  ) {
    return Mic;
  }
  if (cat.includes("game") || cat.includes("gaming") || cat.includes("vr") || t.includes("ps5") || t.includes("xbox")) {
    return Gamepad2;
  }
  if (cat.includes("mobility") || cat.includes("bike") || cat.includes("cycle")) {
    return Bike;
  }
  if (cat.includes("tool") || cat.includes("hardware") || cat.includes("equipment")) {
    return Wrench;
  }
  if (cat.includes("display") || cat.includes("monitor") || cat.includes("tv")) {
    return Monitor;
  }
  return Package;
}

function getMessageTypeBadge(type?: string) {
  switch (type) {
    case "PRODUCT_APPROVED":
      return {
        label: "Approved",
        bg: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20",
        icon: CheckCircle2,
      };
    case "PRODUCT_REVISION_REQUIRED":
      return {
        label: "Revision required",
        bg: "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20",
        icon: AlertTriangle,
      };
    case "PRODUCT_REJECTED":
      return {
        label: "Rejected",
        bg: "bg-destructive/10 text-destructive border-destructive/20",
        icon: XCircle,
      };
    case "PRICE_UPDATE":
      return {
        label: "Price notice",
        bg: "bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/20",
        icon: Tag,
      };
    case "PRODUCT_REVIEW":
      return {
        label: "Under review",
        bg: "bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/20",
        icon: Clock,
      };
    case "ACCOUNT_REVIEW":
      return {
        label: "Account notice",
        bg: "bg-teal-500/10 text-teal-600 dark:text-teal-400 border-teal-500/20",
        icon: ShieldCheck,
      };
    default:
      return {
        label: "Admin notice",
        bg: "bg-secondary text-foreground border-border",
        icon: MessageSquare,
      };
  }
}

export function PayerntMessages({
  messages,
  products,
  unreadCount = 0,
  onBack,
  onMarkAsRead,
  onNavigateToProduct,
  onNavigateTab,
}: PayerntMessagesProps) {
  const [selectedMessageId, setSelectedMessageId] = useState<string | null>(() => {
    return messages.length > 0 ? messages[0].id || messages[0].messageId || null : null;
  });
  const [filterType, setFilterType] = useState<"ALL" | "UNREAD" | "REVIEWS" | "SYSTEM">("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  const filteredMessages = useMemo(() => {
    return messages.filter((m) => {
      const isUnread = !m.read && !m.readAt;
      const type = (m.messageType || m.type || "").toUpperCase();

      if (filterType === "UNREAD" && !isUnread) return false;
      if (
        filterType === "REVIEWS" &&
        !type.includes("PRODUCT") &&
        !type.includes("REVIEW") &&
        !type.includes("REVISION") &&
        !type.includes("APPROV") &&
        !type.includes("REJECT")
      ) {
        return false;
      }
      if (filterType === "SYSTEM" && (type.includes("PRODUCT") || type.includes("REVIEW"))) {
        return false;
      }

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchTitle = (m.title || "").toLowerCase().includes(q);
        const matchContent = (m.content || m.message || "").toLowerCase().includes(q);
        const matchProduct = (m.productName || "").toLowerCase().includes(q);
        if (!matchTitle && !matchContent && !matchProduct) return false;
      }

      return true;
    });
  }, [messages, filterType, searchQuery]);

  const selectedMessage = useMemo(() => {
    if (!selectedMessageId && filteredMessages.length > 0) {
      return filteredMessages[0];
    }
    return (
      messages.find((m) => m.id === selectedMessageId || m.messageId === selectedMessageId) ||
      filteredMessages[0] ||
      null
    );
  }, [selectedMessageId, messages, filteredMessages]);

  const handleSelectMessage = (msg: PayerntMessage) => {
    const id = msg.id || msg.messageId;
    if (id) {
      setSelectedMessageId(id);
      if (!msg.read && !msg.readAt) {
        onMarkAsRead(id);
      }
    }
  };

  const linkedProduct = useMemo(() => {
    if (!selectedMessage?.productId) return null;
    return products.find((p) => p.id === selectedMessage.productId) || null;
  }, [selectedMessage, products]);

  return (
    <div className="max-w-5xl mx-auto space-y-5 text-left pb-12">
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-card text-foreground hover:bg-secondary transition-colors cursor-pointer"
            title="Back"
          >
            <ArrowLeft className="h-4 w-4" />
          </button>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold text-foreground tracking-tight">
              Messages
            </h1>
            {unreadCount > 0 && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-medium text-xs border border-emerald-500/20 tabular-nums">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                {unreadCount} unread
              </span>
            )}
          </div>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search messages"
            className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-border bg-card text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
      </header>

      {/* Filter Pills */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1 text-xs">
        <button
          type="button"
          onClick={() => setFilterType("ALL")}
          className={`px-3 py-1.5 rounded-lg font-medium transition-colors cursor-pointer shrink-0 tabular-nums ${
            filterType === "ALL"
              ? "bg-foreground text-background"
              : "border border-border bg-card text-muted-foreground hover:text-foreground"
          }`}
        >
          All ({messages.length})
        </button>
        <button
          type="button"
          onClick={() => setFilterType("UNREAD")}
          className={`px-3 py-1.5 rounded-lg font-medium transition-colors cursor-pointer shrink-0 flex items-center gap-1.5 tabular-nums ${
            filterType === "UNREAD"
              ? "bg-foreground text-background"
              : "border border-border bg-card text-muted-foreground hover:text-foreground"
          }`}
        >
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span>Unread ({messages.filter((m) => !m.read && !m.readAt).length})</span>
        </button>
        <button
          type="button"
          onClick={() => setFilterType("REVIEWS")}
          className={`px-3 py-1.5 rounded-lg font-medium transition-colors cursor-pointer shrink-0 ${
            filterType === "REVIEWS"
              ? "bg-foreground text-background"
              : "border border-border bg-card text-muted-foreground hover:text-foreground"
          }`}
        >
          Product reviews
        </button>
        <button
          type="button"
          onClick={() => setFilterType("SYSTEM")}
          className={`px-3 py-1.5 rounded-lg font-medium transition-colors cursor-pointer shrink-0 ${
            filterType === "SYSTEM"
              ? "bg-foreground text-background"
              : "border border-border bg-card text-muted-foreground hover:text-foreground"
          }`}
        >
          System notices
        </button>
      </div>

      {/* Master-Detail Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Message List */}
        <div className="lg:col-span-5 rounded-2xl border border-border bg-card p-3 space-y-2 max-h-[680px] overflow-y-auto">
          {filteredMessages.length === 0 ? (
            <div className="p-8 text-center space-y-2.5">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-secondary mx-auto text-muted-foreground">
                <Inbox className="h-5 w-5" />
              </div>
              <div>
                <p className="font-medium text-sm text-foreground">No messages found</p>
                <p className="text-xs text-muted-foreground mt-1">
                  {filterType !== "ALL"
                    ? "Switch to All to view your message history"
                    : "Admin reviews and product notices appear here"}
                </p>
              </div>
            </div>
          ) : (
            filteredMessages.map((msg) => {
              const id = msg.id || msg.messageId || "";
              const isSelected = selectedMessage?.id === id || selectedMessage?.messageId === id;
              const isUnread = !msg.read && !msg.readAt;
              const badge = getMessageTypeBadge(msg.messageType || msg.type);
              const BadgeIcon = badge.icon;
              const CategoryIcon = getCategoryIcon(msg.productCategory, msg.productName);

              return (
                <div
                  key={id}
                  onClick={() => handleSelectMessage(msg)}
                  className={`p-3.5 rounded-xl border transition-colors cursor-pointer ${
                    isSelected
                      ? "bg-secondary border-foreground/25"
                      : "border-border/70 hover:bg-secondary/40 hover:border-border"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-secondary border border-border text-foreground">
                      <CategoryIcon className="h-4 w-4" />
                    </div>

                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 min-w-0">
                          {isUnread && (
                            <span
                              className="h-2 w-2 rounded-full bg-emerald-500 shrink-0"
                              title="Unread"
                            />
                          )}
                          <h4
                            className={`text-xs truncate ${
                              isUnread
                                ? "font-semibold text-foreground"
                                : "font-medium text-foreground/90"
                            }`}
                          >
                            {msg.title || "Admin notice"}
                          </h4>
                        </div>
                        <span className="text-[11px] text-muted-foreground shrink-0 tabular-nums">
                          {msg.createdAt
                            ? new Date(msg.createdAt).toLocaleDateString([], {
                                month: "short",
                                day: "numeric",
                              })
                            : "Recent"}
                        </span>
                      </div>

                      {msg.productName && (
                        <p className="text-[11px] font-medium text-emerald-600 dark:text-emerald-400 truncate mt-0.5">
                          {msg.productName}
                        </p>
                      )}

                      <p className="text-[11px] text-muted-foreground line-clamp-2 mt-1 leading-relaxed">
                        {msg.content || msg.message}
                      </p>

                      <div className="mt-2 flex items-center justify-between">
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-medium border ${badge.bg}`}
                        >
                          <BadgeIcon className="h-2.5 w-2.5" />
                          <span>{badge.label}</span>
                        </span>
                        {isUnread && (
                          <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium">
                            Unread
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Selected Message Detail */}
        <div className="lg:col-span-7 rounded-2xl border border-border bg-card p-5 sm:p-6 min-h-[420px] flex flex-col justify-between">
          {selectedMessage ? (
            <div className="space-y-5">
              <div className="border-b border-border pb-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {(() => {
                      const badge = getMessageTypeBadge(
                        selectedMessage.messageType || selectedMessage.type
                      );
                      const BadgeIcon = badge.icon;
                      return (
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border ${badge.bg}`}
                        >
                          <BadgeIcon className="h-3.5 w-3.5" />
                          <span>{badge.label}</span>
                        </span>
                      );
                    })()}
                    <span className="text-xs text-muted-foreground">
                      From {selectedMessage.senderName || "Payent Admin"}
                    </span>
                  </div>

                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
                    <Clock className="h-3.5 w-3.5" />
                    <span>
                      {selectedMessage.createdAt
                        ? new Date(selectedMessage.createdAt).toLocaleString([], {
                            dateStyle: "medium",
                            timeStyle: "short",
                          })
                        : "Recent"}
                    </span>
                  </div>
                </div>

                <h2 className="text-lg sm:text-xl font-semibold text-foreground tracking-tight">
                  {selectedMessage.title}
                </h2>
              </div>

              {selectedMessage.productId && (
                <div className="p-4 rounded-xl border border-border bg-secondary/35 flex items-center justify-between gap-4">
                  <div className="flex items-center gap-3 min-w-0">
                    {(() => {
                      const Icon = getCategoryIcon(
                        selectedMessage.productCategory,
                        selectedMessage.productName
                      );
                      return (
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-card border border-border text-foreground">
                          <Icon className="h-5 w-5" />
                        </div>
                      );
                    })()}
                    <div className="min-w-0">
                      <span className="text-[11px] text-muted-foreground block">
                        Linked listing
                      </span>
                      <p className="text-xs sm:text-sm font-medium text-foreground truncate">
                        {selectedMessage.productName || linkedProduct?.title || "Gear listing"}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {selectedMessage.productCategory || linkedProduct?.category || "Equipment"}
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => {
                      if (selectedMessage.productId && onNavigateToProduct) {
                        onNavigateToProduct(selectedMessage.productId);
                      } else if (onNavigateTab) {
                        onNavigateTab("products");
                      }
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-foreground text-background font-medium text-xs hover:opacity-90 transition-opacity cursor-pointer shrink-0"
                  >
                    <span>View product</span>
                    <ExternalLink className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              <div className="space-y-2">
                <h3 className="text-xs font-medium text-muted-foreground">Message</h3>
                <div className="p-4 rounded-xl border border-border bg-background text-foreground text-xs sm:text-sm leading-relaxed whitespace-pre-wrap">
                  {selectedMessage.content || selectedMessage.message}
                </div>
              </div>

              <div className="pt-4 border-t border-border flex items-center justify-between text-xs text-muted-foreground">
                <div className="flex items-center gap-1.5">
                  <Check className="h-3.5 w-3.5 text-emerald-500" />
                  <span>Verified notification</span>
                </div>
                <div>
                  Status:{" "}
                  <span className="font-medium text-foreground">
                    {selectedMessage.status || (selectedMessage.read ? "Read" : "Unread")}
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="m-auto text-center p-10 space-y-2.5">
              <MessageSquare className="h-8 w-8 text-muted-foreground mx-auto" />
              <p className="font-medium text-sm text-foreground">Select a message</p>
              <p className="text-xs text-muted-foreground">
                Choose a message from the list to view details and linked actions
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default PayerntMessages;
