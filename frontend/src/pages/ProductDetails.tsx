import { useCanGoBack, useNavigate, useParams, useRouter, Link } from "@tanstack/react-router";
import {
  Check,
  Truck,
  MessageSquare,
  MessageSquareQuote,
  MapPin,
  Star,
  ArrowRight,
  ArrowLeft,
  ShieldCheck,
  Info,
  ShoppingBag,
  Calendar,
  Clock,
  Heart,
  AlertCircle,
  CheckCircle2,
  CalendarCheck,
  CalendarX,
  RotateCcw,
  User,
  Package,
  KeyRound,
  Video,
  ChevronRight,
  ChevronLeft,
  ChevronDown,
  Sun,
  Maximize2,
  X,
  LayoutGrid,
  Sliders,
} from "lucide-react";
import { useState, useEffect, useMemo, useRef, useCallback } from "react";
import { flyToBasket, StickyBookBar } from "@/components/common/MicroMotion";
import { MainLayout } from "@/layouts/MainLayout";
import { Button } from "@/components/common/Button";
import { BackButton } from "@/components/common/BackButton";
import { Rating } from "@/components/common/Rating";
import { RentalProductCard } from "@/components/common/RentalProductCard";
import { useWishlist } from "@/hooks/useWishlist";
import { useAuth } from "@/hooks/useAuth";
import { useCart } from "@/hooks/useCart";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { JsonLd } from "@/components/common/JsonLd";
import { INITIAL_FALLBACK_PRODUCTS } from "@/utils/fallbackProducts";
import { PhotoDetailViewer } from "@/components/common/PhotoDetailViewer";
import { ProductRotationViewer } from "@/components/common/ProductRotationViewer";
import { ProductAngleViewer } from "@/components/common/ProductAngleViewer";
import { RecommendationSection } from "@/components/recommendations/RecommendationSection";
import { RenterBookingCalendar } from "@/components/booking/RenterBookingCalendar";
import { LatticeLoader } from "@/components/reactbits/LatticeLoader";
import { tracker } from "@/utils/eventTracker";
import { api, getApiBase, normalizeProductData } from "@/utils/api";
import { storage, STORAGE_KEYS } from "@/utils/storage";
import { isFakeOrDeletedProduct, isUserOwnProduct } from "@/utils/productFilters";
import { formatOwnerAddress, formatRelativeTime } from "@/utils/formatters";
import type { Product, Order } from "@/types";
import { ProfilePhoto } from "@/components/common/ProfilePhoto";
import { ProductMessageModal } from "@/components/browse/ProductMessageModal";
import { ShareProductModal } from "@/components/common/ShareProductModal";
import { TermsAndConditionsModal } from "@/components/common/TermsAndConditionsModal";
import { rentalSecurityService } from "@/services/rentalSecurityService";
import { reviewsApi, type ReviewItem } from "@/services/api";
import type { RentalSecurity } from "@/types";

const KNOWN_BRANDS = [
  "Sony",
  "DJI",
  "Apple",
  "Canon",
  "Nikon",
  "Fujifilm",
  "Blackmagic",
  "RED",
  "RODE",
  "Sennheiser",
  "Shure",
  "Aputure",
  "Godox",
  "GoPro",
  "Royal Enfield",
];

function getProductBrand(product: Product): string | null {
  if ((product as unknown as { brand?: string }).brand) {
    return (product as unknown as { brand: string }).brand;
  }
  const text = `${product.title} ${product.description || ""}`.toLowerCase();
  for (const b of KNOWN_BRANDS) {
    if (text.includes(b.toLowerCase())) {
      return b;
    }
  }
  return null;
}

// Helper to format ISO YYYY-MM-DD
function toDateInputValue(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

// Helper to format friendly date e.g. "Nov 05, 2026"
function formatDisplayDate(dateStr: string): string {
  if (!dateStr) return "";
  try {
    const parts = dateStr.split("-").map(Number);
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
  } catch {
    return dateStr;
  }
}

// Calculate inclusive days between two YYYY-MM-DD dates
function calculateInclusiveDays(startStr: string, endStr: string): number {
  if (!startStr || !endStr) return 0;
  const [sY, sM, sD] = startStr.split("-").map(Number);
  const [eY, eM, eD] = endStr.split("-").map(Number);
  if (!sY || !sM || !sD || !eY || !eM || !eD) return 0;
  const start = new Date(sY, sM - 1, sD);
  const end = new Date(eY, eM - 1, eD);
  const diffTime = end.getTime() - start.getTime();
  if (diffTime < 0) return 0;
  return Math.round(diffTime / (1000 * 60 * 60 * 24)) + 1;
}

// Short-lived client cache for day slots (30-second TTL)
interface CachedSlots {
  slots: any[];
  timestamp: number;
}
const slotsCache = new Map<string, CachedSlots>();
const inFlightSlotsRequests = new Map<string, Promise<any[]>>();

export const invalidateSlotsCache = (productId?: string) => {
  if (productId) {
    for (const key of slotsCache.keys()) {
      if (key.startsWith(`${productId}:`)) {
        slotsCache.delete(key);
      }
    }
  } else {
    slotsCache.clear();
  }
};

const PRODUCT_REAL_VIDEOS: Record<string, string> = {
  "prod-1792661636447": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792661547/sieetnzml3bw1lnu1o5l.webm",
  "prod-1792662405953": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792662346/bd7frz9yrjjo4gpxry6v.webm",
  "prod-1792993514066": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792993462/g1zwcru3wloqtek8b95o.webm",
  "prod-1792996506773": "https://res.cloudinary.com/dvyendk6j/video/upload/v1792996422/bnb6l42nl1bvon0uwlhb.webm",
};

export default function ProductDetails() {
  const params = useParams({ strict: false }) as { id?: string };
  const routeParamId = params?.id || (typeof window !== "undefined" ? window.location.pathname.split("/").filter(Boolean).pop() || "" : "");
  const id = String(routeParamId || "");
  const navigate = useNavigate();
  const router = useRouter();
  const canGoBack = useCanGoBack();
  const { has, toggle } = useWishlist();
  const { user } = useAuth();
  const { addToCart, cartItems } = useCart();
  const [isAddingToCart, setIsAddingToCart] = useState(false);
  const [justAddedToCart, setJustAddedToCart] = useState(false);
  const [showMessageModal, setShowMessageModal] = useState(false);
  const [securityRecord, setSecurityRecord] = useState<RentalSecurity | null>(null);
  const [categoryRestriction, setCategoryRestriction] = useState<{
    restricted: boolean;
    message: string;
  } | null>(null);
  // SSR-deterministic fallback lookup (client storage cache hydrated in useEffect post-mount for Obs B)
  const initialCachedProduct = useMemo(() => {
    if (!id) return null;
    const targetKey = String(id).toLowerCase().trim();
    const fromFallback = INITIAL_FALLBACK_PRODUCTS.find(
      (p) => String(p.id).toLowerCase() === targetKey || String(p.id) === String(id)
    );
    return fromFallback || null;
  }, [id]);
  const [product, setProduct] = useState<Product | null>(initialCachedProduct);
  const [productLoading, setProductLoading] = useState<boolean>(!initialCachedProduct);
  const [productError, setProductError] = useState<string | null>(null);
  const [reloadCount, setReloadCount] = useState<number>(0);
  const [cachedCatalog, setCachedCatalog] = useState<Product[]>([]);

  // Redesign Visual UI States
  const [selectedImageIndex, setSelectedImageIndex] = useState(0);
  const [showFullCalendar, setShowFullCalendar] = useState(false);
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [showTermsModal, setShowTermsModal] = useState(false);
  const [relatedCarouselPage, setRelatedCarouselPage] = useState(0);
  const [isPhotoViewerOpen, setIsPhotoViewerOpen] = useState(false);
  const [isFullscreenGridView, setIsFullscreenGridView] = useState(false);
  const [isFullscreenVideoActive, setIsFullscreenVideoActive] = useState(false);
  const [isVideoActive, setIsVideoActive] = useState(false);

  // Close full screen viewer on Escape key
  useEffect(() => {
    if (!isPhotoViewerOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setIsPhotoViewerOpen(false);
        setIsFullscreenGridView(false);
        setIsFullscreenVideoActive(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isPhotoViewerOpen]);

  // Dynamic Genuine Reviews State
  const [genuineReviews, setGenuineReviews] = useState<ReviewItem[]>([]);
  const [isReviewsLoading, setIsReviewsLoading] = useState(false);

  useEffect(() => {
    let isMounted = true;
    if (!product?.id) {
      setGenuineReviews([]);
      return;
    }
    setIsReviewsLoading(true);
    reviewsApi
      .getReviews({ product_id: product.id, limit: 6 })
      .then((res) => {
        if (isMounted) {
          setGenuineReviews(res?.reviews || []);
          setIsReviewsLoading(false);
        }
      })
      .catch(() => {
        if (isMounted) {
          setGenuineReviews([]);
          setIsReviewsLoading(false);
        }
      });
    return () => {
      isMounted = false;
    };
  }, [product?.id]);

  // Date Selection & Availability States (initialized post-mount to guarantee SSR/CSR parity)
  const [todayStr, setTodayStr] = useState<string>("");
  const [tomorrowStr, setTomorrowStr] = useState<string>("");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");

  useEffect(() => {
    const now = new Date();
    const todayVal = toDateInputValue(now);
    const tomorrow = new Date(now);
    tomorrow.setDate(tomorrow.getDate() + 1);
    const tomorrowVal = toDateInputValue(tomorrow);
    setTodayStr(todayVal);
    setTomorrowStr(tomorrowVal);
    setStartDate((prev) => prev || todayVal);
    setEndDate((prev) => prev || tomorrowVal);
  }, []);
  const [availabilityChecked, setAvailabilityChecked] = useState<boolean>(false);
  const [isAvailableForDates, setIsAvailableForDates] = useState<boolean | null>(null);
  const [availabilityMessage, setAvailabilityMessage] = useState<string>("");
  const [isCreatingBooking, setIsCreatingBooking] = useState<boolean>(false);
  const [isCheckingAvailability, setIsCheckingAvailability] = useState<boolean>(false);

  // Flexible Rental Duration & Time Slot State
  type DurationMode = "half_day_morning" | "half_day_afternoon" | "full_day" | "custom_slot" | "custom";
  const [durationMode, setDurationMode] = useState<DurationMode>("full_day");
  const [selectedSlot, setSelectedSlot] = useState<"morning" | "afternoon" | "full_day" | "custom_slot">("full_day");
  const [pickupTime, setPickupTime] = useState<string>("10:00 AM");
  const [timeInput, setTimeInput] = useState<string>("10:00");
  const [timeMeridiem, setTimeMeridiem] = useState<"AM" | "PM">("AM");
  const [customHours, setCustomHours] = useState<number>(24);
  const [durationInput, setDurationInput] = useState<string>("1");
  const lastDurationStepAtRef = useRef<number>(0);
  const [daySlots, setDaySlots] = useState<Array<{
    id: "morning" | "afternoon" | "full_day" | "custom_slot";
    name: string;
    label: string;
    startTime: string;
    endTime: string;
    startDatetime: string;
    endDatetime: string;
    status: string;
    statusLabel: string;
    price: number;
  }>>([]);
  const [loadingSlots, setLoadingSlots] = useState<boolean>(false);
  const [slotsError, setSlotsError] = useState<string | null>(null);
  const slotsAbortControllerRef = useRef<AbortController | null>(null);

  // Time Slot Dropdown State
  const [isSlotDropdownOpen, setIsSlotDropdownOpen] = useState(false);
  const slotDropdownRef = useRef<HTMLDivElement>(null);

  // Pickup Time Dropdown State (custom modern picker)
  const [isPickupDropdownOpen, setIsPickupDropdownOpen] = useState(false);
  const pickupDropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdowns on outside click
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (slotDropdownRef.current && !slotDropdownRef.current.contains(event.target as Node)) {
        setIsSlotDropdownOpen(false);
      }
      if (pickupDropdownRef.current && !pickupDropdownRef.current.contains(event.target as Node)) {
        setIsPickupDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  // Standard pickup times for 24-hour and custom slots
  const AVAILABLE_PICKUP_TIMES = useMemo(
    () => [
      "08:00 AM",
      "09:00 AM",
      "10:00 AM",
      "11:00 AM",
      "12:00 PM",
      "01:00 PM",
      "02:00 PM",
      "03:00 PM",
      "04:00 PM",
      "05:00 PM",
      "06:00 PM",
      "07:00 PM",
      "08:00 PM",
    ],
    []
  );

  const parseTimeToMinutes = (tStr: string) => {
    const match = tStr.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/i);
    if (!match) return 600;
    let h = parseInt(match[1], 10);
    const m = parseInt(match[2], 10);
    const period = match[3].toUpperCase();
    if (period === "PM" && h < 12) h += 12;
    if (period === "AM" && h === 12) h = 0;
    return h * 60 + m;
  };

  // Check if a time slot has already passed for today or is blocked by lender/reservations
  const isSlotClosedForSelectedDate = useCallback(
    (slotId: string) => {
      if (!startDate || !todayStr) return false;
      if (startDate < todayStr) return true; // Past dates are closed

      // 1. Check real-time API slot status (evaluates lender blocks, reservations, buffer, and next-day overlap)
      const apiSlot = daySlots.find((s) => s.id === slotId);
      if (apiSlot && (apiSlot.status === "blocked" || apiSlot.status === "booked" || apiSlot.status === "not_available" || apiSlot.status === "closed")) {
        return true;
      }

      // If future date and no API block, it is open
      if (startDate > todayStr) return false;

      // 2. Today: evaluate against current clock time
      const now = new Date();
      const currentMinutes = now.getHours() * 60 + now.getMinutes();

      if (slotId === "morning") {
        // Morning Slot: 8:00 AM to 12:00 PM (ends at 12:00 PM = 720 mins)
        // If current time >= 12:00 PM (e.g. 12:20 PM), close and strike-out!
        return currentMinutes >= 12 * 60;
      }
      if (slotId === "afternoon") {
        // Afternoon Slot: 1:00 PM to 5:00 PM (ends at 5:00 PM = 1020 mins)
        return currentMinutes >= 17 * 60;
      }
      return false;
    },
    [startDate, todayStr, daySlots]
  );

  // Check if a specific pickup time has passed today
  const isPickupTimePastToday = useCallback(
    (tStr: string) => {
      if (!startDate || !todayStr) return false;
      if (startDate < todayStr) return true;
      if (startDate > todayStr) return false;
      const now = new Date();
      const currentMinutes = now.getHours() * 60 + now.getMinutes();
      const targetMin = parseTimeToMinutes(tStr);
      return currentMinutes >= targetMin;
    },
    [startDate, todayStr]
  );

  // Helper to get exactly next day in YYYY-MM-DD
  const getNextDateStr = useCallback((dateStr: string): string => {
    if (!dateStr) return "";
    const parts = dateStr.split("-").map(Number);
    if (parts.length !== 3 || isNaN(parts[0])) return "";
    const nextDay = new Date(parts[0], parts[1] - 1, parts[2] + 1);
    return toDateInputValue(nextDay);
  }, []);

  // Return date and time string for custom hours
  const calculatedCustomReturnStr = useMemo(() => {
    if (!startDate) return "";
    const [y, m, d] = startDate.split("-").map(Number);
    const startMin = parseTimeToMinutes(pickupTime);
    const totalEndMin = startMin + customHours * 60;
    const additionalDays = Math.floor(totalEndMin / 1440);
    const returnMinInDay = totalEndMin % 1440;

    let rh = Math.floor(returnMinInDay / 60);
    const rm = returnMinInDay % 60;
    const period = rh >= 12 ? "PM" : "AM";
    if (rh > 12) rh -= 12;
    if (rh === 0) rh = 12;
    const formattedTime = `${String(rh).padStart(2, "0")}:${String(rm).padStart(2, "0")} ${period}`;

    const returnDate = new Date(y, m - 1, d + additionalDays);
    const dateStr = toDateInputValue(returnDate);
    return `${dateStr} at ${formattedTime}`;
  }, [startDate, pickupTime, customHours]);

  // Authoritative Effective Return Date for UI and booking flows
  const effectiveReturnDate = useMemo(() => {
    if (!startDate) return "";
    if (durationMode === "full_day") {
      return getNextDateStr(startDate);
    }
    if (durationMode === "half_day_morning" || durationMode === "half_day_afternoon") {
      return startDate;
    }
    if (durationMode === "custom_slot") {
      const [y, m, d] = startDate.split("-").map(Number);
      const startMin = parseTimeToMinutes(pickupTime);
      const totalEndMin = startMin + customHours * 60;
      const additionalDays = Math.floor(totalEndMin / 1440);
      const returnDate = new Date(y, m - 1, d + additionalDays);
      return toDateInputValue(returnDate);
    }
    return endDate && endDate > startDate ? endDate : getNextDateStr(startDate);
  }, [startDate, endDate, durationMode, pickupTime, customHours, getNextDateStr]);

  // Keep endDate synchronized with 24-hour rolling return
  useEffect(() => {
    if (durationMode === "full_day" && startDate) {
      const targetEnd = getNextDateStr(startDate);
      if (endDate !== targetEnd) {
        setEndDate(targetEnd);
      }
    } else if ((durationMode === "half_day_morning" || durationMode === "half_day_afternoon") && startDate) {
      if (endDate !== startDate) {
        setEndDate(startDate);
      }
    } else if (durationMode === "custom_slot" && startDate) {
      if (endDate !== effectiveReturnDate) {
        setEndDate(effectiveReturnDate);
      }
    }
  }, [durationMode, startDate, effectiveReturnDate, endDate, getNextDateStr]);

  // Real-time slot fallback: If selected slot has passed today or is blocked by owner, auto-switch to an open slot
  useEffect(() => {
    if (isSlotClosedForSelectedDate(selectedSlot)) {
      if (!isSlotClosedForSelectedDate("afternoon")) {
        setSelectedSlot("afternoon");
        setDurationMode("half_day_afternoon");
      } else if (!isSlotClosedForSelectedDate("morning")) {
        setSelectedSlot("morning");
        setDurationMode("half_day_morning");
      } else if (!isSlotClosedForSelectedDate("custom_slot")) {
        setSelectedSlot("custom_slot");
        setDurationMode("custom_slot");
      } else if (!isSlotClosedForSelectedDate("full_day")) {
        setSelectedSlot("full_day");
        setDurationMode("full_day");
      }
    }
  }, [startDate, isSlotClosedForSelectedDate, selectedSlot]);

  // Adjust pickup time if selected time has passed today
  useEffect(() => {
    if (startDate === todayStr && isPickupTimePastToday(pickupTime)) {
      const firstAvailable = AVAILABLE_PICKUP_TIMES.find((t) => !isPickupTimePastToday(t));
      if (firstAvailable) {
        setPickupTime(firstAvailable);
      }
    }
  }, [startDate, todayStr, pickupTime, isPickupTimePastToday, AVAILABLE_PICKUP_TIMES]);

  // Stale-While-Revalidate: hydrate local cache & fetch latest product details post-mount
  useEffect(() => {
    let isMounted = true;
    setSelectedImageIndex(0);
    setIsVideoActive(false);
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
    setProductError(null);

    const storedCatalog = storage.get<Product[]>("payent_server_products", []);
    if (Array.isArray(storedCatalog) && storedCatalog.length > 0 && isMounted) {
      setCachedCatalog(storedCatalog);
    }

    const cached = initialCachedProduct || api.getCachedProduct(id);
    if (cached) {
      if (isMounted) {
        setProduct(cached);
        setProductLoading(false);
      }
    } else {
      if (isMounted) {
        setProduct(null);
        setProductLoading(true);
      }
    }

    async function loadTargetProduct() {
      let found: Product | null = cached || null;
      let directStatus: number | null = null;
      let hadFetchError = false;
      const apiBase = getApiBase();

      if (apiBase && id) {
        try {
          const res = await fetch(`${apiBase}/api/products/${encodeURIComponent(id)}`, {
            cache: "no-store",
          });
          directStatus = res.status;
          if (res.ok) {
            const raw = await res.json();
            if (raw && raw.id) {
              const normalized = normalizeProductData(raw);
              if (!isFakeOrDeletedProduct(normalized)) {
                found = normalized;
              }
            }
          } else if (res.status >= 500) {
            hadFetchError = true;
          }
        } catch {
          hadFetchError = true;
        }
      }

      if (!found) {
        try {
          const items = await api.getPublicProducts();
          if (Array.isArray(items)) {
            const targetKey = String(id).toLowerCase().trim();
            found =
              items.find(
                (p: Product) =>
                  String(p.id).toLowerCase() === targetKey ||
                  String(p.id) === String(id)
              ) || null;
          }
        } catch {
          hadFetchError = true;
        }
      }

      if (!found) {
        try {
          const localItems = storage.get<Product[]>("payent_server_products", []);
          if (Array.isArray(localItems)) {
            const targetKey = String(id).toLowerCase().trim();
            found =
              localItems.find(
                (p: Product) =>
                  String(p.id).toLowerCase() === targetKey ||
                  String(p.id) === String(id)
              ) || null;
          }
        } catch {
          /* ignore */
        }
      }

      if (!found) {
        const targetKey = String(id).toLowerCase().trim();
        found =
          INITIAL_FALLBACK_PRODUCTS.find(
            (p) =>
              String(p.id).toLowerCase() === targetKey ||
              String(p.id) === String(id)
          ) || null;
      }

      if (isMounted) {
        if (found) {
          setProduct(found);
          setProductError(null);
          api.cacheProduct(found);
        } else if (!cached) {
          setProduct(null);
          if (hadFetchError && directStatus !== 404) {
            setProductError(
              "Unable to load product details right now. Please check your connection and try again."
            );
          } else {
            setProductError(null);
          }
        }
        setProductLoading(false);
      }
    }

    loadTargetProduct();
    return () => {
      isMounted = false;
    };
  }, [id, initialCachedProduct, reloadCount]);

  const [similarProducts, setSimilarProducts] = useState<Product[]>([]);
  const [frequentlyTogether, setFrequentlyTogether] = useState<Product[]>([]);
  const [localOrders, setLocalOrders] = useState<Order[]>([]);

  useEffect(() => {
    const syncLocalOrders = () => {
      setLocalOrders(storage.get<Order[]>(STORAGE_KEYS.orders, []));
    };
    syncLocalOrders();
    if (typeof window !== "undefined") {
      window.addEventListener("payent_orders_updated", syncLocalOrders);
      window.addEventListener("storage", syncLocalOrders);
      return () => {
        window.removeEventListener("payent_orders_updated", syncLocalOrders);
        window.removeEventListener("storage", syncLocalOrders);
      };
    }
  }, []);

  // Existing Bookings lookup for Date Overlap Detection (SSR-safe via post-mount localOrders state)
  const existingProductBookings = useMemo(() => {
    if (!product || localOrders.length === 0) return [];
    return localOrders.filter(
      (o) =>
        (o.productId === product.id || (o as any).product_id === product.id) &&
        o.status !== "cancelled"
    );
  }, [product, localOrders]);

  const currentUserId = user?.id || user?.email || "";
  const ownerId =
    (product as any)?.ownerId ||
    (product as any)?.owner_id ||
    (product as any)?.user_id ||
    product?.owner?.email ||
    "";
  const ownerEmail = ((product as any)?.owner_email || (product as any)?.user_email || product?.owner?.email || "").toLowerCase().trim();
  const userEmail = user?.email?.toLowerCase().trim() || "";
  const ownerName = (
    product?.owner?.name ||
    (product as Product & { owner_name?: string })?.owner_name ||
    ""
  ).toLowerCase().trim();
  const userFullName = (user?.fullName || "").toLowerCase().trim();

  const isOwner = Boolean(
    user &&
    product &&
    !product.isReference &&
    (isUserOwnProduct(product, user) ||
      (ownerId && currentUserId && ownerId === currentUserId) ||
      (ownerEmail && userEmail && ownerEmail === userEmail) ||
      (ownerName && userFullName && ownerName === userFullName))
  );

  const isInCart = Boolean(
    product && cartItems.some((item) => item.product_id === product.id),
  );

  // Slot Availability Fetch Effect with deduplication, short-lived cache, cancellation and timeout
  useEffect(() => {
    if (!startDate || !id) return;
    const cacheKey = `${id}:${startDate}`;

    // 1. Check short-lived client cache (30s)
    const cached = slotsCache.get(cacheKey);
    if (cached && Date.now() - cached.timestamp < 30000) {
      setDaySlots(cached.slots);
      setSlotsError(null);
      setLoadingSlots(false);
      return;
    }

    // 2. Abort prior in-flight request
    if (slotsAbortControllerRef.current) {
      slotsAbortControllerRef.current.abort();
    }
    const controller = new AbortController();
    slotsAbortControllerRef.current = controller;

    setLoadingSlots(true);
    setSlotsError(null);

    const timeoutId = setTimeout(() => {
      controller.abort("TIMEOUT");
    }, 8000);

    // 3. Deduplicate concurrent requests
    let reqPromise = inFlightSlotsRequests.get(cacheKey);
    if (!reqPromise) {
      reqPromise = (async () => {
        const apiBase = getApiBase();
        const r = await fetch(
          `${apiBase}/api/products/${encodeURIComponent(id)}/slots?date=${encodeURIComponent(startDate)}`,
          { signal: controller.signal }
        );
        if (!r.ok) {
          const errData = await r.json().catch(() => null);
          throw new Error(errData?.detail || `Failed to fetch slots (HTTP ${r.status})`);
        }
        const data = await r.json();
        return Array.isArray(data?.slots) ? data.slots : [];
      })();
      inFlightSlotsRequests.set(cacheKey, reqPromise);
    }

    reqPromise
      .then((slots) => {
        if (slotsAbortControllerRef.current !== controller) return;
        slotsCache.set(cacheKey, { slots, timestamp: Date.now() });
        setDaySlots(slots);
        setSlotsError(null);
      })
      .catch((err: any) => {
        if (slotsAbortControllerRef.current !== controller) return;
        if (err.name === "AbortError" || controller.signal.aborted) {
          if (controller.signal.reason === "TIMEOUT") {
            setSlotsError("Slot availability check timed out. Please retry.");
          }
          return;
        }
        console.warn("Could not fetch slots:", err);
        setDaySlots([]);
        setSlotsError(err?.message || "Failed to load real-time slot availability from server.");
      })
      .finally(() => {
        clearTimeout(timeoutId);
        inFlightSlotsRequests.delete(cacheKey);
        if (slotsAbortControllerRef.current === controller) {
          setLoadingSlots(false);
        }
      });

    return () => {
      clearTimeout(timeoutId);
      if (slotsAbortControllerRef.current === controller) {
        controller.abort();
      }
    };
  }, [id, startDate]);

  // Live slot availability synchronization on booking creation, cancellation, or local storage change
  useEffect(() => {
    const handleUpdate = () => {
      if (id) {
        invalidateSlotsCache(id);
      }
      if (startDate && id) {
        const apiBase = getApiBase();
        fetch(`${apiBase}/api/products/${encodeURIComponent(id)}/slots?date=${encodeURIComponent(startDate)}`)
          .then((r) => (r.ok ? r.json() : null))
          .then((data) => {
            if (data && Array.isArray(data.slots)) {
              slotsCache.set(`${id}:${startDate}`, { slots: data.slots, timestamp: Date.now() });
              setDaySlots(data.slots);
            }
          })
          .catch(() => {});
      }
    };
    if (typeof window !== "undefined") {
      window.addEventListener("payent_orders_updated", handleUpdate);
      window.addEventListener("payent_booking_updated", handleUpdate);
      window.addEventListener("storage", handleUpdate);
    }
    return () => {
      if (typeof window !== "undefined") {
        window.removeEventListener("payent_orders_updated", handleUpdate);
        window.removeEventListener("payent_booking_updated", handleUpdate);
        window.removeEventListener("storage", handleUpdate);
      }
    };
  }, [id, startDate]);

  const handleDurationModeChange = (rawMode: string) => {
    const mode: DurationMode =
      rawMode === "half_day_morning" ||
      rawMode === "half_day_afternoon" ||
      rawMode === "full_day" ||
      rawMode === "custom_slot" ||
      rawMode === "custom"
        ? rawMode
        : "full_day";
    setDurationMode(mode);
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");

    if (mode === "half_day_morning") {
      setSelectedSlot("morning");
      if (startDate) setEndDate(startDate);
    } else if (mode === "half_day_afternoon") {
      setSelectedSlot("afternoon");
      if (startDate) setEndDate(startDate);
    } else if (mode === "full_day") {
      setSelectedSlot("full_day");
      // 24-Hour rolling period: end date is next day
      if (startDate) {
        const parts = startDate.split("-").map(Number);
        const nextDay = new Date(parts[0], parts[1] - 1, parts[2] + 1);
        setEndDate(toDateInputValue(nextDay));
      }
    } else if (mode === "custom_slot") {
      setSelectedSlot("custom_slot");
      if (startDate) {
        const parts = startDate.split("-").map(Number);
        const dayOffset = customHours >= 24 ? Math.ceil(customHours / 24) : 0;
        const targetDate = new Date(parts[0], parts[1] - 1, parts[2] + dayOffset);
        setEndDate(toDateInputValue(targetDate));
      }
    } else if (mode === "custom") {
      setSelectedSlot("full_day");
      if (startDate && (!endDate || endDate === startDate)) {
        const parts = startDate.split("-").map(Number);
        const startObj = new Date(parts[0], parts[1] - 1, parts[2]);
        const endObj = new Date(startObj);
        endObj.setDate(startObj.getDate() + 1);
        setEndDate(toDateInputValue(endObj));
      }
    }
  };

  const handleSlotSelect = (rawSlotId: string) => {
    const slotId: "morning" | "afternoon" | "full_day" | "custom_slot" =
      rawSlotId === "morning" || rawSlotId === "afternoon" || rawSlotId === "custom_slot"
        ? (rawSlotId as any)
        : "full_day";
    setSelectedSlot(slotId);
    if (slotId === "morning") {
      setDurationMode("half_day_morning");
      if (startDate) setEndDate(startDate);
    } else if (slotId === "afternoon") {
      setDurationMode("half_day_afternoon");
      if (startDate) setEndDate(startDate);
    } else if (slotId === "custom_slot") {
      setDurationMode("custom_slot");
      if (startDate) {
        const parts = startDate.split("-").map(Number);
        const dayOffset = customHours >= 24 ? Math.ceil(customHours / 24) : 0;
        const targetDate = new Date(parts[0], parts[1] - 1, parts[2] + dayOffset);
        setEndDate(toDateInputValue(targetDate));
      }
    } else {
      setDurationMode("full_day");
      if (startDate) {
        const parts = startDate.split("-").map(Number);
        const nextDay = new Date(parts[0], parts[1] - 1, parts[2] + 1);
        setEndDate(toDateInputValue(nextDay));
      }
    }
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
  };

  // Rental Calculation (24-hour rolling days: 1 day = 24h, 2 days = 48h, etc.)
  const rentalDays = useMemo(() => {
    if (durationMode !== "custom") return 1;
    if (!startDate || !endDate) return 0;
    const start = new Date(`${startDate}T00:00:00`);
    const end = new Date(`${endDate}T00:00:00`);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return 0;
    const diff = Math.round((end.getTime() - start.getTime()) / 86400000);
    return Math.max(1, diff);
  }, [durationMode, startDate, endDate]);

  const calculatedEndDateTimeStr = useMemo(() => {
    if (!startDate) return "";
    if (durationMode === "half_day_morning") {
      return `${startDate} at 12:00 PM (4h)`;
    }
    if (durationMode === "half_day_afternoon") {
      return `${startDate} at 5:00 PM (4h)`;
    }
    if (durationMode === "full_day") {
      const parts = startDate.split("-").map(Number);
      const d = new Date(parts[0], parts[1] - 1, parts[2] + 1);
      return `${toDateInputValue(d)} at ${pickupTime} (24h)`;
    }
    if (durationMode === "custom_slot") {
      return `${calculatedCustomReturnStr} (${customHours}h)`;
    }
    const days = rentalDays > 0 ? rentalDays : 1;
    const parts = startDate.split("-").map(Number);
    const d = new Date(parts[0], parts[1] - 1, parts[2] + days);
    return `${endDate || toDateInputValue(d)} at ${pickupTime} (${days * 24}h)`;
  }, [startDate, endDate, durationMode, rentalDays, pickupTime, calculatedCustomReturnStr, customHours]);

  // Dynamic slot rates
  const morningPrice = useMemo(() => {
    const slot = daySlots.find((s) => s.id === "morning");
    if (slot && slot.price) return slot.price;
    return Math.round((Number(product?.price) || 0) * 0.5);
  }, [daySlots, product?.price]);

  const afternoonPrice = useMemo(() => {
    const slot = daySlots.find((s) => s.id === "afternoon");
    if (slot && slot.price) return slot.price;
    return Math.round((Number(product?.price) || 0) * 0.5);
  }, [daySlots, product?.price]);

  const fullDayPrice = useMemo(() => {
    const slot = daySlots.find((s) => s.id === "full_day");
    if (slot && slot.price) return slot.price;
    return Number(product?.price) || 0;
  }, [daySlots, product?.price]);

  const customSlotPrice = useMemo(() => {
    const baseDailyPrice = Number(product?.price) || 0;
    if (baseDailyPrice <= 0 || customHours <= 0) return 0;
    return Math.max(1, Math.round(((baseDailyPrice * customHours) / 8) * 100) / 100);
  }, [product?.price, customHours]);

  const estimatedTotal = useMemo(() => {
    if (!product) return 0;
    const baseDailyPrice = Number(product.price) || 0;
    if (durationMode === "half_day_morning" || durationMode === "half_day_afternoon") {
      return Math.round(baseDailyPrice * 0.5);
    }
    if (durationMode === "full_day") {
      const fullSlot = daySlots.find((s) => s.id === "full_day");
      if (fullSlot && fullSlot.price) return fullSlot.price;
      return baseDailyPrice;
    }
    if (durationMode === "custom_slot") {
      return customSlotPrice;
    }
    if (rentalDays <= 0) return 0;
    return rentalDays * baseDailyPrice;
  }, [product, durationMode, daySlots, rentalDays, customSlotPrice]);

  // Active Slot Info for Dropdown Display
  const currentSlotInfo = useMemo(() => {
    if (durationMode === "half_day_morning") {
      return {
        id: "morning" as const,
        title: "Morning Slot",
        time: "8:00 AM – 12:00 PM (4 Hours)",
        shortTime: "8 AM - 12 PM",
        price: morningPrice,
        priceSuffix: "",
        icon: Sun,
        iconColor: "text-neutral-900 dark:text-neutral-100",
        iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
        tag: "Morning",
      };
    }
    if (durationMode === "half_day_afternoon") {
      return {
        id: "afternoon" as const,
        title: "Afternoon Slot",
        time: "1:00 PM – 5:00 PM (4 Hours)",
        shortTime: "1 PM - 5 PM",
        price: afternoonPrice,
        priceSuffix: "",
        icon: Sun,
        iconColor: "text-neutral-900 dark:text-neutral-100",
        iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
        tag: "Afternoon",
      };
    }
    if (durationMode === "custom_slot") {
      return {
        id: "custom_slot" as const,
        title: "Custom Slot",
        time: `${pickupTime} (${customHours}h rental)`,
        shortTime: `${customHours}h Custom`,
        price: customSlotPrice,
        priceSuffix: "",
        icon: Sliders,
        iconColor: "text-neutral-900 dark:text-neutral-100",
        iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
        tag: "Custom",
      };
    }
    if (durationMode === "custom") {
      return {
        id: "custom" as const,
        title: "Multi-Day Rental",
        time: `${rentalDays} Days (${startDate} → ${endDate})`,
        shortTime: `${rentalDays} Days Range`,
        price: fullDayPrice,
        priceSuffix: "/day",
        icon: Clock,
        iconColor: "text-neutral-900 dark:text-neutral-100",
        iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
        tag: "Multi-Day",
      };
    }
    return {
      id: "full_day" as const,
      title: "1 Full Day",
      time: `24-Hour Period (${pickupTime} → Next Day ${pickupTime})`,
      shortTime: "24 Hours",
      price: fullDayPrice,
      priceSuffix: "",
      icon: Calendar,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Full Day",
    };
  }, [durationMode, morningPrice, afternoonPrice, fullDayPrice, customSlotPrice, rentalDays, startDate, endDate, pickupTime, customHours]);

  // Clean slot options WITHOUT subtitle descriptions (matching user specification)
  const slotOptions = useMemo(() => [
    {
      id: "morning" as const,
      title: "Morning Slot",
      price: morningPrice,
      priceSuffix: "",
      icon: Sun,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Half-day",
    },
    {
      id: "afternoon" as const,
      title: "Afternoon Slot",
      price: afternoonPrice,
      priceSuffix: "",
      icon: Sun,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Half-day",
    },
    {
      id: "full_day" as const,
      title: "1 Full Day",
      price: fullDayPrice,
      priceSuffix: "",
      icon: Calendar,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Popular",
    },
    {
      id: "custom_slot" as const,
      title: "Custom Slot",
      price: customSlotPrice,
      priceSuffix: "",
      icon: Sliders,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Custom",
    },
    {
      id: "custom" as const,
      title: "Multi-Day Rental",
      price: fullDayPrice,
      priceSuffix: "/day",
      icon: Clock,
      iconColor: "text-neutral-900 dark:text-neutral-100",
      iconBg: "bg-neutral-200/80 dark:bg-neutral-800",
      tag: "Flexible",
    },
  ], [morningPrice, afternoonPrice, fullDayPrice, customSlotPrice]);

  // Handle Date Changes (resets check state)
  const handleStartDateChange = (val: string) => {
    setStartDate(val);
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
    if (durationMode === "full_day") {
      if (val) {
        setEndDate(getNextDateStr(val));
      }
    } else if (durationMode === "custom_slot") {
      if (val) {
        const [y, m, d] = val.split("-").map(Number);
        const startMin = parseTimeToMinutes(pickupTime);
        const totalEndMin = startMin + customHours * 60;
        const additionalDays = Math.floor(totalEndMin / 1440);
        const returnDate = new Date(y, m - 1, d + additionalDays);
        setEndDate(toDateInputValue(returnDate));
      }
    } else if (durationMode === "half_day_morning" || durationMode === "half_day_afternoon") {
      setEndDate(val);
    } else if (endDate && val && endDate <= val) {
      setEndDate(getNextDateStr(val));
    }
  };

  const handleEndDateChange = (val: string) => {
    if (durationMode === "full_day") {
      if (startDate) setEndDate(getNextDateStr(startDate));
      return;
    }
    if (durationMode === "custom_slot") {
      return;
    }
    if (durationMode === "half_day_morning" || durationMode === "half_day_afternoon") {
      if (startDate) setEndDate(startDate);
      return;
    }
    setEndDate(val);
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
  };

  const handleDateRangeChange = (start: string, end: string) => {
    setStartDate(start);
    if (durationMode === "full_day") {
      setEndDate(getNextDateStr(start));
    } else if (durationMode === "half_day_morning" || durationMode === "half_day_afternoon") {
      setEndDate(start);
    } else if (durationMode === "custom_slot") {
      const [y, m, d] = start.split("-").map(Number);
      const startMin = parseTimeToMinutes(pickupTime);
      const totalEndMin = startMin + customHours * 60;
      const additionalDays = Math.floor(totalEndMin / 1440);
      const returnDate = new Date(y, m - 1, d + additionalDays);
      setEndDate(toDateInputValue(returnDate));
    } else {
      setEndDate(end);
    }
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
  };

  // Change duration by adjusting days directly (N days = startDate + N * 24h)
  const handleDaysChange = (newDays: number) => {
    const validDays = Math.max(2, Math.min(90, newDays));
    if (!startDate) return;
    const [sY, sM, sD] = startDate.split("-").map(Number);
    const startObj = new Date(sY, sM - 1, sD);
    const endObj = new Date(startObj);
    endObj.setDate(startObj.getDate() + validDays);
    const endStr = toDateInputValue(endObj);
    setEndDate(endStr);
    setAvailabilityChecked(false);
    setIsAvailableForDates(null);
    setAvailabilityMessage("");
  };

  // CHECK AVAILABILITY LOGIC
  const handleCheckAvailability = async (scrollToBookNow: unknown = true) => {
    if (!startDate) {
      toast.error("Please select a Rental Date.");
      throw new Error("Please select a Rental Date.");
    }
    if (durationMode === "custom" && !endDate) {
      toast.error("Please select both a Start Date and Return Date for multi-day rental.");
      throw new Error("Please select both a Start Date and Return Date for multi-day rental.");
    }

    const start = new Date(startDate);
    const end = new Date(effectiveReturnDate || startDate);
    const today = new Date(todayStr);

    if (start < today) {
      setIsAvailableForDates(false);
      setAvailabilityMessage("Start date cannot be in the past.");
      setAvailabilityChecked(true);
      toast.error("Start date cannot be in the past.");
      throw new Error("Start date cannot be in the past.");
    }

    if (end < start) {
      setIsAvailableForDates(false);
      setAvailabilityMessage("End date must be on or after the start date.");
      setAvailabilityChecked(true);
      toast.error("End date cannot be earlier than start date.");
      throw new Error("End date cannot be earlier than start date.");
    }

    if (product && !product.available) {
      setIsAvailableForDates(false);
      setAvailabilityMessage("This gear is currently marked as unavailable by the owner.");
      setAvailabilityChecked(true);
      throw new Error("This gear is currently marked as unavailable by the owner.");
    }

    // If single day slot selection (morning, afternoon, full_day), inspect live slot status
    if (durationMode !== "custom" && daySlots.length > 0) {
      const targetSlot = daySlots.find((s) => s.id === selectedSlot);
      if (targetSlot) {
        if (targetSlot.status === "blocked" || (targetSlot as any).isBlocked) {
          setIsAvailableForDates(false);
          setAvailabilityMessage(`The selected date or time slot is blocked by the owner for maintenance or personal use.`);
          setAvailabilityChecked(true);
          toast.error("Date or slot is blocked by owner.");
          throw new Error("Date or slot is blocked by owner.");
        }
        if (targetSlot.status === "booked") {
          setIsAvailableForDates(false);
          setAvailabilityMessage(`The ${targetSlot.name} slot is already booked for ${startDate}. Please choose another slot.`);
          setAvailabilityChecked(true);
          toast.error(`Slot ${targetSlot.name} is booked.`);
          throw new Error(`Slot ${targetSlot.name} is booked.`);
        }
        if (targetSlot.status === "not_available") {
          setIsAvailableForDates(false);
          setAvailabilityMessage(`The ${targetSlot.name} slot is not available: ${targetSlot.statusLabel}.`);
          setAvailabilityChecked(true);
          toast.error(`Slot ${targetSlot.name} is not available.`);
          throw new Error(`Slot ${targetSlot.name} is not available.`);
        }
      }
    }

    // Backend authoritative availability verification for requested date span and session
    setIsCheckingAvailability(true);
    const checkStartTime = performance.now();
    const ensureVisibleDelay = async () => {
      const elapsed = performance.now() - checkStartTime;
      if (elapsed < 800) {
        await new Promise((r) => setTimeout(r, 800 - elapsed));
      }
    };
    try {
      const checkEnd = effectiveReturnDate || startDate;
      const effectiveSession = durationMode === "custom" ? "full_day" : selectedSlot;
      const apiBase = getApiBase();
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort("TIMEOUT"), 8000);

      let res: Response;
      try {
        res = await fetch(
          `${apiBase}/api/products/${encodeURIComponent(id)}/availability?start_date=${startDate}&end_date=${checkEnd}&session=${encodeURIComponent(effectiveSession)}`,
          { signal: controller.signal }
        );
      } finally {
        clearTimeout(timeoutId);
      }

      if (!res.ok) {
        if (res.status === 404) {
          // Unseeded showcase product: check against local active reservations
          const localOrders = storage.get<Order[]>(STORAGE_KEYS.orders, []);
          const activeOverlap = localOrders.some((o) => {
            const pId = String(o.productId || (o as any).product_id || "");
            if (pId !== String(id) || o.status === "cancelled") return false;
            if (!o.startDate || !o.endDate) return false;
            // Includes the automatically blocked next calendar day after o.endDate
            const [eY, eM, eD] = String(o.endDate).split("-").map(Number);
            const nextDay = new Date(eY, eM - 1, eD + 1);
            const y = nextDay.getFullYear();
            const m = String(nextDay.getMonth() + 1).padStart(2, "0");
            const d = String(nextDay.getDate()).padStart(2, "0");
            const nextDateStr = `${y}-${m}-${d}`;
            return !(checkEnd < o.startDate || startDate > nextDateStr);
          });
          if (activeOverlap) {
            setIsAvailableForDates(false);
            setAvailabilityMessage("This product is unavailable on the day following an existing booking.");
            setAvailabilityChecked(true);
            toast.error("This product is unavailable on the day following an existing booking.");
            return;
          }
          setIsAvailableForDates(true);
          setAvailabilityMessage("✓ Product and time slot available for selected dates");
          setAvailabilityChecked(true);
          toast.success("Gear is available. Review booking summary below.");
          return;
        }
        setIsAvailableForDates(false);
        setAvailabilityMessage("Could not verify real-time availability with server. Please retry.");
        setAvailabilityChecked(true);
        toast.error("Availability check failed. Please retry.");
        return;
      }
      const availData = await res.json();
      if (availData.is_available === false || availData.isAvailable === false || availData.status === "blocked" || availData.status === "booked") {
        setIsAvailableForDates(false);
        const reason = availData.reason || (availData.status === "blocked" ? "This product is unavailable on the day following an existing booking." : "Selected dates/slot are already reserved.");
        setAvailabilityMessage(reason);
        setAvailabilityChecked(true);
        toast.error(reason);
        return;
      }
      if (availData.conflicts && availData.conflicts.length > 0) {
        const firstConflict = availData.conflicts[0];
        const isPrepBlocked = firstConflict.reason === "preparation_blocked" || (firstConflict.detail && firstConflict.detail.includes("following an existing booking"));
        const isBlocked = firstConflict.reason === "blocked" || isPrepBlocked;
        setIsAvailableForDates(false);
        const conflictText = isPrepBlocked
          ? "This product is unavailable on the day following an existing booking."
          : isBlocked
          ? `Unavailable: Date ${firstConflict.date} is blocked by the equipment owner.`
          : `Unavailable: Date ${firstConflict.date} is already reserved by another renter.`;
        setAvailabilityMessage(conflictText);
        setAvailabilityChecked(true);
        toast.error(conflictText);
        return;
      }

      setIsAvailableForDates(true);
      setAvailabilityMessage("✓ Product and time slot available for selected dates");
      setAvailabilityChecked(true);
      toast.success("Gear is available. Review booking summary below.");
      const shouldScroll = typeof scrollToBookNow === "boolean" ? scrollToBookNow : true;
      if (shouldScroll) {
        setTimeout(() => {
          const el = document.getElementById("product-overview-book-section");
          if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "center" });
          }
        }, 120);
      }
    } catch (e: any) {
      console.debug("Backend availability check error:", e);
      setIsAvailableForDates(false);
      const isTimeout = e?.name === "AbortError" || e?.message?.includes?.("timeout");
      setAvailabilityMessage(
        isTimeout
          ? "Availability check timed out. Please check connection and retry."
          : "Network error during availability check. Please check connection."
      );
      setAvailabilityChecked(true);
      return;
    } finally {
      await ensureVisibleDelay();
      setIsCheckingAvailability(false);
    }
  };

  // PROCEED TO CHECKOUT & DELIVERY FLOW
  const handleProceedToCheckout = () => {
    if (!product) return;

    const finalEndDate = effectiveReturnDate || (durationMode === "full_day" ? getNextDateStr(startDate) : startDate);

    if (!user) {
      toast.info("Please log in to proceed with your gear booking.");
      navigate({
        to: "/login",
        search: {
          redirect: `/checkout?id=${id}&start=${startDate}&end=${finalEndDate}&mode=${durationMode}&slot=${selectedSlot}&startTime=${encodeURIComponent(pickupTime)}&hours=${durationMode === "custom_slot" ? customHours : 24}`
        } as any,
      });
      return;
    }

    if (isOwner) {
      toast.error("You cannot rent your own product.");
      return;
    }

    if (!termsAccepted) {
      toast.error("Please accept the terms and conditions to proceed.");
      return;
    }

    if (!isAvailableForDates || rentalDays <= 0) {
      toast.error("Please check and confirm date availability before proceeding.");
      return;
    }

    if (categoryRestriction?.restricted) {
      toast.error(
        categoryRestriction.message ||
        "You already have a product in this category awaiting delivery. You can book another product in this category once your current order is delivered."
      );
      return;
    }

    navigate({
      to: "/checkout",
      search: {
        id: product.id,
        start: startDate,
        end: finalEndDate,
        mode: durationMode,
        slot: selectedSlot,
        startTime: pickupTime,
        hours: durationMode === "custom_slot" ? customHours : 24,
      } as any,
    });
  };

  // Main BOOK NOW trigger from Hero
  const handleBookNowAction = async () => {
    if (isOwner) {
      toast.error("You cannot rent your own product.");
      throw new Error("You cannot rent your own product.");
    }
    if (!termsAccepted) {
      toast.error("Please accept the terms and conditions to proceed.");
      throw new Error("Please accept the terms and conditions to proceed.");
    }
    if (isAvailableForDates) {
      handleProceedToCheckout();
    } else {
      await handleCheckAvailability(false);
      const el = document.getElementById("rental-booking-section");
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }
  };

  const handleAddToCart = async () => {
    if (!product) return;
    if (!user) {
      toast.info("Please log in to add items to your rental cart.");
      navigate({ to: "/login", search: { redirect: `/product/${id}` } as any });
      return;
    }
    if (!product.available) {
      toast.error("This gear item is currently unavailable.");
      return;
    }
    setIsAddingToCart(true);
    const success = await addToCart(product.id);
    setIsAddingToCart(false);
    if (success) {
      setJustAddedToCart(true);
      flyToBasket(document.activeElement as HTMLElement | null);
      setTimeout(() => setJustAddedToCart(false), 3000);
    }
  };

  useEffect(() => {
    if (!product) return;
    const currentId = product.id;
    tracker.viewProduct(currentId, product.category);

    let isMounted = true;
    async function loadRecommendations() {
      try {
        const [similar, together] = await Promise.all([
          api.getSimilarRecommendations
            ? api.getSimilarRecommendations(String(currentId)).catch(() => [])
            : Promise.resolve([]),
          api.getFrequentlyTogetherRecommendations
            ? api.getFrequentlyTogetherRecommendations(String(currentId)).catch(() => [])
            : Promise.resolve([]),
        ]);
        if (isMounted) {
          setSimilarProducts(Array.isArray(similar) ? similar : []);
          setFrequentlyTogether(Array.isArray(together) ? together : []);
        }
      } catch {
        if (isMounted) {
          setSimilarProducts([]);
          setFrequentlyTogether([]);
        }
      }
    }
    loadRecommendations();

    if (typeof (rentalSecurityService as any)?.getSecurityDeposit === "function") {
      (rentalSecurityService as any)
        .getSecurityDeposit(currentId)
        .then((sec: any) => {
          if (isMounted) setSecurityRecord(sec);
        })
        .catch(() => {});
    } else if (typeof (rentalSecurityService as any)?.getSecurityRecordsByProduct === "function") {
      try {
        const records = (rentalSecurityService as any).getSecurityRecordsByProduct(String(currentId));
        if (isMounted && Array.isArray(records) && records.length > 0) {
          setSecurityRecord(records[0]);
        }
      } catch {}
    }

    return () => {
      isMounted = false;
    };
  }, [product]);

  // Category-based Booking Restriction Check
  useEffect(() => {
    if (!product?.id || !product?.category || !user) {
      setCategoryRestriction(null);
      return;
    }

    let isMounted = true;
    const checkCategoryRestriction = async () => {
      try {
        const orders = storage.get<Order[]>(STORAGE_KEYS.orders, []);
        const activeCategoryOrder = orders.find(
          (o) =>
            o.category === product.category &&
            o.productId !== product.id &&
            ["pending", "confirmed", "in_progress", "active"].includes(o.status || "")
        );

        if (activeCategoryOrder && isMounted) {
          setCategoryRestriction({
            restricted: true,
            message:
              "You already have a product in this category awaiting delivery. You can book another product in this category once your current order is delivered.",
          });
        } else if (isMounted) {
          setCategoryRestriction(null);
        }
      } catch (err) {
        console.warn("Could not check category restrictions:", err);
      }
    };

    checkCategoryRestriction();
    const handleSync = () => checkCategoryRestriction();
    window.addEventListener("payent_orders_updated", handleSync);
    window.addEventListener("payent_queue_updated", handleSync);
    return () => {
      isMounted = false;
      window.removeEventListener("payent_orders_updated", handleSync);
      window.removeEventListener("payent_queue_updated", handleSync);
    };
  }, [product?.id, product?.category, user]);

const productSchema = product ? {
    "@type": "Product",
    name: product.title,
    image: product.image,
    description: product.description,
    category: product.category,
    brand: {
      "@type": "Brand",
      name: "paYent",
    },
    offers: {
      "@type": "Offer",
      priceCurrency: "INR",
      price: product.price,
      priceValidUntil: "2027-12-31",
      availability: product.available
        ? "https://schema.org/InStock"
        : "https://schema.org/OutOfStock",
      url: `https://payent.com/product/${product.id}`,
    },
    ...(Number(product.reviews || genuineReviews.length || 0) > 0 && product.rating != null
      ? {
          aggregateRating: {
            "@type": "AggregateRating",
            ratingValue: Number(product.rating),
            reviewCount: genuineReviews.length || Number(product.reviews),
          },
        }
      : {}),
  } : null;

  const breadcrumbSchema = product ? {
    "@type": "BreadcrumbList",
    itemListElement: [
      {
        "@type": "ListItem",
        position: 1,
        name: "Home",
        item: "https://payent.com",
      },
      {
        "@type": "ListItem",
        position: 2,
        name: "Explore",
        item: "https://payent.com/browse",
      },
      {
        "@type": "ListItem",
        position: 3,
        name: product.title,
        item: `https://payent.com/product/${product.id}`,
      },
    ],
  } : null;

  // Gallery image assembly — collects all product photos, angle views, and rotation frames
  const gallery = useMemo(() => {
    if (!product) return [];
    let imgs: string[] = [];
    const rawImgs = (product as any)?.images;
    if (Array.isArray(rawImgs)) {
      imgs = [...rawImgs];
    } else if (typeof rawImgs === "string") {
      try {
        const parsed = JSON.parse(rawImgs);
        if (Array.isArray(parsed)) imgs = parsed;
        else if (typeof parsed === "string") imgs = [parsed];
      } catch {
        imgs = [rawImgs];
      }
    }

    // Include angleImages if available
    if (Array.isArray(product.angleImages) && product.angleImages.length > 0) {
      product.angleImages.forEach((a: any) => {
        const url = typeof a === "string" ? a : a?.image || a?.url;
        if (url && !imgs.includes(url)) imgs.push(url);
      });
    }

    // Include rotationFrames if available
    if (Array.isArray(product.rotationFrames) && product.rotationFrames.length > 0) {
      product.rotationFrames.forEach((rf: any) => {
        if (typeof rf === "string" && rf && !imgs.includes(rf)) imgs.push(rf);
      });
    }

    const prim = product.image || (product as any).primary_image;
    if (prim && !imgs.includes(prim)) {
      imgs = [prim, ...imgs];
    } else if (!imgs.length && prim) {
      imgs = [prim];
    }

    imgs = Array.from(new Set(imgs.filter(Boolean)));

    return imgs.length > 0 ? imgs : (prim ? [prim] : []);
  }, [product]);

  // Thumbnails row assembly (unique images only, up to 4)
  const thumbnails = useMemo(() => {
    if (gallery.length > 0) return gallery.slice(0, 4);
    const prim = product?.image || "";
    return prim ? [prim] : [];
  }, [gallery, product?.image]);

  const activeDisplayImage = gallery[selectedImageIndex] || thumbnails[selectedImageIndex] || product?.image || "";
  const rawVideoUrl = product?.videoUrl || (product as any)?.video_url || (product?.id ? PRODUCT_REAL_VIDEOS[product.id] : undefined);
  const activeVideoUrl = (rawVideoUrl && !rawVideoUrl.includes("mixkit.co") && !rawVideoUrl.includes("gv4p8hu7ccji2cie9xdk"))
    ? rawVideoUrl
    : (product?.id && PRODUCT_REAL_VIDEOS[product.id])
    ? PRODUCT_REAL_VIDEOS[product.id]
    : "/videos/inspection-sample.mp4";

  const brand = product ? getProductBrand(product) : null;
  const isWishlisted = product ? has(product.id) : false;

  // Related Products (2 cols mobile, 3 sm, 4 md, 5 lg)
  const relatedPageSize = 5;

  const relatedProductsList = useMemo(() => {
    if (!product) return [];
    const currentId = product.id;
    const list = [...similarProducts, ...frequentlyTogether].filter(
      (p, i, arr) =>
        p &&
        p.id !== currentId &&
        !isFakeOrDeletedProduct(p) &&
        !isUserOwnProduct(p, user) &&
        arr.findIndex((x) => x.id === p.id) === i
    );
    if (list.length >= 4) return list;
    const sourceCatalog =
      cachedCatalog.length > 0 ? cachedCatalog : INITIAL_FALLBACK_PRODUCTS;
    for (const p of sourceCatalog) {
      if (
        p &&
        p.id !== currentId &&
        !isFakeOrDeletedProduct(p) &&
        !isUserOwnProduct(p, user) &&
        !list.some((x) => x.id === p.id)
      ) {
        list.push(p);
      }
      if (list.length >= 8) break;
    }
    return list;
  }, [similarProducts, frequentlyTogether, cachedCatalog, product?.id, user]);

  const displayedRelated = useMemo(() => {
    if (relatedProductsList.length <= relatedPageSize) return relatedProductsList;
    const start = (relatedCarouselPage * relatedPageSize) % relatedProductsList.length;
    const slice = relatedProductsList.slice(start, start + relatedPageSize);
    if (slice.length < relatedPageSize) {
      return [...slice, ...relatedProductsList.slice(0, relatedPageSize - slice.length)];
    }
    return slice;
  }, [relatedProductsList, relatedCarouselPage, relatedPageSize]);


  if (productLoading && !product) {
    return (
      <MainLayout>
        <div className="min-h-screen bg-background text-neutral-900 dark:text-neutral-100">
          <div className="mx-auto max-w-7xl px-4 md:px-6 py-6 space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start w-full min-w-0">
              <div className="lg:col-span-6 space-y-3 min-w-0 w-full">
                <div className="aspect-[4/3] w-full rounded-2xl bg-neutral-200/70 dark:bg-[#1E1E1E] border border-neutral-200 dark:border-neutral-800" />
              </div>
              <div className="lg:col-span-6 space-y-4 min-w-0 w-full">
                <div className="h-96 w-full rounded-2xl bg-neutral-200/70 dark:bg-[#1E1E1E] border border-neutral-200 dark:border-neutral-800 p-5 space-y-4" />
              </div>
            </div>
          </div>
        </div>
        <ShareProductModal />
      </MainLayout>
    );
  }

  if (productError && !product) {
    return (
      <MainLayout>
        <div className="mx-auto max-w-3xl px-4 md:px-6 py-24 text-center space-y-4">
          <AlertCircle className="h-10 w-10 text-destructive mx-auto stroke-[1.75]" />
          <h1 className="text-2xl sm:text-3xl font-semibold text-foreground">Unable to load product</h1>
          <p className="text-sm text-muted-foreground">{productError}</p>
          <div className="pt-2 flex items-center justify-center gap-3">
            <Button
              size="sm"
              onClick={() => {
                setProductError(null);
                setProductLoading(true);
                setReloadCount((c) => c + 1);
              }}
            >
              <RotateCcw className="h-3.5 w-3.5 shrink-0" />
              <span>Retry</span>
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => navigate({ to: "/browse" })}
            >
              <LayoutGrid className="h-3.5 w-3.5 shrink-0" />
              <span>Browse Explore Items</span>
            </Button>
          </div>
        </div>
      </MainLayout>
    );
  }

  if (!product) {
    return (
      <MainLayout>
        <div className="mx-auto max-w-3xl px-4 md:px-6 py-24 text-center space-y-4">
          <h1 className="text-3xl font-semibold text-foreground">Product not found</h1>
          <p className="text-sm text-muted-foreground">The equipment you requested may have been unlisted or moved.</p>
          <Button
            size="sm"
            className="mt-4 inline-flex items-center gap-1.5"
            onClick={() => navigate({ to: "/browse" })}
          >
            <LayoutGrid className="h-3.5 w-3.5 shrink-0" />
            <span>Browse Explore Items</span>
          </Button>
        </div>
      </MainLayout>
    );
  }

  return (
    <MainLayout>
      {productSchema && <JsonLd schema={productSchema} />}
      {breadcrumbSchema && <JsonLd schema={breadcrumbSchema} />}

      <div className="min-h-screen bg-neutral-50 dark:bg-[#1E1E1E] text-neutral-900 dark:text-neutral-100 pb-24 transition-colors duration-200 selection:bg-neutral-900 selection:text-white dark:selection:bg-white dark:selection:text-neutral-900">
        <div className="mx-auto max-w-7xl px-2 sm:px-6 lg:px-8 pt-0 sm:pt-2 space-y-5">
          {/* Desktop / Laptop Editorial Header Bar (paYent | Category / Title | Location) */}
          <header className="hidden sm:flex items-center justify-between gap-4 h-14 border-b border-neutral-200/70 dark:border-white/10">
            <Link
              to="/"
              className="text-base font-semibold tracking-tight text-neutral-950 dark:text-white hover:opacity-80 transition-opacity shrink-0"
            >
              paYent
            </Link>
            <div className="flex items-center gap-1.5 text-xs text-neutral-500 dark:text-neutral-400 truncate">
              <span className="capitalize">{product.category || "Equipment"}</span>
              <span>/</span>
              <span className="font-semibold text-neutral-900 dark:text-white truncate">
                {product.title}
              </span>
            </div>
            <span className="text-xs font-medium text-neutral-600 dark:text-neutral-400 shrink-0 truncate max-w-[200px]">
              {formatOwnerAddress(product)}
            </span>
          </header>

          {/* 1. TOP HERO: PRODUCT GALLERY & DETAILS (2-Column Grid) */}
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-x-10 lg:gap-y-6 items-start w-full min-w-0">
            
            {/* 1. Left Top / Mobile 1st: Main Image + Desktop Horizontal Thumbnails */}
            <div className="order-1 lg:order-1 lg:col-span-7 lg:col-start-1 lg:row-start-1 min-w-0 -mx-2 w-[calc(100%+1rem)] sm:mx-0 sm:w-full">
              {/* Main Product Showcase Card (Flush Top on Mobile, Rounded 2xl on Desktop) */}
              <div className="relative rounded-t-none rounded-b-2xl sm:rounded-2xl overflow-hidden bg-neutral-950 aspect-[4/3] sm:aspect-[16/9] min-h-[360px] sm:min-h-[300px] sm:max-h-[370px] max-h-[500px] w-full flex items-center justify-center group">
                {/* Desktop Top-Left Category Pill */}
                <span className="hidden sm:inline-flex items-center px-3 py-1 rounded-full bg-white/95 dark:bg-neutral-900/90 text-neutral-900 dark:text-white text-xs font-semibold shadow-sm absolute top-3.5 left-3.5 z-20 capitalize pointer-events-none">
                  {product.category || "Gear"}
                </span>

                {/* Mobile-Only Left Vertical Thumbnail Media Strip Overlaid on Main Image */}
                <div className="sm:hidden absolute left-3 top-1/2 -translate-y-1/2 z-10 flex flex-col gap-2 pointer-events-auto">
                  {thumbnails.map((thumb, idx) => {
                    const isActive = !isVideoActive && idx === selectedImageIndex;
                    const isFourth = idx === 3;
                    const remainingCount = gallery.length - 4;
                    return (
                      <button
                        key={idx}
                        type="button"
                        aria-label={`View photo ${idx + 1} of ${product.title}`}
                        onMouseEnter={() => {
                          setIsVideoActive(false);
                          setSelectedImageIndex(idx);
                        }}
                        onClick={(e) => {
                          e.stopPropagation();
                          setIsVideoActive(false);
                          setSelectedImageIndex(idx);
                        }}
                        className={cn(
                          "relative w-12 h-12 sm:w-14 sm:h-14 rounded-xl overflow-hidden border-2 transition-colors duration-200 cursor-pointer p-0 bg-transparent shadow-[0_6px_16px_rgba(0,0,0,0.32)] hover:shadow-[0_10px_22px_rgba(0,0,0,0.45)]  hover:-translate-y-0.5",
                          isActive
                            ? "border-white ring-2 ring-black/40 scale-105"
                            : "border-white/55 hover:border-white opacity-90 hover:opacity-100"
                        )}
                      >
                        <img
                          src={thumb}
                          alt={`${product.title} view ${idx + 1}`}
                          loading="lazy"
                          decoding="async"
                          className="w-full h-full object-cover rounded-[10px]"
                        />
                        {isFourth && remainingCount > 0 && (
                          <div className="absolute inset-0 bg-black/60 backdrop-blur-[2px] flex items-center justify-center text-white font-bold text-xs tabular-nums rounded-[10px]">
                            +{remainingCount}
                          </div>
                        )}
                      </button>
                    );
                  })}

                  {/* 10s Video Button Thumbnail */}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setIsVideoActive(true);
                    }}
                    title="Play 10s Inspection Video"
                    aria-label="Play 10-second equipment inspection video"
                    className={cn(
                      "relative w-12 h-12 sm:w-14 sm:h-14 rounded-xl overflow-hidden border-2 transition-colors duration-200 cursor-pointer p-1 flex flex-col items-center justify-center bg-black/45 backdrop-blur-md text-white shadow-[0_6px_16px_rgba(0,0,0,0.32)] hover:shadow-[0_10px_22px_rgba(0,0,0,0.45)]  hover:-translate-y-0.5",
                      isVideoActive
                        ? "border-white ring-2 ring-black/40 scale-105"
                        : "border-white/55 hover:border-white opacity-90 hover:opacity-100"
                    )}
                  >
                    <Video className="h-4 w-4 text-white mb-0.5 shrink-0 stroke-[1.75]" aria-hidden="true" />
                    <span className="text-[9px] font-semibold text-white truncate max-w-full">10s Video</span>
                  </button>
                </div>

                {/* Center Showcase: 10s Video Player or High-Resolution Photo */}
                {isVideoActive ? (
                  <div className="w-full h-full min-h-[380px] sm:min-h-[460px] rounded-xl overflow-hidden bg-black flex flex-col items-center justify-center relative">
                    <video
                      key={activeVideoUrl}
                      src={activeVideoUrl}
                      poster={activeDisplayImage || product?.image}
                      controls
                      autoPlay
                      muted
                      playsInline
                      preload="auto"
                      className="w-full h-full max-h-[520px] object-contain rounded-xl"
                      onLoadedMetadata={(e) => {
                        e.currentTarget.play().catch(() => {});
                      }}
                      onError={(e) => {
                        const target = e.currentTarget;
                        if (product?.id && PRODUCT_REAL_VIDEOS[product.id]) {
                          const fallbackUrl = PRODUCT_REAL_VIDEOS[product.id].replace(/\.webm$/, ".mp4");
                          if (target.src !== fallbackUrl) {
                            target.src = fallbackUrl;
                            target.load();
                            target.play().catch(() => {});
                          }
                        }
                      }}
                    >
                      <source src={activeVideoUrl} type={activeVideoUrl.endsWith(".webm") ? "video/webm" : "video/mp4"} />
                      <source src={activeVideoUrl.replace(/\.webm$/, ".mp4")} type="video/mp4" />
                      <source src={activeVideoUrl.replace(/\.mp4$/, ".webm")} type="video/webm" />
                    </video>
                    <div className="absolute bottom-3 left-3 px-3 py-1 rounded-full bg-neutral-950/85 backdrop-blur-md text-xs text-white font-semibold border border-white/20 flex items-center gap-1.5 select-none pointer-events-none">
                      <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Verified 10s Inspection Video</span>
                    </div>
                  </div>
                ) : (
                  <div className="relative w-full h-full min-h-[380px] sm:min-h-[460px] overflow-hidden flex items-center justify-center bg-neutral-100 dark:bg-neutral-900">
                    <img
                      src={activeDisplayImage}
                      alt={`${product.title} photo ${selectedImageIndex + 1}`}
                      loading="eager"
                      decoding="async"
                      onClick={() => {
                        setIsFullscreenVideoActive(false);
                        setIsPhotoViewerOpen(true);
                      }}
                      className="w-full h-full min-h-[380px] sm:min-h-[460px] max-h-[540px] object-cover object-center cursor-pointer"
                    />
                    <div className="absolute inset-x-0 top-0 h-20 bg-gradient-to-b from-black/45 to-transparent pointer-events-none" />
                    <div className="absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/45 to-transparent pointer-events-none" />
                  </div>
                )}

                {/* Top-Right: Vertical Fullscreen & Wishlist Buttons (below floating search bar on mobile, normal top-right on laptop/desktop) */}
                <div className="absolute top-16 sm:top-3.5 right-3.5 z-10 flex items-start gap-2 pointer-events-auto">
                  <div className="flex flex-col items-center gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setIsFullscreenVideoActive(isVideoActive);
                        setIsPhotoViewerOpen(true);
                      }}
                      title={isVideoActive ? "View Video Full Screen" : "View Image Full Screen"}
                      aria-label={isVideoActive ? "View Video Full Screen" : "View Image Full Screen"}
                      className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-full bg-neutral-950/80 hover:bg-neutral-950 text-white transition-colors shadow-sm border border-white/20 backdrop-blur-md cursor-pointer"
                    >
                      <Maximize2 className="h-4 w-4" aria-hidden="true" />
                    </button>

                    <button
                      type="button"
                      onClick={async () => {
                        const token = storage.get<string | null>(STORAGE_KEYS.token, null);
                        if (!token) {
                          toast.info("Please log in to save items to your wishlist");
                          return;
                        }
                        const was = isWishlisted;
                        const ok = await toggle(String(product.id));
                        if (!ok) {
                          toast.error("Failed to update wishlist. Please try again.");
                          return;
                        }
                        toast.success(was ? "Removed from Wishlist" : "Added to Wishlist");
                      }}
                      aria-pressed={isWishlisted}
                      aria-label={isWishlisted ? "Remove from Wishlist" : "Add to Wishlist"}
                      className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-full bg-neutral-950/80 hover:bg-neutral-950 text-white transition-colors shadow-sm border border-white/20 backdrop-blur-md cursor-pointer pointer-events-auto"
                    >
                      <Heart className={cn("h-4 w-4 transition-colors", isWishlisted ? "fill-white text-white animate-heart-pop" : "")} aria-hidden="true" />
                    </button>
                  </div>
                </div>

                {/* Bottom-Left: Reviews Pill Overlaid on Image */}
                {(() => {
                  const totalCount =
                    genuineReviews.length > 0
                      ? genuineReviews.length
                      : product.reviews
                      ? Number(product.reviews)
                      : 0;
                  const avgRating =
                    totalCount > 0 && product.rating != null ? Number(product.rating) : null;

                  return (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        document.getElementById("customer-reviews-section")?.scrollIntoView({ behavior: "smooth" });
                      }}
                      title="View Customer Reviews"
                      className="absolute bottom-3 left-3 z-20 inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-neutral-950/80 hover:bg-neutral-950 text-white border border-white/15 shadow-sm backdrop-blur-md transition-colors cursor-pointer text-[11px] select-none pointer-events-auto"
                    >
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400 shrink-0" aria-hidden="true" />
                      <span className="font-bold tabular-nums">
                        {avgRating != null ? avgRating.toFixed(1) : "New"}
                      </span>
                      <span className="text-white/75 font-medium tabular-nums">
                        ({totalCount})
                      </span>
                    </button>
                  );
                })()}

                {/* Bottom-Right Compact Horizontal Badges: Available & 10s Video (~20% narrower) */}
                <div className="absolute bottom-3 right-3 z-10 flex items-center gap-1.5 pointer-events-auto">
                  {product.available ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-neutral-950/80 text-white font-semibold text-[11px] shadow-sm backdrop-blur-md border border-white/15 select-none">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      Available
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-neutral-950/80 text-rose-300 font-semibold text-[11px] shadow-sm backdrop-blur-md border border-rose-500/30 select-none">
                      <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
                      Reserved
                    </span>
                  )}

                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setIsVideoActive((prev) => !prev);
                    }}
                    title="Watch 10-second verified equipment inspection video"
                    className={cn(
                      "sm:hidden inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold transition-colors shadow-sm backdrop-blur-md border cursor-pointer",
                      isVideoActive
                        ? "bg-white text-neutral-950 border-white"
                        : "bg-neutral-950/80 hover:bg-neutral-950 text-white border-white/20"
                    )}
                  >
                    <Video className="h-3 w-3" aria-hidden="true" />
                    <span>{isVideoActive ? "Show Photos" : "10s Video"}</span>
                  </button>
                </div>
              </div>

              {/* Desktop Horizontal Thumbnail Strip + 10s Video Tile Below Main Image */}
              <div className="hidden sm:flex items-center gap-3 mt-3">
                {thumbnails.map((thumb, idx) => {
                  const isActive = !isVideoActive && idx === selectedImageIndex;
                  return (
                    <button
                      key={`desktop-thumb-${idx}`}
                      type="button"
                      aria-label={`View photo ${idx + 1} of ${product.title}`}
                      onMouseEnter={() => {
                        setIsVideoActive(false);
                        setSelectedImageIndex(idx);
                      }}
                      onClick={() => {
                        setIsVideoActive(false);
                        setSelectedImageIndex(idx);
                      }}
                      className={cn(
                        "relative w-20 h-14 rounded-xl overflow-hidden border-2 transition-colors cursor-pointer bg-neutral-100 dark:bg-neutral-800 shrink-0",
                        isActive
                          ? "border-neutral-950 dark:border-white shadow-sm"
                          : "border-transparent hover:border-neutral-300 dark:hover:border-white/30 opacity-85 hover:opacity-100"
                      )}
                    >
                      <img
                        src={thumb}
                        alt={`${product.title} view ${idx + 1}`}
                        loading="lazy"
                        decoding="async"
                        className="w-full h-full object-cover"
                      />
                    </button>
                  );
                })}
                <button
                  type="button"
                  onClick={() => setIsVideoActive((prev) => !prev)}
                  className={cn(
                    "h-14 px-4 rounded-xl flex items-center justify-center gap-1.5 text-xs font-semibold transition-colors cursor-pointer shrink-0",
                    isVideoActive
                      ? "bg-white text-neutral-950 border-2 border-neutral-950"
                      : "bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 hover:opacity-90"
                  )}
                >
                  <Video className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{isVideoActive ? "Show photos" : "10s video"}</span>
                </button>
              </div>
            </div>

            {/* 3. Rental Booking Section (after Product Overview on mobile, right elevated card on desktop) */}
            <div id="rental-booking-section" className="order-3 lg:order-3 lg:col-span-5 lg:col-start-8 lg:row-start-1 lg:row-span-2 -mt-5 lg:mt-0 space-y-3 text-left lg:sticky lg:top-6 min-w-0 w-full">
              <div className="pt-0 pb-1 space-y-4 lg:rounded-2xl lg:bg-white lg:dark:bg-[#23252C] lg:border lg:border-neutral-200/80 lg:dark:border-white/10 lg:shadow-[0_14px_44px_rgba(0,0,0,0.06)] lg:p-6">
                {/* Clean Editorial Header (Price + Rating on Desktop, Rental booking on Mobile) */}
                <div className="flex items-baseline justify-between gap-3">
                  <div className="flex items-center gap-2 lg:hidden">
                    <Calendar className="h-4 w-4 text-neutral-700 dark:text-neutral-300 stroke-[1.75]" aria-hidden="true" />
                    <h2 className="text-lg sm:text-xl font-semibold tracking-tight text-neutral-950 dark:text-white font-display">
                      Rental booking
                    </h2>
                  </div>
                  <div className="hidden lg:flex items-baseline gap-1">
                    <span className="text-2xl font-bold tracking-tight text-neutral-950 dark:text-white tabular-nums">
                      ₹{(Number(product.price) || 0).toLocaleString("en-IN")}
                    </span>
                    <span className="text-xs font-medium text-neutral-500 dark:text-neutral-400">
                      / day
                    </span>
                  </div>
                  <div className="lg:hidden text-xs font-semibold text-neutral-700 dark:text-neutral-200 tabular-nums">
                    <span className="text-sm font-bold text-neutral-950 dark:text-white">
                      ₹{(Number(product.price) || 0).toLocaleString("en-IN")}
                    </span>{" "}
                    / day
                  </div>
                  <div className="hidden lg:flex items-center gap-1 text-xs font-semibold text-neutral-700 dark:text-neutral-200">
                    <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" aria-hidden="true" />
                    <span>{product.rating != null ? Number(product.rating).toFixed(1) : "5.0"}</span>
                    <span className="text-neutral-400">·</span>
                    <span className="text-neutral-500 dark:text-neutral-400">
                      {genuineReviews.length > 0 ? genuineReviews.length : Number(product.reviews || 0)}
                    </span>
                  </div>
                </div>

                {/* Desktop Green Multi-Day Promo Banner */}
                <div className="hidden lg:flex items-center rounded-xl bg-emerald-50 dark:bg-emerald-950/40 px-3.5 py-2 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  Save 10% when you rent 3 days or more
                </div>

                {/* Date Picker */}
                <div className="space-y-2">
                  <span className="block text-[11px] font-bold  text-neutral-800 dark:text-neutral-200">
                    Date
                  </span>

                  <button
                    type="button"
                    onClick={() => setShowFullCalendar((prev) => !prev)}
                    className="w-full px-4 py-3 rounded-2xl border border-neutral-200/80 dark:border-white/10 bg-white/80 dark:bg-[#1E1E1E]/80 backdrop-blur-sm hover:border-neutral-400 dark:hover:border-white/25 transition-colors flex items-center justify-between cursor-pointer shadow-xs"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <Calendar className="h-4 w-4 text-neutral-700 dark:text-neutral-200 shrink-0" aria-hidden="true" />
                      <span className="text-xs sm:text-sm font-bold text-neutral-950 dark:text-white tabular-nums truncate">
                        {startDate
                          ? new Date(`${startDate}T00:00:00`).toLocaleDateString("en-GB", {
                              weekday: "short",
                              day: "numeric",
                              month: "short",
                              year: "numeric",
                            })
                          : "Select date"}
                      </span>
                    </div>
                    <ChevronDown
                      className={cn(
                        "h-4 w-4 text-neutral-700 dark:text-neutral-200 transition-transform duration-200 shrink-0",
                        showFullCalendar && "rotate-180"
                      )}
                      aria-hidden="true"
                    />
                  </button>

                  {showFullCalendar && (
                    <div className="pt-2 max-w-sm sm:max-w-md mx-auto">
                      <RenterBookingCalendar
                        productId={product.id}
                        selectedStartDate={startDate}
                        selectedEndDate={endDate}
                        onDateChange={handleDateRangeChange}
                        productTitle={product.title}
                        pricePerDay={Number(product.price) || 0}
                        productAvailable={product.available}
                        durationMode={durationMode}
                        selectedSlot={selectedSlot}
                        session={selectedSlot}
                        onSelectStartDate={handleStartDateChange}
                        onSelectEndDate={handleEndDateChange}
                        onSelectDurationMode={handleDurationModeChange}
                        onSelectSlot={handleSlotSelect}
                        onCheckAvailability={handleCheckAvailability}
                        isCheckingAvailability={isCheckingAvailability}
                        availabilityChecked={availabilityChecked}
                        isAvailableForDates={isAvailableForDates}
                        availabilityMessage={availabilityMessage}
                      />
                    </div>
                  )}
                </div>

                {/* Single Unified Field: Duration (Days/Hours) + Delivery / Pickup Time */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold  text-neutral-800 dark:text-neutral-200">
                      Duration &amp; Delivery / Pickup
                    </span>
                    <div className="inline-flex p-0.5 rounded-full bg-neutral-200/80 dark:bg-white/[0.08] border border-neutral-200/60 dark:border-white/10 text-[10px] font-bold">
                      <button
                        type="button"
                        onClick={() => {
                          if (durationMode === "custom_slot") {
                            handleSlotSelect("full_day");
                            setDurationInput("1");
                          }
                        }}
                        className={cn(
                          "px-2.5 py-1 rounded-full transition-colors cursor-pointer",
                          durationMode !== "custom_slot"
                            ? "bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 shadow-xs"
                            : "text-neutral-800 dark:text-neutral-200 hover:text-neutral-950 dark:hover:text-white"
                        )}
                      >
                        Days
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          handleSlotSelect("custom_slot");
                          setDurationInput(String(customHours));
                        }}
                        className={cn(
                          "px-2.5 py-1 rounded-full transition-colors cursor-pointer",
                          durationMode === "custom_slot"
                            ? "bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 shadow-xs"
                            : "text-neutral-800 dark:text-neutral-200 hover:text-neutral-950 dark:hover:text-white"
                        )}
                      >
                        Hours
                      </button>
                    </div>
                  </div>

                  {(() => {
                    const isHours = durationMode === "custom_slot";
                    const currentVal = isHours ? customHours : durationMode === "custom" ? rentalDays : 1;
                    const minVal = 1;
                    const maxVal = isHours ? 72 : 90;

                    const applyDurationValue = (next: number) => {
                      const clamped = Math.max(minVal, Math.min(maxVal, Math.round(next) || minVal));
                      setDurationInput(String(clamped));
                      if (isHours) {
                        setCustomHours(clamped);
                        if (startDate) {
                          const parts = startDate.split("-").map(Number);
                          const dayOffset = clamped >= 24 ? Math.ceil(clamped / 24) : 0;
                          const targetDate = new Date(parts[0], parts[1] - 1, parts[2] + dayOffset);
                          setEndDate(toDateInputValue(targetDate));
                        }
                      } else if (clamped === 1) {
                        handleSlotSelect("full_day");
                      } else {
                        if (durationMode !== "custom") {
                          handleDurationModeChange("custom");
                        }
                        handleDaysChange(clamped);
                      }
                    };

                    const stepDuration = (delta: -1 | 1) => {
                      const now = Date.now();
                      if (now - lastDurationStepAtRef.current < 80) return;
                      lastDurationStepAtRef.current = now;
                      const parsed = parseInt(durationInput, 10);
                      const baseVal = Number.isNaN(parsed) ? currentVal : parsed;
                      applyDurationValue(baseVal + delta);
                    };

                    return (
                      <div className="min-h-[50px] px-2.5 py-1.5 rounded-2xl border border-neutral-200/80 dark:border-white/10 bg-white/80 dark:bg-[#1E1E1E]/80 backdrop-blur-sm shadow-xs hover:border-neutral-400 dark:hover:border-white/25 focus-within:border-neutral-950 dark:focus-within:border-white/40 flex items-center justify-between gap-2.5 transition-colors">
                        {/* Left Half: Manual Days/Hours Stepper */}
                        <div className="flex items-center gap-1.5 min-w-0 flex-1 bg-neutral-100/75 dark:bg-white/[0.04] rounded-xl p-1 border border-neutral-200/50 dark:border-white/[0.06]">
                          <button
                            type="button"
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={(e) => {
                              e.preventDefault();
                              e.stopPropagation();
                              stepDuration(-1);
                            }}
                            disabled={currentVal <= minVal}
                            aria-label="Decrease duration"
                            className="h-7 w-7 rounded-lg bg-white dark:bg-[#262626] hover:bg-neutral-950 hover:text-white dark:hover:bg-white dark:hover:text-neutral-950 shadow-xs border border-neutral-200/70 dark:border-white/10 flex items-center justify-center font-bold text-sm text-neutral-900 dark:text-white disabled:opacity-35 disabled:pointer-events-none active:scale-90 cursor-pointer transition-colors shrink-0 touch-manipulation"
                          >
                            -
                          </button>
                          <div className="flex items-baseline justify-center gap-1 min-w-0 flex-1">
                            <input
                              type="text"
                              inputMode="numeric"
                              pattern="[0-9]*"
                              value={durationInput}
                              onChange={(e) => {
                                const digits = e.target.value.replace(/\D/g, "");
                                setDurationInput(digits);
                                if (digits) {
                                  const parsed = parseInt(digits, 10);
                                  if (!Number.isNaN(parsed) && parsed >= minVal && parsed <= maxVal) {
                                    applyDurationValue(parsed);
                                  }
                                }
                              }}
                              onBlur={() => {
                                const parsed = parseInt(durationInput, 10);
                                applyDurationValue(Number.isNaN(parsed) ? currentVal : parsed);
                              }}
                              aria-label={isHours ? "Enter custom hours manually" : "Enter custom days manually"}
                              className="w-8 text-center text-sm font-semibold tabular-nums bg-transparent text-neutral-950 dark:text-white focus:outline-none"
                            />
                            <span className="text-[11px] font-bold text-neutral-700 dark:text-neutral-200 shrink-0">
                              {isHours ? (currentVal === 1 ? "hr" : "hrs") : currentVal === 1 ? "day" : "days"}
                            </span>
                          </div>
                          <button
                            type="button"
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={(e) => {
                              e.preventDefault();
                              e.stopPropagation();
                              stepDuration(1);
                            }}
                            disabled={currentVal >= maxVal}
                            aria-label="Increase duration"
                            className="h-7 w-7 rounded-lg bg-white dark:bg-[#262626] hover:bg-neutral-950 hover:text-white dark:hover:bg-white dark:hover:text-neutral-950 shadow-xs border border-neutral-200/70 dark:border-white/10 flex items-center justify-center font-bold text-sm text-neutral-900 dark:text-white disabled:opacity-35 disabled:pointer-events-none active:scale-90 cursor-pointer transition-colors shrink-0 touch-manipulation"
                          >
                            +
                          </button>
                        </div>

                        <div className="h-7 w-px bg-gradient-to-b from-transparent via-neutral-300 dark:via-white/15 to-transparent shrink-0" aria-hidden="true" />

                        {/* Right Half: Phone-Keyboard Manual Delivery / Pickup Time */}
                        <div className="flex items-center justify-end gap-1.5 bg-neutral-100/75 dark:bg-white/[0.04] rounded-xl p-1 pl-2 border border-neutral-200/50 dark:border-white/[0.06] shrink-0">
                          <Clock className="h-3.5 w-3.5 text-neutral-800 dark:text-neutral-200 shrink-0" aria-hidden="true" />
                          <input
                            type="text"
                            inputMode="numeric"
                            maxLength={5}
                            placeholder="10:00"
                            value={timeInput}
                            onChange={(e) => {
                              const digits = e.target.value.replace(/\D/g, "").slice(0, 4);
                              let formatted = digits;
                              if (digits.length >= 3) {
                                formatted = `${digits.slice(0, 2)}:${digits.slice(2)}`;
                              }
                              setTimeInput(formatted);
                              if (digits.length === 4) {
                                const hRaw = parseInt(digits.slice(0, 2), 10);
                                const mRaw = parseInt(digits.slice(2, 4), 10);
                                const h = Math.max(1, Math.min(12, hRaw || 12));
                                const m = Math.max(0, Math.min(59, mRaw));
                                const hh = String(h).padStart(2, "0");
                                const mm = String(m).padStart(2, "0");
                                setPickupTime(`${hh}:${mm} ${timeMeridiem}`);
                              }
                            }}
                            onBlur={() => {
                              const digits = timeInput.replace(/\D/g, "");
                              let h = 10;
                              let m = 0;
                              if (digits.length === 1 || digits.length === 2) {
                                h = Math.max(1, Math.min(12, parseInt(digits, 10) || 10));
                              } else if (digits.length === 3) {
                                h = Math.max(1, Math.min(12, parseInt(digits.slice(0, 1), 10) || 10));
                                m = Math.max(0, Math.min(59, parseInt(digits.slice(1, 3), 10) || 0));
                              } else if (digits.length >= 4) {
                                h = Math.max(1, Math.min(12, parseInt(digits.slice(0, 2), 10) || 10));
                                m = Math.max(0, Math.min(59, parseInt(digits.slice(2, 4), 10) || 0));
                              }
                              const hh = String(h).padStart(2, "0");
                              const mm = String(m).padStart(2, "0");
                              setTimeInput(`${hh}:${mm}`);
                              setPickupTime(`${hh}:${mm} ${timeMeridiem}`);
                            }}
                            aria-label="Enter delivery or pickup time with keyboard"
                            className="w-11 text-center text-xs sm:text-sm font-semibold text-neutral-950 dark:text-white bg-transparent focus:outline-none tabular-nums"
                          />
                          <button
                            type="button"
                            onClick={() => {
                              const nextMer = timeMeridiem === "AM" ? "PM" : "AM";
                              setTimeMeridiem(nextMer);
                              const normalized = timeInput.includes(":") ? timeInput : "10:00";
                              setPickupTime(`${normalized} ${nextMer}`);
                            }}
                            aria-label="Toggle AM or PM"
                            className="h-7 px-2.5 rounded-lg bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 hover:opacity-90 text-[10px] font-semibold tracking-wide shadow-xs cursor-pointer transition-colors"
                          >
                            {timeMeridiem}
                          </button>
                        </div>
                      </div>
                    );
                  })()}
                </div>

                {/* Unified Schedule & Total Strip */}
                <div className="rounded-2xl border border-neutral-200/70 dark:border-white/10 bg-neutral-100/70 dark:bg-white/[0.04] px-4 py-3.5 space-y-2.5 text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="min-w-0">
                      <span className="block text-[10px] font-bold  text-neutral-700 dark:text-neutral-300">
                        Delivery / Pickup
                      </span>
                      <span className="block mt-0.5 font-bold text-neutral-950 dark:text-white tabular-nums truncate">
                        {startDate
                          ? `${new Date(`${startDate}T00:00:00`).toLocaleDateString("en-GB", {
                              weekday: "short",
                              day: "numeric",
                              month: "short",
                            })} · ${pickupTime.replace(/^0/, "")}`
                          : pickupTime}
                      </span>
                    </div>
                    <div className="min-w-0 text-right">
                      <span className="block text-[10px] font-bold  text-emerald-700 dark:text-emerald-400">
                        Return ({durationMode === "custom_slot" ? `${customHours}h` : `${durationMode === "custom" ? rentalDays : 1}d`})
                      </span>
                      <span className="block mt-0.5 font-bold text-neutral-950 dark:text-white tabular-nums truncate">
                        {effectiveReturnDate
                          ? `${new Date(`${effectiveReturnDate}T00:00:00`).toLocaleDateString("en-GB", {
                              weekday: "short",
                              day: "numeric",
                              month: "short",
                            })} · ${
                              durationMode === "custom_slot"
                                ? calculatedCustomReturnStr.split(" at ")[1] || pickupTime.replace(/^0/, "")
                                : pickupTime.replace(/^0/, "")
                            }`
                          : "Next Day"}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-baseline justify-between pt-1">
                    <span className="text-xs font-semibold text-neutral-800 dark:text-neutral-200">
                      Total ({durationMode === "custom" ? `${rentalDays} days` : durationMode === "custom_slot" ? `${customHours} hours` : "1 day"})
                    </span>
                    <span className="text-xl font-semibold text-neutral-950 dark:text-white tabular-nums tracking-tight">
                      ₹{estimatedTotal.toLocaleString("en-IN", { minimumFractionDigits: Number.isInteger(estimatedTotal) ? 0 : 2, maximumFractionDigits: 2 })}
                    </span>
                  </div>
                </div>

                {/* Slot Availability Banner & Action CTA */}
                {availabilityChecked && isAvailableForDates ? (
                  <div className="space-y-2.5 pt-1">
                    <div className="flex items-center gap-2 select-none">
                      <button
                        type="button"
                        role="checkbox"
                        aria-checked={termsAccepted}
                        onClick={() => setTermsAccepted((prev) => !prev)}
                        className="relative flex h-8 w-8 -ml-1.5 items-center justify-center cursor-pointer rounded-md"
                        aria-label="Toggle terms and conditions acceptance"
                      >
                        <span
                          aria-hidden="true"
                          className={cn(
                            "flex h-5 w-5 items-center justify-center rounded-[5px] border transition-colors",
                            termsAccepted
                              ? "bg-neutral-950 border-neutral-950 text-white dark:bg-white dark:border-white dark:text-neutral-950"
                              : "border-neutral-400 dark:border-neutral-600 bg-white dark:bg-[#1E1E1E]"
                          )}
                        >
                          {termsAccepted && <Check className="h-3.5 w-3.5 stroke-[2]" />}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowTermsModal(true)}
                        className="text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:text-neutral-950 dark:hover:text-white transition-colors cursor-pointer group inline-flex items-center gap-1.5"
                      >
                        <span className="underline decoration-neutral-400 dark:decoration-neutral-500 group-hover:decoration-neutral-950 dark:group-hover:decoration-white">
                          T&amp;C will apply
                        </span>
                        <span className="text-[11px] px-1.5 py-0.5 rounded-md bg-neutral-200/80 dark:bg-neutral-800 text-neutral-700 dark:text-neutral-300 group-hover:bg-neutral-300 dark:group-hover:bg-neutral-700 transition-colors">
                          view
                        </span>
                      </button>
                    </div>

                    <Button
                      type="button"
                      onClick={handleProceedToCheckout}
                      disabled={categoryRestriction?.restricted}
                      className="w-auto min-w-[40%] sm:w-[40%] ml-auto py-3 px-5 rounded-2xl font-bold text-xs shadow-xs transition-colors flex items-center justify-center gap-1.5 cursor-pointer bg-neutral-950 hover:bg-neutral-800 text-white dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 min-h-[44px] whitespace-nowrap"
                    >
                      <ShoppingBag className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>Confirm Booking · ₹{estimatedTotal.toLocaleString("en-IN", { minimumFractionDigits: Number.isInteger(estimatedTotal) ? 0 : 2, maximumFractionDigits: 2 })}</span>
                    </Button>
                  </div>
                ) : availabilityChecked && isAvailableForDates === false ? (
                  <div className="space-y-2.5">
                    <div className="p-2.5 rounded-2xl bg-red-500/10 border border-red-500/20 text-red-700 dark:text-red-400 text-xs font-semibold flex items-center gap-2">
                      <CalendarX className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{availabilityMessage}</span>
                    </div>
                    <Button
                      type="button"
                      onClick={handleCheckAvailability}
                      disabled={isCheckingAvailability}
                      className="w-auto min-w-[40%] sm:w-[40%] lg:w-full ml-auto lg:ml-0 py-3 px-5 rounded-2xl lg:rounded-full font-bold text-xs lg:text-sm bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 hover:opacity-95 transition-opacity cursor-pointer flex items-center justify-center gap-1.5 min-h-[44px] lg:min-h-[48px] whitespace-nowrap shadow-xs"
                    >
                      <CalendarCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{isCheckingAvailability ? "Verifying..." : "Re-check availability"}</span>
                    </Button>
                  </div>
                ) : (
                  <Button
                    type="button"
                    id="check-availability-action-btn"
                    onClick={handleCheckAvailability}
                    disabled={isCheckingAvailability || categoryRestriction?.restricted}
                    className="w-auto min-w-[40%] sm:w-[40%] lg:w-full ml-auto lg:ml-0 py-3 px-5 rounded-2xl lg:rounded-full font-bold text-xs lg:text-sm shadow-xs transition-colors flex items-center justify-center gap-1.5 cursor-pointer bg-neutral-950 hover:bg-neutral-800 text-white dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 disabled:opacity-70 disabled:cursor-not-allowed min-h-[44px] lg:min-h-[48px] whitespace-nowrap"
                  >
                    {isCheckingAvailability ? (
                      <LatticeLoader
                        status="working"
                        label="Verifying real-time availability..."
                        gridSize={3}
                        pattern="ripple"
                        showTimer
                        embedded
                      />
                    ) : (
                      <>
                        <CalendarCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>Check availability</span>
                      </>
                    )}
                  </Button>
                )}

                {/* Desktop Booking Card Caption & Trust Guarantees */}
                <div className="hidden lg:block space-y-3 pt-1">
                  <p className="text-center text-[11px] text-neutral-500 dark:text-neutral-400">
                    You won&apos;t be charged until the lender accepts
                  </p>
                  <div className="space-y-2 pt-2 border-t border-neutral-100 dark:border-white/10 text-xs text-neutral-600 dark:text-neutral-300">
                    <div className="flex items-center gap-2.5">
                      <span className="h-3 w-3 rounded-[3px] bg-emerald-600 shrink-0" aria-hidden="true" />
                      <span>
                        <strong className="font-semibold text-neutral-900 dark:text-white">Free cancellation</strong> up to 24 hours before pickup
                      </span>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <span className="h-3 w-3 rounded-[3px] bg-neutral-950 dark:bg-white shrink-0" aria-hidden="true" />
                      <span>
                        <strong className="font-semibold text-neutral-900 dark:text-white">Damage protection</strong> included, up to ₹25,000
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* 2. Product Overview Section (first after main image on mobile, editorial overview on desktop) */}
            {(() => {
              const SPEC_LABELS: Record<string, string> = {
                processor: "Processor",
                cpu: "Processor",
                ram: "Memory",
                memory: "Memory",
                storage: "Storage",
                ssd: "Storage",
                screen: "Screen",
                display: "Display",
                gpu: "GPU & Ports",
                gpuPorts: "GPU & Ports",
                lensMount: "Lens Mount",
                sensorResolution: "Sensor",
                flightTime: "Flight Time",
                batteryCapacity: "Battery",
                engineCc: "Engine",
                mileage: "Mileage",
                powerWattage: "Power",
                connectivity: "GPU & Ports",
                weightKg: "Weight",
                brand: "Brand",
                model: "Model",
                year: "Year",
                condition: "Condition",
              };

              const formatSpecLabel = (key: string) =>
                SPEC_LABELS[key] ||
                key
                  .replace(/([a-z])([A-Z])/g, "$1 $2")
                  .replace(/_/g, " ")
                  .replace(/\b\w/g, (c) => c.toUpperCase());

              let parsedSpecs: Record<string, unknown> = {};
              const rawSpecs = (product as any).specs ?? (product as any).specifications;
              if (rawSpecs && typeof rawSpecs === "object" && !Array.isArray(rawSpecs)) {
                parsedSpecs = rawSpecs as Record<string, unknown>;
              } else if (typeof rawSpecs === "string" && rawSpecs.trim()) {
                try {
                  const maybeObj = JSON.parse(rawSpecs);
                  if (maybeObj && typeof maybeObj === "object" && !Array.isArray(maybeObj)) {
                    parsedSpecs = maybeObj as Record<string, unknown>;
                  }
                } catch {
                  // Non-JSON string specs handled below
                }
              }

              const entries: Array<[string, string]> = [];
              const seenKeys = new Set<string>();

              for (const [k, v] of Object.entries(parsedSpecs)) {
                if (v === null || v === undefined || v === "" || typeof v === "object" || typeof v === "boolean") continue;
                const label = formatSpecLabel(k);
                if (seenKeys.has(label.toLowerCase())) continue;
                seenKeys.add(label.toLowerCase());
                entries.push([label, String(v).trim()]);
                if (entries.length >= 8) break;
              }

              if (Array.isArray((product as any).customSpecs)) {
                for (const cs of (product as any).customSpecs) {
                  if (entries.length >= 8) break;
                  if (cs?.label && cs?.value && !seenKeys.has(String(cs.label).toLowerCase())) {
                    seenKeys.add(String(cs.label).toLowerCase());
                    entries.push([String(cs.label).trim(), String(cs.value).trim()]);
                  }
                }
              }

              const fallbackPairs: Array<[string, unknown]> = [
                ["Brand", (product as any).brand],
                ["Model", (product as any).model],
                ["Year", (product as any).year],
                ["Condition", product.condition],
              ];
              for (const [label, val] of fallbackPairs) {
                if (entries.length >= 4) break;
                if (!val || seenKeys.has(label.toLowerCase())) continue;
                seenKeys.add(label.toLowerCase());
                entries.push([label, String(val).trim()]);
              }

              const specsGridNode =
                entries.length > 0 ? (
                  <div className="flex flex-nowrap gap-2.5 overflow-x-auto pb-1 scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] sm:grid sm:grid-cols-4 sm:gap-3 sm:overflow-visible sm:pb-0">
                    {entries.map(([label, val]) => (
                      <div
                        key={label}
                        className="min-w-[132px] shrink-0 sm:min-w-0 rounded-xl border border-neutral-200/80 dark:border-white/10 bg-white dark:bg-[#23252C] px-3.5 py-2.5"
                      >
                        <div className="text-[11px] font-medium text-neutral-500 dark:text-neutral-400 truncate">
                          {label}
                        </div>
                        <div className="text-[13px] font-semibold text-neutral-950 dark:text-white truncate mt-0.5">
                          {val}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : null;

              return (
                <div id="product-overview-book-section" className="order-2 lg:order-2 lg:col-span-7 lg:col-start-1 lg:row-start-2 min-w-0 w-full">
                  {/* Desktop Editorial Product Overview */}
                  <div className="hidden sm:block space-y-4 text-left">
                    <div>
                      <h1 className="text-2xl lg:text-[28px] font-bold tracking-tight text-neutral-950 dark:text-white leading-tight">
                        {product.title}
                      </h1>
                      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-neutral-600 dark:text-neutral-400">
                        <span className="inline-flex items-center gap-1 font-semibold text-neutral-900 dark:text-white">
                          <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" aria-hidden="true" />
                          <span>{product.rating != null ? Number(product.rating).toFixed(1) : "5.0"}</span>
                          <span className="font-normal text-neutral-500 dark:text-neutral-400">
                            ({genuineReviews.length > 0 ? genuineReviews.length : Number(product.reviews || 0)} reviews)
                          </span>
                        </span>
                        <span>
                          Condition: <strong className="font-semibold text-neutral-900 dark:text-white">{product.condition || "Like new"}</strong>
                        </span>
                        <span>{formatOwnerAddress(product)}</span>
                      </div>
                    </div>

                    {specsGridNode}

                    {/* Lender Card */}
                    {(() => {
                      const lenderName =
                        product.owner?.name || product.ownerName || product.owner_name || "Verified Lender";
                      const lenderInitial = lenderName.trim().charAt(0).toUpperCase() || "P";
                      return (
                        <div className="rounded-2xl border border-neutral-200/80 dark:border-white/10 bg-white dark:bg-[#23252C] px-4 py-3.5 flex items-center justify-between gap-4">
                          <div className="flex items-center gap-3 min-w-0">
                            <div className="h-10 w-10 rounded-full bg-neutral-950 dark:bg-white text-white dark:text-neutral-950 flex items-center justify-center font-bold text-sm shrink-0">
                              {lenderInitial}
                            </div>
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 text-sm font-bold text-neutral-950 dark:text-white truncate">
                                <span className="truncate">{lenderName}</span>
                                <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-emerald-600 dark:text-emerald-400 shrink-0">
                                  <Check className="h-3 w-3 stroke-[2.5]" aria-hidden="true" />
                                  Verified
                                </span>
                              </div>
                              <div className="text-xs text-neutral-500 dark:text-neutral-400 truncate">
                                Verified lender · Replies quickly
                              </div>
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => setShowMessageModal(true)}
                            className="px-4 py-1.5 rounded-full border border-neutral-300 dark:border-white/20 text-xs font-semibold text-neutral-900 dark:text-white hover:bg-neutral-100 dark:hover:bg-white/10 transition-colors cursor-pointer shrink-0"
                          >
                            Message
                          </button>
                        </div>
                      );
                    })()}

                    {/* Description */}
                    <p className="text-sm text-neutral-600 dark:text-neutral-300 leading-relaxed">
                      {product.description || "Verified equipment available for rent on paYent."}
                    </p>
                  </div>

                  {/* Mobile Compact Product Overview + Specs */}
                  <div className="sm:hidden py-1 space-y-3 text-left">
                    <div className="flex items-center gap-2">
                      <Info className="h-4 w-4 text-neutral-700 dark:text-neutral-300 stroke-[1.75]" aria-hidden="true" />
                      <h2 className="text-base sm:text-lg font-bold text-neutral-950 dark:text-white">
                        Product Overview
                      </h2>
                    </div>
                    {/* 1. Lender Details: Name, Location, and Condition */}
                    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs sm:text-sm">
                      <div className="flex items-center gap-1.5 text-neutral-950 dark:text-white">
                        <User className="h-4 w-4 text-neutral-700 dark:text-neutral-300 shrink-0" aria-hidden="true" />
                        <span className="font-medium text-neutral-600 dark:text-neutral-400">Lender:</span>
                        <span className="font-bold">
                          {product.owner?.name || product.ownerName || product.owner_name || "Verified Lender"}
                        </span>
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 dark:text-emerald-400 shrink-0" aria-hidden="true" />
                      </div>

                      <div className="flex items-center gap-1.5 text-neutral-950 dark:text-white">
                        <MapPin className="h-4 w-4 text-neutral-700 dark:text-neutral-300 shrink-0" aria-hidden="true" />
                        <span className="font-medium text-neutral-600 dark:text-neutral-400">Location:</span>
                        <span className="font-bold">{formatOwnerAddress(product)}</span>
                      </div>

                      <div className="flex items-center gap-1.5 text-neutral-950 dark:text-white">
                        <ShieldCheck className="h-4 w-4 text-neutral-700 dark:text-neutral-300 shrink-0" aria-hidden="true" />
                        <span className="font-medium text-neutral-600 dark:text-neutral-400">Condition:</span>
                        <span className="font-bold">{product.condition || "Like New"}</span>
                      </div>
                    </div>

                    {specsGridNode}

                    {/* 2. Product Description */}
                    <p className="text-sm text-neutral-700 dark:text-neutral-300 leading-relaxed pt-1">
                      {product.description || "Verified equipment available for rent on paYent."}
                    </p>
                  </div>
                </div>
              );
            })()}
          </section>

          {/* 2. RELATED PRODUCTS (Unified Storefront Card Grid: 2x2 Mobile, 4 cols Desktop) */}
          <section className="space-y-4 sm:space-y-5 pt-2">
            <div className="flex items-center justify-between gap-2.5">
              <h2 className="text-lg sm:text-2xl font-semibold text-neutral-950 dark:text-white tracking-tight font-display">
                Related Products
              </h2>
            </div>

            <div className="relative">
              {/* Left Arrow Button */}
              {relatedProductsList.length > relatedPageSize && (
                <button
                  type="button"
                  onClick={() => setRelatedCarouselPage((p) => Math.max(0, p - 1))}
                  disabled={relatedCarouselPage === 0}
                  className="hidden sm:flex absolute -left-4 top-1/2 -translate-y-1/2 z-10 h-10 w-10 items-center justify-center rounded-full bg-white/95 dark:bg-[#1E1E1E]/95 backdrop-blur-md border border-neutral-200 dark:border-neutral-800 shadow-md hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer transition-colors"
                  aria-label="Previous related products"
                >
                  <ChevronLeft className="h-4 w-4 text-neutral-900 dark:text-white" aria-hidden="true" />
                </button>
              )}

              {/* Related Product Cards (Cute Compact Home-Style Portrait Cards) */}
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3 sm:gap-3.5">
                {displayedRelated.map((rel) => (
                  <RentalProductCard
                    key={rel.id}
                    product={rel}
                    variant="portrait"
                    className="w-full sm:w-full md:w-full"
                  />
                ))}
              </div>

              {/* Right Arrow Button */}
              {relatedProductsList.length > relatedPageSize && (
                <button
                  type="button"
                  onClick={() => setRelatedCarouselPage((p) => p + 1)}
                  disabled={(relatedCarouselPage + 1) * relatedPageSize >= relatedProductsList.length}
                  className="hidden sm:flex absolute -right-4 top-1/2 -translate-y-1/2 z-10 h-10 w-10 items-center justify-center rounded-full bg-white/95 dark:bg-[#1E1E1E]/95 backdrop-blur-md border border-neutral-200 dark:border-neutral-800 shadow-md hover:bg-neutral-100 dark:hover:bg-neutral-800 disabled:opacity-30 disabled:cursor-not-allowed cursor-pointer transition-colors"
                  aria-label="Next related products"
                >
                  <ChevronRight className="h-4 w-4 text-neutral-900 dark:text-white" aria-hidden="true" />
                </button>
              )}
            </div>
          </section>

          {/* 3. CUSTOMER REVIEWS (Monochrome Storefront Surface) */}
          <section id="customer-reviews-section" className="space-y-6 pt-2">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-left">
              <div className="flex items-center gap-2.5">
                <h2 className="text-xl sm:text-2xl font-semibold text-neutral-950 dark:text-white tracking-tight font-display">
                  Customer Reviews
                </h2>
                <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-neutral-200/80 dark:bg-neutral-800 text-neutral-700 dark:text-neutral-300 tabular-nums">
                  {genuineReviews.length} {genuineReviews.length === 1 ? "review" : "reviews"}
                </span>
              </div>
              <Link
                to="/reviews"
                className="inline-flex items-center gap-2 min-h-[40px] px-4 py-2 rounded-full bg-neutral-950 hover:bg-neutral-800 text-white dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 text-xs sm:text-sm font-semibold shadow-xs transition-colors self-start sm:self-auto cursor-pointer"
              >
                <MessageSquareQuote className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Write a Review</span>
              </Link>
            </div>

            {genuineReviews.length > 0 ? (
              <div className="flex gap-4 sm:gap-6 overflow-x-auto snap-x snap-mandatory pb-4 scrollbar-none scroll-smooth text-left">
                {genuineReviews.map((rev) => {
                  const ratingVal =
                    typeof rev.rating === "number" && rev.rating > 0
                      ? Math.min(5, Math.max(0, Math.round(rev.rating)))
                      : 0;
                  const photo = rev.userProfilePhotoUrl || rev.user_profile_photo_url || rev.userAvatar;
                  return (
                    <div
                      key={rev.id}
                      className="snap-start shrink-0 w-[82vw] sm:w-[calc(33.333%-1rem)] flex flex-col justify-between py-2 pr-4"
                    >
                      <div>
                        {/* Monochrome Rating (Matches Home Page CustomerReviews) */}
                        <div
                          className="flex items-center gap-1 mb-3"
                          role="img"
                          aria-label={ratingVal > 0 ? `${ratingVal} out of 5 stars` : "No rating provided"}
                        >
                          {Array.from({ length: 5 }).map((_, i) => (
                            <Star
                              key={i}
                              className={cn(
                                "h-4 w-4 stroke-[1.75]",
                                i < ratingVal
                                  ? "fill-neutral-950 dark:fill-white text-neutral-950 dark:text-white"
                                  : "text-neutral-300 dark:text-neutral-700"
                              )}
                              aria-hidden="true"
                            />
                          ))}
                          {ratingVal === 0 && (
                            <span className="text-[10px] text-neutral-400 ml-1 font-medium">
                              (Unrated)
                            </span>
                          )}
                        </div>

                        {/* Review Comment */}
                        <p className="text-sm text-neutral-700 dark:text-neutral-300 leading-relaxed line-clamp-4">
                          &ldquo;{rev.comment}&rdquo;
                        </p>
                      </div>

                      <div className="mt-5 pt-3.5 border-t border-neutral-100 dark:border-neutral-800/80 flex items-center justify-between gap-2 text-xs">
                        <div className="flex items-center gap-2.5 min-w-0 pr-2">
                          {photo ? (
                            <img
                              src={photo}
                              alt={rev.userName}
                              loading="lazy"
                              decoding="async"
                              className="h-9 w-9 rounded-xl object-cover border border-neutral-200 dark:border-neutral-700 shadow-xs shrink-0"
                            />
                          ) : (
                            <div className="h-9 w-9 rounded-xl bg-neutral-100 dark:bg-neutral-800 text-neutral-900 dark:text-white font-bold flex items-center justify-center border border-neutral-200 dark:border-neutral-700 shadow-xs shrink-0 text-xs">
                              {(rev.userName || "U").charAt(0).toUpperCase()}
                            </div>
                          )}
                          <div className="min-w-0">
                            <div className="font-semibold text-neutral-900 dark:text-white truncate max-w-[140px]">
                              {rev.userName}
                            </div>
                            {rev.isVerified && (
                              <span className="inline-flex items-center px-1.5 py-0.5 mt-0.5 rounded text-[9px] font-bold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                                ✓ Verified Renter
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="text-neutral-600 dark:text-neutral-400 shrink-0 tabular-nums">
                          {formatRelativeTime(rev.createdAt)}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="w-full py-6 sm:py-8 text-center flex flex-col items-center justify-center space-y-5">
                {/* Product Preview Card */}
                {product && (
                  <div className="flex items-center gap-3.5 px-4 py-2.5 rounded-2xl bg-neutral-100 dark:bg-neutral-900 border border-neutral-200 dark:border-neutral-800 max-w-sm w-full text-left">
                    <div className="h-12 w-12 rounded-xl overflow-hidden bg-white dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 flex items-center justify-center shrink-0">
                      <img
                        src={product.image || "/brand/payent-logo-icon.png"}
                        alt={product.title}
                        loading="lazy"
                        decoding="async"
                        className="h-full w-full object-cover"
                      />
                    </div>
                    <div className="min-w-0 flex-1">
                      <h3 className="text-xs font-bold text-neutral-950 dark:text-white truncate">{product.title}</h3>
                      <p className="text-xs text-neutral-600 dark:text-neutral-400 capitalize truncate">{product.category || "Gear"}</p>
                    </div>
                    <div className="flex items-center gap-1 text-xs font-bold text-amber-600 dark:text-amber-400 shrink-0 tabular-nums">
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                      <span>
                        {product.rating != null && Number(product.reviews || 0) > 0
                          ? Number(product.rating).toFixed(1)
                          : "New"}
                      </span>
                    </div>
                  </div>
                )}

                <div className="space-y-1.5 max-w-md">
                  <h3 className="text-base sm:text-lg font-bold text-neutral-950 dark:text-white">
                    No customer reviews yet
                  </h3>
                  <p className="text-xs sm:text-sm text-neutral-600 dark:text-neutral-400 leading-relaxed">
                    Have you rented this gear through paYent? Share verified feedback to help other renters decide.
                  </p>
                </div>

                <Link
                  to="/reviews"
                  className="inline-flex items-center gap-2 min-h-[40px] px-6 py-2.5 rounded-full bg-neutral-950 hover:bg-neutral-800 text-white dark:bg-white dark:text-neutral-950 dark:hover:bg-neutral-200 text-xs sm:text-sm font-semibold shadow-xs transition-colors cursor-pointer"
                >
                  <MessageSquareQuote className="h-4 w-4" aria-hidden="true" />
                  <span>Write a Review</span>
                </Link>
              </div>
            )}
          </section>

        </div>

        {/* Full-Screen Photo Detail Viewer Lightbox Modal (Supports Photos & 10s Video) */}
        {isPhotoViewerOpen && (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="fullscreen-viewer-title"
            className="fixed inset-0 z-50 flex flex-col items-center justify-between bg-black/95 backdrop-blur-md p-4 sm:p-6 select-none"
            onClick={() => {
              setIsPhotoViewerOpen(false);
              setIsFullscreenGridView(false);
              setIsFullscreenVideoActive(false);
            }}
          >
            {/* Top Bar with Title, Counter, Video/Photo Toggle, Grid/Single Toggle and Close Button */}
            <div
              className="w-full max-w-6xl flex items-center justify-between gap-4 pb-3 border-b border-white/10 text-white z-10"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3 min-w-0">
                <span className="px-3 py-1 rounded-full bg-white/10 text-xs font-semibold backdrop-blur-md border border-white/20 shrink-0 tabular-nums">
                  {isFullscreenVideoActive
                    ? "Verified 10s Video"
                    : isFullscreenGridView
                    ? `All Photos (${gallery.length})`
                    : `Photo ${selectedImageIndex + 1} of ${gallery.length}`}
                </span>
                <h3 id="fullscreen-viewer-title" className="text-sm sm:text-base font-bold text-white truncate max-w-md">
                  {product.title}
                </h3>
              </div>

              <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
                {/* Watch 10s Video Toggle button */}
                {activeVideoUrl && (
                  <button
                    type="button"
                    onClick={() => {
                      setIsFullscreenVideoActive((prev) => !prev);
                      setIsFullscreenGridView(false);
                    }}
                    className={cn(
                      "px-3 py-1.5 rounded-full text-xs font-semibold transition-colors cursor-pointer backdrop-blur-md border flex items-center gap-1.5",
                      isFullscreenVideoActive
                        ? "bg-white text-neutral-950 border-white shadow-md"
                        : "bg-white/10 hover:bg-white/20 text-white border-white/20"
                    )}
                  >
                    <Video className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{isFullscreenVideoActive ? "Show Photos" : "10s Video"}</span>
                  </button>
                )}

                {/* Toggle Grid View */}
                <button
                  type="button"
                  onClick={() => {
                    setIsFullscreenGridView((prev) => !prev);
                    setIsFullscreenVideoActive(false);
                  }}
                  className={cn(
                    "px-3 py-1.5 rounded-full text-xs font-semibold transition-colors cursor-pointer backdrop-blur-md border flex items-center gap-1.5",
                    isFullscreenGridView
                      ? "bg-white text-neutral-950 border-white"
                      : "bg-white/10 hover:bg-white/20 text-white border-white/20"
                  )}
                >
                  <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{isFullscreenGridView ? "Single View" : "All Photos"}</span>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setIsPhotoViewerOpen(false);
                    setIsFullscreenGridView(false);
                    setIsFullscreenVideoActive(false);
                  }}
                  className="min-h-[40px] min-w-[40px] flex items-center justify-center p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors cursor-pointer backdrop-blur-md border border-white/20 shadow-md"
                  aria-label="Close full screen viewer"
                >
                  <X className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>
            </div>

            {/* Content: Grid of All Photos/Video OR Single Large Photo/Video */}
            {isFullscreenGridView ? (
              <div
                className="w-full max-w-5xl flex-1 overflow-y-auto py-6 px-2 grid grid-cols-2 sm:grid-cols-2 md:grid-cols-4 gap-4 items-center my-auto"
                onClick={(e) => e.stopPropagation()}
              >
                {/* 10s Video Card in Grid View */}
                {activeVideoUrl && (
                  <button
                    type="button"
                    aria-label="Watch 10-second verification video"
                    onClick={() => {
                      setIsFullscreenVideoActive(true);
                      setIsFullscreenGridView(false);
                    }}
                    className={cn(
                      "group relative aspect-[4/3] rounded-2xl overflow-hidden bg-black/60 border-2 transition-colors cursor-pointer shadow-lg p-2 flex flex-col items-center justify-center",
                      isFullscreenVideoActive
                        ? "border-white ring-2 ring-white/40"
                        : "border-white/20 hover:border-white/60"
                    )}
                  >
                    <div className="relative w-full h-full rounded-xl overflow-hidden bg-black flex items-center justify-center">
                      <video
                        src={activeVideoUrl}
                        poster={activeDisplayImage || product?.image}
                        className="w-full h-full object-cover opacity-60 group-hover:opacity-80 transition-opacity pointer-events-none"
                        muted
                        playsInline
                      />
                      <div className="absolute inset-0 flex flex-col items-center justify-center gap-1.5 bg-black/40">
                        <div className="h-10 w-10 rounded-full bg-white text-neutral-950 flex items-center justify-center shadow-lg">
                          <Video className="h-5 w-5" aria-hidden="true" />
                        </div>
                        <span className="px-2.5 py-0.5 rounded-full bg-black/80 text-white text-xs font-semibold border border-white/20">
                          10s Video
                        </span>
                      </div>
                    </div>
                    <span className="absolute bottom-2 left-2 px-2 py-0.5 rounded-md bg-black/75 text-white text-xs font-medium">
                      Video
                    </span>
                  </button>
                )}

                {gallery.map((src, idx) => (
                  <button
                    key={idx}
                    type="button"
                    aria-label={`Select photo ${idx + 1} of ${product.title}`}
                    onClick={() => {
                      setSelectedImageIndex(idx);
                      setIsFullscreenVideoActive(false);
                      setIsFullscreenGridView(false);
                    }}
                    className={cn(
                      "group relative aspect-[4/3] rounded-2xl overflow-hidden bg-black/50 border-2 transition-colors cursor-pointer shadow-lg p-2 flex items-center justify-center",
                      !isFullscreenVideoActive && idx === selectedImageIndex
                        ? "border-white ring-2 ring-white/40"
                        : "border-white/20 hover:border-white/60"
                    )}
                  >
                    <img src={src} alt={`${product.title} angle ${idx + 1}`} loading="lazy" decoding="async" className="w-full h-full object-contain" />
                    <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                      <span className="px-3 py-1 rounded-full bg-white text-neutral-950 text-xs font-semibold shadow-md">
                        Photo #{idx + 1}
                      </span>
                    </div>
                    <span className="absolute bottom-2 left-2 px-2 py-0.5 rounded-md bg-black/70 text-white text-xs font-medium tabular-nums">
                      #{idx + 1}
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <>
                {/* Central Stage: High-Res Video or High-Res Image with Nav Chevrons */}
                <div
                  className="relative w-full max-w-5xl flex-1 flex items-center justify-center min-h-0 my-auto py-2"
                  onClick={(e) => e.stopPropagation()}
                >
                  {isFullscreenVideoActive && activeVideoUrl ? (
                    <div className="relative w-full max-w-4xl max-h-[72vh] flex items-center justify-center">
                      <video
                        key={activeVideoUrl}
                        src={activeVideoUrl}
                        poster={activeDisplayImage || product?.image}
                        controls
                        autoPlay
                        playsInline
                        className="max-h-[72vh] max-w-full rounded-2xl shadow-2xl bg-black border border-white/20"
                        onError={(e) => {
                          const target = e.currentTarget;
                          if (!target.currentSrc?.includes("l2vmxn9hwk6p0cs4ajoz")) {
                            target.src = "https://res.cloudinary.com/dvyendk6j/video/upload/v1793724284/l2vmxn9hwk6p0cs4ajoz.mp4";
                            target.load();
                            target.play().catch(() => {});
                          }
                        }}
                      >
                        <source src={activeVideoUrl} type="video/mp4" />
                        <source src={activeVideoUrl.replace(/\.mp4$/, ".webm")} type="video/webm" />
                      </video>
                      <div className="absolute top-3 left-3 px-3 py-1 rounded-full bg-black/75 backdrop-blur-md text-xs text-white font-semibold border border-white/20 flex items-center gap-1.5 select-none pointer-events-none">
                        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Verified 10s Inspection Video</span>
                      </div>
                    </div>
                  ) : (
                    <>
                      <img
                        src={gallery[selectedImageIndex] || activeDisplayImage}
                        alt={product.title}
                        decoding="async"
                        className="max-h-[70vh] max-w-full object-contain rounded-2xl drop-shadow-2xl"
                      />

                      {gallery.length > 1 && (
                        <>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedImageIndex((prev) => (prev > 0 ? prev - 1 : gallery.length - 1));
                            }}
                            className="absolute left-2 sm:left-4 top-1/2 -translate-y-1/2 p-3 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 transition-colors cursor-pointer backdrop-blur-md shadow-xl"
                            aria-label="Previous image"
                          >
                            <ChevronLeft className="h-6 w-6" aria-hidden="true" />
                          </button>

                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedImageIndex((prev) => (prev < gallery.length - 1 ? prev + 1 : 0));
                            }}
                            className="absolute right-2 sm:right-4 top-1/2 -translate-y-1/2 p-3 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 transition-colors cursor-pointer backdrop-blur-md shadow-xl"
                            aria-label="Next image"
                          >
                            <ChevronRight className="h-6 w-6" aria-hidden="true" />
                          </button>
                        </>
                      )}
                    </>
                  )}
                </div>

                {/* Bottom Thumbnails Row */}
                <div
                  className="flex items-center justify-center gap-2.5 pt-2 max-w-full overflow-x-auto z-10 pb-1"
                  onClick={(e) => e.stopPropagation()}
                >
                  {activeVideoUrl && (
                    <button
                      type="button"
                      onClick={() => setIsFullscreenVideoActive(true)}
                      aria-label="Watch 10s Inspection Video"
                      className={cn(
                        "h-14 w-14 sm:h-16 sm:w-16 rounded-xl overflow-hidden border-2 transition-colors p-1 bg-black/60 shrink-0 cursor-pointer flex flex-col items-center justify-center gap-0.5 relative group",
                        isFullscreenVideoActive
                          ? "border-white ring-2 ring-white/40"
                          : "border-white/20 hover:border-white/50 opacity-75 hover:opacity-100"
                      )}
                      title="Watch 10s Inspection Video"
                    >
                      <Video className="h-5 w-5 text-white stroke-[1.75]" aria-hidden="true" />
                      <span className="text-xs font-medium text-white">Video</span>
                    </button>
                  )}

                  {gallery.map((src, idx) => (
                    <button
                      key={idx}
                      type="button"
                      aria-label={`View photo ${idx + 1} of ${product.title}`}
                      onClick={() => {
                        setIsFullscreenVideoActive(false);
                        setSelectedImageIndex(idx);
                      }}
                      className={cn(
                        "h-14 w-14 sm:h-16 sm:w-16 rounded-xl overflow-hidden border-2 transition-colors p-1 bg-black/40 shrink-0 cursor-pointer",
                        !isFullscreenVideoActive && idx === selectedImageIndex
                          ? "border-white ring-2 ring-white/40"
                          : "border-white/20 opacity-65 hover:opacity-100"
                      )}
                    >
                      <img src={src} alt={`${product.title} thumbnail ${idx + 1}`} loading="lazy" decoding="async" className="h-full w-full object-contain" />
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        {/* Product Message Modal */}
        {showMessageModal && (
          <ProductMessageModal
            isOpen={showMessageModal}
            onClose={() => setShowMessageModal(false)}
            product={product}
          />
        )}

        {/* Terms & Conditions Popup Modal */}
        <TermsAndConditionsModal
          open={showTermsModal}
          onClose={() => setShowTermsModal(false)}
          onAccept={() => {
            setTermsAccepted(true);
            toast.success("Terms and conditions accepted");
          }}
          productTitle={product?.title}
          isAccepted={termsAccepted}
        />

        <ShareProductModal />

        {/* Mobile Sticky Book Bar */}
        {product && (
          <StickyBookBar
            priceLabel={`₹${Number(product.pricePerDay || 0).toLocaleString("en-IN")}`}
            subLabel="/ day"
            ctaLabel={isCheckingAvailability ? "Checking..." : "Check availability"}
            disabled={isCheckingAvailability}
            onAction={() => handleCheckAvailability(true)}
          />
        )}
      </div>
    </MainLayout>
  );
}
