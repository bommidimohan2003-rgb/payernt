import type { ReactNode } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { ShareProductModal } from "@/components/common/ShareProductModal";

export function MainLayout({
  children,
  hideFooter,
  hideNavbar,
}: {
  children: ReactNode;
  hideFooter?: boolean;
  hideNavbar?: boolean;
}) {
  return (
    <div className="min-h-screen flex flex-col pb-[calc(7.5rem+env(safe-area-inset-bottom,0px))] md:pb-32 bg-background text-foreground transition-colors duration-200">
      {!hideNavbar && <Navbar />}
      <main className="flex-1">{children}</main>
      {!hideFooter && <Footer />}
      <ShareProductModal />
    </div>
  );
}

