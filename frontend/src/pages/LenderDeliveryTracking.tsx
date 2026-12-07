import { useEffect, useState, useRef, useCallback } from "react";
import { useNavigate, useParams } from "@tanstack/react-router";
import {
  Bike,
  Clock,
  Check,
  AlertCircle,
  MessageSquare,
  Radio,
  Calendar,
  User,
  Phone,
  MapPin,
  Navigation,
  Loader2,
  ShieldCheck,
  PackageCheck,
} from "lucide-react";
import { toast } from "sonner";
import { BackButton } from "@/components/common/BackButton";
import { Button } from "@/components/common/Button";
import { DeliveryMap } from "@/components/delivery/DeliveryMap";
import { api } from "@/utils/api";
import { storage, STORAGE_KEYS } from "@/utils/storage";
import { useAuth } from "@/hooks/useAuth";
import type {
  BookingDeliveryResponse,
  DeliveryLocationUpdate,
} from "@/types";

function formatStatus(status: string): string {
  switch (status) {
    case "PENDING":
      return "Awaiting Rider";
    case "ASSIGNED":
    case "ACCEPTED":
      return "Rider Assigned";
    case "HEADING_TO_LENDER":
      return "Rider Heading to Pickup";
    case "LENDER_REACHED":
      return "Rider at Pickup Hub";
    case "PREPARING":
      return "Preparing Gear";
    case "READY":
      return "Ready for Pickup";
    case "PICKED_UP":
    case "OUT_FOR_DELIVERY":
    case "IN_TRANSIT":
      return "In Transit to Renter";
    case "NEAR_DESTINATION":
    case "ARRIVED_AT_RENTER":
      return "Near Renter";
    case "DELIVERED":
    case "RENTER_VERIFIED":
    case "RENTAL_ACTIVATED":
    case "COMPLETED":
      return "Delivered";
    case "CANCELLED":
      return "Cancelled";
    default:
      return status;
  }
}

export default function LenderDeliveryTracking() {
  const params = useParams({ strict: false }) as { id?: string };
  const bookingId = params.id || "";
  const navigate = useNavigate();
  const { ready } = useAuth();

  const [data, setData] = useState<BookingDeliveryResponse | null>(null);
  const [locations, setLocations] = useState<DeliveryLocationUpdate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string>("just now");
  const [osrmStats, setOsrmStats] = useState<{
    distanceKm: number;
    durationMin: number;
  } | null>(null);
  const [geocodedDest, setGeocodedDest] = useState<{
    lat: number;
    lng: number;
  } | null>(null);
  const [geocodedPickup, setGeocodedPickup] = useState<{
    lat: number;
    lng: number;
  } | null>(null);

  // Vendor Pickup OTP State
  const [showOtpBox, setShowOtpBox] = useState(false);
  const [vendorOtp, setVendorOtp] = useState("");
  const [otpSubmitting, setOtpSubmitting] = useState(false);
  const [otpSending, setOtpSending] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const rawToken =
    storage.get<string | null>(STORAGE_KEYS.token, null) ||
    (typeof window !== "undefined"
      ? window.localStorage.getItem("paye₹nt_token") ||
        window.localStorage.getItem("payernt_token") ||
        window.localStorage.getItem("payent:token") ||
        window.localStorage.getItem("payent_token") ||
        window.localStorage.getItem("payent_auth_token") ||
        window.localStorage.getItem("token")
      : null);
  const token = rawToken
    ? rawToken.trim().replace(/^"|"$/g, "")
    : null;

  const fetchDeliveryData = useCallback(async () => {
    if (!token || !bookingId) return;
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
      setError(e.message || "Failed to load delivery boy tracking.");
    } finally {
      setLoading(false);
    }
  }, [token, bookingId]);

  useEffect(() => {
    if (ready) {
      fetchDeliveryData();
    }
  }, [ready, fetchDeliveryData]);

  // WebSocket + 5-second auto-tracking polling fallback
  useEffect(() => {
    if (!token || !data?.delivery?.id) return;
    const deliveryId = data.delivery.id;
    const isCompleted =
      data.delivery.status === "DELIVERED" ||
      data.delivery.status === "COMPLETED" ||
      data.delivery.status === "CANCELLED";

    if (isCompleted) return;

    const isEmulator =
      typeof window !== "undefined" &&
      window.location.hostname === "10.0.2.2";
    const isLocal =
      typeof window !== "undefined" &&
      (window.location.hostname === "localhost" ||
        window.location.hostname === "127.0.0.1");
    const apiBase =
      (typeof window !== "undefined" && (window as any).PAYENT_API_URL) ||
      (isEmulator
        ? "http://10.0.2.2:8001"
        : isLocal
          ? "http://127.0.0.1:8001"
          : import.meta.env.VITE_API_URL ||
            (typeof window !== "undefined"
              ? window.location.origin
              : "http://127.0.0.1:8001"));
    const wsProto = apiBase.startsWith("https") ? "wss" : "ws";
    const cleanHost = apiBase.replace(/^https?:\/\//, "");
    const wsUrl = `${wsProto}://${cleanHost}/api/deliveries/${deliveryId}/ws?token=${encodeURIComponent(token)}`;

    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
      wsRef.current = ws;
      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload.type === "delivery.location_updated") {
            const loc = payload.data;
            setData((prev) =>
              prev
                ? {
                    ...prev,
                    delivery: {
                      ...prev.delivery,
                      current_latitude: loc.latitude,
                      current_longitude: loc.longitude,
                      eta_minutes:
                        loc.etaMinutes ?? prev.delivery.eta_minutes,
                      updated_at: loc.recordedAt,
                    },
                  }
                : prev
            );
            setLocations((prev) => [...prev, loc]);
            setLastUpdated("just now");
          } else if (payload.type === "delivery.status_updated") {
            setData((prev) =>
              prev
                ? {
                    ...prev,
                    delivery: {
                      ...prev.delivery,
                      status: payload.data.status,
                      updated_at: payload.data.updatedAt,
                    },
                  }
                : prev
            );
            toast.info(`Rider update: ${formatStatus(payload.data.status)}`);
          }
        } catch {
          // Ignored
        }
      };
    } catch {
      // Polling fallback handles updates
    }

    const fallbackPoll = setInterval(() => {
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
                      pickup_address:
                        t.pickup_address ??
                        t.pickupAddress ??
                        inner.pickup_address ??
                        prev.delivery.pickup_address,
                      delivery_address:
                        t.delivery_address ??
                        t.deliveryAddress ??
                        inner.delivery_address ??
                        prev.delivery.delivery_address,
                      delivery_latitude:
                        t.delivery_latitude ??
                        t.deliveryLatitude ??
                        inner.delivery_latitude ??
                        prev.delivery.delivery_latitude,
                      delivery_longitude:
                        t.delivery_longitude ??
                        t.deliveryLongitude ??
                        inner.delivery_longitude ??
                        prev.delivery.delivery_longitude,
                      current_latitude:
                        t.current_latitude ??
                        t.currentLatitude ??
                        inner.current_latitude ??
                        prev.delivery.current_latitude,
                      current_longitude:
                        t.current_longitude ??
                        t.currentLongitude ??
                        inner.current_longitude ??
                        prev.delivery.current_longitude,
                      delivery_boy_id:
                        t.delivery_boy_id ??
                        t.deliveryBoyId ??
                        inner.delivery_boy_id ??
                        prev.delivery.delivery_boy_id,
                      delivery_boy_name:
                        t.delivery_boy_name ??
                        t.deliveryBoyName ??
                        inner.delivery_boy_name ??
                        prev.delivery.delivery_boy_name,
                      delivery_boy_phone:
                        t.delivery_boy_phone ??
                        t.deliveryBoyPhone ??
                        inner.delivery_boy_phone ??
                        prev.delivery.delivery_boy_phone,
                      eta_minutes:
                        t.eta_minutes ??
                        t.etaMinutes ??
                        inner.eta_minutes ??
                        prev.delivery.eta_minutes,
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
    }, 5000);

    return () => {
      clearInterval(fallbackPoll);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [token, data?.delivery?.id, data?.delivery?.status]);

  const geocodeAddressWithFallback = useCallback(
    async (
      rawAddr: string,
      signal: AbortSignal
    ): Promise<{ lat: number; lng: number } | null> => {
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
  }, [
    data?.delivery?.delivery_latitude,
    data?.delivery?.delivery_longitude,
    data?.delivery?.delivery_address,
    geocodeAddressWithFallback,
  ]);

  useEffect(() => {
    const deliv = data?.delivery;
    if (!deliv) return;
    const addr = deliv.pickup_address?.trim();
    if (!addr) return;
    const controller = new AbortController();
    geocodeAddressWithFallback(addr, controller.signal).then((coords) => {
      if (coords) setGeocodedPickup(coords);
    });
    return () => controller.abort();
  }, [data?.delivery?.pickup_address, geocodeAddressWithFallback]);

  const handleSendPickupOtp = async () => {
    try {
      setOtpSending(true);
      const res = await api.sendVendorHandoverOtp(bookingId);
      if (res.success) {
        setShowOtpBox(true);
        setVendorOtp("");
        toast.success(res.message || "Pickup OTP sent for handover verification.");
      }
    } catch (err: any) {
      toast.error(err?.message || "Failed to send pickup OTP.");
    } finally {
      setOtpSending(false);
    }
  };

  const handleVerifyPickupOtp = async () => {
    if (vendorOtp.trim().length < 4) return;
    try {
      setOtpSubmitting(true);
      const res = await api.verifyVendorHandoverOtp(bookingId, vendorOtp.trim());
      if (res.success) {
        toast.success("Delivery boy pickup verified! Rider is now in transit to renter.");
        setShowOtpBox(false);
        setVendorOtp("");
        fetchDeliveryData();
      }
    } catch (err: any) {
      toast.error(err?.message || "Invalid OTP. Please check and try again.");
    } finally {
      setOtpSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="max-w-5xl mx-auto px-4 py-16 text-center">
        <Loader2 className="h-8 w-8 animate-spin mx-auto text-primary" />
        <p className="mt-4 text-sm text-muted-foreground">
          Loading delivery boy live location...
        </p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center">
        <AlertCircle className="h-12 w-12 text-destructive mx-auto" />
        <h2 className="mt-4 text-xl font-bold">
          Delivery Boy Tracking Unavailable
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">
          {error || "Unable to load tracking details for this rental."}
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Button
            variant="outline"
            onClick={() => navigate({ to: "/payernt/requests" })}
          >
            Back to Rental Requests
          </Button>
          <Button onClick={fetchDeliveryData}>Retry</Button>
        </div>
      </div>
    );
  }

  const { delivery, booking, counterparty } = data;
  const etaMinutes = osrmStats?.durationMin ?? delivery.eta_minutes;
  const isDelivered =
    delivery.status === "DELIVERED" || delivery.status === "COMPLETED";
  const isPickupLeg = [
    "PENDING",
    "ASSIGNED",
    "ACCEPTED",
    "HEADING_TO_LENDER",
    "LENDER_REACHED",
    "PREPARING",
    "READY",
  ].includes(delivery.status);

  const hasLiveRiderGps =
    delivery.current_latitude != null && delivery.current_longitude != null;
  const activeDestLat =
    isPickupLeg && hasLiveRiderGps
      ? (geocodedPickup?.lat ?? delivery.delivery_latitude ?? geocodedDest?.lat)
      : (delivery.delivery_latitude ?? geocodedDest?.lat);
  const activeDestLng =
    isPickupLeg && hasLiveRiderGps
      ? (geocodedPickup?.lng ?? delivery.delivery_longitude ?? geocodedDest?.lng)
      : (delivery.delivery_longitude ?? geocodedDest?.lng);
  const activeDestLabel =
    isPickupLeg && hasLiveRiderGps
      ? delivery.pickup_address || "Your Pickup Hub"
      : delivery.delivery_address || "Renter Delivery Address";

  const statusStepMap: Record<string, number> = {
    PENDING: 0,
    ASSIGNED: 0,
    ACCEPTED: 0,
    HEADING_TO_LENDER: 1,
    LENDER_REACHED: 1,
    PREPARING: 1,
    READY: 1,
    PICKED_UP: 2,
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

  return (
    <div className="w-full space-y-6 pb-8">
      <div className="flex items-center justify-start">
        <BackButton
          fallback="/payernt/requests"
          label="Back to Rental Requests"
        />
      </div>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight flex items-center gap-2.5">
            <Bike className="h-7 w-7 text-emerald-500" />
            Lender Delivery Boy Tracking
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-1">
            Booking #{booking.id.slice(0, 16)} &bull; {booking.productTitle}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span className="text-xs px-3 py-1.5 rounded-full font-semibold border bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20 flex items-center gap-1.5">
            <Radio className="h-3 w-3 animate-pulse" />
            {formatStatus(delivery.status)}
          </span>

          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate({ to: "/payernt/messages" })}
            className="flex items-center gap-1.5"
          >
            <MessageSquare className="h-4 w-4" /> Message Renter
          </Button>
        </div>
      </div>

        {/* Main Grid */}
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-6">
          {/* Left: OSRM Live Map & Milestones */}
          <div className="space-y-6">
            <DeliveryMap
              pickupLat={
                locations[0]?.latitude ??
                geocodedPickup?.lat ??
                delivery.current_latitude
              }
              pickupLng={
                locations[0]?.longitude ??
                geocodedPickup?.lng ??
                delivery.current_longitude
              }
              pickupLabel={delivery.pickup_address || "Rider Start"}
              deliveryLat={activeDestLat}
              deliveryLng={activeDestLng}
              deliveryLabel={activeDestLabel}
              currentLat={delivery.current_latitude}
              currentLng={delivery.current_longitude}
              heading={
                locations.length > 0
                  ? locations[locations.length - 1]?.heading
                  : null
              }
              history={locations}
              status={delivery.status}
              onRouteStats={setOsrmStats}
              className="h-[460px] w-full"
            />

            {/* Lender Milestone Progress */}
            <div className="card-premium p-5 space-y-4">
              <h3 className="font-semibold text-sm flex items-center justify-between">
                <span>Handover & Transit Progress</span>
                <span className="text-xs text-muted-foreground font-normal">
                  Last updated: {lastUpdated}
                </span>
              </h3>

              <div className="grid grid-cols-4 gap-2 pt-2">
                {[
                  { label: "Accepted" },
                  { label: "Rider Pickup" },
                  { label: "To Renter" },
                  { label: "Delivered" },
                ].map((step, idx) => {
                  const isDone =
                    currentStepIdx > idx ||
                    (currentStepIdx === 3 && idx === 3);
                  const isCurrent = currentStepIdx === idx && !isDone;
                  return (
                    <div
                      key={step.label}
                      className="flex flex-col items-center text-center gap-1.5"
                    >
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
                      <span
                        className={`text-[10px] sm:text-[11px] font-medium ${
                          isDone || isCurrent
                            ? "text-foreground font-semibold"
                            : "text-muted-foreground"
                        }`}
                      >
                        {step.label}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Right Sidebar: Rider ETA, Contact & Handover */}
          <div className="space-y-5">
            {/* ETA Card */}
            <div className="card-premium p-5 space-y-3 bg-gradient-to-br from-card to-secondary/30">
              <div className="flex items-center justify-between">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground">
                  {isPickupLeg
                    ? "Rider Arrival at Pickup (OSRM)"
                    : "Transit to Renter (OSRM)"}
                </span>
                {etaMinutes != null && etaMinutes > 0 && !isDelivered && (
                  <span className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                    {new Date(
                      Date.now() + etaMinutes * 60000
                    ).toLocaleTimeString([], {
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
                    : etaMinutes != null && etaMinutes > 0
                      ? `${etaMinutes} mins`
                      : "Awaiting Rider GPS"}
                </span>
                {!isDelivered && etaMinutes != null && etaMinutes > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {osrmStats
                      ? `remaining • ${osrmStats.distanceKm} km`
                      : "remaining"}
                  </span>
                )}
              </div>
              <p className="text-xs text-muted-foreground flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-primary shrink-0" />
                {isDelivered
                  ? "Gear delivered safely to renter."
                  : isPickupLeg
                    ? "Delivery partner is heading to your pickup hub."
                    : "Delivery partner is en route to the renter."}
              </p>
            </div>

            {/* Assigned Delivery Boy Card */}
            <div className="card-premium p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground flex items-center gap-1.5">
                  <Bike className="h-3.5 w-3.5 text-emerald-500" />
                  Assigned Delivery Partner
                </span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-semibold">
                  {delivery.current_latitude != null ? "GPS Active" : "Standby"}
                </span>
              </div>

              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-bold text-foreground">
                    {delivery.delivery_boy_name || "Awaiting Rider Assignment"}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {delivery.delivery_boy_phone || "Phone shared once assigned"}
                  </p>
                </div>
                {delivery.delivery_boy_phone && (
                  <a
                    href={`tel:${delivery.delivery_boy_phone}`}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700"
                  >
                    <Phone className="h-3.5 w-3.5" />
                    Call Rider
                  </a>
                )}
              </div>

              <div className="space-y-1.5 pt-2 border-t border-border text-xs">
                <div className="flex items-start gap-2 text-muted-foreground">
                  <Navigation className="h-3.5 w-3.5 text-emerald-500 shrink-0 mt-0.5" />
                  <span className="truncate">
                    Pickup:{" "}
                    <strong className="text-foreground">
                      {delivery.pickup_address || "Your Hub"}
                    </strong>
                  </span>
                </div>
                <div className="flex items-start gap-2 text-muted-foreground">
                  <MapPin className="h-3.5 w-3.5 text-indigo-500 shrink-0 mt-0.5" />
                  <span className="truncate">
                    Drop:{" "}
                    <strong className="text-foreground">
                      {delivery.delivery_address || "Renter Address"}
                    </strong>
                  </span>
                </div>
              </div>
            </div>

            {/* Lender Pickup Verification Control */}
            {isPickupLeg && !delivery.vendor_otp_verified && (
              <div className="card-premium p-4 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
                  <PackageCheck className="h-4 w-4 text-primary" />
                  <span>Handover to Delivery Boy</span>
                </div>
                <p className="text-xs text-muted-foreground">
                  When the rider arrives at your location, verify their pickup OTP to start transit to the renter.
                </p>
                {!showOtpBox ? (
                  <Button
                    onClick={handleSendPickupOtp}
                    disabled={otpSending}
                    className="w-full"
                    size="sm"
                  >
                    <ShieldCheck className="h-4 w-4 mr-1.5" />
                    {otpSending ? "Sending OTP..." : "Verify Delivery Boy Pickup (OTP)"}
                  </Button>
                ) : (
                  <div className="space-y-2">
                    <input
                      type="text"
                      value={vendorOtp}
                      onChange={(e) => setVendorOtp(e.target.value)}
                      placeholder="Enter 4-6 digit Pickup OTP"
                      className="w-full px-3 py-2 rounded-xl border border-border bg-background text-sm"
                    />
                    <Button
                      onClick={handleVerifyPickupOtp}
                      disabled={otpSubmitting || vendorOtp.trim().length < 4}
                      className="w-full"
                      size="sm"
                    >
                      {otpSubmitting ? "Verifying..." : "Confirm Pickup & Start Transit"}
                    </Button>
                  </div>
                )}
              </div>
            )}

            {/* Booked Gear + Renter Summary */}
            <div className="card-premium p-4 space-y-3">
              <div className="flex items-center gap-3">
                <img
                  src={booking.productImage}
                  alt={booking.productTitle}
                  className="h-14 w-14 rounded-xl object-cover border border-border shrink-0"
                />
                <div className="min-w-0 flex-1">
                  <h4 className="font-semibold text-sm truncate">
                    {booking.productTitle}
                  </h4>
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground mt-0.5">
                    <Calendar className="h-3.5 w-3.5" />
                    <span>
                      {booking.startDate} – {booking.endDate}
                    </span>
                  </div>
                  <div className="text-xs font-bold text-foreground mt-0.5">
                    ₹{booking.total} Total
                  </div>
                </div>
              </div>

              <div className="pt-2 border-t border-border space-y-1.5">
                <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground block">
                  Renter Information
                </span>
                <div className="flex items-center gap-2 text-xs font-medium text-foreground">
                  <User className="h-3.5 w-3.5 text-muted-foreground" />
                  <span>{counterparty.name}</span>
                </div>
                {counterparty.phone && (
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Phone className="h-3.5 w-3.5 text-muted-foreground" />
                    <a
                      href={`tel:${counterparty.phone}`}
                      className="hover:underline text-foreground"
                    >
                      {counterparty.phone}
                    </a>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
  );
}
