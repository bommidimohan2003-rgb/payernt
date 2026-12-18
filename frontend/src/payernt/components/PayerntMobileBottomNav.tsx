import React, { useState } from "react";
import { useNavigate, useRouterState } from "@tanstack/react-router";
import {
  Package,
  Calendar,
  Wallet,
  MoreHorizontal,
  MessageSquare,
  BarChart3,
  HelpCircle,
  Settings,
  Globe,
  User,
  LogOut,
  Bot,
  PlusCircle,
  ShieldCheck,
  LayoutDashboard,
  Bell,
  ArrowLeft,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { useLanguage, LanguageModal } from "@/i18n";
import { PayentAgentIcon } from "@/components/common/PayentAgentIcon";

interface PayerntMobileBottomNavProps {
  pendingRequestsCount?: number;
  unreadMessagesCount?: number;
  onLogout?: () => void;
}

export function PayerntMobileBottomNav({
  pendingRequestsCount = 0,
  unreadMessagesCount = 0,
  onLogout,
}: PayerntMobileBottomNavProps) {
  const navigate = useNavigate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const [isMoreOpen, setIsMoreOpen] = useState(false);
  const [isMoreExpanded, setIsMoreExpanded] = useState(false);
  const [isLangModalOpen, setIsLangModalOpen] = useState(false);
  const { tCommon, language } = useLanguage();

  const currentTab = (() => {
    if (pathname === "/payernt" || pathname === "/payernt/") return "list";
    if (pathname.startsWith("/payernt/products") && !pathname.startsWith("/payernt/products/create")) return "products";
    if (pathname.startsWith("/payernt/list") || pathname.startsWith("/payernt/products/create")) return "list";
    if (pathname.startsWith("/payernt/bookings") || pathname.startsWith("/payernt/requests")) return "bookings";
    if (pathname.startsWith("/payernt/wallet") || pathname.startsWith("/payernt/earnings")) return "wallet";
    if (pathname.startsWith("/payernt/dashboard")) return "dashboard";
    return "";
  })();

  const handleNav = (path: string) => {
    setIsMoreOpen(false);
    if (path === "/payernt/agent") {
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("open-payent-help-chat"));
      }
      return;
    }
    navigate({ to: path as any });
  };

  const getLanguageLabel = () => {
    if (language === "te") return "తెలుగు";
    if (language === "hi") return "हिन्दी";
    return "English";
  };

  const primaryTabs = [
    { id: "list", label: "Listings", icon: PlusCircle, path: "/payernt" },
    { id: "products", label: "Products", icon: Package, path: "/payernt/products" },
    {
      id: "bookings",
      label: "Bookings",
      icon: Calendar,
      path: "/payernt/bookings",
      badge: pendingRequestsCount > 0 ? pendingRequestsCount : undefined,
    },
    { id: "wallet", label: "Wallet", icon: Wallet, path: "/payernt/wallet" },
  ];

  const moreItems = [
    { id: "profile", label: "Profile & Account", icon: User, path: "/payernt/profile" },
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, path: "/payernt/dashboard" },
    { id: "analytics", label: "Analytics", icon: BarChart3, path: "/payernt/analytics" },
    { id: "kyc", label: "Aadhaar KYC", icon: ShieldCheck, path: "/payernt/kyc" },
    {
      id: "messages",
      label: tCommon.messages,
      icon: MessageSquare,
      path: "/payernt/messages",
      badge: unreadMessagesCount > 0 ? unreadMessagesCount : undefined,
    },
    {
      id: "notifications",
      label: "Notifications",
      icon: Bell,
      path: "/payernt/notifications",
    },
    {
      id: "agent",
      label: "Payent Agent",
      icon: Bot,
      path: "/payernt/agent",
    },
    { id: "settings", label: tCommon.settings, icon: Settings, path: "/payernt/settings" },
    { id: "help", label: tCommon.helpAndSupport, icon: HelpCircle, path: "/payernt/help" },
  ];

  const isMoreActive =
    isMoreOpen ||
    moreItems.some((item) => pathname.startsWith(item.path));

  return (
    <>
      {/* Apple-Style Compact Liquid Glass Dock + Separate Agent Button on Same Line */}
      <div className="fixed bottom-[calc(0.75rem+env(safe-area-inset-bottom,0px))] inset-x-3 z-40 sm:hidden pointer-events-none flex items-center justify-center gap-2">
        <nav
          className="pointer-events-auto flex-1 max-w-[310px] bg-white/55 dark:bg-[#1E1E1E]/55 backdrop-blur-2xl saturate-150 border border-white/60 dark:border-white/15 shadow-[0_12px_40px_rgba(0,0,0,0.14)] dark:shadow-[0_14px_44px_rgba(0,0,0,0.6)] rounded-full p-1 ring-1 ring-black/[0.04] dark:ring-white/[0.06]"
          aria-label="Lender Mobile Bottom Navigation"
        >
          <div className="grid grid-cols-5 gap-0.5 items-center w-full">
            {primaryTabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = currentTab === tab.id;
              return (
                <motion.button
                  key={tab.id}
                  type="button"
                  whileTap={{ scale: 0.92 }}
                  transition={{ type: "spring", stiffness: 500, damping: 30 }}
                  onClick={() => handleNav(tab.path)}
                  className={`relative flex flex-col items-center justify-center gap-0.5 min-h-[40px] py-0.5 px-1 rounded-full transition-colors duration-200 cursor-pointer ${
                    isActive
                      ? "text-white dark:text-neutral-950 font-semibold"
                      : "text-neutral-700 dark:text-neutral-300 hover:text-neutral-950 dark:hover:text-white"
                  }`}
                  aria-label={tab.label}
                  aria-current={isActive ? "page" : undefined}
                >
                  {isActive && (
                    <motion.span
                      layoutId="payernt-dock-active-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      className="absolute inset-0 rounded-full bg-neutral-950 dark:bg-white shadow-sm"
                      aria-hidden="true"
                    />
                  )}

                  <div className="relative z-10 flex items-center justify-center">
                    <Icon className="h-4 w-4 stroke-[1.85]" />
                    {tab.badge !== undefined && (
                      <span className="absolute -top-1.5 -right-2 flex h-3.5 min-w-[14px] px-1 items-center justify-center rounded-full bg-neutral-950 dark:bg-white text-[8px] font-bold text-white dark:text-neutral-950 ring-2 ring-white dark:ring-neutral-950 tabular-nums">
                        {tab.badge}
                      </span>
                    )}
                  </div>
                  <span className="relative z-10 text-[9px] tracking-tight leading-none truncate max-w-full px-0.5">
                    {tab.label}
                  </span>
                </motion.button>
              );
            })}

            {/* 5th Tab: More */}
            <motion.button
              type="button"
              whileTap={{ scale: 0.92 }}
              transition={{ type: "spring", stiffness: 500, damping: 30 }}
              onClick={() => setIsMoreOpen(true)}
              className={`relative flex flex-col items-center justify-center gap-0.5 min-h-[40px] py-0.5 px-1 rounded-full transition-colors duration-200 cursor-pointer ${
                isMoreActive
                  ? "text-white dark:text-neutral-950 font-semibold"
                  : "text-neutral-700 dark:text-neutral-300 hover:text-neutral-950 dark:hover:text-white"
              }`}
              aria-label={tCommon.more}
            >
              {isMoreActive && (
                <motion.span
                  layoutId="payernt-dock-active-pill"
                  transition={{ type: "spring", stiffness: 420, damping: 32 }}
                  className="absolute inset-0 rounded-full bg-neutral-950 dark:bg-white shadow-sm"
                  aria-hidden="true"
                />
              )}

              <div className="relative z-10 flex items-center justify-center">
                <MoreHorizontal className="h-4 w-4 stroke-[1.85]" />
                {unreadMessagesCount > 0 && (
                  <span className="absolute -top-1 -right-1 flex h-2 w-2 rounded-full bg-emerald-500 ring-2 ring-white dark:ring-neutral-950" />
                )}
              </div>
              <span className="relative z-10 text-[9px] tracking-tight leading-none">
                {tCommon.more}
              </span>
            </motion.button>
          </div>
        </nav>

        {/* Separate Agent Button on Same Line (Not Combined) */}
        <motion.button
          type="button"
          whileTap={{ scale: 0.92 }}
          transition={{ type: "spring", stiffness: 500, damping: 30 }}
          onClick={() => handleNav("/payernt/agent")}
          aria-label="Payent Agent"
          title="Payent Agent"
          className={`pointer-events-auto h-11 w-11 shrink-0 rounded-full backdrop-blur-2xl saturate-150 border shadow-[0_12px_40px_rgba(0,0,0,0.18)] dark:shadow-[0_14px_44px_rgba(0,0,0,0.6)] ring-1 ring-black/[0.04] dark:ring-white/[0.06] flex items-center justify-center transition-colors duration-200 cursor-pointer ${
            pathname.startsWith("/payernt/agent")
              ? "bg-neutral-950 text-white border-neutral-950 dark:bg-white dark:text-neutral-950 dark:border-white"
              : "bg-neutral-900 text-white border-white/15 dark:bg-[#1E1E1E] dark:text-white dark:border-white/20 hover:bg-neutral-950"
          }`}
        >
          <PayentAgentIcon size={20} showAccent />
        </motion.button>
      </div>

      {/* More Menu Sheet Modal */}
      <AnimatePresence>
        {isMoreOpen && (
          <div className="fixed inset-0 z-50 sm:hidden flex flex-col justify-end">
            {/* Backdrop */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setIsMoreOpen(false)}
              className="absolute inset-0 bg-black/60 backdrop-blur-xs"
            />

            {/* Bottom Sheet Drawer */}
            <motion.div
              initial={{ y: "100%" }}
              animate={{ y: 0 }}
              exit={{ y: "100%" }}
              transition={{ type: "spring", damping: 25, stiffness: 280 }}
              drag="y"
              dragConstraints={{ top: 0, bottom: 0 }}
              dragElastic={{ top: 0.08, bottom: 0.35 }}
              onDragEnd={(_e, info) => {
                if (info.offset.y > 90 || info.velocity.y > 400) {
                  if (isMoreExpanded) {
                    setIsMoreExpanded(false);
                  } else {
                    setIsMoreOpen(false);
                  }
                } else if (info.offset.y < -50) {
                  setIsMoreExpanded(true);
                }
              }}
              className={`relative z-10 w-full flex flex-col rounded-t-3xl bg-white dark:bg-[#1E1E1E] border-t border-neutral-200/90 dark:border-white/[0.1] px-5 pt-2 pb-[max(env(safe-area-inset-bottom),20px)] shadow-2xl space-y-3 overflow-hidden transition-[max-height] duration-300 ${
                isMoreExpanded ? "max-h-[88vh]" : "max-h-[58vh]"
              }`}
            >
              {/* Clickable / Draggable Top Handle Line (moves drawer up/down) */}
              <div className="flex flex-col items-center shrink-0">
                <button
                  type="button"
                  onClick={() => setIsMoreExpanded((prev) => !prev)}
                  className="py-1.5 px-8 cursor-pointer group focus:outline-none"
                  aria-label={isMoreExpanded ? "Move drawer downward" : "Move drawer upward"}
                >
                  <span className="block w-11 h-1.5 rounded-full bg-neutral-300 dark:bg-neutral-700 group-hover:bg-neutral-400 dark:group-hover:bg-neutral-500 transition-colors" />
                </button>

                <div className="w-full flex items-center justify-between pt-1 pb-1">
                  <button
                    type="button"
                    onClick={() => {
                      setIsMoreOpen(false);
                      setIsMoreExpanded(false);
                    }}
                    className="h-8 px-2.5 rounded-full bg-neutral-100 hover:bg-neutral-200 dark:bg-white/[0.06] dark:hover:bg-white/10 inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-800 dark:text-neutral-200 cursor-pointer transition-colors"
                    aria-label="Back"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    <span>Back</span>
                  </button>
                  <span className="text-sm font-bold text-neutral-900 dark:text-white font-display">
                    {tCommon.moreOptions}
                  </span>
                  <div className="w-14" aria-hidden="true" />
                </div>
              </div>

              {/* Items List (Scrollbar Hidden) */}
              <div className="space-y-1 flex-1 overflow-y-auto scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
                {moreItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleNav(item.path)}
                      className="w-full flex items-center justify-between p-3 rounded-2xl text-xs font-bold text-neutral-700 dark:text-neutral-300 hover:text-black dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-white/[0.06] active:scale-[0.99] transition-colors min-h-[48px] cursor-pointer"
                    >
                      <div className="flex items-center gap-3">
                        <div className="p-2 rounded-xl bg-neutral-100 dark:bg-white/[0.06] text-neutral-800 dark:text-neutral-200">
                          <Icon className="h-4 w-4 stroke-[1.8]" />
                        </div>
                        <span className="text-sm font-semibold">{item.label}</span>
                      </div>
                      {item.badge !== undefined && (
                        <span className="h-4 min-w-4 px-1.5 rounded-full bg-neutral-900 text-white dark:bg-white dark:text-black text-[10px] font-semibold flex items-center justify-center">
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}

                {/* Languages Option directly below Settings */}
                <button
                  type="button"
                  onClick={() => {
                    setIsMoreOpen(false);
                    setIsLangModalOpen(true);
                  }}
                  className="w-full flex items-center justify-between p-3 rounded-2xl text-xs font-bold text-neutral-700 dark:text-neutral-300 hover:text-black dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-white/[0.06] active:scale-[0.99] transition-colors min-h-[48px] cursor-pointer"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-xl bg-neutral-100 dark:bg-white/[0.06] text-neutral-800 dark:text-neutral-200">
                      <Globe className="h-4 w-4 stroke-[1.8]" />
                    </div>
                    <span className="text-sm font-semibold">{tCommon.languages}</span>
                  </div>
                  <span className="text-xs font-semibold px-2 py-0.5 rounded-lg bg-neutral-200/80 dark:bg-white/10 text-neutral-800 dark:text-neutral-200">
                    {getLanguageLabel()}
                  </span>
                </button>

                {onLogout && (
                  <div className="pt-2 border-t border-neutral-200/80 dark:border-white/10 mt-2">
                    <button
                      type="button"
                      onClick={() => {
                        setIsMoreOpen(false);
                        onLogout();
                      }}
                      className="w-full flex items-center gap-3 p-3 rounded-2xl text-xs font-bold text-neutral-600 dark:text-neutral-400 hover:text-black dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-white/[0.06] active:scale-[0.99] transition-colors min-h-[48px] cursor-pointer"
                    >
                      <div className="p-2 rounded-xl bg-neutral-100 dark:bg-white/[0.06] text-neutral-700 dark:text-neutral-300">
                        <LogOut className="h-4 w-4" />
                      </div>
                      <span className="text-sm font-semibold">{tCommon.logout}</span>
                    </button>
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <LanguageModal isOpen={isLangModalOpen} onClose={() => setIsLangModalOpen(false)} />
    </>
  );
}

export default PayerntMobileBottomNav;
