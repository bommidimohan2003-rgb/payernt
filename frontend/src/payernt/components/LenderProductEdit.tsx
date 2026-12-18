import React, { useState, useEffect, useRef } from "react";
import { useNavigate, useParams, Link } from "@tanstack/react-router";
import { BackButton } from "@/components/common/BackButton";
import {
  ArrowLeft,
  Camera,
  Upload,
  X,
  Check,
  AlertTriangle,
  RefreshCw,
  Package,
  Layers,
  Sparkles,
  ShieldCheck,
  Tag,
  DollarSign,
  MapPin,
  Clock,
  CheckCircle2,
  AlertCircle,
  Eye,
  Plus,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { usePayernt } from "../context";
import type { PayerntProduct, VerificationStatus } from "../types";
import { resolveProductImageUrl, resolveProductDailyRate } from "../productUtils";
import { uploadImageToCloudinary } from "@/utils/cloudinary";
import { CATEGORIES as WIZARD_CATEGORIES } from "./ListProductWizard";
import { CameraCaptureModal } from "@/components/lender/CameraCaptureModal";
import payerntApi from "../payerntApiService";

const CATEGORIES = [
  "Cameras",
  "Lenses",
  "Drones",
  "Audio & Microphones",
  "Lighting",
  "Gimbals & Rigs",
  "Laptops & Computing",
  "Gaming Consoles",
  "Action Cameras",
  "Projectors",
  "Accessories",
  "Other",
];

const CONDITION_GRADES = ["Like New", "Excellent", "Good", "Fair"];

export function LenderProductEdit({ productId: propId }: { productId?: string }) {
  const navigate = useNavigate();
  const params = useParams({ strict: false }) as { id?: string; productId?: string };
  const productId = propId || params.id || params.productId || "";
  const { userProducts, updateProduct } = usePayernt();

  const [product, setProduct] = useState<PayerntProduct | null>(null);
  const [isLoadingProduct, setIsLoadingProduct] = useState(true);

  // File picker ref for fallback upload
  const primaryFileInputRef = useRef<HTMLInputElement>(null);

  // Camera modal state
  const [isCameraModalOpen, setIsCameraModalOpen] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploadingMedia, setIsUploadingMedia] = useState(false);
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [techSpecs, setTechSpecs] = useState<Record<string, string>>({});
  const [additionalSpecs, setAdditionalSpecs] = useState<{ label: string; value: string }[]>([]);
  const [newSpecLabel, setNewSpecLabel] = useState("");
  const [newSpecValue, setNewSpecValue] = useState("");

  // Form State
  const [editFormData, setEditFormData] = useState<{
    title: string;
    category: string;
    brand: string;
    model: string;
    description: string;
    dailyPrice: string;
    weeklyPrice: string;
    securityDeposit: string;
    conditionGrade: string;
    conditionNotes: string;
    visibleDamage: boolean;
    damageDetails: string;
    city: string;
    area: string;
    pincode: string;
    pickupInstructions: string;
    primaryImage: string;
    images: string[];
    availabilityStatus: "available" | "paused";
  }>({
    title: "",
    category: "Cameras",
    brand: "",
    model: "",
    description: "",
    dailyPrice: "500",
    weeklyPrice: "",
    securityDeposit: "0",
    conditionGrade: "Like New",
    conditionNotes: "",
    visibleDamage: false,
    damageDetails: "",
    city: "Visakhapatnam",
    area: "",
    pincode: "",
    pickupInstructions: "",
    primaryImage: "",
    images: [],
    availabilityStatus: "available",
  });

  // Populate form from product
  const populateForm = (p: PayerntProduct) => {
    const daily = resolveProductDailyRate(p, 500);
    const weekly = p.pricing?.weekly ?? (p as any).weekly_rate ?? (p as any).weeklyRate ?? "";
    const depositVal = p.pricing?.securityDeposit ?? (p as any).security_deposit ?? 0;
    const condGrade = typeof p.condition === "object" ? p.condition?.grade || "Like New" : p.condition || "Like New";
    const condNotes = typeof p.condition === "object" ? p.condition?.additionalNotes || p.condition?.notes || "" : "";
    const visDmg = typeof p.condition === "object" ? Boolean(p.condition?.visibleDamage) : false;
    const dmgDetails = p.damageDetails || (typeof p.condition === "object" ? p.condition?.damageDetails || p.condition?.damageDescription || "" : "");
    const cityVal = typeof p.location === "object" ? p.location?.city || "Visakhapatnam" : p.location || "Visakhapatnam";
    const areaVal = typeof p.location === "object" ? p.location?.area || "" : "";
    const pinVal = typeof p.location === "object" ? p.location?.pincode || (p.location as any)?.postalCode || "" : (p as any).pincode || "";
    const pickupInst = typeof p.location === "object" ? p.location?.pickupInstructions || "" : (p as any).pickup_instructions || "";
    const resolvedImg = resolveProductImageUrl(p);

    const existingImgs = Array.isArray(p.images)
      ? p.images.filter(Boolean)
      : typeof p.images === "string"
      ? (() => {
          try {
            const parsed = JSON.parse(p.images);
            return Array.isArray(parsed) ? parsed : [];
          } catch {
            return [];
          }
        })()
      : [];

    setEditFormData({
      title: p.title || p.name || "",
      category: p.category || "Cameras",
      brand: p.brand || p.specs?.brand || "",
      model: p.model || p.specs?.model || "",
      description: p.description || "",
      dailyPrice: String(daily),
      weeklyPrice: weekly ? String(weekly) : "",
      securityDeposit: depositVal ? String(depositVal) : "0",
      conditionGrade: condGrade,
      conditionNotes: condNotes,
      visibleDamage: visDmg,
      damageDetails: dmgDetails,
      city: cityVal,
      area: areaVal,
      pincode: pinVal,
      pickupInstructions: pickupInst,
      primaryImage: resolvedImg,
      images: existingImgs,
      availabilityStatus: p.availabilityStatus === "paused" ? "paused" : "available",
    });

    const knownSpecKeys = new Set([
      "lensMount",
      "sensorResolution",
      "processor",
      "ram",
      "storage",
      "flightTime",
      "batteryCapacity",
      "engineCc",
      "mileage",
      "powerWattage",
      "connectivity",
    ]);
    const parsedSpecsObj: Record<string, string> = {};
    const extraSpecs: { label: string; value: string }[] = [];

    const mergeSpecSource = (src: unknown) => {
      if (!src || typeof src !== "object" || Array.isArray(src)) return;
      for (const [k, v] of Object.entries(src as Record<string, unknown>)) {
        if (v === null || v === undefined || v === "" || typeof v === "object" || typeof v === "boolean") continue;
        const valStr = String(v).trim();
        if (!valStr) continue;
        if (knownSpecKeys.has(k)) {
          parsedSpecsObj[k] = valStr;
        } else if (!["brand", "model", "year", "serialNumber", "weightKg", "dimensions"].includes(k)) {
          if (!extraSpecs.some((e) => e.label.toLowerCase() === k.toLowerCase())) {
            extraSpecs.push({ label: k, value: valStr });
          }
        }
      }
    };

    mergeSpecSource(p.specs);
    if (typeof (p as any).specifications === "string" && (p as any).specifications.trim().startsWith("{")) {
      try {
        mergeSpecSource(JSON.parse((p as any).specifications));
      } catch {}
    } else {
      mergeSpecSource((p as any).specifications);
    }
    if (Array.isArray((p as any).customSpecs)) {
      for (const item of (p as any).customSpecs) {
        if (item?.label && item?.value && !extraSpecs.some((e) => e.label.toLowerCase() === String(item.label).toLowerCase())) {
          extraSpecs.push({ label: String(item.label), value: String(item.value) });
        }
      }
    }

    setTechSpecs(parsedSpecsObj);
    setAdditionalSpecs(extraSpecs);
  };

  // Load product on mount / parameter change
  useEffect(() => {
    if (!productId) {
      setIsLoadingProduct(false);
      return;
    }

    const found = userProducts.find(
      (p) => String(p.id) === String(productId) || String(p.title).toLowerCase().replace(/\s+/g, "-") === productId
    );

    if (found) {
      setProduct(found);
      populateForm(found);
      setIsLoadingProduct(false);
    } else {
      setIsLoadingProduct(true);
      payerntApi
        .getProductById(productId)
        .then((res) => {
          if (res.success && res.product) {
            setProduct(res.product);
            populateForm(res.product);
          }
        })
        .catch((e) => {
          console.warn("[LenderProductEdit] Failed to fetch product:", e);
        })
        .finally(() => {
          setIsLoadingProduct(false);
        });
    }
  }, [productId, userProducts]);

  // Handle Camera Capture for Primary Product Photo
  const handleCameraCapture = async (imageDataUrl: string) => {
    if (isUploadingMedia) {
      toast.error("An image upload is already in progress.");
      return;
    }

    if (!imageDataUrl || (!imageDataUrl.startsWith("data:image/") && !imageDataUrl.startsWith("blob:"))) {
      toast.error("Invalid image capture format.");
      return;
    }

    // Size validation (20MB limit)
    const base64Length = imageDataUrl.length - (imageDataUrl.indexOf(",") + 1);
    const approximateSizeBytes = (base64Length * 3) / 4;
    if (approximateSizeBytes > 20 * 1024 * 1024) {
      toast.error("Captured image is too large (exceeds 20MB limit).");
      return;
    }

    setIsUploadingMedia(true);
    setUploadProgress(0);
    const loadingToastId = toast.loading("Uploading product photo to storage...");

    try {
      const hostedUrl = await uploadImageToCloudinary(imageDataUrl, (percent) => {
        setUploadProgress(percent);
      });

      if (!hostedUrl || !hostedUrl.startsWith("http")) {
        throw new Error("Invalid URL returned from storage provider.");
      }

      setEditFormData((prev) => ({
        ...prev,
        primaryImage: hostedUrl,
      }));
      toast.success("Primary product photo updated successfully!", { id: loadingToastId });
    } catch (err: any) {
      console.error("[LenderProductEdit] Camera photo upload failed:", err);
      toast.error(err?.message || "Failed to upload photo. Please check your connection and try again.", {
        id: loadingToastId,
      });
    } finally {
      if (imageDataUrl.startsWith("blob:")) {
        try {
          URL.revokeObjectURL(imageDataUrl);
        } catch {}
      }
      setIsUploadingMedia(false);
      setUploadProgress(null);
    }
  };

  // Fallback File Upload Handler for Primary Photo
  const handlePrimaryFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      toast.error("Please select a valid image file.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      toast.error("Image file is too large (max 20MB).");
      return;
    }

    setIsUploadingMedia(true);
    try {
      const url = await uploadImageToCloudinary(file);
      setEditFormData((prev) => ({
        ...prev,
        primaryImage: url,
        images: prev.images.includes(url) ? prev.images : [url, ...prev.images],
      }));
      toast.success("Primary photo uploaded successfully.");
    } catch (err: any) {
      toast.error(err?.message || "Failed to upload photo to storage.");
    } finally {
      setIsUploadingMedia(false);
      if (e.target) e.target.value = "";
    }
  };

  // Multi-Photo Gallery Upload Handler
  const handleMultipleFilesSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;

    const validFiles = files.filter((file) => {
      if (!file.type.startsWith("image/")) {
        toast.error(`${file.name} is not a valid image file.`);
        return false;
      }
      if (file.size > 20 * 1024 * 1024) {
        toast.error(`${file.name} exceeds the 20MB limit.`);
        return false;
      }
      return true;
    });

    if (validFiles.length === 0) {
      if (e.target) e.target.value = "";
      return;
    }

    setIsUploadingMedia(true);
    const loadingToastId = toast.loading(
      `Uploading ${validFiles.length} ${validFiles.length === 1 ? "photo" : "photos"}...`
    );

    try {
      const uploadedUrls: string[] = [];
      for (const file of validFiles) {
        const url = await uploadImageToCloudinary(file);
        if (url) uploadedUrls.push(url);
      }

      if (uploadedUrls.length > 0) {
        setEditFormData((prev) => {
          const merged = Array.from(
            new Set([
              ...(prev.primaryImage ? [prev.primaryImage] : []),
              ...prev.images,
              ...uploadedUrls,
            ])
          );
          return {
            ...prev,
            primaryImage: prev.primaryImage || uploadedUrls[0],
            images: merged,
          };
        });
        toast.success(
          `Uploaded ${uploadedUrls.length} ${uploadedUrls.length === 1 ? "photo" : "photos"}!`,
          { id: loadingToastId }
        );
      } else {
        toast.dismiss(loadingToastId);
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to upload one or more photos.", { id: loadingToastId });
    } finally {
      setIsUploadingMedia(false);
      if (e.target) e.target.value = "";
    }
  };

  const handleSetCoverPhoto = (url: string) => {
    setEditFormData((prev) => ({
      ...prev,
      primaryImage: url,
      images: [url, ...prev.images.filter((img) => img !== url)],
    }));
    toast.success("Cover photo updated.");
  };

  const handleRemoveGalleryPhoto = (url: string) => {
    setEditFormData((prev) => {
      const nextImages = prev.images.filter((img) => img !== url);
      const nextPrimary =
        prev.primaryImage === url ? nextImages[0] || "" : prev.primaryImage;
      return {
        ...prev,
        primaryImage: nextPrimary,
        images: nextImages,
      };
    });
  };

  // Handle Form Submit
  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!product) return;

    const trimmedTitle = editFormData.title.trim();
    if (!trimmedTitle || trimmedTitle.length < 3) {
      toast.error("Please enter a valid product title (at least 3 characters).");
      return;
    }

    const priceNum = Number(editFormData.dailyPrice);
    if (!priceNum || priceNum <= 0) {
      toast.error("Please enter a valid daily rental price greater than 0.");
      return;
    }

    if (editFormData.visibleDamage && !editFormData.damageDetails.trim()) {
      toast.error("Please describe the visible wear or damage locations.");
      return;
    }

    if (editFormData.availabilityStatus === "available") {
      try {
        const kycRes = await payerntApi.getKycStatus();
        if (kycRes && kycRes.status !== "APPROVED") {
          toast.error("Admin-approved KYC verification is required before activating or publishing products.");
          return;
        }
      } catch {
        toast.error("Admin-approved KYC verification is required before activating or publishing products.");
        return;
      }
    }

    const weeklyNum = editFormData.weeklyPrice
      ? Number(editFormData.weeklyPrice)
      : Math.round(priceNum * 7 * 0.85);
    const depositNum =
      editFormData.securityDeposit !== ""
        ? Math.max(0, Number(editFormData.securityDeposit))
        : (product.pricing?.securityDeposit ?? 0);

    setIsSavingEdit(true);
    try {
      const specsPayload: Record<string, string> = {};
      for (const [k, v] of Object.entries(techSpecs)) {
        if (v && v.trim()) specsPayload[k] = v.trim();
      }
      for (const item of additionalSpecs) {
        if (item.label.trim() && item.value.trim()) {
          specsPayload[item.label.trim()] = item.value.trim();
        }
      }
      if (editFormData.brand.trim()) specsPayload.brand = editFormData.brand.trim();
      if (editFormData.model.trim()) specsPayload.model = editFormData.model.trim();

      const updates: Partial<PayerntProduct> = {
        title: trimmedTitle,
        name: trimmedTitle,
        category: editFormData.category,
        brand: editFormData.brand.trim() || undefined,
        model: editFormData.model.trim() || undefined,
        description: editFormData.description.trim(),
        specifications: Object.keys(specsPayload).length > 0 ? JSON.stringify(specsPayload) : undefined,
        specs: {
          ...(product.specs || {}),
          ...specsPayload,
        },
        ...(additionalSpecs.length > 0 ? { customSpecs: additionalSpecs } : {}),
        primaryImage: editFormData.primaryImage.trim() || product.primaryImage,
        primary_image: editFormData.primaryImage.trim() || product.primaryImage,
        image: editFormData.primaryImage.trim() || product.primaryImage,
        images: editFormData.images,
        price: priceNum,
        daily_rate: priceNum,
        dailyRate: priceNum,
        pricePerDay: priceNum,
        pricing: {
          ...product.pricing,
          daily: priceNum,
          weekly: weeklyNum,
          monthly: Math.round(priceNum * 30 * 0.7),
          securityDeposit: depositNum,
        },
        condition: {
          ...((product.condition && typeof product.condition === "object") ? product.condition : {}),
          grade: editFormData.conditionGrade as any,
          visibleDamage: editFormData.visibleDamage,
          damageDetails: editFormData.visibleDamage ? editFormData.damageDetails.trim() : "None",
          damageDescription: editFormData.visibleDamage ? editFormData.damageDetails.trim() : "None",
          additionalNotes: editFormData.conditionNotes.trim() || undefined,
          scratches: product.condition?.scratches ?? "None",
          functionalIssues: product.condition?.functionalIssues ?? false,
          previousRepairs: product.condition?.previousRepairs ?? false,
          accessoriesIncluded: product.condition?.accessoriesIncluded ?? [],
        },
        condition_grade: editFormData.conditionGrade,
        damageDetails: editFormData.visibleDamage ? editFormData.damageDetails.trim() : "None",
        location: {
          ...((product.location && typeof product.location === "object") ? product.location : {}),
          city: editFormData.city.trim(),
          area: editFormData.area.trim(),
          pincode: editFormData.pincode.trim(),
          pickupInstructions: editFormData.pickupInstructions.trim(),
          pickupAvailable: product.location?.pickupAvailable ?? true,
          doorstepDeliveryAvailable: product.location?.doorstepDeliveryAvailable ?? false,
        },
        city: editFormData.city.trim(),
        area: editFormData.area.trim(),
        pincode: editFormData.pincode.trim(),
        pickup_instructions: editFormData.pickupInstructions.trim(),
        pickupInstructions: editFormData.pickupInstructions.trim(),
        availabilityStatus: editFormData.availabilityStatus,
      };

      const res = await updateProduct(product.id, updates);
      if (res && !res.success) {
        toast.error(res.error || "Failed to save product changes.");
        return;
      }

      toast.success("Product listing updated successfully!");
      // Navigate to the updated product details page
      navigate({ to: "/payernt/products/$id", params: { id: product.id } });
    } catch (err: any) {
      console.error("[LenderProductEdit] Save error:", err);
      toast.error(err?.message || "Failed to save product changes.");
    } finally {
      setIsSavingEdit(false);
    }
  };

  const getStatusBadge = (verificationStatus?: VerificationStatus, status?: string) => {
    const effStatus = verificationStatus || status;
    if (effStatus === "draft") {
      return (
        <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-secondary text-muted-foreground border border-border">
          DRAFT
        </span>
      );
    }
    if (
      effStatus === "under_review" ||
      effStatus === "submitted" ||
      effStatus === "pending" ||
      effStatus === "pending_admin_review"
    ) {
      return (
        <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 flex items-center gap-1.5 shadow-2xs">
          <Clock className="h-3.5 w-3.5" /> PENDING ADMIN REVIEW
        </span>
      );
    }
    if (effStatus === "approved" || effStatus === "verified" || effStatus === "active") {
      return (
        <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-neutral-900 text-white dark:bg-white dark:text-neutral-950 border border-neutral-900 dark:border-white flex items-center gap-1.5 shadow-2xs">
          <CheckCircle2 className="h-3.5 w-3.5" /> APPROVED & LIVE
        </span>
      );
    }
    return (
      <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-secondary text-muted-foreground border border-border">
        LISTED
      </span>
    );
  };

  if (isLoadingProduct) {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center text-center p-8 space-y-4 max-w-4xl mx-auto">
        <div className="w-12 h-12 rounded-2xl bg-secondary/80 border border-border flex items-center justify-center">
          <RefreshCw className="w-6 h-6 text-muted-foreground animate-spin" />
        </div>
        <p className="text-sm font-semibold text-muted-foreground">Loading product details for editing...</p>
      </div>
    );
  }

  if (!product) {
    return (
      <div className="min-h-[50vh] flex flex-col items-center justify-center text-center p-8 space-y-4 max-w-md mx-auto">
        <div className="w-16 h-16 rounded-2xl bg-destructive/10 border border-destructive/20 text-destructive flex items-center justify-center">
          <AlertCircle className="w-8 h-8" />
        </div>
        <div>
          <h2 className="text-xl font-bold text-foreground">Product Not Found</h2>
          <p className="text-sm text-muted-foreground mt-1">
            No equipment listing was found matching ID <code className="font-mono text-xs bg-muted px-1.5 py-0.5 rounded">{productId}</code>
          </p>
        </div>
        <button
          onClick={() => navigate({ to: "/payernt/products" })}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-foreground text-background text-xs font-bold shadow-sm hover:opacity-90 transition-colors cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to My Products
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto pb-16">
      {/* Hidden File Input for fallback upload */}
      <input
        ref={primaryFileInputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={handlePrimaryFileSelect}
      />

      {/* Camera Capture Modal */}
      {isCameraModalOpen && (
        <CameraCaptureModal
          isOpen={isCameraModalOpen}
          onClose={() => setIsCameraModalOpen(false)}
          onCapture={handleCameraCapture}
          onFallbackUpload={() => primaryFileInputRef.current?.click()}
          isUploading={isUploadingMedia}
          uploadProgress={uploadProgress}
        />
      )}

      {/* Sticky Frosted Header & Action Bar */}
      <div className="sticky top-0 z-30 bg-background/85 backdrop-blur-xl py-3 -mx-3 px-3 sm:mx-0 sm:px-0 border-b border-border/60 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <BackButton
            fallback={`/payernt/products/${product.id}`}
            label="Back"
          />
          <div className="min-w-0">
            <h1 className="text-base sm:text-xl font-bold text-foreground tracking-tight truncate">
              Edit Equipment Listing
            </h1>
            <p className="text-xs text-muted-foreground truncate">
              {product.title || product.name}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {getStatusBadge(product.verificationStatus, product.status)}
          <button
            type="button"
            onClick={() => navigate({ to: "/payernt/products/$id", params: { id: product.id } })}
            className="px-4 py-2 rounded-lg border border-border hover:bg-secondary text-xs font-medium text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSaveEdit}
            disabled={isSavingEdit || isUploadingMedia}
            className="px-4 py-2 rounded-lg bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 hover:opacity-90 text-xs font-medium transition-[transform,opacity] active:scale-[0.98] cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
          >
            {isUploadingMedia ? (
              <>
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                <span>Uploading...</span>
              </>
            ) : isSavingEdit ? (
              <>
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                <span>Saving...</span>
              </>
            ) : (
              <>
                <Check className="h-3.5 w-3.5 stroke-[2]" />
                <span>Save changes</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Main 2-Column Editorial Edit Form */}
      <form onSubmit={handleSaveEdit} className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-5 min-w-0">
        {/* SECTION 1: BASIC PRODUCT IDENTITY */}
        <div className="p-5 sm:p-6 rounded-2xl border border-border/80 bg-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm sm:text-base font-semibold text-foreground">Equipment identification</h2>
              <p className="text-xs text-muted-foreground">Title, category, technical specs, and description</p>
            </div>
            <span className="text-xs font-medium text-muted-foreground bg-secondary px-2.5 py-1 rounded-lg border border-border">
              Core specs
            </span>
          </div>

          <div>
            <label className="block text-xs font-medium text-foreground mb-1">
              Product Title <span className="text-destructive">*</span>
            </label>
            <input
              type="text"
              required
              minLength={3}
              value={editFormData.title}
              onChange={(e) => setEditFormData({ ...editFormData, title: e.target.value })}
              placeholder="e.g. Sony FX3 Cinema Camera Kit"
              className="w-full px-3.5 py-2 rounded-xl border border-border bg-background text-foreground text-xs sm:text-sm font-semibold focus:outline-hidden focus:ring-1 focus:ring-foreground"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">
                Category <span className="text-destructive">*</span>
              </label>
              <select
                value={editFormData.category}
                onChange={(e) => setEditFormData({ ...editFormData, category: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground cursor-pointer font-medium"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Brand</label>
              <input
                type="text"
                value={editFormData.brand}
                onChange={(e) => setEditFormData({ ...editFormData, brand: e.target.value })}
                placeholder="e.g. Sony"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Model</label>
              <input
                type="text"
                value={editFormData.model}
                onChange={(e) => setEditFormData({ ...editFormData, model: e.target.value })}
                placeholder="e.g. FX3"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
          </div>

          {/* DYNAMIC CATEGORY TECHNICAL SPECIFICATIONS */}
          {(() => {
            const catLower = (editFormData.category || "").toLowerCase();
            const matchedCat =
              WIZARD_CATEGORIES.find(
                (c) =>
                  c.id.toLowerCase() === catLower ||
                  c.label.toLowerCase() === catLower ||
                  catLower.includes(c.id.toLowerCase()) ||
                  (c.id === "computers" && (catLower.includes("laptop") || catLower.includes("computer"))) ||
                  (c.id === "cameras" && catLower.includes("camera"))
              ) || WIZARD_CATEGORIES[0];

            if (!matchedCat?.specFields?.length) return null;
            return (
              <div className="space-y-2 pt-3 border-t border-border/60">
                <label className="text-xs font-bold text-foreground flex items-center gap-1.5">
                  <span>{matchedCat.label} Technical Specifications</span>
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {matchedCat.specFields.map((field) => (
                    <div key={field.id} className={field.span || ""}>
                      <span className="text-[10px] font-semibold text-foreground">{field.label}</span>
                      <input
                        type="text"
                        value={techSpecs[field.id] || ""}
                        onChange={(e) =>
                          setTechSpecs((prev) => ({ ...prev, [field.id]: e.target.value }))
                        }
                        placeholder={field.placeholder}
                        className="w-full mt-0.5 px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-primary outline-none"
                      />
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}

          {/* OPTIONAL ADDITIONAL SPECIFICATIONS */}
          <div className="space-y-2 pt-3 border-t border-border/60">
            <label className="text-xs font-bold text-foreground">
              Additional Specifications (Optional)
            </label>
            {additionalSpecs.length > 0 && (
              <div className="space-y-1.5">
                {additionalSpecs.map((s, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between p-2 rounded-xl bg-secondary/40 border border-border text-xs"
                  >
                    <span className="font-semibold text-foreground">
                      {s.label}: <span className="font-normal text-muted-foreground">{s.value}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setAdditionalSpecs((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-muted-foreground hover:text-destructive cursor-pointer"
                      aria-label={`Remove ${s.label}`}
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 pt-1">
              <input
                type="text"
                value={newSpecLabel}
                onChange={(e) => setNewSpecLabel(e.target.value)}
                placeholder="e.g. Battery Capacity"
                className="sm:col-span-2 px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-primary outline-none"
              />
              <input
                type="text"
                value={newSpecValue}
                onChange={(e) => setNewSpecValue(e.target.value)}
                placeholder="e.g. 5000 mAh"
                className="sm:col-span-2 px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:ring-2 focus:ring-primary outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  if (!newSpecLabel.trim() || !newSpecValue.trim()) return;
                  setAdditionalSpecs((prev) => [
                    ...prev,
                    { label: newSpecLabel.trim(), value: newSpecValue.trim() },
                  ]);
                  setNewSpecLabel("");
                  setNewSpecValue("");
                }}
                className="px-3 py-2 rounded-xl border border-border bg-secondary hover:bg-secondary/80 text-foreground text-xs font-bold flex items-center justify-center gap-1 cursor-pointer transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold text-foreground mb-1">
              Product Description <span className="text-destructive">*</span>
            </label>
            <textarea
              required
              rows={4}
              value={editFormData.description}
              onChange={(e) => setEditFormData({ ...editFormData, description: e.target.value })}
              placeholder="Describe your equipment, included accessories, optical condition, capabilities, and rental guidelines..."
              className="w-full px-3.5 py-2.5 rounded-xl border border-border bg-background text-foreground text-xs sm:text-sm leading-relaxed focus:outline-hidden focus:ring-1 focus:ring-foreground resize-none"
            />
          </div>
        </div>

        {/* SECTION 2: PRICING & AVAILABILITY */}
        <div className="p-5 sm:p-6 rounded-2xl border border-border/80 bg-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm sm:text-base font-semibold text-foreground">Rental rates and availability</h2>
              <p className="text-xs text-muted-foreground">Daily fee, refundable deposit, and listing status</p>
            </div>
            <span className="text-xs font-medium text-muted-foreground bg-secondary px-2.5 py-1 rounded-lg border border-border">
              Pricing
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">
                Daily Rate (₹) <span className="text-destructive">*</span>
              </label>
              <div className="relative">
                <span className="absolute left-3 top-2 text-xs font-mono text-muted-foreground">₹</span>
                <input
                  type="number"
                  required
                  min="1"
                  value={editFormData.dailyPrice}
                  onChange={(e) => setEditFormData({ ...editFormData, dailyPrice: e.target.value })}
                  className="w-full pl-7 pr-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs sm:text-sm font-mono font-bold focus:outline-hidden focus:ring-1 focus:ring-foreground"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">
                Weekly Rate (₹) <span className="text-[10px] font-normal text-muted-foreground">(Optional)</span>
              </label>
              <div className="relative">
                <span className="absolute left-3 top-2 text-xs font-mono text-muted-foreground">₹</span>
                <input
                  type="number"
                  min="1"
                  value={editFormData.weeklyPrice}
                  onChange={(e) => setEditFormData({ ...editFormData, weeklyPrice: e.target.value })}
                  placeholder="Auto calculated"
                  className="w-full pl-7 pr-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs font-mono focus:outline-hidden focus:ring-1 focus:ring-foreground"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">
                Security Deposit (₹) <span className="text-[10px] font-normal text-muted-foreground">(Refundable)</span>
              </label>
              <div className="relative">
                <span className="absolute left-3 top-2 text-xs font-mono text-muted-foreground">₹</span>
                <input
                  type="number"
                  min="0"
                  value={editFormData.securityDeposit}
                  onChange={(e) => setEditFormData({ ...editFormData, securityDeposit: e.target.value })}
                  placeholder="0"
                  className="w-full pl-7 pr-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs font-mono focus:outline-hidden focus:ring-1 focus:ring-foreground"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Listing Status</label>
              <select
                value={editFormData.availabilityStatus}
                onChange={(e) => setEditFormData({ ...editFormData, availabilityStatus: e.target.value as any })}
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs font-semibold focus:outline-hidden focus:ring-1 focus:ring-foreground cursor-pointer"
              >
                <option value="available">Active & Rentable</option>
                <option value="paused">Paused (Temporarily unavailable)</option>
              </select>
            </div>
          </div>
        </div>
        </div>

        <div className="lg:col-span-5 space-y-5 lg:sticky lg:top-20 self-start min-w-0">
        {/* SECTION 3: PRODUCT PHOTOS & CAMERA CAPTURE */}
        <div className="p-5 sm:p-6 rounded-2xl border border-border/80 bg-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm sm:text-base font-semibold text-foreground">Product photography</h2>
              <p className="text-xs text-muted-foreground">Cover photo and additional gallery angles</p>
            </div>
            <span className="text-xs font-medium text-muted-foreground bg-secondary px-2.5 py-1 rounded-lg border border-border">
              Media
            </span>
          </div>

          {/* Primary Product Photo */}
          <div className="p-4 sm:p-5 rounded-2xl bg-secondary/20 border border-border space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <label className="block text-xs font-bold text-foreground">
                  Primary Product Photo
                </label>
                <p className="text-[11px] text-muted-foreground">
                  The hero cover photo shown on catalog cards and search listings.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setIsCameraModalOpen(true)}
                disabled={isUploadingMedia}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-primary-foreground text-xs font-bold hover:bg-primary/90 transition-colors cursor-pointer shadow-xs disabled:opacity-50"
              >
                <Camera className="h-4 w-4" />
                <span>Take Photo</span>
              </button>
            </div>

            {/* Single Primary Image Preview */}
            <div className="relative rounded-2xl overflow-hidden border border-border bg-neutral-900 aspect-video sm:aspect-[16/9] max-h-72 w-full flex items-center justify-center shadow-inner group">
              {editFormData.primaryImage ? (
                <>
                  <img
                    src={editFormData.primaryImage}
                    alt="Primary Product Photo"
                    className="w-full h-full object-cover object-center"
                    onError={(e) => {
                      (e.target as HTMLElement).style.display = "none";
                    }}
                  />
                  <div className="absolute top-3 left-3">
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-black/70 backdrop-blur-md text-[11px] font-bold text-white border border-white/15 shadow-sm">
                      <Sparkles className="w-3 h-3 text-amber-400" />
                      Cover Photo
                    </span>
                  </div>
                </>
              ) : (
                <div className="flex flex-col items-center justify-center text-center p-6 text-muted-foreground">
                  <div className="h-12 w-12 rounded-2xl bg-secondary/60 grid place-items-center mb-2">
                    <Camera className="h-6 w-6 text-muted-foreground" />
                  </div>
                  <p className="text-xs font-semibold text-foreground">No product photo yet</p>
                  <p className="text-[11px] text-muted-foreground mt-0.5">Click &ldquo;Take Photo&rdquo; to launch your phone camera</p>
                </div>
              )}

              {/* Uploading overlay */}
              {isUploadingMedia && (
                <div className="absolute inset-0 bg-black/75 backdrop-blur-xs flex flex-col items-center justify-center p-4 z-20">
                  <div className="h-8 w-8 rounded-full border-2 border-primary border-t-transparent animate-spin mb-2" />
                  <p className="text-xs font-bold text-white">Uploading photo to secure storage...</p>
                  {uploadProgress !== null && (
                    <div className="w-48 bg-white/20 rounded-full h-1.5 mt-2 overflow-hidden">
                      <div
                        className="bg-primary h-full transition-colors duration-300 rounded-full"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Hosted image URL fallback / inspection */}
            <div>
              <label className="block text-[11px] font-semibold text-muted-foreground mb-1">
                Hosted Image URL
              </label>
              <input
                type="url"
                value={editFormData.primaryImage}
                onChange={(e) => setEditFormData({ ...editFormData, primaryImage: e.target.value })}
                placeholder="https://... (auto-filled on camera capture)"
                className="w-full px-3.5 py-2 rounded-xl border border-border bg-background text-foreground text-xs font-mono focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
          </div>

          {/* Multiple Gallery Photos */}
          <div className="p-4 sm:p-5 rounded-2xl bg-secondary/20 border border-border space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <label className="block text-xs font-bold text-foreground">
                  Additional Gallery Photos ({editFormData.images.length})
                </label>
                <p className="text-[11px] text-muted-foreground">
                  Upload multiple angles so renters can inspect your gear thoroughly.
                </p>
              </div>
              <label
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl border border-border bg-background hover:bg-secondary text-foreground text-xs font-bold transition-colors shadow-xs ${
                  isUploadingMedia ? "opacity-50 pointer-events-none" : "cursor-pointer"
                }`}
              >
                <Upload className="h-4 w-4" />
                <span>Add Multiple Photos</span>
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  disabled={isUploadingMedia}
                  onChange={handleMultipleFilesSelect}
                  className="hidden"
                />
              </label>
            </div>

            {editFormData.images.length > 0 ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {editFormData.images.map((imgUrl, idx) => {
                  const isCover = imgUrl === editFormData.primaryImage;
                  return (
                    <div
                      key={`${imgUrl}-${idx}`}
                      className="group relative aspect-square rounded-xl overflow-hidden border border-border bg-neutral-900 shadow-xs"
                    >
                      <img
                        src={imgUrl}
                        alt={`Product photo ${idx + 1}`}
                        className="w-full h-full object-cover"
                      />

                      {isCover ? (
                        <span className="absolute top-2 left-2 px-2 py-0.5 rounded-full bg-black/75 text-white text-[10px] font-bold backdrop-blur-xs">
                          Cover
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleSetCoverPhoto(imgUrl)}
                          className="absolute top-2 left-2 px-2 py-0.5 rounded-full bg-black/70 hover:bg-black text-white text-[10px] font-semibold backdrop-blur-xs opacity-0 group-hover:opacity-100 transition-opacity cursor-pointer"
                        >
                          Set Cover
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleRemoveGalleryPhoto(imgUrl)}
                        aria-label={`Remove photo ${idx + 1}`}
                        className="absolute top-2 right-2 h-6 w-6 rounded-full bg-black/75 hover:bg-red-600 text-white flex items-center justify-center transition-colors cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })}

                <label
                  className={`aspect-square rounded-xl border border-dashed border-border bg-background/60 hover:bg-secondary/50 flex flex-col items-center justify-center gap-1.5 text-muted-foreground hover:text-foreground transition-colors ${
                    isUploadingMedia ? "opacity-50 pointer-events-none" : "cursor-pointer"
                  }`}
                >
                  <Plus className="h-5 w-5" />
                  <span className="text-[11px] font-semibold">Add More</span>
                  <input
                    type="file"
                    accept="image/*"
                    multiple
                    disabled={isUploadingMedia}
                    onChange={handleMultipleFilesSelect}
                    className="hidden"
                  />
                </label>
              </div>
            ) : (
              <label
                className={`flex flex-col items-center justify-center text-center p-6 rounded-xl border border-dashed border-border bg-background/60 hover:bg-secondary/40 text-muted-foreground transition-colors ${
                  isUploadingMedia ? "opacity-50 pointer-events-none" : "cursor-pointer"
                }`}
              >
                <Upload className="h-5 w-5 mb-1.5" />
                <span className="text-xs font-semibold text-foreground">
                  Select multiple photos from your device
                </span>
                <span className="text-[11px] text-muted-foreground mt-0.5">
                  PNG, JPG, or WEBP up to 20MB each
                </span>
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  disabled={isUploadingMedia}
                  onChange={handleMultipleFilesSelect}
                  className="hidden"
                />
              </label>
            )}
          </div>
        </div>

        {/* SECTION 4: CONDITION & DAMAGE DISCLOSURE */}
        <div className="p-5 sm:p-6 rounded-2xl border border-border/80 bg-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm sm:text-base font-semibold text-foreground">Condition and disclosures</h2>
              <p className="text-xs text-muted-foreground">Accurate condition notes protect your gear at handover</p>
            </div>
            <span className="text-xs font-medium text-muted-foreground bg-secondary px-2.5 py-1 rounded-lg border border-border">
              Inspection
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Condition Grade</label>
              <select
                value={editFormData.conditionGrade}
                onChange={(e) => setEditFormData({ ...editFormData, conditionGrade: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground cursor-pointer font-medium"
              >
                {CONDITION_GRADES.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Condition Notes</label>
              <input
                type="text"
                value={editFormData.conditionNotes}
                onChange={(e) => setEditFormData({ ...editFormData, conditionNotes: e.target.value })}
                placeholder="e.g. Minor scuff on lens hood, optics 100% spotless"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
          </div>

          <div className="p-3.5 rounded-2xl bg-secondary/20 border border-border space-y-2">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={editFormData.visibleDamage}
                onChange={(e) => setEditFormData({ ...editFormData, visibleDamage: e.target.checked })}
                className="rounded border-border text-foreground focus:ring-foreground h-4 w-4 cursor-pointer"
              />
              <span className="text-xs font-bold text-foreground">
                Equipment has visible cosmetic wear, scuffs, or minor markings
              </span>
            </label>
            {editFormData.visibleDamage && (
              <div className="pt-1">
                <label className="block text-xs font-bold text-foreground mb-1">
                  Damage Details & Locations <span className="text-destructive">*</span>
                </label>
                <input
                  type="text"
                  required={editFormData.visibleDamage}
                  value={editFormData.damageDetails}
                  onChange={(e) => setEditFormData({ ...editFormData, damageDetails: e.target.value })}
                  placeholder="e.g. Scuff mark on tripod mount base, small scratch near battery latch"
                  className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
                />
              </div>
            )}
          </div>
        </div>

        {/* SECTION 5: PICKUP LOCATION & INSTRUCTIONS */}
        <div className="p-5 sm:p-6 rounded-2xl border border-border/80 bg-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm sm:text-base font-semibold text-foreground">Handover location</h2>
              <p className="text-xs text-muted-foreground">City, area, and pickup instructions for renters</p>
            </div>
            <span className="text-xs font-medium text-muted-foreground bg-secondary px-2.5 py-1 rounded-lg border border-border">
              Pickup
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">City</label>
              <input
                type="text"
                value={editFormData.city}
                onChange={(e) => setEditFormData({ ...editFormData, city: e.target.value })}
                placeholder="e.g. Visakhapatnam"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Area / Locality</label>
              <input
                type="text"
                value={editFormData.area}
                onChange={(e) => setEditFormData({ ...editFormData, area: e.target.value })}
                placeholder="e.g. MVP Colony"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-foreground mb-1">Pincode</label>
              <input
                type="text"
                value={editFormData.pincode}
                onChange={(e) => setEditFormData({ ...editFormData, pincode: e.target.value })}
                placeholder="e.g. 530017"
                className="w-full px-3 py-2 rounded-xl border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-foreground mb-1">
              Pickup instructions &amp; landmarks
            </label>
            <input
              type="text"
              value={editFormData.pickupInstructions}
              onChange={(e) => setEditFormData({ ...editFormData, pickupInstructions: e.target.value })}
              placeholder="e.g. Gate 2, near HDFC Bank ATM"
              className="w-full px-3 py-2 rounded-lg border border-border bg-background text-foreground text-xs focus:outline-hidden focus:ring-1 focus:ring-foreground"
            />
          </div>
        </div>
        </div>
      </form>
    </div>
  );
}

export default LenderProductEdit;
