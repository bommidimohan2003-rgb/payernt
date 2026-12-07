import React from "react";
import { Search, CalendarCheck, ShieldCheck } from "lucide-react";

export function HowItWorks() {
  const steps = [
    {
      num: "01",
      name: "Discover",
      caption: "Create an account and choose verified gear near you",
      icon: Search,
    },
    {
      num: "02",
      name: "Book",
      caption: "Select rental dates and complete escrow-protected payment",
      icon: CalendarCheck,
    },
    {
      num: "03",
      name: "Enjoy and return",
      caption: "Receive your equipment, use it, and return on schedule",
      icon: ShieldCheck,
    },
  ];

  return (
    <section className="w-full py-5 sm:py-7 bg-white dark:bg-[#1E1E1E]">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-3.5 sm:mb-4">
          <h2 className="text-xl sm:text-2xl font-semibold tracking-tight text-neutral-950 dark:text-white">
            How paYent Works
          </h2>
        </div>

        <div className="flex md:grid md:grid-cols-3 gap-5 md:gap-10 lg:gap-12 overflow-x-auto snap-x snap-mandatory pb-1 scrollbar-none max-w-4xl">
          {steps.map((s) => {
            const Icon = s.icon;
            return (
              <div
                key={s.num}
                className="snap-start shrink-0 w-[68vw] sm:w-[44vw] md:w-auto flex flex-col gap-2.5 py-2 text-left"
              >
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-neutral-200 dark:border-neutral-700/80 bg-neutral-50 dark:bg-[#242424] text-neutral-950 dark:text-white">
                    <Icon className="h-4 w-4 stroke-[1.75]" aria-hidden="true" />
                  </div>
                  <span className="text-xs font-mono font-medium text-neutral-500 dark:text-neutral-400 tabular-nums">
                    {s.num}
                  </span>
                </div>

                <div className="space-y-1">
                  <h3 className="text-sm sm:text-base font-semibold text-neutral-950 dark:text-white">
                    {s.name}
                  </h3>
                  <p className="text-xs sm:text-sm text-neutral-600 dark:text-neutral-400 leading-relaxed">
                    {s.caption}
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

export default HowItWorks;
