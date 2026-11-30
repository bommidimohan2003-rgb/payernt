import { createFileRoute } from "@tanstack/react-router";
import { lazy, Suspense } from "react";

export interface DeliveryKycSearchParams {
  partnerId?: string;
}

const DeliveryKyc = lazy(() => import("@/admin/pages/DeliveryKyc"));

export const Route = createFileRoute("/admin/delivery-kyc")({
  validateSearch: (search: Record<string, unknown>): DeliveryKycSearchParams => {
    const raw = typeof search.partnerId === "string" ? search.partnerId.trim() : undefined;
    // Optional partnerId: letters, digits, dash, underscore, max 64 chars
    if (raw && /^[A-Za-z0-9_-]{1,64}$/.test(raw)) {
      return { partnerId: raw };
    }
    return {};
  },
  component: () => (
    <Suspense
      fallback={
        <div className="h-64 flex items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
        </div>
      }
    >
      <DeliveryKyc />
    </Suspense>
  ),
});

export default Route;
