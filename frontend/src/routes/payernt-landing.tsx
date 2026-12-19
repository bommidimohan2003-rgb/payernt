import { createFileRoute } from "@tanstack/react-router";
import { getSeoMetadata } from "@/utils/seo";
import { LenderLanding } from "@/pages/LenderLanding";

export const Route = createFileRoute("/payernt-landing")({
  head: () =>
    getSeoMetadata({
      title: "paye₹nt Host Portal — Turn Idle Tech Gear Into Verified Rental Income",
      description:
        "List cameras, laptops, drones, audio gear and tools with Aadhaar-verified borrowers, escrow-backed payments and up to ₹50,000 protection coverage.",
      path: "/payernt-landing",
    }),
  component: LenderLanding,
});

export default Route;
