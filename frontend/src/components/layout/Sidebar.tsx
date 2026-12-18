import React, { useState } from "react";
import { Link, useRouterState, useNavigate } from "@tanstack/react-router";
import {
  Bell,
  Heart,
  LayoutDashboard,
  MessageSquare,
  Package,
  User,
  Globe,
  LogOut,
  ShieldCheck,
  Sparkles,
  Headphones,
  ArrowRight,
  Lock,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/hooks/useAuth";
import { useUnreadMessages } from "@/hooks/useUnreadMessages";
import { useLanguage, LanguageModal } from "@/i18n";

export function Sidebar() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { unreadCount } = useUnreadMessages();
  const { tCommon, language } = useLanguage();
  const [isLangModalOpen, setIsLangModalOpen] = useState(false);

  const getLanguageLabel = () => {
    if (language === "te") return "తెలుగు";
    if (language === "hi") return "हिन्दी";
    return "English";
  };

  const navItems = [
    { to: "/dashboard", icon: LayoutDashboard, label: tCommon.overview },
    { to: "/orders", icon: Package, label: tCommon.orders },
    { to: "/wishlist", icon: Heart, label: tCommon.wishlist },
    { to: "/notifications", icon: Bell, label: tCommon.notifications },
    { to: "/messages", icon: MessageSquare, label: tCommon.messages },
    { to: "/profile", icon: User, label: tCommon.profile },
  ];

  return (
    <>
      <aside className="hidden lg:flex flex-col items-center w-16 shrink-0 sticky top-20 h-fit space-y-2.5 pb-8">
        <nav
          aria-label="Renter Workspace Navigation"
          className="w-full p-2 space-y-1.5 bg-white dark:bg-[#1E1E1E] border border-neutral-200 dark:border-neutral-700/80 rounded-2xl shadow-xs flex flex-col items-center"
        >
          {/* Compact Workspace Symbol Header */}
          <div
            title={`Creator Workspace (${user?.role === "lender" ? "Lender" : "Renter"})`}
            aria-label={`Creator Workspace (${user?.role === "lender" ? "Lender" : "Renter"})`}
            className="w-10 h-9 mb-1 border-b border-neutral-200/80 dark:border-neutral-700/80 flex items-center justify-center"
          >
            <span className="h-6 w-6 rounded-lg bg-neutral-950 dark:bg-white text-white dark:text-neutral-950 text-[11px] font-semibold grid place-items-center">
              {user?.role === "lender" ? "L" : "R"}
            </span>
          </div>

          {/* Icon-Only Navigation Items */}
          {navItems.map((it) => {
            const active = pathname === it.to;
            const isMessages = it.to === "/messages";
            return (
              <Link
                key={it.to}
                to={it.to}
                title={it.label}
                aria-label={it.label}
                className={cn(
                  "relative h-10 w-10 rounded-xl flex items-center justify-center transition-colors",
                  active
                    ? "bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 shadow-xs"
                    : "text-neutral-600 dark:text-neutral-400 hover:text-neutral-950 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-[#262626]"
                )}
              >
                <it.icon
                  className={cn(
                    "h-4 w-4",
                    active ? "text-white dark:text-neutral-950" : "text-neutral-600 dark:text-neutral-400"
                  )}
                  aria-hidden="true"
                />
                {isMessages && unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-emerald-500 text-white text-[10px] font-bold flex items-center justify-center leading-none tabular-nums">
                    {unreadCount > 99 ? "99+" : unreadCount}
                  </span>
                )}
              </Link>
            );
          })}

          {/* Languages Icon */}
          <button
            type="button"
            onClick={() => setIsLangModalOpen(true)}
            title={`${tCommon.languages} (${getLanguageLabel()})`}
            aria-label={`${tCommon.languages} (${getLanguageLabel()})`}
            className="h-10 w-10 rounded-xl flex items-center justify-center text-neutral-600 dark:text-neutral-400 hover:text-neutral-950 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-[#262626] transition-colors cursor-pointer"
          >
            <Globe className="h-4 w-4" aria-hidden="true" />
          </button>

          {/* Logout Icon */}
          {user && (
            <div className="pt-1.5 border-t border-neutral-200/80 dark:border-neutral-700/80 w-full flex justify-center">
              <button
                type="button"
                onClick={() => {
                  logout();
                  navigate({ to: "/" });
                }}
                title={tCommon.logout}
                aria-label={tCommon.logout}
                className="h-10 w-10 rounded-xl flex items-center justify-center text-neutral-600 dark:text-neutral-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-neutral-100 dark:hover:bg-[#262626] transition-colors cursor-pointer"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          )}

          {/* Compact Escrow Symbol */}
          <div className="pt-1.5 border-t border-neutral-200/80 dark:border-neutral-700/80 w-full flex justify-center">
            <div
              title="Escrow Protected • Bookings use 4-digit handover PIN verification and deposit escrow."
              aria-label="Escrow Protected"
              className="h-9 w-10 rounded-xl bg-neutral-50 dark:bg-[#262626] border border-neutral-200 dark:border-neutral-700/80 grid place-items-center text-neutral-800 dark:text-neutral-200"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
          </div>
        </nav>

        {/* Compact Concierge Symbol Link */}
        <Link
          to="/support"
          title="Production Concierge • Chat With Concierge"
          aria-label="Production Concierge"
          className="h-11 w-11 rounded-2xl bg-neutral-950 text-white hover:bg-neutral-800 dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 border border-neutral-200 dark:border-neutral-700/80 shadow-xs grid place-items-center transition-colors"
        >
          <Headphones className="h-4 w-4" aria-hidden="true" />
        </Link>
      </aside>

      <LanguageModal isOpen={isLangModalOpen} onClose={() => setIsLangModalOpen(false)} />
    </>
  );
}

export default Sidebar;
