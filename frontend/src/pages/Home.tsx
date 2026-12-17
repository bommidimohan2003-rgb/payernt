import React, { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Hero } from "@/components/home/Hero";
import { Categories } from "@/components/home/Categories";
import { ExploreRentals } from "@/components/home/ExploreRentals";
import { NewArrivals } from "@/components/home/NewArrivals";
import { RecentlyViewed } from "@/components/home/RecentlyViewed";
import { RecommendedForYou } from "@/components/home/RecommendedForYou";
import { CustomerReviews } from "@/components/home/CustomerReviews";
import { HowItWorks } from "@/components/home/HowItWorks";
import { WhyChoose } from "@/components/home/WhyChoose";
import { MainLayout } from "@/layouts/MainLayout";
import { JsonLd } from "@/components/common/JsonLd";

const orgSchema = {
  "@type": "Organization",
  name: "paYent Rentals",
  url: "https://payent.com",
  logo: "https://payent.com/brand/payent-logo-512.png",
  sameAs: [
    "https://twitter.com/payent",
    "https://instagram.com/payent",
    "https://linkedin.com/company/payent",
    "https://youtube.com/@payent",
  ],
  contactPoint: {
    "@type": "ContactPoint",
    email: "payentsupport@gmail.com",
    contactType: "customer support",
  },
};

const websiteSchema = {
  "@type": "WebSite",
  name: "paYent Rentals",
  url: "https://payent.com",
  potentialAction: {
    "@type": "SearchAction",
    target: "https://payent.com/browse?q={search_term_string}",
    "query-input": "required name=search_term_string",
  },
};

const HOME_REVEAL_SESSION_KEY = "payent:home_revealed";
let hasPlayedHomeReveal = false;

export default function Home() {
  const [isRevealing, setIsRevealing] = useState(false);
  const shouldReduceMotion = useReducedMotion();

  useEffect(() => {
    let alreadyRevealed = hasPlayedHomeReveal;
    try {
      if (sessionStorage.getItem(HOME_REVEAL_SESSION_KEY) === "true") {
        alreadyRevealed = true;
      }
    } catch {}

    if (alreadyRevealed) return;

    hasPlayedHomeReveal = true;
    try {
      sessionStorage.setItem(HOME_REVEAL_SESSION_KEY, "true");
    } catch {}

    setIsRevealing(true);
    const timer = setTimeout(
      () => setIsRevealing(false),
      shouldReduceMotion ? 150 : 1250,
    );
    return () => clearTimeout(timer);
  }, [shouldReduceMotion]);

  return (
    <MainLayout>
      <AnimatePresence>
        {isRevealing && (
          <motion.div
            key="home-reveal-loader"
            initial={{ opacity: 1 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0, transition: { duration: 0.4, ease: [0.22, 1, 0.36, 1] } }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-white/65 dark:bg-[#121212]/70 backdrop-blur-2xl pointer-events-none select-none"
            aria-label="Loading home content"
            role="status"
          >
            <motion.div
              initial={{ rotate: 0, scale: 0.9, opacity: 0.85 }}
              animate={
                shouldReduceMotion
                  ? { opacity: [0.7, 1, 0.7] }
                  : {
                      rotate: 360,
                      scale: [0.9, 1.05, 1.15],
                      opacity: 1,
                    }
              }
              exit={
                shouldReduceMotion
                  ? { opacity: 0 }
                  : {
                      scale: 1.65,
                      opacity: 0,
                      transition: { duration: 0.38, ease: [0.22, 1, 0.36, 1] },
                    }
              }
              transition={{
                duration: 1.25,
                ease: [0.4, 0, 0.2, 1],
              }}
              className="grid grid-cols-2 gap-1.5"
              aria-hidden="true"
            >
              {[0, 1, 2, 3].map((index) => {
                const isPrimaryDiagonal = index === 0 || index === 3;
                return (
                  <motion.span
                    key={index}
                    animate={
                      shouldReduceMotion
                        ? undefined
                        : {
                            scale: isPrimaryDiagonal
                              ? [0.85, 1.24, 0.95, 1.18]
                              : [0.95, 0.85, 1.24, 1.18],
                          }
                    }
                    transition={{
                      duration: 1.25,
                      ease: "easeInOut",
                    }}
                    className="h-[18px] w-[18px] rounded-[5px] border-2 border-neutral-950 dark:border-white"
                  />
                );
              })}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <JsonLd schema={orgSchema} />
      <JsonLd schema={websiteSchema} />

      {/* 1. Text-Focused Editorial Hero Section */}
      <Hero />

      {/* 2. 6 Canonical Categories with Circular Line Icons & Subcategories */}
      <Categories />

      {/* 3. Explore Rentals Section (#explore-rentals with Filters & Sort) */}
      <ExploreRentals />

      {/* 4. New Arrivals (Sorted Newest First with Pagination) */}
      <NewArrivals />

      {/* 5. Recently Viewed (Logged-in only; hidden if empty) */}
      <RecentlyViewed />

      {/* 6. Recommended For You (Personalized with Popular Fallback) */}
      <RecommendedForYou />

      {/* 7. Customer Reviews ("Real Stories, Real Experiences" Carousel) */}
      <CustomerReviews />

      {/* 8. How paYent Works (3-Step Connected Flow) */}
      <HowItWorks />

      {/* 9. Why Choose paYent (10 Verified Platform Benefits) */}
      <WhyChoose />
    </MainLayout>
  );
}
