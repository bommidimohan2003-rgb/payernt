import { createFileRoute } from "@tanstack/react-router";
import { LenderLegalPage } from "@/payernt/components/LenderLegalPage";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/privacy")({
  head: () =>
    getSeoMetadata({
      title: "Host Privacy Policy | paye₹nt",
      description:
        "How paye₹nt protects host identity, Aadhaar KYC, listing media, and payout data.",
      path: "/payernt/privacy",
    }),
  component: () => <LenderLegalPage docKey="privacy" />,
});
