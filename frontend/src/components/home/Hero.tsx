import React, { useState, useEffect } from "react";
import { ArrowRight } from "lucide-react";

export function Hero() {
  const [isDarkTheme, setIsDarkTheme] = useState(false);

  // Sync rendered studio product assets with root .dark class without SSR/CSR hydration mismatch
  useEffect(() => {
    if (typeof document === "undefined") return;
    const root = document.documentElement;
    const syncTheme = () => setIsDarkTheme(root.classList.contains("dark"));
    syncTheme();

    const observer = new MutationObserver(syncTheme);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);

  const handleScrollToExplore = () => {
    const section = document.getElementById("explore-rentals");
    if (section) {
      section.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <section
      aria-label="paYent Rentals Hero"
      className="relative w-full overflow-hidden bg-transparent py-4 sm:py-6 md:py-10 lg:py-12 transition-colors duration-200"
    >
      <div className="relative mx-auto max-w-7xl px-3 sm:px-6 lg:px-8">
        {/* Same two-column composition across mobile, tablet, and desktop */}
        <div className="grid grid-cols-[minmax(0,44fr)_minmax(0,56fr)] items-center gap-2 sm:gap-5 md:gap-6 lg:gap-10">
          {/* ========================================================
              LEFT COLUMN: Dot-Matrix Display Headline, Subhead & Pill CTA
              ======================================================== */}
          <div className="text-left max-w-xl space-y-2.5 sm:space-y-4 md:space-y-5 lg:space-y-6 min-w-0">
            <h1 className="text-[1.75rem] xs:text-[2.1rem] sm:text-[3rem] md:text-[3.5rem] lg:text-[4.25rem] xl:text-[4.75rem] font-sans tracking-[-0.03em] leading-[1.02]">
              <span className="sr-only">Rent Anything You Need</span>
              <span
                aria-hidden="true"
                className="block font-semibold leading-[1.04] text-transparent bg-clip-text bg-[radial-gradient(circle,#171717_0.95px,transparent_1.05px)] sm:bg-[radial-gradient(circle,#171717_1.25px,transparent_1.35px)] dark:bg-[radial-gradient(circle,#f5f5f5_0.95px,transparent_1.05px)] dark:sm:bg-[radial-gradient(circle,#f5f5f5_1.25px,transparent_1.35px)] [background-size:2.6px_2.6px] sm:[background-size:3.5px_3.5px]"
              >
                <span className="block">Rent</span>
                <span className="block pb-0.5">Anything</span>
              </span>
              <span
                aria-hidden="true"
                className="block font-semibold text-neutral-950 dark:text-white tracking-[-0.035em] mt-0.5"
              >
                You Need
              </span>
            </h1>

            <p className="text-[11px] sm:text-sm md:text-base lg:text-[1.15rem] leading-snug sm:leading-relaxed tracking-tight">
              <span className="font-semibold text-neutral-950 dark:text-white">
                Get What You Need,{" "}
              </span>
              <span className="font-normal text-neutral-500 dark:text-neutral-400">
                Without Owning It.
              </span>
            </p>

            <div className="pt-0.5 sm:pt-1">
              <button
                type="button"
                onClick={handleScrollToExplore}
                id="hero-explore-rentals-cta"
                className="group inline-flex items-center gap-2 sm:gap-3 pl-3.5 pr-1.5 py-1.5 sm:pl-6 sm:pr-2.5 sm:py-2.5 lg:pl-7 lg:pr-3 lg:py-3 rounded-full bg-neutral-950 text-white hover:bg-neutral-800 dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 text-[11px] sm:text-sm lg:text-[15px] font-medium transition-colors duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white focus-visible:ring-offset-2 whitespace-nowrap"
              >
                <span>Explore Rentals</span>
                <span className="inline-flex h-5 w-5 sm:h-7 sm:w-7 lg:h-8 lg:w-8 items-center justify-center rounded-full bg-white text-neutral-950 dark:bg-neutral-950 dark:text-white shrink-0">
                  <ArrowRight
                    className="h-3 w-3 sm:h-3.5 sm:w-3.5 lg:h-4 lg:w-4 stroke-[2] transition-transform duration-150 group-hover:translate-x-0.5 motion-reduce:transform-none"
                    aria-hidden="true"
                  />
                </span>
              </button>
            </div>
          </div>

          {/* ========================================================
              RIGHT COLUMN: Transparent Floating Product Trio (Same on Mobile & Desktop)
              ======================================================== */}
          <div className="relative w-full aspect-[16/10] max-h-[420px] select-none">
            {/* 1. BLACK OVER-EAR HEADPHONES (Left) */}
            <div className="absolute top-[11%] left-[2%] w-[37%] max-w-[230px] z-20 -rotate-[4deg]">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute bottom-[2%] left-[12%] right-[10%] h-[16%] rounded-full bg-black/15 dark:bg-black/75 blur-md sm:blur-lg"
              />
              <img
                src={isDarkTheme ? "/hero_headphones_dark.webp" : "/hero_headphones.webp"}
                alt="Matte black wireless over-ear headphones"
                width={746}
                height={819}
                className="relative w-full h-auto object-contain drop-shadow-[8px_12px_16px_rgba(0,0,0,0.20)] sm:drop-shadow-[12px_20px_24px_rgba(0,0,0,0.22)] dark:drop-shadow-[0_22px_32px_rgba(0,0,0,0.9)]"
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>

            {/* 2. SILVER LAPTOP (Top Right) */}
            <div className="absolute top-[3%] right-[1%] w-[50%] max-w-[330px] z-10">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute bottom-[2%] left-[12%] right-[8%] h-[18%] rounded-full bg-black/12 dark:bg-black/70 blur-lg sm:blur-xl rotate-[16deg]"
              />
              <img
                src={isDarkTheme ? "/hero_laptop_dark.webp" : "/hero_laptop.webp"}
                alt="Brushed silver laptop"
                width={944}
                height={680}
                className="relative w-full h-auto object-contain drop-shadow-[6px_12px_16px_rgba(0,0,0,0.16)] sm:drop-shadow-[10px_20px_26px_rgba(0,0,0,0.18)] dark:drop-shadow-[0_20px_32px_rgba(0,0,0,0.9)]"
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>

            {/* 3. DSLR CAMERA (Bottom Center) */}
            <div className="absolute bottom-[2%] left-[34%] w-[33%] max-w-[215px] z-30">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-[2%] left-[8%] right-[8%] h-[16%] rounded-full bg-black/18 dark:bg-black/80 blur-md sm:blur-lg"
              />
              <img
                src="/hero_camera_front.png"
                alt="Monochrome professional DSLR camera with zoom lens"
                width={833}
                height={809}
                className="relative w-full h-auto object-contain drop-shadow-[6px_12px_16px_rgba(0,0,0,0.22)] sm:drop-shadow-[10px_18px_22px_rgba(0,0,0,0.24)] dark:drop-shadow-[0_24px_34px_rgba(0,0,0,0.92)]"
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export default Hero;
