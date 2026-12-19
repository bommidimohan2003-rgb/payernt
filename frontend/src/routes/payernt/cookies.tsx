import { createFileRoute } from "@tanstack/react-router";
import { LenderLegalPage } from "@/payernt/components/LenderLegalPage";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/cookies")({
  head: () =>
    getSeoMetadata({
      title: "Host Cookie Policy | paye₹nt",
      description:
        "How paye₹nt uses browser cookies and local storage inside the host portal.",
      path: "/payernt/cookies",
    }),
  component: () => <LenderLegalPage docKey="cookies" />,
});
