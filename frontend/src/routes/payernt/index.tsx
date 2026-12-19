import { createFileRoute } from "@tanstack/react-router";
import { LenderLanding } from "@/pages/LenderLanding";
import { getSeoMetadata } from "@/utils/seo";

export const Route = createFileRoute("/payernt/")({
  head: () =>
    getSeoMetadata({
      title: "paye₹nt Host Portal — Turn Idle Tech Gear Into Verified Rental Income",
      description:
        "List cameras, laptops, drones, audio gear and tools with Aadhaar-verified borrowers, escrow-backed payments and up to ₹50,000 protection coverage.",
      path: "/payernt",
    }),
  component: PayerntHomeLandingPage,
});

function PayerntHomeLandingPage() {
  return (
    <div className="w-full -mx-2 sm:-mx-0">
      <LenderLanding hideNav />
    </div>
  );
}

export default Route;
