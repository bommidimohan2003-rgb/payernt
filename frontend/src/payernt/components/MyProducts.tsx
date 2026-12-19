import React, { useState, useMemo } from "react";
import {
  Package,
  Plus,
  Power,
  Trash2,
  Edit3,
  Eye,
  CheckCircle2,
  AlertCircle,
  Clock,
  IndianRupee,
  Sparkles,
  Star,
  ShieldCheck,
  Filter,
  X,
  MapPin,
  Tag,
  ArrowLeft,
  Video,
  AlertTriangle,
  ArrowRight,
  Search,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";
import type { PayerntProduct, VerificationStatus } from "../types";
import { resolveProductImageUrl, resolveProductDailyRate } from "../productUtils";
import { HoldButton } from "@/components/reactbits/HoldButton";

export interface MyProductsProps {
  products: PayerntProduct[];
  onToggleAvailability: (productId: string) => Promise<{ success: boolean; error?: string } | void> | void;
  onDeleteProduct: (productId: string) => Promise<{ success: boolean; error?: string } | void> | void;
  onUpdateProduct?: (productId: string, updates: Partial<PayerntProduct>) => Promise<{ success: boolean; product?: PayerntProduct; error?: string }> | void;
  onAddNewGear: () => void;
  onNavigateToRequests: () => void;
  onBack?: () => void;
  onInspectProduct?: (product: PayerntProduct) => void;
  onEditProduct?: (product: PayerntProduct) => void;
}

export function MyProducts({
  products,
  onToggleAvailability,
  onDeleteProduct,
  onUpdateProduct,
  onAddNewGear,
  onNavigateToRequests,
  onBack,
  onInspectProduct,
  onEditProduct,
}: MyProductsProps) {
  const navigate = useNavigate();
  const [filterTab, setFilterTab] = useState<"all" | "approved" | "under_review" | "draft" | "paused">("all");
  const [searchQuery, setSearchQuery] = useState("");

  // Delete Confirmation Dialog State
  const [productToDelete, setProductToDelete] = useState<PayerntProduct | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const isApprovedProduct = (p: PayerntProduct) =>
    p.verificationStatus === "approved" ||
    p.verificationStatus === "verified" ||
    p.status === "approved" ||
    p.status === "active";

  const isUnderReviewProduct = (p: PayerntProduct) =>
    p.verificationStatus === "under_review" ||
    p.verificationStatus === "submitted" ||
    p.verificationStatus === "needs_correction" ||
    p.status === "under_review" ||
    p.status === "pending" ||
    p.status === "pending_admin_review" ||
    p.status === "pending_confirmation" ||
    p.status === "revision_required";

  // Filter products by tab + search query, ordered highest to lowest daily rate
  const filteredProducts = products
    .filter((p) => {
      const q = searchQuery.trim().toLowerCase();
      if (q) {
        const hay = `${p.title || ""} ${p.name || ""} ${p.category || ""} ${p.brand || ""} ${p.model || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (filterTab === "all") return true;
      if (filterTab === "approved") return isApprovedProduct(p);
      if (filterTab === "under_review") return isUnderReviewProduct(p);
      if (filterTab === "draft") return p.verificationStatus === "draft" || p.status === "draft";
      if (filterTab === "paused") return p.availabilityStatus === "paused";
      return true;
    })
    .sort((a, b) => resolveProductDailyRate(b, 0) - resolveProductDailyRate(a, 0));

  const getStatusBadge = (verificationStatus?: VerificationStatus, status?: string) => {
    const effStatus = verificationStatus || status;

    if (effStatus === "draft") {
      return (
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-neutral-200 border border-white/15">
          Draft
        </span>
      );
    }
    if (
      effStatus === "under_review" ||
      effStatus === "submitted" ||
      effStatus === "pending" ||
      effStatus === "pending_admin_review" ||
      effStatus === "pending_confirmation"
    ) {
      return (
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-amber-300 border border-amber-400/30 flex items-center gap-1">
          <Clock className="h-3 w-3 stroke-[1.75]" /> Pending review
        </span>
      );
    }
    if (effStatus === "needs_correction" || effStatus === "revision_required") {
      return (
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-orange-300 border border-orange-400/30 flex items-center gap-1">
          <AlertCircle className="h-3 w-3 stroke-[1.75]" /> Needs correction
        </span>
      );
    }
    if (effStatus === "rejected") {
      return (
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-red-300 border border-red-400/30 flex items-center gap-1">
          <X className="h-3 w-3 stroke-[1.75]" /> Rejected
        </span>
      );
    }
    if (effStatus === "approved" || effStatus === "verified" || effStatus === "active") {
      return (
        <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-emerald-300 border border-emerald-400/30 flex items-center gap-1">
          <CheckCircle2 className="h-3 w-3 stroke-[1.75]" /> Approved
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-black/65 backdrop-blur-md text-neutral-200 border border-white/15">
        Listed
      </span>
    );
  };

  const handleInspect = (product: PayerntProduct) => {
    if (onInspectProduct) {
      onInspectProduct(product);
    } else {
      try {
        navigate({ to: "/payernt/products/$id", params: { id: String(product.id) } });
      } catch {
        navigate({ to: `/payernt/products/${product.id}` as any });
      }
    }
  };

  const handleEdit = (product: PayerntProduct) => {
    if (onEditProduct) {
      onEditProduct(product);
    } else {
      try {
        navigate({ to: "/payernt/products/$id/edit", params: { id: String(product.id) } });
      } catch {
        navigate({ to: `/payernt/products/${product.id}/edit` as any });
      }
    }
  };

  const handleConfirmDelete = async () => {
    if (!productToDelete) return;
    setIsDeleting(true);
    try {
      const res = await onDeleteProduct(productToDelete.id);
      if (res && typeof res === "object" && res.success === false) {
        toast.error(res.error || "Failed to delete product.");
        return;
      }
      toast.success(`"${productToDelete.title || productToDelete.name || "Equipment"}" listing deleted successfully.`);
      setProductToDelete(null);
    } catch (err: any) {
      toast.error(err?.message || "Failed to delete product.");
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="w-full space-y-4 text-left pb-6">
      {/* Back Button */}
      {onBack && (
        <div>
          <button
            onClick={onBack}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border border-border/80 bg-card hover:bg-secondary text-xs font-semibold text-foreground transition-colors cursor-pointer shadow-2xs group"
          >
            <ArrowLeft className="h-3.5 w-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Back to Dashboard</span>
          </button>
        </div>
      )}

      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-2.5 min-w-0">
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-foreground font-display truncate">
            My equipment listings
          </h1>
          <span className="text-xs font-mono text-muted-foreground tabular-nums shrink-0">
            {products.length} {products.length === 1 ? "item" : "items"}
          </span>
        </div>

        <button
          onClick={onAddNewGear}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 hover:opacity-90 text-xs font-medium transition-[transform,opacity] active:scale-[0.98] cursor-pointer shrink-0 ml-auto"
        >
          <Plus className="h-4 w-4 stroke-[1.75]" />
          <span>Add equipment</span>
        </button>
      </div>

      {/* Search & Filter Strip */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="h-4 w-4 stroke-[1.75] text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search listings"
            className="w-full h-9 pl-9 pr-8 rounded-lg border border-border bg-card text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-foreground/15 transition-colors"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground cursor-pointer transition-colors"
              aria-label="Clear search"
            >
              <X className="h-3.5 w-3.5 stroke-[1.75]" />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0 no-scrollbar">
          {[
            { id: "all", label: `All (${products.length})` },
            {
              id: "approved",
              label: `Live (${products.filter(isApprovedProduct).length})`,
            },
            {
              id: "under_review",
              label: `Review (${products.filter(isUnderReviewProduct).length})`,
            },
            {
              id: "draft",
              label: `Drafts (${
                products.filter((p) => p.verificationStatus === "draft" || p.status === "draft").length
              })`,
            },
            {
              id: "paused",
              label: `Paused (${
                products.filter((p) => p.availabilityStatus === "paused").length
              })`,
            },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setFilterTab(tab.id as any)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors cursor-pointer border tabular-nums ${
                filterTab === tab.id
                  ? "bg-neutral-950 text-white border-neutral-950 dark:bg-white dark:text-neutral-950 dark:border-white"
                  : "bg-card hover:bg-secondary text-muted-foreground hover:text-foreground border-border"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Products Grid */}
      {filteredProducts.length === 0 ? (
        <div className="p-12 text-center rounded-2xl border border-dashed border-border bg-secondary/15 space-y-3">
          <div className="h-12 w-12 rounded-2xl bg-secondary text-muted-foreground flex items-center justify-center mx-auto border border-border">
            <Package className="h-6 w-6 opacity-70" />
          </div>
          <h3 className="text-sm font-bold text-foreground">No listings found in this filter</h3>
          <p className="text-xs text-muted-foreground max-w-sm mx-auto">
            You haven't listed any equipment matching this criteria yet.
          </p>
          <button
            onClick={onAddNewGear}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-accent-primary hover:bg-accent-hover text-white text-xs font-bold active:scale-[0.98] transition-colors cursor-pointer mt-1"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>List a Product</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 sm:gap-4">
          {filteredProducts.map((product) => {
            const dailyRate = resolveProductDailyRate(product, 0);
            const hasVideo = Boolean(product.videoUrl || (product as any).video_url);
            const imgUrl = resolveProductImageUrl(product);
            const isPaused = product.availabilityStatus === "paused";

            return (
              <div
                key={product.id}
                onClick={() => handleInspect(product)}
                className="group relative w-full aspect-[4/4.6] min-h-[216px] sm:min-h-[248px] flex flex-col justify-between rounded-2xl overflow-hidden bg-neutral-950 border border-border/80 shadow-xs hover:shadow-md transition-shadow duration-200 cursor-pointer p-3 select-none"
              >
                {/* 1. COMPACT PRODUCT PHOTO */}
                <div className="absolute inset-0 w-full h-full overflow-hidden bg-neutral-900 pointer-events-none">
                  {imgUrl ? (
                    <img
                      src={imgUrl}
                      alt={product.title || product.name || "Equipment"}
                      className="w-full h-full object-cover object-center pointer-events-none"
                      loading="lazy"
                    />
                  ) : (
                    <div className="w-full h-full flex flex-col items-center justify-center text-muted-foreground/40 p-4 text-center bg-neutral-900">
                      <Package className="h-8 w-8 mb-1.5 opacity-40 text-neutral-400 stroke-[1.5]" />
                      <span className="text-[11px] font-medium text-neutral-400">No image</span>
                    </div>
                  )}

                  {/* Soft bottom gradient overlay for readability */}
                  <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/30 via-45% to-transparent pointer-events-none" />
                </div>

                {/* 2. TOP STATUS & QUICK ACTIONS */}
                <div className="relative z-10 flex items-start justify-between gap-1.5 pointer-events-auto">
                  <div className="flex items-center gap-1 flex-wrap">
                    {!isApprovedProduct(product) ? (
                      getStatusBadge(product.verificationStatus, product.status)
                    ) : isPaused ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-black/65 backdrop-blur-md px-2 py-0.5 text-[11px] font-medium text-amber-300 border border-amber-400/30">
                        <Clock className="h-3 w-3 text-amber-300 stroke-[1.75]" />
                        <span>Paused</span>
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-black/65 backdrop-blur-md px-2 py-0.5 text-[11px] font-medium text-emerald-300 border border-emerald-400/30">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        <span>Live</span>
                      </span>
                    )}

                    {product.rating && Number(product.rating) > 0 && (
                      <div className="flex items-center gap-0.5 bg-black/65 backdrop-blur-md text-white text-[11px] font-medium px-1.5 py-0.5 rounded-full border border-white/15 tabular-nums">
                        <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                        <span>{Number(product.rating).toFixed(1)}</span>
                      </div>
                    )}

                    {hasVideo && (
                      <div
                        className="flex items-center justify-center bg-black/65 backdrop-blur-md text-white/90 h-5 w-5 rounded-full border border-white/15"
                        title="10s Inspection Video Available"
                      >
                        <Video className="h-3 w-3 stroke-[1.75]" />
                      </div>
                    )}
                  </div>

                  {/* Top-right Pause/Resume, Edit & Delete buttons */}
                  <div className="flex items-center gap-1 shrink-0">
                    {isApprovedProduct(product) && (
                      <button
                        type="button"
                        onClick={async (e) => {
                          e.stopPropagation();
                          e.preventDefault();
                          const res = await onToggleAvailability(product.id);
                          if (!res || res.success !== false) {
                            toast.success(
                              isPaused
                                ? "Listing is now Live for renters"
                                : "Listing paused"
                            );
                          }
                        }}
                        className={`h-7 w-7 rounded-lg backdrop-blur-md transition-colors border flex items-center justify-center cursor-pointer ${
                          isPaused
                            ? "bg-amber-500/85 hover:bg-amber-500 text-white border-amber-400/50"
                            : "bg-black/60 hover:bg-black/85 text-emerald-400 border-white/15"
                        }`}
                        title={isPaused ? "Resume listing" : "Pause listing"}
                        aria-label={isPaused ? "Resume listing" : "Pause listing"}
                      >
                        <Power className="h-3.5 w-3.5 stroke-[1.75]" />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        e.preventDefault();
                        handleEdit(product);
                      }}
                      className="h-7 w-7 rounded-lg bg-black/60 hover:bg-black/85 backdrop-blur-md text-white/90 hover:text-white transition-colors border border-white/15 flex items-center justify-center cursor-pointer"
                      title="Edit listing"
                    >
                      <Edit3 className="h-3.5 w-3.5 stroke-[1.75]" />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        e.preventDefault();
                        setProductToDelete(product);
                      }}
                      className="h-7 w-7 rounded-lg bg-black/60 hover:bg-destructive text-neutral-200 hover:text-white backdrop-blur-md transition-colors border border-white/15 flex items-center justify-center cursor-pointer"
                      title="Delete listing"
                    >
                      <Trash2 className="h-3.5 w-3.5 stroke-[1.75]" />
                    </button>
                  </div>
                </div>

                {/* 3. BOTTOM OVERLAY: CATEGORY, TITLE, RATE & INSPECT */}
                <div className="relative z-10 space-y-1.5 mt-auto text-left pointer-events-auto">
                  {product.category && (
                    <span className="inline-block text-[11px] font-medium text-white/75 truncate max-w-full">
                      {product.category}
                    </span>
                  )}
                  <h3
                    className="font-semibold text-sm leading-snug line-clamp-1 text-white"
                    title={product.title || product.name}
                  >
                    {product.title || product.name || "Untitled Equipment"}
                  </h3>

                  <div className="flex items-center justify-between gap-2">
                    <div className="text-sm font-semibold font-mono text-white leading-none tabular-nums">
                      ₹{Number(dailyRate).toLocaleString("en-IN")}
                      <span className="text-[11px] font-normal text-white/75 ml-0.5 font-sans">/d</span>
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        e.preventDefault();
                        handleInspect(product);
                      }}
                      className="rounded-lg py-1 px-2.5 text-[11px] font-medium inline-flex items-center justify-center gap-1 bg-white/95 hover:bg-white text-neutral-950 transition-colors cursor-pointer shrink-0"
                      title="Inspect equipment details"
                    >
                      <span>Inspect</span>
                      <ArrowRight className="h-3 w-3 stroke-[1.75]" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ============================================================ */}
      {/* SAFE DELETE CONFIRMATION DIALOG */}
      {/* ============================================================ */}
      {productToDelete && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-md flex items-center justify-center p-4">
          <div className="bg-surface-modal border border-border rounded-2xl max-w-md w-full p-6 space-y-4 shadow-elevation-3 animate-in zoom-in-95 duration-200 text-left">
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-2xl bg-destructive/10 text-destructive flex items-center justify-center border border-destructive/20 shrink-0">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-foreground">Delete Equipment Listing?</h3>
                <p className="text-xs text-muted-foreground">
                  This action is permanent and cannot be undone.
                </p>
              </div>
            </div>

            <div className="p-3 rounded-2xl bg-secondary/40 border border-border flex items-center gap-3">
              <div className="h-12 w-12 rounded-xl overflow-hidden bg-secondary shrink-0 border border-border flex items-center justify-center">
                {resolveProductImageUrl(productToDelete) ? (
                  <img
                    src={resolveProductImageUrl(productToDelete)}
                    alt={productToDelete.title || "Equipment"}
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <Package className="h-5 w-5 text-muted-foreground" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <span className="text-[10px] font-bold uppercase text-muted-foreground block truncate">
                  {productToDelete.category}
                </span>
                <span className="text-xs font-bold text-foreground block truncate">
                  {productToDelete.title || productToDelete.name}
                </span>
                <span className="text-[11px] font-mono text-muted-foreground block">
                  ₹{resolveProductDailyRate(productToDelete, 0).toLocaleString("en-IN")}/day
                </span>
              </div>
            </div>

            <p className="text-xs text-muted-foreground leading-relaxed">
              Are you sure you want to delete this listing? It will be removed from your catalog and will no longer accept new rental bookings.
            </p>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
              <button
                type="button"
                onClick={() => setProductToDelete(null)}
                className="px-4 py-2 rounded-xl border border-border hover:bg-secondary text-xs font-semibold text-foreground transition-colors cursor-pointer"
              >
                Cancel
              </button>
              <HoldButton
                variant="destructive"
                duration={1500}
                holdText="Hold to permanently delete..."
                completeText="Deleted"
                disabled={isDeleting}
                onHold={handleConfirmDelete}
                className="text-xs py-2 px-4"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Hold to Delete Listing</span>
              </HoldButton>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default MyProducts;
