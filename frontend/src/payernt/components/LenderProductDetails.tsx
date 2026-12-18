import React, { useState, useEffect, useMemo } from "react";
import { useNavigate, useParams } from "@tanstack/react-router";
import { BackButton } from "@/components/common/BackButton";
import {
  Package,
  Clock,
  ShieldCheck,
  Power,
  Trash2,
  Edit3,
  MapPin,
  Video,
  AlertTriangle,
  Check,
  Loader2,
} from "lucide-react";
import { toast } from "sonner";
import { usePayernt } from "../context";
import { getOptimizedImageUrl } from "@/utils/images";
import type { PayerntProduct } from "../types";
import payerntApi from "../payerntApiService";
import { VendorAvailabilityCalendar } from "./VendorAvailabilityCalendar";
import {
  resolveProductImageUrl,
  resolveProductDailyRate,
  normalizePayerntProduct,
} from "../productUtils";

const PRODUCT_REAL_VIDEOS: Record<string, string> = {
  "prod-1792661636447":
    "https://res.cloudinary.com/dvyendk6j/video/upload/v1792661547/sieetnzml3bw1lnu1o5l.webm",
  "prod-1792662405953":
    "https://res.cloudinary.com/dvyendk6j/video/upload/v1792662346/bd7frz9yrjjo4gpxry6v.webm",
  "prod-1792993514066":
    "https://res.cloudinary.com/dvyendk6j/video/upload/v1792993462/g1zwcru3wloqtek8b95o.webm",
  "prod-1792996506773":
    "https://res.cloudinary.com/dvyendk6j/video/upload/v1792996422/bnb6l42nl1bvon0uwlhb.webm",
};

function parseSpecsEntries(rawSpecs: unknown): Array<[string, string]> {
  if (!rawSpecs) return [];
  let obj: Record<string, unknown> | null = null;
  if (typeof rawSpecs === "string") {
    try {
      const parsed = JSON.parse(rawSpecs);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        obj = parsed as Record<string, unknown>;
      }
    } catch {
      return [];
    }
  } else if (typeof rawSpecs === "object" && !Array.isArray(rawSpecs)) {
    obj = rawSpecs as Record<string, unknown>;
  }
  if (!obj) return [];
  return Object.entries(obj)
    .filter(([, val]) => val !== null && val !== undefined && String(val).trim() !== "")
    .map(([key, val]) => [
      key
        .replace(/([A-Z])/g, " $1")
        .replace(/_/g, " ")
        .replace(/^\w/, (c) => c.toUpperCase())
        .trim(),
      String(val).trim(),
    ]);
}

export function LenderProductDetails({ productId: propId }: { productId?: string }) {
  const navigate = useNavigate();
  const params = useParams({ strict: false }) as { id?: string; productId?: string };
  const productId = propId || params.id || params.productId || "";
  const { userProducts, toggleAvailability, deleteProduct, updateProduct } = usePayernt();

  const [product, setProduct] = useState<PayerntProduct | null>(null);
  const [isLoadingProduct, setIsLoadingProduct] = useState(true);
  const [isEditingPrice, setIsEditingPrice] = useState(false);
  const [newPrice, setNewPrice] = useState("");
  const [isSavingPrice, setIsSavingPrice] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isTogglingAvailability, setIsTogglingAvailability] = useState(false);

  // Time-Slot & Availability Settings
  const [allowHalfDay, setAllowHalfDay] = useState(true);
  const [morningSlotEnabled, setMorningSlotEnabled] = useState(true);
  const [afternoonSlotEnabled, setAfternoonSlotEnabled] = useState(true);
  const [fullDaySlotEnabled, setFullDaySlotEnabled] = useState(true);
  const [halfDayRate, setHalfDayRate] = useState<string>("");
  const [bufferMinutes, setBufferMinutes] = useState(60);
  const [blockedDates, setBlockedDates] = useState<string[]>([]);
  const [isSavingConfig, setIsSavingConfig] = useState(false);

  useEffect(() => {
    if (!productId) return;
    payerntApi.getProductAvailabilityConfig(productId).then((res) => {
      if (res.success && res.config) {
        setAllowHalfDay(res.config.allowHalfDay ?? true);
        setMorningSlotEnabled(res.config.morningSlotEnabled ?? true);
        setAfternoonSlotEnabled(res.config.afternoonSlotEnabled ?? true);
        setFullDaySlotEnabled(res.config.fullDaySlotEnabled ?? true);
        setHalfDayRate(res.config.halfDayRate ? String(res.config.halfDayRate) : "");
        setBufferMinutes(res.config.bufferMinutes || 60);
        setBlockedDates(res.config.blockedDates || []);
      }
    });
  }, [productId]);

  useEffect(() => {
    if (!productId) {
      setIsLoadingProduct(false);
      return;
    }

    const found = userProducts.find(
      (p) =>
        String(p.id) === String(productId) ||
        String(p.title).toLowerCase().replace(/\s+/g, "-") === productId
    );

    if (found) {
      const canonical = normalizePayerntProduct(found);
      setProduct(canonical);
      const rate = resolveProductDailyRate(canonical, 0);
      setNewPrice(String(rate));
      setIsLoadingProduct(false);
    } else {
      setIsLoadingProduct(true);
      payerntApi
        .getProductById(productId)
        .then((res) => {
          if (res.success && res.product) {
            const canonical = normalizePayerntProduct(res.product);
            setProduct(canonical);
            const rate = resolveProductDailyRate(canonical, 0);
            setNewPrice(String(rate));
          }
        })
        .catch((e) => {
          console.warn("[LenderProductDetails] Error fetching product:", e);
        })
        .finally(() => {
          setIsLoadingProduct(false);
        });
    }
  }, [productId, userProducts]);

  const specsEntries = useMemo(() => {
    if (!product) return [];
    const raw = (product as any).specifications ?? (product as any).specs;
    return parseSpecsEntries(raw);
  }, [product]);

  if (isLoadingProduct) {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center text-center p-8 gap-3 max-w-5xl mx-auto">
        <div className="w-10 h-10 rounded-xl bg-secondary border border-border flex items-center justify-center">
          <Loader2 className="w-5 h-5 text-muted-foreground animate-spin" />
        </div>
        <p className="text-sm font-medium text-muted-foreground">
          Loading listing details
        </p>
      </div>
    );
  }

  if (!product) {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center text-center p-8 gap-4 max-w-5xl mx-auto">
        <div className="w-12 h-12 rounded-xl bg-secondary border border-border flex items-center justify-center">
          <Package className="w-6 h-6 text-muted-foreground" />
        </div>
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-foreground">Listing not found</h2>
          <p className="text-sm text-muted-foreground max-w-sm">
            This equipment listing may have been removed or is unavailable.
          </p>
        </div>
        <BackButton fallback="/payernt/products" label="Back to products" />
      </div>
    );
  }

  const isApproved =
    product.status === "published" ||
    product.status === "approved" ||
    product.verificationStatus === "approved" ||
    product.isApproved === true ||
    product.approved === true;

  const isPending =
    product.status === "pending_approval" ||
    product.status === "pending" ||
    product.status === "under_review";

  const isAvailable =
    product.availabilityStatus === "available" ||
    (typeof product.availability === "string" && product.availability === "available") ||
    Boolean(product.isAvailable);

  const dailyRate = resolveProductDailyRate(product, 0);
  const weeklyRate = Number(
    product.pricing?.weekly ??
      (product as any).weekly_rate ??
      (product as any).weeklyRate ??
      Math.round(dailyRate * 7 * 0.85)
  );
  const monthlyRate = Number(
    product.pricing?.monthly ??
      (product as any).monthly_rate ??
      (product as any).monthlyRate ??
      Math.round(dailyRate * 30 * 0.7)
  );
  const securityDeposit = Number(
    product.pricing?.securityDeposit ??
      product.securityDeposit ??
      (product as any).security_deposit ??
      0
  );
  const replacementValue = Number(product.replacementValue ?? product.fairMarketPrice ?? 0);

  const locationLabel =
    typeof product.location === "object" && product.location !== null
      ? [product.location.city, product.location.state].filter(Boolean).join(", ") ||
        product.city ||
        "Available locally"
      : String(product.location || product.city || "Available locally");

  const handoverAddress =
    [
      typeof product.location === "object" ? product.location?.area : (product as any).area,
      typeof product.location === "object" ? product.location?.city : product.city || "",
      typeof product.location === "object"
        ? product.location?.pincode
        : (product as any).pincode || "",
    ]
      .filter(Boolean)
      .join(", ") || locationLabel;

  const pickupInstructions =
    product.pickupInstructions ||
    (product as any).pickup_instructions ||
    (typeof product.location === "object" ? product.location?.pickupInstructions : "");

  const conditionGrade =
    typeof product.condition === "object"
      ? product.condition?.grade || "Good"
      : product.condition || "Good";

  const conditionNotes =
    typeof product.condition === "object"
      ? product.condition?.additionalNotes || product.condition?.notes
      : "";

  const damageText =
    product.damageDetails ||
    (typeof product.condition === "object" && product.condition?.visibleDamage
      ? product.condition?.damageDetails ||
        product.condition?.damageDescription ||
        "Disclosed cosmetic markings"
      : "");

  const inspectionVideoUrl =
    product.videoUrl ||
    (product as any).video_url ||
    (product.id ? PRODUCT_REAL_VIDEOS[product.id] : "");

  const accessoryItems = product.accessories
    ? (Array.isArray(product.accessories)
        ? product.accessories
        : String(product.accessories).split(",")
      )
        .map((acc) => (typeof acc === "string" ? acc.trim() : String(acc)))
        .filter(Boolean)
    : [];

  const handlePriceSave = async () => {
    if (!product) return;
    const val = Number(newPrice);
    if (isNaN(val) || val <= 0) {
      toast.error("Enter a valid daily rate greater than 0");
      return;
    }
    setIsSavingPrice(true);
    try {
      const updates = {
        price: val,
        daily_rate: val,
        dailyRate: val,
        pricePerDay: val,
        pricing: {
          ...product.pricing,
          daily: val,
        },
      };
      const res = await updateProduct(product.id, updates);
      if (res && res.success) {
        const nextProduct = res.product
          ? normalizePayerntProduct(res.product)
          : { ...product, ...updates };
        setProduct(nextProduct);
        setNewPrice(String(resolveProductDailyRate(nextProduct, val)));
        setIsEditingPrice(false);
        toast.success(`Daily rate updated to ₹${val.toLocaleString("en-IN")}`);
      } else {
        toast.error(res?.error || "Failed to update daily rate");
      }
    } finally {
      setIsSavingPrice(false);
    }
  };

  const handleToggleAvailability = async () => {
    if (!product || isTogglingAvailability) return;
    setIsTogglingAvailability(true);
    try {
      const res = await toggleAvailability(product.id);
      if (res && !res.success) {
        toast.error(res.error || "Failed to update availability");
        return;
      }
      const nextStatus = isAvailable ? "paused" : "available";
      setProduct((prev) =>
        prev
          ? {
              ...prev,
              availabilityStatus: nextStatus,
              availability: nextStatus,
              isAvailable: !isAvailable,
            }
          : prev
      );
      toast.success(isAvailable ? "Listing paused" : "Listing is now active");
    } catch (err: any) {
      toast.error(err?.message || "Failed to update availability");
    } finally {
      setIsTogglingAvailability(false);
    }
  };

  const handleDelete = async () => {
    if (!product || isDeleting) return;
    setIsDeleting(true);
    try {
      const res = await deleteProduct(product.id);
      if (res && !res.success) {
        toast.error(res.error || "Failed to delete listing");
        return;
      }
      toast.success("Listing deleted");
      navigate({ to: "/payernt/products" });
    } catch (err: any) {
      toast.error(err?.message || "Failed to delete listing");
    } finally {
      setIsDeleting(false);
    }
  };

  const handleSaveAvailabilityConfig = async () => {
    if (!productId) return;
    setIsSavingConfig(true);
    try {
      const res = await payerntApi.updateProductAvailabilityConfig(productId, {
        allowHalfDay,
        morningSlotEnabled,
        afternoonSlotEnabled,
        fullDaySlotEnabled,
        halfDayRate: halfDayRate ? Number(halfDayRate) : undefined,
        bufferMinutes,
        blockedDates,
      });
      if (res.success) {
        toast.success("Availability settings saved");
      } else {
        toast.error(res.error || "Failed to update availability settings");
      }
    } catch (err: any) {
      toast.error(err?.message || "Error saving availability settings");
    } finally {
      setIsSavingConfig(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-8">
      {/* Top Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-border">
        <div className="flex items-center gap-3 min-w-0">
          <BackButton fallback="/payernt/products" label="Products" />
          <div className="h-4 w-px bg-border shrink-0" />
          <span className="text-xs font-mono text-muted-foreground truncate tabular-nums">
            #{product.id}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              navigate({ to: "/payernt/products/$id/edit", params: { id: product.id } })
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-foreground text-background hover:opacity-90 transition-opacity cursor-pointer"
          >
            <Edit3 className="w-3.5 h-3.5" />
            <span>Edit listing</span>
          </button>

          <button
            type="button"
            disabled={isTogglingAvailability}
            onClick={handleToggleAvailability}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer disabled:opacity-50 ${
              isAvailable
                ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400 hover:bg-amber-500/15"
                : "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/15"
            }`}
          >
            <Power className="w-3.5 h-3.5" />
            <span>{isAvailable ? "Pause listing" : "Resume listing"}</span>
          </button>

          {!confirmDelete ? (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-border bg-card text-muted-foreground hover:text-destructive hover:border-destructive/40 transition-colors cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Delete</span>
            </button>
          ) : (
            <div className="inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-lg bg-destructive/10 border border-destructive/25">
              <span className="text-xs font-medium text-destructive">Confirm delete?</span>
              <button
                type="button"
                disabled={isDeleting}
                onClick={handleDelete}
                className="px-2.5 py-1 rounded-md text-xs font-medium bg-destructive text-destructive-foreground hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
              >
                {isDeleting ? "Deleting…" : "Delete"}
              </button>
              <button
                type="button"
                disabled={isDeleting}
                onClick={() => setConfirmDelete(false)}
                className="px-2 py-1 rounded-md text-xs font-medium text-muted-foreground hover:text-foreground cursor-pointer"
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      </header>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Visuals, Specs, Condition & Handover */}
        <div className="lg:col-span-7 space-y-6">
          {/* Hero Media Frame */}
          <div className="rounded-2xl overflow-hidden border border-border bg-card">
            <div className="relative aspect-[4/3] bg-secondary/40 flex items-center justify-center overflow-hidden">
              <img
                src={getOptimizedImageUrl(
                  resolveProductImageUrl(product) ||
                    "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=800&fit=crop",
                  { width: 900 }
                )}
                alt={product.title}
                className="w-full h-full object-cover"
              />

              {/* Top-left Status Pills */}
              <div className="absolute top-3.5 left-3.5 flex flex-wrap items-center gap-2">
                {isApproved ? (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-background/90 backdrop-blur-sm border border-border text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                    Approved
                  </span>
                ) : isPending ? (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-background/90 backdrop-blur-sm border border-border text-[11px] font-medium text-amber-600 dark:text-amber-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                    Under review
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-background/90 backdrop-blur-sm border border-border text-[11px] font-medium text-muted-foreground">
                    {product.status || "Draft"}
                  </span>
                )}

                <span
                  className={`inline-flex items-center px-2.5 py-1 rounded-full bg-background/90 backdrop-blur-sm border border-border text-[11px] font-medium ${
                    isAvailable
                      ? "text-foreground"
                      : "text-muted-foreground"
                  }`}
                >
                  {isAvailable ? "Active for rent" : "Paused"}
                </span>
              </div>
            </div>

            {product.images && product.images.length > 1 && (
              <div className="flex gap-2 p-3 border-t border-border bg-card overflow-x-auto">
                {product.images.map((img, i) => (
                  <div
                    key={i}
                    className="w-16 h-12 rounded-lg overflow-hidden border border-border bg-secondary/40 shrink-0"
                  >
                    <img
                      src={getOptimizedImageUrl(img, { width: 160 })}
                      alt={`${product.title} view ${i + 1}`}
                      className="w-full h-full object-cover"
                    />
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Overview, Specs, Condition & Handover */}
          <div className="p-6 rounded-2xl border border-border bg-card space-y-6">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span>{product.category || "Electronics"}</span>
                {product.brand && (
                  <>
                    <span>·</span>
                    <span>{product.brand}</span>
                  </>
                )}
                {product.model && (
                  <>
                    <span>·</span>
                    <span>{product.model}</span>
                  </>
                )}
              </div>
              <h1 className="text-2xl font-semibold tracking-tight text-foreground">
                {product.title}
              </h1>
              {product.description && (
                <p className="text-sm text-muted-foreground leading-relaxed pt-1">
                  {product.description}
                </p>
              )}
            </div>

            {/* Technical Specifications */}
            {specsEntries.length > 0 && (
              <div className="pt-5 border-t border-border space-y-3">
                <h2 className="text-sm font-medium text-foreground">
                  Technical specifications
                </h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {specsEntries.map(([label, value]) => (
                    <div
                      key={label}
                      className="px-3.5 py-2.5 rounded-xl bg-secondary/40 border border-border/70 flex flex-col gap-0.5"
                    >
                      <span className="text-[11px] text-muted-foreground">{label}</span>
                      <span className="text-xs font-medium text-foreground break-words">
                        {value}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Included Accessories */}
            {accessoryItems.length > 0 && (
              <div className="pt-5 border-t border-border space-y-2.5">
                <h2 className="text-sm font-medium text-foreground">
                  Included accessories
                </h2>
                <div className="flex flex-wrap gap-2">
                  {accessoryItems.map((label, i) => (
                    <span
                      key={i}
                      className="px-2.5 py-1 rounded-lg bg-secondary/70 border border-border/70 text-xs font-medium text-foreground"
                    >
                      {label}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Condition & Physical Wear */}
            <div className="pt-5 border-t border-border space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-medium text-foreground">
                  Condition and physical wear
                </h2>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-secondary text-foreground border border-border">
                  {conditionGrade}
                </span>
              </div>

              {conditionNotes && (
                <p className="text-xs text-muted-foreground leading-relaxed">
                  {conditionNotes}
                </p>
              )}

              {damageText ? (
                <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-700 dark:text-amber-400 space-y-1">
                  <div className="font-medium flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                    <span>Disclosed cosmetic wear</span>
                  </div>
                  <p className="text-xs leading-relaxed opacity-90">{damageText}</p>
                </div>
              ) : (
                <div className="text-xs text-muted-foreground flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0" />
                  <span>No visible cosmetic wear or defects reported</span>
                </div>
              )}
            </div>

            {/* Handover & Pickup */}
            <div className="pt-5 border-t border-border space-y-3">
              <h2 className="text-sm font-medium text-foreground">
                Handover and pickup
              </h2>
              <div className="flex items-center gap-2 text-xs font-medium text-foreground">
                <MapPin className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                <span>{handoverAddress}</span>
              </div>
              {pickupInstructions && (
                <div className="p-3.5 rounded-xl bg-secondary/40 border border-border/70 text-xs text-muted-foreground leading-relaxed space-y-1">
                  <span className="font-medium text-foreground block">
                    Instructions for renter
                  </span>
                  <p>{pickupInstructions}</p>
                </div>
              )}
            </div>
          </div>

          {/* 10s Inspection Video */}
          {Boolean(inspectionVideoUrl) && (
            <div className="p-5 rounded-2xl border border-border bg-card space-y-3.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                  <Video className="w-4 h-4 text-muted-foreground" />
                  <span>10s inspection video</span>
                </div>
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2.5 py-0.5 rounded-full">
                  <ShieldCheck className="w-3 h-3" />
                  Verified clip
                </span>
              </div>

              <div className="relative rounded-xl overflow-hidden bg-black border border-border aspect-video">
                <video
                  src={inspectionVideoUrl}
                  controls
                  playsInline
                  preload="metadata"
                  className="w-full h-full object-contain"
                >
                  {inspectionVideoUrl && (
                    <source
                      src={inspectionVideoUrl}
                      type={inspectionVideoUrl.endsWith(".webm") ? "video/webm" : "video/mp4"}
                    />
                  )}
                  {inspectionVideoUrl && (
                    <source
                      src={inspectionVideoUrl.replace(/\.webm$/, ".mp4")}
                      type="video/mp4"
                    />
                  )}
                </video>
              </div>

              <p className="text-xs text-muted-foreground">
                Recorded condition clip stored for handover verification
              </p>
            </div>
          )}
        </div>

        {/* Right Column: Rates, Availability & Verification */}
        <div className="lg:col-span-5 space-y-5">
          {/* Rate Card */}
          <div className="p-5 rounded-2xl border border-border bg-card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-foreground">Rental rate</h2>
              <button
                type="button"
                onClick={() => setIsEditingPrice(!isEditingPrice)}
                className="text-xs font-medium text-muted-foreground hover:text-foreground inline-flex items-center gap-1 cursor-pointer transition-colors"
              >
                <Edit3 className="w-3 h-3" />
                <span>{isEditingPrice ? "Cancel" : "Edit"}</span>
              </button>
            </div>

            {!isEditingPrice ? (
              <div className="flex items-baseline gap-1.5 tabular-nums">
                <span className="text-3xl font-semibold tracking-tight text-foreground">
                  ₹{dailyRate.toLocaleString("en-IN")}
                </span>
                <span className="text-xs text-muted-foreground">/ day</span>
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="relative">
                  <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm text-muted-foreground">
                    ₹
                  </span>
                  <input
                    type="number"
                    value={newPrice}
                    onChange={(e) => setNewPrice(e.target.value)}
                    className="w-full pl-7 pr-3 py-2 rounded-lg border border-border bg-background text-sm font-medium text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                    placeholder="Rate per day"
                  />
                </div>
                <button
                  type="button"
                  disabled={isSavingPrice}
                  onClick={handlePriceSave}
                  className="w-full py-2 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer disabled:opacity-50"
                >
                  {isSavingPrice ? "Saving…" : "Save daily rate"}
                </button>
              </div>
            )}

            <dl className="pt-3.5 border-t border-border text-xs space-y-2.5 tabular-nums">
              <div className="flex items-center justify-between">
                <dt className="text-muted-foreground">Weekly rate</dt>
                <dd className="font-medium text-foreground">
                  ₹{weeklyRate.toLocaleString("en-IN")}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted-foreground">Monthly rate</dt>
                <dd className="font-medium text-foreground">
                  ₹{monthlyRate.toLocaleString("en-IN")}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted-foreground">Security deposit</dt>
                <dd className="font-medium text-foreground">
                  ₹{securityDeposit.toLocaleString("en-IN")}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted-foreground">Replacement value</dt>
                <dd className="font-medium text-foreground">
                  ₹{replacementValue.toLocaleString("en-IN")}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-muted-foreground shrink-0">Location</dt>
                <dd className="font-medium text-foreground text-right truncate">
                  {locationLabel}
                </dd>
              </div>
            </dl>
          </div>

          {/* Time Slots & Availability */}
          <div className="p-5 rounded-2xl border border-border bg-card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-foreground flex items-center gap-2">
                <Clock className="w-4 h-4 text-muted-foreground" />
                <span>Slots and availability</span>
              </h2>
              <span className="text-[11px] text-muted-foreground">Flexible</span>
            </div>

            <div className="space-y-3">
              <label className="flex items-center gap-2.5 cursor-pointer text-xs font-medium text-foreground">
                <input
                  type="checkbox"
                  checked={allowHalfDay}
                  onChange={(e) => setAllowHalfDay(e.target.checked)}
                  className="rounded border-border text-foreground focus:ring-ring h-4 w-4 cursor-pointer"
                />
                <span>Enable half-day rental slots</span>
              </label>

              {allowHalfDay && (
                <div className="ml-6 space-y-2.5 p-3 rounded-xl bg-secondary/40 border border-border/70">
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-foreground">
                    <input
                      type="checkbox"
                      checked={morningSlotEnabled}
                      onChange={(e) => setMorningSlotEnabled(e.target.checked)}
                      className="rounded border-border text-foreground focus:ring-ring h-3.5 w-3.5 cursor-pointer"
                    />
                    <span className="font-medium">Morning slot</span>
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      8:00 AM – 12:00 PM
                    </span>
                  </label>

                  <label className="flex items-center gap-2 cursor-pointer text-xs text-foreground">
                    <input
                      type="checkbox"
                      checked={afternoonSlotEnabled}
                      onChange={(e) => setAfternoonSlotEnabled(e.target.checked)}
                      className="rounded border-border text-foreground focus:ring-ring h-3.5 w-3.5 cursor-pointer"
                    />
                    <span className="font-medium">Afternoon slot</span>
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      1:00 PM – 5:00 PM
                    </span>
                  </label>

                  <div className="pt-2 border-t border-border/60 space-y-1.5">
                    <label className="text-[11px] text-muted-foreground block">
                      Custom half-day rate (blank uses 50% of daily)
                    </label>
                    <div className="relative">
                      <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">
                        ₹
                      </span>
                      <input
                        type="number"
                        placeholder={String(Math.round(dailyRate * 0.5))}
                        value={halfDayRate}
                        onChange={(e) => setHalfDayRate(e.target.value)}
                        className="w-full pl-6 pr-3 py-1.5 rounded-lg border border-border bg-background text-xs font-medium text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                  </div>
                </div>
              )}

              <label className="flex items-center gap-2.5 cursor-pointer text-xs font-medium text-foreground">
                <input
                  type="checkbox"
                  checked={fullDaySlotEnabled}
                  onChange={(e) => setFullDaySlotEnabled(e.target.checked)}
                  className="rounded border-border text-foreground focus:ring-ring h-4 w-4 cursor-pointer"
                />
                <span>Enable full-day rentals</span>
                <span className="text-[11px] text-muted-foreground font-normal tabular-nums">
                  8:00 AM – 5:00 PM
                </span>
              </label>
            </div>

            {/* Turnaround Buffer */}
            <div className="pt-4 border-t border-border space-y-1.5">
              <label className="text-xs font-medium text-foreground block">
                Turnaround buffer
              </label>
              <select
                value={bufferMinutes}
                onChange={(e) => setBufferMinutes(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg border border-border bg-background text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-ring cursor-pointer"
              >
                <option value={30}>30 minutes</option>
                <option value={60}>60 minutes (recommended)</option>
                <option value={90}>90 minutes</option>
                <option value={120}>120 minutes</option>
              </select>
              <p className="text-[11px] text-muted-foreground">
                Buffer between bookings for inspection and handover
              </p>
            </div>

            {/* Blocked Dates Calendar */}
            <div className="pt-4 border-t border-border">
              <VendorAvailabilityCalendar
                productId={productId}
                initialBlockedDates={blockedDates}
                onDatesChange={(newDates) => setBlockedDates(newDates)}
                standalone={true}
                onSave={async (newDates) => {
                  setBlockedDates(newDates);
                  const res = await payerntApi.updateProductAvailabilityConfig(productId, {
                    allowHalfDay,
                    morningSlotEnabled,
                    afternoonSlotEnabled,
                    fullDaySlotEnabled,
                    halfDayRate: halfDayRate ? Number(halfDayRate) : undefined,
                    bufferMinutes,
                    blockedDates: newDates,
                  });
                  if (res.success) {
                    if (typeof window !== "undefined") {
                      window.dispatchEvent(new CustomEvent("payent_booking_updated"));
                    }
                    toast.success("Blocked dates saved");
                  } else {
                    toast.error(res.error || "Failed to update blocked dates");
                    throw new Error(res.error || "Failed to update blocked dates");
                  }
                }}
                title="Block dates for personal use"
                subtitle="Select dates or ranges to prevent bookings"
              />
            </div>

            {/* Save Config */}
            <button
              type="button"
              disabled={isSavingConfig}
              onClick={handleSaveAvailabilityConfig}
              className="w-full py-2.5 rounded-lg bg-foreground text-background text-xs font-medium hover:opacity-90 transition-opacity cursor-pointer flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {isSavingConfig ? (
                <span>Saving…</span>
              ) : (
                <>
                  <Check className="w-4 h-4" />
                  <span>Save availability settings</span>
                </>
              )}
            </button>
          </div>

          {/* Verification Status */}
          <div className="p-5 rounded-2xl border border-border bg-card space-y-3">
            <h2 className="text-sm font-medium text-foreground">
              Verification status
            </h2>
            <div className="flex items-start gap-3 p-3.5 rounded-xl bg-secondary/40 border border-border/70">
              <ShieldCheck className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
              <div className="text-xs space-y-0.5">
                <div className="font-medium text-foreground">
                  {isApproved ? "Approved for peer lending" : "Under review"}
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Serial number and KYC details verified
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default LenderProductDetails;
