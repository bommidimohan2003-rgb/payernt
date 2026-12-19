import React from "react";
import { LenderLandingNav } from "@/components/lender-landing/LenderLandingNav";
import {
  HeroSection,
  TrustBarSection,
  ProblemSection,
  SolutionSection,
  FeaturesAndPresetsSection,
  HowItWorksSection,
  BenefitsSection,
  CaseStudiesSection,
  TestimonialsSection,
  FaqsSection,
  FinalCtaSection,
  LenderLandingFooter,
} from "@/components/lender-landing/LenderLandingSections";

export function PayerntLenderLanding({ hideNav = false }: { hideNav?: boolean }) {
  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground transition-colors duration-200">
      {!hideNav && <LenderLandingNav />}
      <main className="flex-1">
        <HeroSection />
        <TrustBarSection />
        <ProblemSection />
        <SolutionSection />
        <FeaturesAndPresetsSection />
        <HowItWorksSection />
        <BenefitsSection />
        <CaseStudiesSection />
        <TestimonialsSection />
        <FaqsSection />
        <FinalCtaSection />
      </main>
      <LenderLandingFooter />
    </div>
  );
}

export default PayerntLenderLanding;
