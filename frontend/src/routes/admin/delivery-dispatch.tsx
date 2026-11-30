import { createFileRoute } from "@tanstack/react-router";
import { lazy, Suspense } from "react";

const DeliveryOrders = lazy(() => import("@/admin/pages/DeliveryOrders"));

export const Route = createFileRoute("/admin/delivery-dispatch")({
  component: () => (
    <Suspense
      fallback={
        <div className="h-64 flex items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
        </div>
      }
    >
      <DeliveryOrders />
    </Suspense>
  ),
});

export default Route;
