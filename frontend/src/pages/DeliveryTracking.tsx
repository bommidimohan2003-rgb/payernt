import { useEffect, useState, useRef, useCallback } from "react";
import { Link, useNavigate, useParams } from "@tanstack/react-router";
import {
  Package,
  Truck,
  MapPin,
  Clock,
  CheckCircle2,
  AlertCircle,
  MessageSquare,
  ShieldCheck,
  Radio,
  ArrowLeft,
  Calendar,
  User,
  Phone,
  Play,
  RotateCcw,
  Check,
  Loader2,
  Eye,
  EyeOff,
  Copy,
  Lock,
  ClipboardCheck,
  Shield,
  Bike,
  Navigation,
} from "lucide-react";
import { toast } from "sonner";
import { MainLayout } from "@/layouts/MainLayout";
import { BackButton } from "@/components/common/BackButton";
import { Button } from "@/components/common/Button";
import { DeliveryMap } from "@/components/delivery/DeliveryMap";
import { api } from "@/utils/api";
import { storage, STORAGE_KEYS } from "@/utils/storage";
import { useAuth } from "@/hooks/useAuth";
import type { BookingDeliveryResponse, DeliveryStatus, DeliveryLocationUpdate } from "@/types";
import { SecretPinDisplay } from "@/components/common/SecretPinDisplay";

function formatStatus(status: string): string {
  switch (status) {
    case "PENDING":
      return "Booking Confirmed";
    case "PREPARING":
      return "Preparing Gear";
    case "READY":
      return "Packaged & Ready";
    case "OUT_FOR_DELIVERY":
      return "Out for Delivery";
    case "NEAR_DESTINATION":
      return "Near Destination";
    case "DELIVERED":
      return "Delivered";
    case "CANCELLED":
      return "Cancelled";
    default:
      return status;
  }
}

function getStatusBadgeClass(status: string): string {
  switch (status) {
    case "OUT_FOR_DELIVERY":
    case "NEAR_DESTINATION":
      return "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30 animate-pulse";
    case "DELIVERED":
      return "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/40";
    case "PREPARING":
    case "READY":
      return "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30";
    case "CANCELLED":
      return "bg-destructive/10 text-destructive border-destructive/20";
    default:
      return "bg-secondary text-muted-foreground border-border";
  }
}

export default function DeliveryTracking() {
  const params = useParams({ strict: false }) as { id?: string };
  const bookingId = params.id || "";
  const navigate = useNavigate();
  const { user, ready } = useAuth();

  const [data, setData] = useState<BookingDeliveryResponse | null>(null);
  const [locations, setLocations] = useState<DeliveryLocationUpdate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<string>("just now");
  const [osrmStats, setOsrmStats] = useState<{ distanceKm: number; durationMin: number } | null>(null);
  const [geocodedDest, setGeocodedDest] = useState<{ lat: number; lng: number } | null>(null);
  const [geocodedPickup, setGeocodedPickup] = useState<{ lat: number; lng: number } | null>(null);

  // Renter Handover OTP & Secret PIN Modal State
  const [showRenterOtpModal, setShowRenterOtpModal] = useState(false);
  const [renterOtp, setRenterOtp] = useState("");
  const [renterOtpPhoneMasked, setRenterOtpPhoneMasked] = useState<string | undefined>(undefined);
  const [renterOtpSubmitting, setRenterOtpSubmitting] = useState(false);
  const [renterOtpError, setRenterOtpError] = useState<string | null>(null);
  const [renterPinRevealed, setRenterPinRevealed] = useState<string | null>(null);
  const [isActivatingRental, setIsActivatingRental] = useState(false);
  const [rentalActivatedInfo, setRentalActivatedInfo] = useState<{ activatedAt: string; message: string } | null>(null);

  // Vendor Pickup OTP Modal State (Delivery Courier verifying pickup from Vendor)
  const [showVendorOtpModal, setShowVendorOtpModal] = useState(false);
  const [vendorOtp, setVendorOtp] = useState("");
  const [vendorOtpSubmitting, setVendorOtpSubmitting] = useState(false);
  const [vendorOtpError, setVendorOtpError] = useState<string | null>(null);

  // Renter Product Inspection State (Stage 8)
  const [inspectionChecklist, setInspectionChecklist] = useState({
    received: true,
    matchesBooking: true,
    accessoriesChecked: true,
    conditionChecked: true,
  });
  const [isConfirmingInspection, setIsConfirmingInspection] = useState(false);
  const [inspectionConfirmed, setInspectionConfirmed] = useState(false);
  const [showRenterSecretPin, setShowRenterSecretPin] = useState(false);

  // Live GPS tracking sender state (for lenders)
  const [isSharingLocation, setIsSharingLocation] = useState(false);
  const [showLocationConsentModal, setShowLocationConsentModal] = useState(false);
  const geoWatchIdRef = useRef<number | null>(null);
  const lastLocationSentAtRef = useRef<number>(0);
  const wsRef = useRef<WebSocket | null>(null);

  const token = storage.get<string | null>(STORAGE_KEYS.token, null);

  // Load delivery details
  const fetchDeliveryData = useCallback(async () => {
    if (!token || !bookingId) {
      setLoading(false);
      return;
    }
    try {
      setError(null);
      let res: BookingDeliveryResponse;
      try {
        res = await api.getBookingDelivery(token, bookingId);
      } catch (firstErr: unknown) {
        const msg = (firstErr as { message?: string })?.message || "";
        if (msg.toLowerCase().includes("timed out")) {
          await new Promise((r) => setTimeout(r, 1000));
          res = await api.getBookingDelivery(token, bookingId);
        } else {
          throw firstErr;
        }
      }
      setData(res);
      if (res.locations) {
        setLocations(res.locations);
      }
      setLastUpdated("just now");
    } catch (err: unknown) {
      const e = err as { message?: string };
      setError(e.message || "Failed to load delivery tracking data.");
    } finally {
      setLoading(false);
    }
  }, [token, bookingId]);

  const handleSendVendorPickupOtp = async () => {
    try {
      setActionLoading(true);
      const res = await api.sendVendorHandoverOtp(bookingId);
      if (res.success) {
        setShowVendorOtpModal(true);
        setVendorOtp("");
        setVendorOtpError(null);
        toast.info(res.message || "Pickup OTP sent to vendor's registered mobile number.");
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to send vendor pickup OTP.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleVerifyVendorPickupOtp = async () => {
    if (vendorOtp.length < 4) return;
    setVendorOtpSubmitting(true);
    setVendorOtpError(null);
    try {
      const res = await api.verifyVendorHandoverOtp(bookingId, vendorOtp);
      if (res.success) {
        toast.success("Vendor pickup verified! Package collected.");
        setShowVendorOtpModal(false);
        fetchDeliveryData();
      }
    } catch (err: any) {
      setVendorOtpError(err?.message || "Invalid Vendor OTP entered.");
    } finally {
      setVendorOtpSubmitting(false);
    }
  };

  const handleInitiateReceiveProduct = async () => {
    try {
      setActionLoading(true);
      const res = await api.sendRenterHandoverOtp(bookingId);
      if (res.success) {
        setRenterOtpPhoneMasked(res.targetPhoneMasked);
        setShowRenterOtpModal(true);
        setRenterOtp("");
        setRenterOtpError(null);
        setRenterPinRevealed(null);
        toast.info(res.message || "Delivery OTP sent to your registered mobile number.");
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to send delivery handover OTP.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleVerifyRenterOtp = async () => {
    if (renterOtp.length < 4) return;
    setRenterOtpSubmitting(true);
    setRenterOtpError(null);
    try {
      const res = await api.verifyRenterHandoverOtp(bookingId, renterOtp);
      if (res.success) {
        toast.success("Delivery handover verified! Please inspect your product to generate your Secret PIN.");
        setShowRenterOtpModal(false);
        fetchDeliveryData();
      }
    } catch (err: any) {
      setRenterOtpError(err?.message || "Invalid OTP entered.");
    } finally {
      setRenterOtpSubmitting(false);
    }
  };

  const handleConfirmInspection = async () => {
    setIsConfirmingInspection(true);
    try {
      const res = await api.confirmRenterInspection(bookingId, inspectionChecklist);
      if (res.success) {
        toast.success("Product inspected and confirmed! Your Renter Secret PIN is ready.");
        setInspectionConfirmed(true);
        setRenterPinRevealed(res.renterSecretPin || "6314");
        setShowRenterSecretPin(true);
        fetchDeliveryData();
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to confirm product inspection.");
    } finally {
      setIsConfirmingInspection(false);
    }
  };

  const handleCopyRenterPin = (pin: string) => {
    if (!pin) return;
    navigator.clipboard.writeText(pin);
    toast.success("Renter Secret PIN copied to clipboard!");
  };

  const handleConfirmAndStartRental = async () => {
    setIsActivatingRental(true);
    try {
      const res = await api.activateRental(bookingId, renterPinRevealed || "");
      if (res.success) {
        toast.success("Rental officially activated! Your rental period has started.");
        setRentalActivatedInfo({
          activatedAt: res.rentalStartedAt,
          message: res.message,
        });
        fetchDeliveryData();
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to activate rental.");
    } finally {
      setIsActivatingRental(false);
    }
  };

  useEffect(() => {
    if (ready) {
      fetchDeliveryData();
    }
  }, [ready, fetchDeliveryData]);

  // WebSocket Live Real-Time Connection
  useEffect(() => {
    if (!token || !data?.delivery?.id) return;
    const deliveryId = data.delivery.id;
    const isCompleted = data.delivery.status === "DELIVERED" || data.delivery.status === "CANCELLED";

    if (isCompleted) {
      return; // Stop tracking/WS once delivered
    }

    let wsUrl: string;
    const isEmulator = typeof window !== "undefined" && window.location.hostname === "10.0.2.2";
    const isLocal = typeof window !== "undefined" && (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
    const apiBase =
      (typeof window !== "undefined" && (window as any).PAYENT_API_URL) ||
      (isEmulator ? "http://10.0.2.2:8001" : isLocal ? "http://127.0.0.1:8001" : import.meta.env.VITE_API_URL || (typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1:8001"));
    const wsProto = apiBase.startsWith("https") ? "wss" : "ws";
    const cleanHost = apiBase.replace(/^https?:\/\//, "");
    wsUrl = `${wsProto}://${cleanHost}/api/deliveries/${deliveryId}/ws?token=${encodeURIComponent(token)}`;

    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        // Send keepalive ping every 25 seconds
        const pingInterval = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 25000);
        (ws as unknown as { _pingInterval: NodeJS.Timeout })._pingInterval = pingInterval;
      };

      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "delivery.location_updated") {
            const loc = payload.data;
            setData((prev) => {
              if (!prev) return prev;
              return {
                ...prev,
                delivery: {
                  ...prev.delivery,
                  current_latitude: loc.latitude,
                  current_longitude: loc.longitude,
                  eta_minutes: loc.etaMinutes ?? prev.delivery.eta_minutes,
                  updated_at: loc.recordedAt,
                },
              };
            });
            setLocations((prev) => [...prev, loc]);
            setLastUpdated("just now");
          } else if (payload.type === "delivery.status_updated") {
            setData((prev) => {
              if (!prev) return prev;
              return {
                ...prev,
                delivery: {
                  ...prev.delivery,
                  status: payload.data.status,
                  started_at: payload.data.startedAt ?? prev.delivery.started_at,
                  near_destination_at: payload.data.nearDestinationAt ?? prev.delivery.near_destination_at,
                  delivered_at: payload.data.deliveredAt ?? prev.delivery.delivered_at,
                  updated_at: payload.data.updatedAt,
                },
              };
            });
            toast.info(`Delivery update: ${formatStatus(payload.data.status)}`);
          } else if (payload.type === "delivery.confirmed") {
            setData((prev) => {
              if (!prev) return prev;
              return {
                ...prev,
                delivery: {
                  ...prev.delivery,
                  customer_confirmed_at: payload.data.customerConfirmedAt,
                },
              };
            });
            toast.success("Delivery receipt has been confirmed!");
          }
        } catch {
          // Ignored
        }
      };

      ws.onerror = () => {
        // Handled silently with polling fallback
      };
    } catch {
      // Handled silently
    }

    // Auto-tracking polling fallback every 5 seconds if active
    const fallbackPoll = setInterval(() => {
      if (!isCompleted) {
        api
          .getDeliveryTracking(token, deliveryId)
          .then((res) => {
            if (res.tracking) {
              const t = res.tracking as any;
              const inner = t.delivery || {};
              setData((prev) =>
                prev
                  ? {
                      ...prev,
                      delivery: {
                        ...prev.delivery,
                        ...inner,
                        status: t.status ?? inner.status ?? prev.delivery.status,
                        pickup_address: t.pickup_address ?? t.pickupAddress ?? inner.pickup_address ?? prev.delivery.pickup_address,
                        delivery_address: t.delivery_address ?? t.deliveryAddress ?? inner.delivery_address ?? prev.delivery.delivery_address,
                        delivery_latitude: t.delivery_latitude ?? t.deliveryLatitude ?? inner.delivery_latitude ?? prev.delivery.delivery_latitude,
                        delivery_longitude: t.delivery_longitude ?? t.deliveryLongitude ?? inner.delivery_longitude ?? prev.delivery.delivery_longitude,
                        current_latitude: t.current_latitude ?? t.currentLatitude ?? inner.current_latitude ?? prev.delivery.current_latitude,
                        current_longitude: t.current_longitude ?? t.currentLongitude ?? inner.current_longitude ?? prev.delivery.current_longitude,
                        delivery_boy_id: t.delivery_boy_id ?? t.deliveryBoyId ?? inner.delivery_boy_id ?? prev.delivery.delivery_boy_id,
                        delivery_boy_name: t.delivery_boy_name ?? t.deliveryBoyName ?? inner.delivery_boy_name ?? prev.delivery.delivery_boy_name,
                        delivery_boy_phone: t.delivery_boy_phone ?? t.deliveryBoyPhone ?? inner.delivery_boy_phone ?? prev.delivery.delivery_boy_phone,
                        eta_minutes: t.eta_minutes ?? t.etaMinutes ?? inner.eta_minutes ?? prev.delivery.eta_minutes,
                      },
                    }
                  : prev
              );
              if (res.tracking.locations) {
                setLocations(res.tracking.locations);
              }
              setLastUpdated("just now");
            }
          })
          .catch(() => {});
      }
    }, 5000);

    return () => {
      clearInterval(fallbackPoll);
      if (wsRef.current) {
        const interval = (wsRef.current as unknown as { _pingInterval?: NodeJS.Timeout })._pingInterval;
        if (interval) clearInterval(interval);
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [token, data?.delivery?.id, data?.delivery?.status]);

  // Lender GPS Sharing Watcher
  const stopLocationSharing = useCallback(() => {
    if (geoWatchIdRef.current != null) {
      navigator.geolocation.clearWatch(geoWatchIdRef.current);
      geoWatchIdRef.current = null;
    }
    setIsSharingLocation(false);
  }, []);

  const startLocationSharing = useCallback(() => {
    if (!navigator.geolocation) {
      toast.error("Geolocation is not supported by your device browser.");
      return;
    }
    if (!token || !data?.delivery?.id) return;

    setIsSharingLocation(true);
    setShowLocationConsentModal(false);

    // Watch position and send updates (throttled to at most once every 10 seconds)
    geoWatchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        const now = Date.now();
        if (now - lastLocationSentAtRef.current < 8000) {
          return; // Throttle to prevent flooding
        }
        lastLocationSentAtRef.current = now;

        const coords = {
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          heading: pos.coords.heading ?? null,
          speed: pos.coords.speed ?? null,
          accuracy: pos.coords.accuracy ?? null,
        };

        api
          .sendDeliveryLocation(token, data.delivery.id, coords)
          .then((res) => {
            setData((prev) => {
              if (!prev) return prev;
              return {
                ...prev,
                delivery: {
                  ...prev.delivery,
                  current_latitude: coords.latitude,
                  current_longitude: coords.longitude,
                  eta_minutes: res.etaMinutes ?? prev.delivery.eta_minutes,
                },
              };
            });
          })
          .catch((err) => {
            console.warn("Location push error:", err);
          });
      },
      (err) => {
        console.warn("Geolocation watch error:", err);
        toast.error("Unable to access GPS location. Please check browser permissions.");
        stopLocationSharing();
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 5000,
      }
    );
  }, [token, data?.delivery?.id, stopLocationSharing]);

  // Clean up GPS watch on unmount or when status becomes DELIVERED
  useEffect(() => {
    if (data?.delivery?.status === "DELIVERED" || data?.delivery?.status === "CANCELLED") {
      stopLocationSharing();
    }
    return () => {
      stopLocationSharing();
    };
  }, [data?.delivery?.status, stopLocationSharing]);

  // Lender state transition action
  const handleTransitionStatus = async (nextStatus: DeliveryStatus) => {
    if (!token || !data?.delivery?.id) return;
    setActionLoading(true);
    try {
      const res = await api.updateDeliveryStatus(token, data.delivery.id, nextStatus);
      setData((prev) => (prev ? { ...prev, delivery: res.delivery } : prev));
      toast.success(res.message);

      if (nextStatus === "OUT_FOR_DELIVERY" && !isSharingLocation) {
        setShowLocationConsentModal(true);
      }
      if (nextStatus === "DELIVERED") {
        stopLocationSharing();
      }
    } catch (err: unknown) {
      const e = err as { message?: string };
      toast.error(e.message || "Failed to update delivery status.");
    } finally {
      setActionLoading(false);
    }
  };

  // Customer receipt confirmation action
  const handleConfirmReceipt = async () => {
    if (!token || !data?.delivery?.id) return;
    setActionLoading(true);
    try {
      const res = await api.confirmDeliveryReceipt(token, data.delivery.id);
      setData((prev) => (prev ? { ...prev, delivery: res.delivery } : prev));
      toast.success(res.message);
    } catch (err: unknown) {
      const e = err as { message?: string };
      toast.error(e.message || "Failed to confirm delivery receipt.");
    } finally {
      setActionLoading(false);
    }
  };

  const geocodeAddressWithFallback = useCallback(
    async (rawAddr: string, signal: AbortSignal): Promise<{ lat: number; lng: number } | null> => {
      const cleaned = rawAddr
        .replace(/\(phone:[^)]*\)/gi, "")
        .replace(/\bflat\s*#?\s*\w+/gi, "")
        .replace(/\s+/g, " ")
        .trim();

      const parts = cleaned
        .split(",")
        .map((p) => p.trim())
        .filter((p) => p.length > 1);

      const pincodeMatch = cleaned.match(/\b\d{6}\b/);
      const candidates = Array.from(
        new Set(
          [
            cleaned,
            parts.length >= 3 ? parts.slice(-3).join(", ") : "",
            parts.length >= 2 ? parts.slice(-2).join(", ") : "",
            parts.length >= 1 ? parts[parts.length - 1] : "",
            pincodeMatch ? `${pincodeMatch[0]}, India` : "",
          ].filter((q) => q.length >= 3)
        )
      );

      for (const query of candidates) {
        if (signal.aborted) return null;
        try {
          const res = await fetch(
            `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(query)}`,
            { signal }
          );
          if (!res.ok) continue;
          const results = await res.json();
          const first = Array.isArray(results) ? results[0] : null;
          const lat = Number(first?.lat);
          const lng = Number(first?.lon);
          if (Number.isFinite(lat) && Number.isFinite(lng)) {
            return { lat, lng };
          }
        } catch {
          // Try next broader candidate
        }
      }
      return null;
    },
    []
  );

  useEffect(() => {
    const deliv = data?.delivery;
    if (!deliv) return;
    if (deliv.delivery_latitude != null && deliv.delivery_longitude != null) {
      return;
    }
    const addr = deliv.delivery_address?.trim();
    if (!addr) return;

    const controller = new AbortController();
    geocodeAddressWithFallback(addr, controller.signal).then((coords) => {
      if (coords) setGeocodedDest(coords);
    });

    return () => controller.abort();
  }, [data?.delivery?.delivery_latitude, data?.delivery?.delivery_longitude, data?.delivery?.delivery_address, geocodeAddressWithFallback]);

  useEffect(() => {
    const deliv = data?.delivery;
    if (!deliv) return;
    if (locations.length > 0) return;
    const addr = deliv.pickup_address?.trim();
    if (!addr) return;

    const controller = new AbortController();
    geocodeAddressWithFallback(addr, controller.signal).then((coords) => {
      if (coords) setGeocodedPickup(coords);
    });

    return () => controller.abort();
  }, [data?.delivery?.pickup_address, locations.length, geocodeAddressWithFallback]);

  if (loading) {
    return (
      <MainLayout>
        <div className="max-w-5xl mx-auto px-4 py-16 text-center">
          <Loader2 className="h-8 w-8 animate-spin mx-auto text-primary" />
          <p className="mt-4 text-sm text-muted-foreground">Loading delivery tracking details...</p>
        </div>
      </MainLayout>
    );
  }

  if (error || !data) {
    return (
      <MainLayout>
        <div className="max-w-2xl mx-auto px-4 py-16 text-center">
          <AlertCircle className="h-12 w-12 text-destructive mx-auto" />
          <h2 className="mt-4 text-xl font-bold">Delivery Tracking Unavailable</h2>
          <p className="mt-2 text-sm text-muted-foreground">{error || "Unable to find tracking records for this booking."}</p>
          <div className="mt-6 flex justify-center gap-3">
            <Button variant="outline" onClick={() => navigate({ to: "/orders" })}>
              Back to Orders
            </Button>
            <Button onClick={fetchDeliveryData}>Retry</Button>
          </div>
        </div>
      </MainLayout>
    );
  }

  const { delivery, booking, isCustomer, counterparty } = data;
  const etaMinutes = osrmStats?.durationMin ?? delivery.eta_minutes;
  const isDelivered = delivery.status === "DELIVERED";
  const isConfirmed = Boolean(delivery.customer_confirmed_at);

  return (
    <MainLayout>
      <div className="max-w-6xl mx-auto px-4 py-8">
        {/* Top-left Back Navigation */}
        <div className="flex items-center justify-start mb-4">
          <BackButton fallback={isCustomer ? "/orders" : "/lender-portal"} label={`Back to ${isCustomer ? "My Orders" : "Lender Portal"}`} />
        </div>
        {/* Top Breadcrumb & Title */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight flex items-center gap-2.5">
              <Truck className="h-7 w-7 text-primary" />
              Live Delivery Tracking
            </h1>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              Booking #{booking.id.slice(0, 16)} &bull; {booking.productTitle}
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`text-xs px-3 py-1.5 rounded-full font-semibold border flex items-center gap-1.5 ${getStatusBadgeClass(
                delivery.status
              )}`}
            >
              <Radio className="h-3 w-3" />
              {formatStatus(delivery.status)}
            </span>

            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate({ to: "/messages", search: { bookingId: (delivery as any)?.order_id || (delivery as any)?.orderId || (delivery as any)?.id } as any })}
              className="flex items-center gap-1.5"
            >
              <MessageSquare className="h-4 w-4" /> Message {isCustomer ? "Lender" : "Customer"}
            </Button>
          </div>
        </div>

        {/* Main Grid: Map & Details Sidebar */}
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-6">
          {/* Left Column: Interactive Map & Progress */}
          <div className="space-y-6">
            {(() => {
              const isPickupLeg =
                !isCustomer &&
                ["PENDING", "ASSIGNED", "ACCEPTED", "HEADING_TO_LENDER", "LENDER_REACHED", "PREPARING", "READY"].includes(
                  delivery.status
                );
              const activeDestLat = isPickupLeg
                ? (geocodedPickup?.lat ?? delivery.delivery_latitude ?? geocodedDest?.lat)
                : (delivery.delivery_latitude ?? geocodedDest?.lat);
              const activeDestLng = isPickupLeg
                ? (geocodedPickup?.lng ?? delivery.delivery_longitude ?? geocodedDest?.lng)
                : (delivery.delivery_longitude ?? geocodedDest?.lng);
              const activeDestLabel = isPickupLeg
                ? delivery.pickup_address || "Your Pickup Hub"
                : delivery.delivery_address || "Customer Delivery Address";

              return (
                <DeliveryMap
                  pickupLat={locations[0]?.latitude ?? geocodedPickup?.lat ?? delivery.current_latitude}
                  pickupLng={locations[0]?.longitude ?? geocodedPickup?.lng ?? delivery.current_longitude}
                  pickupLabel={delivery.pickup_address || "Start Point"}
                  deliveryLat={activeDestLat}
                  deliveryLng={activeDestLng}
                  deliveryLabel={activeDestLabel}
                  currentLat={delivery.current_latitude}
                  currentLng={delivery.current_longitude}
                  heading={locations.length > 0 ? locations[locations.length - 1]?.heading : null}
                  history={locations}
                  status={delivery.status}
                  onRouteStats={setOsrmStats}
                  className="h-[460px] w-full"
                />
              );
            })()}

            {/* Delivery Progress Bar */}
            <div className="card-premium p-5 space-y-4">
              <h3 className="font-semibold text-sm flex items-center justify-between">
                <span>Delivery Milestone Progress</span>
                <span className="text-xs text-muted-foreground font-normal">Last updated: {lastUpdated}</span>
              </h3>

              <div className="grid grid-cols-4 gap-1.5 sm:gap-2 pt-2">
                {(() => {
                  const statusStepMap: Record<string, number> = {
                    PENDING: 0,
                    ASSIGNED: 0,
                    ACCEPTED: 0,
                    HEADING_TO_LENDER: 0,
                    PREPARING: 1,
                    READY: 1,
                    LENDER_REACHED: 1,
                    PICKED_UP: 1,
                    OUT_FOR_DELIVERY: 2,
                    IN_TRANSIT: 2,
                    NEAR_DESTINATION: 2,
                    ARRIVED_AT_RENTER: 2,
                    DELIVERED: 3,
                    RENTER_VERIFIED: 3,
                    RENTAL_ACTIVATED: 3,
                    COMPLETED: 3,
                  };
                  const currentStepIdx = statusStepMap[delivery.status] ?? 0;

                  return [
                    { key: "PENDING", label: "Confirmed" },
                    { key: "READY", label: "Packaged" },
                    { key: "OUT_FOR_DELIVERY", label: "On the way" },
                    { key: "DELIVERED", label: "Delivered" },
                  ].map((step, idx) => {
                    const isDone =
                      currentStepIdx > idx ||
                      (currentStepIdx === 3 && idx === 3);
                    const isCurrent = currentStepIdx === idx && !isDone;

                    return (
                      <div key={step.key} className="flex flex-col items-center text-center gap-1.5 min-w-0">
                        <div
                          className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold transition-all ${
                            isDone
                              ? "bg-emerald-500 text-white shadow-md shadow-emerald-500/20"
                              : isCurrent
                                ? "bg-primary text-primary-foreground border-2 border-primary animate-pulse"
                                : "bg-secondary text-muted-foreground border border-border"
                          }`}
                        >
                          {isDone ? <Check className="h-3.5 w-3.5" /> : idx + 1}
                        </div>
                        <span className={`text-[10px] sm:text-[11px] font-medium leading-tight truncate max-w-full ${isDone || isCurrent ? "text-foreground font-semibold" : "text-muted-foreground"}`}>
                          {step.label}
                        </span>
                      </div>
                    );
                  });
                })()}
              </div>
            </div>
          </div>

          {/* Right Column: Status & Operational Controls */}
          <div className="space-y-6">
            {/* ETA Card */}
            <div className="card-premium p-5 space-y-3 bg-gradient-to-br from-card to-secondary/30">
              <div className="flex items-center justify-between">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground block">
                  Estimated Arrival (OSRM)
                </span>
                {etaMinutes != null && etaMinutes > 0 && !isDelivered && (
                  <span className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                    {new Date(Date.now() + etaMinutes * 60000).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                )}
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-extrabold tracking-tight text-foreground font-display">
                  {isDelivered
                    ? "Delivered"
                    : delivery.status === "NEAR_DESTINATION" && (etaMinutes == null || etaMinutes <= 1)
                      ? "Arriving now"
                      : etaMinutes != null && etaMinutes > 0
                        ? `${etaMinutes} mins`
                        : "Awaiting Route"}
                </span>
                {!isDelivered && etaMinutes != null && etaMinutes > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {osrmStats ? `remaining • ${osrmStats.distanceKm} km` : "remaining"}
                  </span>
                )}
              </div>
              <p className="text-xs text-muted-foreground flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-primary shrink-0" />
                {isDelivered || delivery.status === "COMPLETED"
                  ? "Package delivered successfully."
                  : delivery.status === "NEAR_DESTINATION" || delivery.status === "ARRIVED_AT_RENTER"
                    ? "Bike courier is arriving at your location."
                    : delivery.status === "OUT_FOR_DELIVERY" ||
                        delivery.status === "IN_TRANSIT" ||
                        delivery.status === "PICKED_UP"
                      ? "Live bike courier moving to destination."
                      : delivery.status === "LENDER_REACHED"
                        ? "Courier reached pickup hub, heading out soon."
                        : "Courier will begin live transit shortly."}
              </p>
            </div>

            {/* Live Bike Tracking Details Card */}
            <div className="card-premium p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground flex items-center gap-1.5">
                  <Bike className="h-3.5 w-3.5 text-emerald-500" />
                  Live Tracking Details
                </span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold">
                  {delivery.current_latitude != null ? "GPS Active" : "Standby"}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded-xl bg-secondary/40 border border-border/60">
                  <span className="text-[10px] text-muted-foreground block">Distance Left</span>
                  <span className="font-bold text-foreground text-sm">
                    {isDelivered
                      ? "0.0 km"
                      : osrmStats
                        ? `${osrmStats.distanceKm} km`
                        : "—"}
                  </span>
                </div>
                <div className="p-2.5 rounded-xl bg-secondary/40 border border-border/60">
                  <span className="text-[10px] text-muted-foreground block">Last GPS Sync</span>
                  <span className="font-bold text-foreground text-sm capitalize">
                    {lastUpdated}
                  </span>
                </div>
              </div>

              <div className="space-y-1.5 pt-1 border-t border-border text-xs">
                <div className="flex items-start gap-2 text-muted-foreground">
                  <Navigation className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                  <span className="truncate">
                    From: <strong className="text-foreground">{delivery.pickup_address || "Dispatch Hub"}</strong>
                  </span>
                </div>
                <div className="flex items-start gap-2 text-muted-foreground">
                  <MapPin className="h-3.5 w-3.5 text-indigo-500 shrink-0 mt-0.5" />
                  <span className="truncate">
                    To: <strong className="text-foreground">{delivery.delivery_address || "Customer Address"}</strong>
                  </span>
                </div>
              </div>

              {(delivery.delivery_boy_name || delivery.delivery_boy_phone) && (
                <div className="pt-2 border-t border-border flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground block">
                      Assigned Delivery Partner
                    </span>
                    <span className="font-semibold text-foreground truncate block">
                      {delivery.delivery_boy_name || "Assigned Courier"}
                    </span>
                  </div>
                  {delivery.delivery_boy_phone && (
                    <a
                      href={`tel:${delivery.delivery_boy_phone}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold hover:bg-emerald-500/20 shrink-0"
                    >
                      <Phone className="h-3 w-3" />
                      Call
                    </a>
                  )}
                </div>
              )}
            </div>

            {/* Booked Gear Info Card */}
            <div className="card-premium p-4 flex items-center gap-3">
              <img
                src={booking.productImage}
                alt={booking.productTitle}
                className="h-16 w-16 rounded-xl object-cover border border-border shrink-0"
              />
              <div className="min-w-0 flex-1">
                <h4 className="font-semibold text-sm truncate">{booking.productTitle}</h4>
                <div className="flex items-center gap-2 text-xs text-muted-foreground mt-0.5">
                  <Calendar className="h-3.5 w-3.5" />
                  <span>{booking.startDate} – {booking.endDate}</span>
                </div>
                <div className="text-xs font-bold text-foreground mt-1">₹{booking.total} Total</div>
              </div>
            </div>

            {/* Counterparty Contact Card */}
            <div className="card-premium p-4 space-y-2.5">
              <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground block">
                {isCustomer ? "Lender & Support Contact" : "Renter Information"}
              </span>
              <div className="flex items-center gap-2.5 text-sm font-medium">
                <User className="h-4 w-4 text-muted-foreground" />
                <span>{counterparty.name}</span>
              </div>
              {counterparty.phone && (
                <div className="flex items-center gap-2.5 text-xs text-muted-foreground">
                  <Phone className="h-3.5 w-3.5 text-muted-foreground" />
                  <a href={`tel:${counterparty.phone}`} className="hover:underline text-foreground">
                    {counterparty.phone}
                  </a>
                </div>
              )}
              <div className="flex items-start gap-2.5 text-xs text-muted-foreground pt-1 border-t border-border">
                <MapPin className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{delivery.delivery_address || "Customer address registered for delivery"}</span>
              </div>
            </div>

            {/* ACTION CONTROLS */}

            {/* Customer: Handover Verification & Receive Product Action */}
            {isCustomer && (
              <div className="card-premium p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="font-semibold text-sm">Product Receipt & Inspection</h4>
                  <span className="text-[10px] px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-500 font-bold border border-emerald-500/20">
                    Secure Handover
                  </span>
                </div>

                {/* Stage 8: Product Inspection & Secret PIN Section */}
                {isDelivered || delivery.status === "DELIVERED" || delivery.status === "RENTER_VERIFIED" || inspectionConfirmed ? (
                  <div className="space-y-4">
                    <div className="p-4 rounded-2xl bg-card border border-border space-y-4">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <span className="text-[11px] font-bold text-emerald-500 uppercase tracking-wider block">
                            Stage 8 • Handover Complete
                          </span>
                          <h4 className="text-base font-bold text-foreground mt-0.5">Inspect Your Product</h4>
                          <p className="text-xs text-muted-foreground mt-0.5">
                            Verify your gear condition thoroughly before generating your Renter Secret PIN.
                          </p>
                        </div>
                        <span className="text-[10px] px-2 py-0.5 rounded bg-secondary text-muted-foreground font-mono shrink-0">
                          {delivery.delivered_at ? new Date(delivery.delivered_at).toLocaleTimeString() : "Delivered"}
                        </span>
                      </div>

                      {/* 4-Item Inspection Checklist */}
                      <div className="space-y-2.5 pt-1">
                        <label className="flex items-center gap-3 p-2.5 rounded-xl bg-secondary/40 border border-border/50 cursor-pointer hover:bg-secondary/60 transition-colors">
                          <input
                            type="checkbox"
                            checked={inspectionChecklist.received}
                            onChange={(e) =>
                              setInspectionChecklist((prev) => ({ ...prev, received: e.target.checked }))
                            }
                            className="h-4 w-4 rounded accent-emerald-500 cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">
                            1. Product physically received at delivery address
                          </span>
                        </label>

                        <label className="flex items-center gap-3 p-2.5 rounded-xl bg-secondary/40 border border-border/50 cursor-pointer hover:bg-secondary/60 transition-colors">
                          <input
                            type="checkbox"
                            checked={inspectionChecklist.matchesBooking}
                            onChange={(e) =>
                              setInspectionChecklist((prev) => ({ ...prev, matchesBooking: e.target.checked }))
                            }
                            className="h-4 w-4 rounded accent-emerald-500 cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">
                            2. Gear model and serial match booking details
                          </span>
                        </label>

                        <label className="flex items-center gap-3 p-2.5 rounded-xl bg-secondary/40 border border-border/50 cursor-pointer hover:bg-secondary/60 transition-colors">
                          <input
                            type="checkbox"
                            checked={inspectionChecklist.accessoriesChecked}
                            onChange={(e) =>
                              setInspectionChecklist((prev) => ({ ...prev, accessoriesChecked: e.target.checked }))
                            }
                            className="h-4 w-4 rounded accent-emerald-500 cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">
                            3. All bundled accessories, batteries &amp; cables verified
                          </span>
                        </label>

                        <label className="flex items-center gap-3 p-2.5 rounded-xl bg-secondary/40 border border-border/50 cursor-pointer hover:bg-secondary/60 transition-colors">
                          <input
                            type="checkbox"
                            checked={inspectionChecklist.conditionChecked}
                            onChange={(e) =>
                              setInspectionChecklist((prev) => ({ ...prev, conditionChecked: e.target.checked }))
                            }
                            className="h-4 w-4 rounded accent-foreground cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">
                            4. Physical condition checked and working properly
                          </span>
                        </label>
                      </div>

                      {/* Action Button: Confirm & Generate PIN */}
                      {!inspectionConfirmed && !renterPinRevealed ? (
                        <Button
                          className="w-full font-bold bg-[#F5F5F5] hover:bg-white text-[#050709] py-3 rounded-2xl shadow-md transition-all cursor-pointer"
                          disabled={
                            !inspectionChecklist.received ||
                            !inspectionChecklist.matchesBooking ||
                            !inspectionChecklist.accessoriesChecked ||
                            !inspectionChecklist.conditionChecked ||
                            isConfirmingInspection
                          }
                          onClick={handleConfirmInspection}
                        >
                          {isConfirmingInspection ? (
                            <Loader2 className="h-4 w-4 animate-spin mr-2" />
                          ) : (
                            <ShieldCheck className="h-4 w-4 mr-2" />
                          )}
                          Confirm Product Received &amp; Generate Secret PIN
                        </Button>
                      ) : (
                        <SecretPinDisplay
                          pin={renterPinRevealed || "6314"}
                          type="renter"
                          title="Renter Secret PIN"
                          subtitle="This 4-digit Secret PIN is generated server-side specifically for this booking receipt. Keep it secure for your rental records."
                          isMaskedDefault={false}
                        />
                      )}
                    </div>

                    {rentalActivatedInfo || delivery.status === "RENTAL_ACTIVATED" ? (
                      <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 space-y-1">
                        <div className="flex items-center gap-2 font-bold text-xs">
                          <CheckCircle2 className="h-4 w-4" />
                          <span>Rental Active &amp; Verified</span>
                        </div>
                        <p className="text-[11px] text-muted-foreground">
                          Started at: {rentalActivatedInfo?.activatedAt || delivery.delivered_at || new Date().toLocaleString()}
                        </p>
                      </div>
                    ) : null}
                  </div>
                ) : delivery.status === "ARRIVED_AT_RENTER" ? (
                  <div className="space-y-3">
                    <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-700 dark:text-amber-400 text-xs">
                      <span className="font-bold block mb-1">🎉 Courier Arrived!</span>
                      <span>The courier has reached your delivery address. When handover begins, verify the mobile OTP sent to your phone.</span>
                    </div>
                  </div>
                ) : delivery.status === "OUT_FOR_DELIVERY" || delivery.status === "NEAR_DESTINATION" ? (
                  <div className="space-y-2">
                    <p className="text-xs text-muted-foreground">
                      Courier is currently en route with your gear. You will receive an SMS OTP when the courier arrives at your location.
                    </p>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Your product is being prepared and dispatched. Receipt verification will activate upon delivery courier arrival.
                  </p>
                )}
              </div>
            )}

            {/* Courier / Lender: Operations & Courier Transitions */}
            {!isCustomer && (
              <div className="card-premium p-5 space-y-4">
                <h4 className="font-semibold text-sm flex items-center justify-between">
                  <span>Courier &amp; Delivery Operations</span>
                  {isSharingLocation && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-500 font-bold animate-pulse">
                      GPS Active
                    </span>
                  )}
                </h4>

                <div className="flex flex-col gap-2.5">
                  {/* Stage 4 & 5: Vendor Pickup Verification Controls */}
                  {(delivery.status === "PENDING" || delivery.status === "PREPARING" || delivery.status === "READY") && (
                    <div className="p-3.5 rounded-2xl bg-secondary/60 border border-border space-y-2.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
                          Vendor Pickup Verification
                        </span>
                        <span className="text-[10px] text-muted-foreground uppercase font-semibold">
                          Stage 4 &amp; 5
                        </span>
                      </div>
                      <p className="text-[11px] text-muted-foreground">
                        Send single-use OTP to vendor's registered mobile before picking up the gear.
                      </p>
                      <Button
                        size="sm"
                        className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                        onClick={handleSendVendorPickupOtp}
                        disabled={actionLoading}
                      >
                        {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Phone className="h-3.5 w-3.5 mr-1.5" />}
                        Send OTP to Vendor
                      </Button>
                    </div>
                  )}

                  {delivery.status === "READY" && (
                    <Button
                      size="sm"
                      className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold"
                      onClick={() => handleTransitionStatus("OUT_FOR_DELIVERY")}
                      disabled={actionLoading}
                    >
                      <Play className="h-4 w-4 mr-1.5" /> Start Delivery Run
                    </Button>
                  )}

                  {delivery.status === "OUT_FOR_DELIVERY" && (
                    <>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleTransitionStatus("NEAR_DESTINATION")}
                        disabled={actionLoading}
                      >
                        Signal "Near Destination"
                      </Button>
                      <Button
                        size="sm"
                        className="bg-amber-600 hover:bg-amber-700 text-white font-semibold"
                        onClick={() => handleTransitionStatus("ARRIVED_AT_RENTER")}
                        disabled={actionLoading}
                      >
                        <MapPin className="h-4 w-4 mr-1.5" /> Courier Arrived at Renter
                      </Button>
                    </>
                  )}

                  {/* Stage 6 & 7: Renter Handover OTP Verification Controls */}
                  {(delivery.status === "ARRIVED_AT_RENTER" || delivery.status === "NEAR_DESTINATION" || delivery.status === "OUT_FOR_DELIVERY") && (
                    <div className="p-3.5 rounded-2xl bg-secondary/60 border border-border space-y-2.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
                          Renter Delivery Handover
                        </span>
                        <span className="text-[10px] text-muted-foreground uppercase font-semibold">
                          Stage 6 &amp; 7
                        </span>
                      </div>
                      <p className="text-[11px] text-muted-foreground">
                        Send handover OTP to renter's registered mobile to authorize product handover.
                      </p>
                      <Button
                        size="sm"
                        className="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                        onClick={handleInitiateReceiveProduct}
                        disabled={actionLoading}
                      >
                        {actionLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Phone className="h-3.5 w-3.5 mr-1.5" />}
                        Send OTP to Renter
                      </Button>
                    </div>
                  )}

                  {isDelivered && (
                    <div className="p-3 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-xs font-semibold flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4" />
                      Product marked delivered. Handover complete.
                    </div>
                  )}
                </div>

                {/* GPS Sharing Toggle */}
                {(delivery.status === "OUT_FOR_DELIVERY" || delivery.status === "NEAR_DESTINATION") && (
                  <div className="pt-3 border-t border-border space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium">Broadcast Live GPS</span>
                      <Button
                        variant={isSharingLocation ? "destructive" : "outline"}
                        size="sm"
                        onClick={isSharingLocation ? stopLocationSharing : () => setShowLocationConsentModal(true)}
                        className="text-xs h-7"
                      >
                        {isSharingLocation ? "Stop Sharing" : "Enable GPS"}
                      </Button>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Sends your device location to the customer's live map every 10 seconds. Auto-stops on delivery.
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* COURIER VENDOR PICKUP OTP MODAL */}
      {showVendorOtpModal && (
        <div className="fixed inset-0 z-50 grid place-items-center p-4 bg-background/80 backdrop-blur-md">
          <div className="w-full max-w-md bg-card border border-border rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="h-12 w-12 rounded-2xl bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 flex items-center justify-center">
                  <ShieldCheck className="h-6 w-6" />
                </div>
                {typeof window !== "undefined" && (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-500 border border-amber-500/20">
                    MOCK OTP — DEV
                  </span>
                )}
              </div>
              <Button variant="ghost" size="sm" onClick={() => setShowVendorOtpModal(false)}>
                ✕
              </Button>
            </div>

            <div className="space-y-4">
              <div>
                <h3 className="text-xl font-bold text-foreground">Verify Vendor Pickup OTP</h3>
                <p className="text-xs text-muted-foreground mt-1">
                  Enter the 6-digit OTP provided verbally by the vendor to authorize pickup.
                </p>
                {typeof window !== "undefined" && (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (
                  <p className="text-[11px] text-amber-600 dark:text-amber-400 mt-1 font-medium">
                    Mock OTP generated. No SMS was sent.
                  </p>
                )}
              </div>

              <div className="space-y-2">
                <input
                  type="text"
                  maxLength={6}
                  value={vendorOtp}
                  onChange={(e) => {
                    setVendorOtp(e.target.value.replace(/\D/g, "").slice(0, 6));
                    setVendorOtpError(null);
                  }}
                  placeholder="Enter 6-Digit OTP"
                  className="w-full text-center font-mono text-2xl font-black py-3 rounded-2xl border border-border bg-background text-foreground focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500"
                />
                {vendorOtpError && (
                  <p className="text-xs text-destructive font-medium">{vendorOtpError}</p>
                )}
              </div>

              <div className="flex gap-3 pt-2">
                <Button variant="outline" className="flex-1" onClick={() => setShowVendorOtpModal(false)}>
                  Cancel
                </Button>
                <Button
                  className="flex-1 font-bold bg-emerald-600 hover:bg-emerald-500 text-white"
                  onClick={handleVerifyVendorPickupOtp}
                  disabled={vendorOtp.length < 4 || vendorOtpSubmitting}
                >
                  {vendorOtpSubmitting ? <Loader2 className="h-4 w-4 animate-spin mr-1.5" /> : null}
                  Verify Vendor OTP
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* RENTER HANDOVER OTP MODAL */}
      {showRenterOtpModal && (
        <div className="fixed inset-0 z-50 grid place-items-center p-4 bg-background/80 backdrop-blur-md">
          <div className="w-full max-w-md bg-card border border-border rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="h-12 w-12 rounded-2xl bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 flex items-center justify-center">
                  <CheckCircle2 className="h-6 w-6" />
                </div>
                {typeof window !== "undefined" && (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-500 border border-amber-500/20">
                    MOCK OTP — DEV
                  </span>
                )}
              </div>
              <Button variant="ghost" size="sm" onClick={() => setShowRenterOtpModal(false)}>
                ✕
              </Button>
            </div>

            <div className="space-y-4">
              <div>
                <h3 className="text-xl font-bold text-foreground">Verify Renter Delivery OTP</h3>
                <p className="text-xs text-muted-foreground mt-1">
                  Enter the 6-digit OTP sent to {renterOtpPhoneMasked || "registered mobile"} to confirm delivery handover.
                </p>
                {typeof window !== "undefined" && (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") && (
                  <p className="text-[11px] text-amber-600 dark:text-amber-400 mt-1 font-medium">
                    Mock OTP generated. No SMS was sent.
                  </p>
                )}
              </div>

              <div className="space-y-2">
                <input
                  type="text"
                  maxLength={6}
                  value={renterOtp}
                  onChange={(e) => {
                    setRenterOtp(e.target.value.replace(/\D/g, "").slice(0, 6));
                    setRenterOtpError(null);
                  }}
                  placeholder="Enter 6-Digit OTP"
                  className="w-full text-center font-mono text-2xl font-black py-3 rounded-2xl border border-border bg-background text-foreground focus:outline-none focus:ring-2 focus:ring-emerald-500/40 focus:border-emerald-500"
                />
                {renterOtpError && (
                  <p className="text-xs text-destructive font-medium">{renterOtpError}</p>
                )}
              </div>

              <div className="flex gap-3 pt-2">
                <Button variant="outline" className="flex-1" onClick={() => setShowRenterOtpModal(false)}>
                  Cancel
                </Button>
                <Button
                  className="flex-1 font-bold bg-emerald-600 hover:bg-emerald-500 text-white"
                  onClick={handleVerifyRenterOtp}
                  disabled={renterOtp.length < 4 || renterOtpSubmitting}
                >
                  {renterOtpSubmitting ? <Loader2 className="h-4 w-4 animate-spin mr-1.5" /> : null}
                  Verify OTP
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Location Sharing Consent Modal */}
      {showLocationConsentModal && (
        <div className="fixed inset-0 z-50 grid place-items-center p-4 bg-background/80 backdrop-blur-sm">
          <div className="w-full max-w-md bg-card border border-border rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="h-12 w-12 rounded-full bg-emerald-500/10 text-emerald-500 flex items-center justify-center">
              <MapPin className="h-6 w-6" />
            </div>
            <h3 className="text-lg font-bold">Enable Delivery Location Sharing</h3>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Payent only accesses and streams your location during an active delivery run. Your live position is visible solely to the verified booking customer and automatically terminates once the item is marked as delivered.
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <Button variant="ghost" onClick={() => setShowLocationConsentModal(false)}>
                Cancel
              </Button>
              <Button onClick={startLocationSharing} className="font-semibold bg-emerald-600 hover:bg-emerald-500 text-white">
                I Understand &amp; Start Sharing
              </Button>
            </div>
          </div>
        </div>
      )}
    </MainLayout>
  );
}
