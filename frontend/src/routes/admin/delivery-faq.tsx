import { createFileRoute } from "@tanstack/react-router";
import { lazy, Suspense } from "react";

const DeliveryFaqs = lazy(() => import("@/admin/pages/DeliveryFaqs"));

export const Route = createFileRoute("/admin/delivery-faq")({
  component: () => (
    <Suspense
      fallback={
        <div className="h-64 flex items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
        </div>
      }
    >
      <DeliveryFaqs />
    </Suspense>
  ),
});

export default Route;
