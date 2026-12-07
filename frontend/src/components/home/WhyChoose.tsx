import React from "react";
import {
  BadgePercent,
  Layers,
  ShieldCheck,
  Truck,
  Receipt,
  CalendarCheck,
  UserCheck,
  Headphones,
} from "lucide-react";

export function WhyChoose() {
  const benefits = [
    {
      title: "Affordable Rentals",
      desc: "High-value gear at flexible daily & weekly rates",
      icon: BadgePercent,
    },
    {
      title: "Wide Equipment Range",
      desc: "Cameras, drones, laptops, bikes, audio & tools",
      icon: Layers,
    },
    {
      title: "Secure Payment Holding",
      desc: "Funds held safely until verified handover & return",
      icon: ShieldCheck,
    },
    {
      title: "Delivery or Pickup",
      desc: "Doorstep delivery or direct local owner handoff",
      icon: Truck,
    },
    {
      title: "Transparent Pricing",
      desc: "Clear daily rates & deposits with zero hidden fees",
      icon: Receipt,
    },
    {
      title: "Flexible Booking",
      desc: "Book single shoots, trips, or multi-week runs",
      icon: CalendarCheck,
    },
    {
      title: "Verified Owners & Renters",
      desc: "Identity-checked members on every rental",
      icon: UserCheck,
    },
    {
      title: "Dedicated Support",
      desc: "Responsive help for updates, extensions & returns",
      icon: Headphones,
    },
  ];

  return (
    <section className="w-full py-5 sm:py-7 bg-white dark:bg-[#1E1E1E]">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-3.5 sm:mb-4">
          <h2 className="text-xl sm:text-2xl font-semibold tracking-tight text-neutral-950 dark:text-white">
            Why Choose paYent
          </h2>
        </div>

        <div className="flex lg:grid lg:grid-cols-8 gap-5 sm:gap-7 lg:gap-4 xl:gap-5 overflow-x-auto snap-x snap-mandatory pb-1 scrollbar-none">
          {benefits.map((b, idx) => {
            const Icon = b.icon;
            return (
              <div
                key={idx}
                className="snap-start shrink-0 w-[56vw] sm:w-[34vw] lg:w-auto flex flex-col gap-2 py-1.5 text-left"
              >
                <div className="h-9 w-9 shrink-0 rounded-xl border border-neutral-200 dark:border-neutral-700/80 bg-neutral-50 dark:bg-[#242424] flex items-center justify-center text-neutral-900 dark:text-white">
                  <Icon className="h-4 w-4 stroke-[1.75]" aria-hidden="true" />
                </div>
                <div className="space-y-1">
                  <h3 className="text-xs sm:text-sm font-semibold text-neutral-950 dark:text-white leading-snug">
                    {b.title}
                  </h3>
                  <p className="text-xs text-neutral-600 dark:text-neutral-400 leading-relaxed">
                    {b.desc}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export default WhyChoose;
