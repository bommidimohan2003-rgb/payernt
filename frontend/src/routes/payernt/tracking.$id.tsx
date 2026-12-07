import { lazy, Suspense } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { getSeoMetadata } from "@/utils/seo";

const LenderDeliveryTracking = lazy(
  () => import("@/pages/LenderDeliveryTracking")
);

export const Route = createFileRoute("/payernt/tracking/$id")({
  head: ({ params }) =>
    getSeoMetadata({
      title: "Delivery Boy Tracking | paye₹nt",
      description:
        "Real-time OSRM GPS tracking of the assigned delivery partner for your paye₹nt rental.",
      path: `/payernt/tracking/${params.id}`,
    }),
  component: () => (
    <Suspense
      fallback={
        <div className="min-h-[60vh] flex items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
        </div>
      }
    >
      <LenderDeliveryTracking />
    </Suspense>
  ),
});
