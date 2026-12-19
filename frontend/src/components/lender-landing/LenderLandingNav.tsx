import React, { useState } from "react";
import { Link } from "@tanstack/react-router";
import { Menu, X, Sun, Moon } from "lucide-react";
import { useTheme } from "@/hooks/useTheme";
import { LENDER_NAV_LINKS } from "./LenderLandingData";

export function LenderLandingNav() {
  const { theme, toggle: toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 w-full border-b border-border bg-background/95 backdrop-blur-sm">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Brand */}
        <Link
          to="/payernt"
          className="inline-flex items-center gap-2 shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-lg"
        >
          <span className="text-lg font-semibold tracking-tight text-foreground">
            paye<span className="text-foreground">₹</span>nt
          </span>
          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-secondary border border-border text-muted-foreground">
            Host portal
          </span>
        </Link>

        {/* Desktop Nav */}
        <nav
          aria-label="Lender portal navigation"
          className="hidden xl:flex items-center gap-1"
        >
          {LENDER_NAV_LINKS.map((item) => (
            <Link
              key={item.to}
              to={item.to as any}
              className="px-2.5 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground hover:bg-secondary/70 transition-colors whitespace-nowrap"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        {/* Right Actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="h-9 w-9 inline-flex items-center justify-center rounded-lg border border-border bg-card hover:bg-secondary text-foreground transition-colors cursor-pointer"
          >
            {theme === "dark" ? (
              <Sun className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Moon className="h-4 w-4" aria-hidden="true" />
            )}
          </button>

          <Link
            to="/payernt/dashboard"
            className="hidden sm:inline-flex items-center px-3 py-2 rounded-lg border border-border bg-card hover:bg-secondary text-xs font-medium text-foreground transition-colors whitespace-nowrap"
          >
            Host dashboard
          </Link>

          <Link
            to="/payernt/list"
            className="hidden sm:inline-flex items-center px-3.5 py-2 rounded-lg bg-foreground text-background hover:opacity-90 text-xs font-medium transition-opacity whitespace-nowrap"
          >
            List your gear
          </Link>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileOpen}
            className="xl:hidden h-9 w-9 inline-flex items-center justify-center rounded-lg border border-border bg-card hover:bg-secondary text-foreground transition-colors cursor-pointer"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="xl:hidden border-t border-border bg-card px-4 py-4 space-y-3">
          <nav aria-label="Mobile lender navigation" className="grid grid-cols-1 gap-1">
            {LENDER_NAV_LINKS.map((item) => (
              <Link
                key={item.to}
                to={item.to as any}
                onClick={() => setMobileOpen(false)}
                className="px-3 py-2.5 rounded-lg text-sm font-medium text-foreground hover:bg-secondary transition-colors"
              >
                {item.label}
              </Link>
            ))}
          </nav>

          <div className="pt-3 border-t border-border grid grid-cols-2 gap-2">
            <Link
              to="/payernt/dashboard"
              onClick={() => setMobileOpen(false)}
              className="inline-flex items-center justify-center px-3 py-2.5 rounded-lg border border-border bg-background text-xs font-medium text-foreground hover:bg-secondary transition-colors"
            >
              Host dashboard
            </Link>
            <Link
              to="/payernt/list"
              onClick={() => setMobileOpen(false)}
              className="inline-flex items-center justify-center px-3 py-2.5 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity"
            >
              List your gear
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
