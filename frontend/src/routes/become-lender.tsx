import { createFileRoute } from "@tanstack/react-router";
import { getSeoMetadata } from "@/utils/seo";
import { LenderLanding } from "@/pages/LenderLanding";

export const Route = createFileRoute("/become-lender")({
  head: () =>
    getSeoMetadata({
      title: "Become a Lender | paye₹nt Host Portal",
      description:
        "Turn idle tech gear into verified rental income with Aadhaar-verified borrowers, escrow-backed payments, and up to ₹50,000 protection coverage.",
      path: "/become-lender",
    }),
  component: LenderLanding,
});

export default Route;
