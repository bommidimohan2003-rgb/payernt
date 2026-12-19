import { createFileRoute } from "@tanstack/react-router";
import { LenderLegalPage } from "@/payernt/components/LenderLegalPage";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/refund")({
  head: () =>
    getSeoMetadata({
      title: "Host Refund & Cancellation Policy | paye₹nt",
      description:
        "Escrow holds, cancellations, deposits, and damage claim rules for paye₹nt hosts.",
      path: "/payernt/refund",
    }),
  component: () => <LenderLegalPage docKey="refund" />,
});
