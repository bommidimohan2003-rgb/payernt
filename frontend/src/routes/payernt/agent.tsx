import { useEffect } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/agent")({
  head: () =>
    getSeoMetadata({
      title: "Payent Agent — Lender AI Assistant | Payernt",
      description:
        "Instant automated assistant for equipment listings, rental approvals, wallet payouts, and 10s video inspection.",
      path: "/payernt/agent",
    }),
  component: PayerntAgentRoute,
});

function PayerntAgentRoute() {
  const navigate = useNavigate();

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("open-payent-help-chat"));
    }
    navigate({ to: "/payernt", replace: true });
  }, [navigate]);

  return null;
}
