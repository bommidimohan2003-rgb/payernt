import { createFileRoute } from "@tanstack/react-router";
import { LenderLegalPage } from "@/payernt/components/LenderLegalPage";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/terms")({
  head: () =>
    getSeoMetadata({
      title: "Host Terms of Service | paye₹nt",
      description:
        "Terms for listing, pricing, handing over, and earning from your gear on paye₹nt.",
      path: "/payernt/terms",
    }),
  component: () => <LenderLegalPage docKey="terms" />,
});
