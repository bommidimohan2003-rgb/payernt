import React, { useState, useEffect } from "react";
import { ArrowRight } from "lucide-react";

const HERO_CAPTION = "Get What You Need, Without Owning It.";

export function Hero() {
  const [currentText, setCurrentText] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);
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

  // Smooth continuous typewriter animation on the single caption, respecting reduced motion
  useEffect(() => {
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      setCurrentText(HERO_CAPTION);
      return;
    }

    let timer: ReturnType<typeof setTimeout>;

    if (!isDeleting) {
      if (currentText.length < HERO_CAPTION.length) {
        timer = setTimeout(() => {
          setCurrentText(HERO_CAPTION.slice(0, currentText.length + 1));
        }, 46);
      } else {
        timer = setTimeout(() => {
          setIsDeleting(true);
        }, 2200);
      }
    } else {
      if (currentText.length > 0) {
        timer = setTimeout(() => {
          setCurrentText(HERO_CAPTION.slice(0, currentText.length - 1));
        }, 24);
      } else {
        timer = setTimeout(() => {
          setIsDeleting(false);
        }, 320);
      }
    }

    return () => clearTimeout(timer);
  }, [currentText, isDeleting]);

  const handleScrollToExplore = () => {
    const section = document.getElementById("explore-rentals");
    if (section) {
      section.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <section
      aria-label="paYent Rentals Hero"
      className="relative w-full overflow-hidden bg-white dark:bg-[#1E1E1E] py-2.5 sm:py-3.5 md:py-4 lg:py-5 transition-colors duration-200"
    >
      {/* Studio Window-Pane Lighting (Light Mode) & Overhead Softbox (Dark Mode) */}
      <div
        className="pointer-events-none absolute inset-y-0 right-0 w-[82%] sm:w-[74%] md:w-[68%] opacity-[0.1] dark:opacity-0"
        style={{
          maskImage: "linear-gradient(to left, rgba(0,0,0,1) 45%, rgba(0,0,0,0) 100%)",
          WebkitMaskImage: "linear-gradient(to left, rgba(0,0,0,1) 45%, rgba(0,0,0,0) 100%)",
        }}
        aria-hidden="true"
      >
        <div className="absolute inset-0 bg-[linear-gradient(126deg,transparent_12%,rgba(0,0,0,0.6)_24%,transparent_36%,rgba(0,0,0,0.65)_48%,transparent_60%,rgba(0,0,0,0.45)_72%,transparent_82%)]" />
      </div>

      <div
        className="pointer-events-none absolute inset-y-0 right-0 w-[82%] sm:w-[74%] md:w-[68%] opacity-0 dark:opacity-100"
        style={{
          maskImage: "linear-gradient(to left, rgba(0,0,0,1) 40%, rgba(0,0,0,0) 100%)",
          WebkitMaskImage: "linear-gradient(to left, rgba(0,0,0,1) 40%, rgba(0,0,0,0) 100%)",
        }}
        aria-hidden="true"
      >
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_68%_46%,rgba(255,255,255,0.065)_0%,rgba(255,255,255,0.02)_42%,transparent_72%)]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-3 sm:px-6 lg:px-8">
        {/* Identical two-column composition across mobile, tablet, and desktop */}
        <div className="grid grid-cols-[minmax(0,48fr)_minmax(0,52fr)] items-center gap-2 sm:gap-4 md:gap-5 lg:gap-6 min-h-[155px] sm:min-h-[180px] md:min-h-[220px] lg:min-h-[300px]">
          {/* ========================================================
              LEFT COLUMN (48%): Editorial Typography & CTA
              ======================================================== */}
          <div className="z-10 text-left max-w-xl py-1 pr-1 sm:pr-2 md:pr-4">
            {/* Main Heading: Dot-matrix typography for Rent / Anything, Medium for You Need */}
            <h1 className="text-[1.45rem] sm:text-[1.85rem] md:text-[2.25rem] lg:text-[2.85rem] xl:text-[3.15rem] font-sans tracking-tight leading-[1.08] text-balance">
              <span className="sr-only">Rent Anything You Need</span>
              <span
                aria-hidden="true"
                className="block font-extrabold leading-[1.2] pb-0.5 text-transparent bg-clip-text bg-[radial-gradient(circle,#171717_0.95px,transparent_1.05px)] sm:bg-[radial-gradient(circle,#171717_1.05px,transparent_1.15px)] dark:bg-[radial-gradient(circle,#f5f5f5_0.95px,transparent_1.05px)] dark:sm:bg-[radial-gradient(circle,#f5f5f5_1.05px,transparent_1.15px)] [background-size:2.5px_2.5px] sm:[background-size:3px_3px]"
              >
                <span className="block">Rent</span>
                <span className="block pb-1">Anything</span>
              </span>
              <span aria-hidden="true" className="block font-medium text-neutral-950 dark:text-white mt-0.5 sm:mt-1">
                You Need
              </span>
            </h1>

            {/* Horizontal Monochrome Accent Divider (Empty track that fills with black/white) */}
            <div
              className="w-10 sm:w-12 md:w-14 h-[4px] sm:h-[4.5px] md:h-[5px] rounded-full border border-neutral-950/35 dark:border-white/35 bg-transparent overflow-hidden mt-2 mb-2 sm:mt-3 sm:mb-3"
              aria-hidden="true"
            >
              <div
                className="h-full bg-neutral-950 dark:bg-white rounded-full transition-[width] duration-100 ease-out"
                style={{ width: `${Math.round((currentText.length / HERO_CAPTION.length) * 100)}%` }}
              />
            </div>

            {/* Editorial Subhead Caption */}
            <div className="py-0.5">
              <p className="border-l-2 border-neutral-950 dark:border-white pl-2 sm:pl-3 text-[11px] sm:text-sm md:text-[0.95rem] lg:text-[1.0625rem] leading-snug tracking-tight lg:whitespace-nowrap">
                <span className="font-medium text-neutral-900 dark:text-neutral-100">
                  Get What You Need,{" "}
                </span>
                <span className="font-normal text-neutral-500 dark:text-neutral-400">
                  Without Owning It.
                </span>
              </p>
            </div>

            {/* Outlined Pill CTA Button */}
            <div className="mt-2.5 sm:mt-3 md:mt-3.5 flex items-center">
              <button
                type="button"
                onClick={handleScrollToExplore}
                id="hero-explore-rentals-cta"
                className="group inline-flex items-center gap-1.5 sm:gap-2.5 min-h-[38px] sm:min-h-[44px] px-3.5 py-1.5 sm:px-6 sm:py-2.5 rounded-full border border-neutral-950 dark:border-white bg-transparent text-neutral-950 dark:text-white hover:bg-neutral-950 hover:text-white dark:hover:bg-white dark:hover:text-neutral-950 text-[11px] sm:text-xs md:text-sm font-semibold transition-colors duration-150 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white whitespace-nowrap"
              >
                <span>Explore Rentals</span>
                <ArrowRight className="h-3.5 w-3.5 sm:h-4 sm:w-4 stroke-[1.75] group-hover:translate-x-1 transition-transform motion-reduce:transform-none" aria-hidden="true" />
              </button>
            </div>
          </div>

          {/* ========================================================
              RIGHT COLUMN (52%): Standalone Studio Trio with Grounded Contact Shadows
              Single <img> per product swapped dynamically via isDarkTheme
              ======================================================== */}
          <div className="relative w-full h-[155px] sm:h-[180px] md:h-[220px] lg:h-[300px] select-none">
            {/* 1. SILVER LAPTOP */}
            <div className="absolute -top-[2%] right-[1%] sm:-top-[2%] sm:right-[3%] md:-top-[2%] md:right-[4%] lg:-top-[8%] xl:-top-[9%] lg:right-[5%] w-[55%] sm:w-[50%] md:w-[48%] lg:w-[47%] max-w-[300px] z-10">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-[3%] left-[10%] right-[8%] h-[20%] rounded-full bg-black/12 dark:bg-black/70 blur-md rotate-[26deg]"
              />
              <img
                src={isDarkTheme ? "/hero_laptop_dark.webp" : "/hero_laptop.webp"}
                alt="Brushed silver laptop"
                width={944}
                height={680}
                className="relative w-full h-auto object-contain drop-shadow-[8px_16px_18px_rgba(0,0,0,0.20)] dark:drop-shadow-[0_18px_28px_rgba(0,0,0,0.92)]"
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>

            {/* 2. BLACK OVER-EAR HEADPHONES */}
            <div className="absolute top-[12%] left-[0%] sm:top-[13%] sm:left-[0%] md:top-[14%] md:left-[1%] lg:top-[14%] lg:left-[1%] w-[35%] sm:w-[32%] md:w-[31%] lg:w-[30%] max-w-[180px] z-20 rotate-[6deg]">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute bottom-[1%] left-[14%] right-[4%] h-[18%] rounded-full bg-black/15 dark:bg-black/75 blur-md"
              />
              <img
                src={isDarkTheme ? "/hero_headphones_dark.webp" : "/hero_headphones.webp"}
                alt="Matte black wireless over-ear headphones"
                width={746}
                height={819}
                className="relative w-full h-auto object-contain drop-shadow-[10px_18px_18px_rgba(0,0,0,0.26)] dark:drop-shadow-[0_20px_28px_rgba(0,0,0,0.95)]"
                loading="eager"
                fetchPriority="high"
                decoding="async"
              />
            </div>

            {/* 3. MONOCHROME DSLR CAMERA — front-facing PNG with balanced spacing from headphones & laptop */}
            <div className="absolute -bottom-[4%] left-[37%] sm:-bottom-[4%] sm:left-[36%] md:-bottom-[4%] md:left-[35%] lg:-bottom-[4%] lg:left-[36%] w-[29%] sm:w-[28%] md:w-[26%] lg:w-[25%] max-w-[160px] z-30">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-[3%] left-[8%] right-[2%] h-[18%] rounded-full bg-black/18 dark:bg-black/80 blur-md"
              />
              <img
                src="/hero_camera_front.png"
                alt="Monochrome professional DSLR camera with zoom lens"
                width={833}
                height={809}
                className="relative w-full h-auto object-contain drop-shadow-[10px_18px_20px_rgba(0,0,0,0.28)] dark:drop-shadow-[0_22px_30px_rgba(0,0,0,0.95)]"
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
