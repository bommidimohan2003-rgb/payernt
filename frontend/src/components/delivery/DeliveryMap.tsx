import { useState, useEffect, useRef, useCallback } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { LocateFixed, Maximize2, Navigation, Radio } from "lucide-react";
import { useTheme } from "@/hooks/useTheme";

interface DeliveryMapProps {
  pickupLat?: number | null;
  pickupLng?: number | null;
  pickupLabel?: string;
  deliveryLat?: number | null;
  deliveryLng?: number | null;
  deliveryLabel?: string;
  currentLat?: number | null;
  currentLng?: number | null;
  heading?: number | null;
  history?: Array<{ latitude: number; longitude: number }>;
  status?: string;
  className?: string;
  onRouteStats?: (stats: { distanceKm: number; durationMin: number } | null) => void;
}

const haversineMeters = (
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): number => {
  const R = 6371000;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) *
      Math.cos(toRad(lat2)) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
};

// Custom SVG Icons for markers
const createPickupIcon = () =>
  L.divIcon({
    className: "custom-map-icon",
    html: `
      <div class="relative flex flex-col items-center">
        <div class="px-2 py-0.5 mb-1 rounded-full bg-emerald-600 text-white text-[10px] font-bold shadow-md whitespace-nowrap border border-white/80">
          Start
        </div>
        <div class="w-8 h-8 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-lg border-2 border-white dark:border-zinc-900">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4"/>
          </svg>
        </div>
      </div>
    `,
    iconSize: [48, 52],
    iconAnchor: [24, 52],
  });

const createDestinationIcon = () =>
  L.divIcon({
    className: "custom-map-icon",
    html: `
      <div class="relative flex flex-col items-center">
        <div class="px-2 py-0.5 mb-1 rounded-full bg-indigo-600 text-white text-[10px] font-bold shadow-md whitespace-nowrap border border-white/80">
          Drop
        </div>
        <div class="w-8 h-8 rounded-full bg-indigo-600 text-white flex items-center justify-center shadow-lg border-2 border-white dark:border-zinc-900">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6"/>
          </svg>
        </div>
      </div>
    `,
    iconSize: [48, 52],
    iconAnchor: [24, 52],
  });

const createDriverIcon = (heading: number = 0, isDelivered: boolean = false) => {
  const flipBike = heading > 180 && heading < 360 ? "scaleX(-1)" : "";
  return L.divIcon({
    className: "custom-map-driver-icon",
    html: `
      <div class="relative flex items-center justify-center">
        ${
          !isDelivered
            ? `<div class="absolute w-14 h-14 rounded-full bg-emerald-500/20 animate-ping"></div>
               <div class="absolute w-11 h-11 rounded-full bg-emerald-500/30"></div>`
            : ""
        }
        <div class="relative w-10 h-10 rounded-full bg-emerald-600 text-white flex items-center justify-center shadow-xl border-2 border-white dark:border-zinc-900" style="transform: ${flipBike}; transition: transform 0.3s ease;">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24">
            <circle cx="18.5" cy="17.5" r="3.5"/>
            <circle cx="5.5" cy="17.5" r="3.5"/>
            <circle cx="15" cy="5" r="1"/>
            <path d="M12 17.5V14l-3-3 4-3 2 3h2"/>
          </svg>
        </div>
      </div>
    `,
    iconSize: [52, 52],
    iconAnchor: [26, 26],
  });
};

export function DeliveryMap({
  pickupLat,
  pickupLng,
  pickupLabel = "Lender Hub",
  deliveryLat,
  deliveryLng,
  deliveryLabel = "Destination",
  currentLat,
  currentLng,
  heading = 0,
  history = [],
  status = "OUT_FOR_DELIVERY",
  className = "h-[420px] w-full",
  onRouteStats,
}: DeliveryMapProps) {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const pickupMarkerRef = useRef<L.Marker | null>(null);
  const destMarkerRef = useRef<L.Marker | null>(null);
  const driverMarkerRef = useRef<L.Marker | null>(null);
  const routeCasingRef = useRef<L.Polyline | null>(null);
  const routePolylineRef = useRef<L.Polyline | null>(null);
  const historyPolylineRef = useRef<L.Polyline | null>(null);
  const hasInitialFitRef = useRef(false);
  const hasFittedRouteRef = useRef(false);
  const lastOsrmFetchRef = useRef<{ lat: number; lng: number; time: number } | null>(null);
  const onRouteStatsRef = useRef(onRouteStats);
  onRouteStatsRef.current = onRouteStats;
  const { theme } = useTheme();

  const isTerminalStatus =
    status === "DELIVERED" || status === "COMPLETED" || status === "CANCELLED";

  const [autoFollow, setAutoFollow] = useState(!isTerminalStatus);
  const [osrmRouteCoords, setOsrmRouteCoords] = useState<[number, number][] | null>(null);
  const [routeStats, setRouteStats] = useState<{ distanceKm: number; durationMin: number } | null>(null);

  // Click-to-load consent state for third-party map embed (Requirement 7)
  const [hasMapConsent, setHasMapConsent] = useState(() => {
    if (typeof window === "undefined") return false;
    return localStorage.getItem("payent:map_embed_consent") === "true";
  });

  const isDarkMode =
    theme === "dark" ||
    ((theme as string) === "system" &&
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);

  // Initialize Leaflet map
  useEffect(() => {
    if (!hasMapConsent) return;
    if (!mapContainerRef.current) return;
    if (mapInstanceRef.current) return;

    const defaultCenter: [number, number] = [
      currentLat ?? deliveryLat ?? pickupLat ?? 17.6868,
      currentLng ?? deliveryLng ?? pickupLng ?? 83.2185,
    ];

    const map = L.map(mapContainerRef.current, {
      center: defaultCenter,
      zoom: 14,
      zoomControl: false,
    });

    const tileUrl = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

    L.tileLayer(tileUrl, {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    const tilePane = map.getPane("tilePane");
    if (tilePane) {
      tilePane.style.filter = isDarkMode
        ? "invert(100%) hue-rotate(180deg) brightness(95%) contrast(90%)"
        : "";
    }

    L.control.zoom({ position: "topright" }).addTo(map);

    // Pause auto-follow when user manually drags the map
    map.on("dragstart", () => {
      setAutoFollow(false);
    });

    mapInstanceRef.current = map;
    hasInitialFitRef.current = false;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
      pickupMarkerRef.current = null;
      destMarkerRef.current = null;
      driverMarkerRef.current = null;
      routeCasingRef.current = null;
      routePolylineRef.current = null;
      historyPolylineRef.current = null;
      hasInitialFitRef.current = false;
      hasFittedRouteRef.current = false;
    };
  }, [hasMapConsent, isDarkMode]);

  // Fetch OSRM driving route from current courier (or pickup) to destination
  useEffect(() => {
    if (!hasMapConsent) return;
    const originLat = currentLat ?? pickupLat;
    const originLng = currentLng ?? pickupLng;
    if (
      originLat == null ||
      originLng == null ||
      deliveryLat == null ||
      deliveryLng == null
    ) {
      setOsrmRouteCoords(null);
      setRouteStats(null);
      onRouteStatsRef.current?.(null);
      return;
    }

    const now = Date.now();
    const last = lastOsrmFetchRef.current;
    if (
      last &&
      now - last.time < 4500 &&
      haversineMeters(last.lat, last.lng, originLat, originLng) < 30
    ) {
      return;
    }

    const controller = new AbortController();
    const straightMeters = haversineMeters(originLat, originLng, deliveryLat, deliveryLng);
    if (straightMeters < 10) {
      const arrivedStats = { distanceKm: 0.1, durationMin: 1 };
      setOsrmRouteCoords(null);
      setRouteStats(arrivedStats);
      onRouteStatsRef.current?.(arrivedStats);
      return;
    }

    lastOsrmFetchRef.current = { lat: originLat, lng: originLng, time: now };

    const applyHaversineFallback = () => {
      const km = Math.max(0.1, Number((straightMeters / 1000).toFixed(1)));
      const mins = Math.max(2, Math.round((km / 25) * 60));
      const fallbackStats = { distanceKm: km, durationMin: mins };
      setRouteStats(fallbackStats);
      onRouteStatsRef.current?.(fallbackStats);
    };

    const url = `https://router.project-osrm.org/route/v1/driving/${originLng},${originLat};${deliveryLng},${deliveryLat}?overview=full&geometries=geojson`;

    fetch(url, { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((json) => {
        const route = json?.routes?.[0];
        const coords = route?.geometry?.coordinates;
        if (Array.isArray(coords) && coords.length > 1) {
          const latLngs: [number, number][] = coords.map(
            ([lng, lat]: [number, number]) => [lat, lng]
          );
          setOsrmRouteCoords(latLngs);
          const distanceKm = Math.max(
            0.1,
            Number(((route.distance || straightMeters) / 1000).toFixed(1))
          );
          const osrmMins = Math.round((route.duration || 0) / 60);
          const urbanBikeMins = Math.max(2, Math.round((distanceKm / 25) * 60));
          const stats = {
            distanceKm,
            durationMin: Math.max(urbanBikeMins, osrmMins),
          };
          setRouteStats(stats);
          onRouteStatsRef.current?.(stats);
        } else {
          applyHaversineFallback();
        }
      })
      .catch(() => {
        applyHaversineFallback();
      });

    return () => controller.abort();
  }, [hasMapConsent, currentLat, currentLng, pickupLat, pickupLng, deliveryLat, deliveryLng]);

  // Update Markers, OSRM Route Polylines, and Auto-Tracking Camera
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;

    const bounds = L.latLngBounds([]);

    // 1. Start Point Marker (always visible so Start -> End route is clear)
    if (pickupLat != null && pickupLng != null) {
      const pickupLatLng: [number, number] = [pickupLat, pickupLng];
      if (pickupMarkerRef.current) {
        pickupMarkerRef.current.setLatLng(pickupLatLng);
      } else {
        const marker = L.marker(pickupLatLng, {
          icon: createPickupIcon(),
        }).addTo(map);
        marker.bindPopup(`<strong>Start Point:</strong> ${pickupLabel}`);
        pickupMarkerRef.current = marker;
      }
      bounds.extend(pickupLatLng);
    } else if (pickupMarkerRef.current) {
      pickupMarkerRef.current.remove();
      pickupMarkerRef.current = null;
    }

    // 2. Delivery Destination Marker (update in place)
    if (deliveryLat != null && deliveryLng != null) {
      const destLatLng: [number, number] = [deliveryLat, deliveryLng];
      if (destMarkerRef.current) {
        destMarkerRef.current.setLatLng(destLatLng);
      } else {
        const marker = L.marker(destLatLng, {
          icon: createDestinationIcon(),
        }).addTo(map);
        marker.bindPopup(`<strong>Delivery:</strong> ${deliveryLabel}`);
        destMarkerRef.current = marker;
      }
      bounds.extend(destLatLng);
    } else if (destMarkerRef.current) {
      destMarkerRef.current.remove();
      destMarkerRef.current = null;
    }

    // 3. Current Courier / Live Bike Marker (smoothly animated toward destination)
    let animFrameId: number | null = null;
    if (currentLat != null && currentLng != null) {
      const driverLatLng: [number, number] = [currentLat, currentLng];
      const isDelivered = isTerminalStatus;

      if (driverMarkerRef.current) {
        const prev = driverMarkerRef.current.getLatLng();
        const marker = driverMarkerRef.current;
        marker.setIcon(createDriverIcon(heading ?? 0, isDelivered));
        const movedMeters = haversineMeters(prev.lat, prev.lng, currentLat, currentLng);
        if (movedMeters > 1 && movedMeters < 15000) {
          const startLat = prev.lat;
          const startLng = prev.lng;
          const startTime = performance.now();
          const durationMs = 900;
          const step = (now: number) => {
            const t = Math.min(1, (now - startTime) / durationMs);
            const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
            marker.setLatLng([
              startLat + (currentLat - startLat) * eased,
              startLng + (currentLng - startLng) * eased,
            ]);
            if (t < 1) {
              animFrameId = requestAnimationFrame(step);
            }
          };
          animFrameId = requestAnimationFrame(step);
        } else {
          marker.setLatLng(driverLatLng);
        }
      } else {
        const marker = L.marker(driverLatLng, {
          icon: createDriverIcon(heading ?? 0, isDelivered),
          zIndexOffset: 1000,
        }).addTo(map);
        marker.bindPopup(`<strong>Live Bike Courier</strong><br>Status: ${status}`);
        driverMarkerRef.current = marker;
      }
      bounds.extend(driverLatLng);
    }

    // 4. Clear any old traveled trail so ONLY the remaining route is shown
    if (historyPolylineRef.current) {
      historyPolylineRef.current.remove();
      historyPolylineRef.current = null;
    }

    // 5. Draw ONLY Remaining OSRM Road Route (Google Maps-style casing + bright blue route)
    const originLat = currentLat ?? pickupLat;
    const originLng = currentLng ?? pickupLng;
    if (
      originLat != null &&
      originLng != null &&
      deliveryLat != null &&
      deliveryLng != null
    ) {
      const routePoints: [number, number][] =
        osrmRouteCoords && osrmRouteCoords.length > 1
          ? osrmRouteCoords
          : [
              [originLat, originLng],
              [deliveryLat, deliveryLng],
            ];

      const isFallbackStraight = !(osrmRouteCoords && osrmRouteCoords.length > 1);

      if (routeCasingRef.current) {
        routeCasingRef.current.setLatLngs(routePoints);
      } else {
        routeCasingRef.current = L.polyline(routePoints, {
          color: "#1e3a8a",
          weight: 10,
          opacity: isFallbackStraight ? 0.25 : 0.75,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(map);
      }
      routeCasingRef.current.setStyle({
        opacity: isFallbackStraight ? 0.25 : 0.75,
      });

      if (routePolylineRef.current) {
        routePolylineRef.current.setLatLngs(routePoints);
        routePolylineRef.current.setStyle({
          dashArray: isFallbackStraight ? "6, 8" : undefined,
          opacity: isFallbackStraight ? 0.85 : 1,
        });
      } else {
        routePolylineRef.current = L.polyline(routePoints, {
          color: "#2563eb",
          weight: 6,
          dashArray: isFallbackStraight ? "6, 8" : undefined,
          opacity: isFallbackStraight ? 0.85 : 1,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(map);
      }

      routePoints.forEach((pt) => bounds.extend(pt));
    }

    // 6. Camera positioning: fitBounds once on initial load, and re-fit once when OSRM route first arrives
    const hasRouteReady = Boolean(osrmRouteCoords && osrmRouteCoords.length > 1);
    if ((!hasInitialFitRef.current || (hasRouteReady && !hasFittedRouteRef.current)) && bounds.isValid()) {
      map.fitBounds(bounds, { padding: [55, 55], maxZoom: 16 });
      hasInitialFitRef.current = true;
      if (hasRouteReady) {
        hasFittedRouteRef.current = true;
      }
    } else if (autoFollow && currentLat != null && currentLng != null) {
      map.panTo([currentLat, currentLng], { animate: true, duration: 0.8 });
    }

    return () => {
      if (animFrameId != null) cancelAnimationFrame(animFrameId);
    };
  }, [
    pickupLat,
    pickupLng,
    deliveryLat,
    deliveryLng,
    currentLat,
    currentLng,
    heading,
    history,
    status,
    pickupLabel,
    deliveryLabel,
    osrmRouteCoords,
    autoFollow,
    isTerminalStatus,
  ]);

  const handleCenterOnDriver = useCallback(() => {
    setAutoFollow(true);
    if (!mapInstanceRef.current) return;
    if (currentLat != null && currentLng != null) {
      mapInstanceRef.current.flyTo([currentLat, currentLng], 15, {
        duration: 1.0,
      });
    }
  }, [currentLat, currentLng]);

  const handleFitAll = useCallback(() => {
    setAutoFollow(false);
    if (!mapInstanceRef.current) return;
    const bounds = L.latLngBounds([]);
    if (pickupLat != null && pickupLng != null)
      bounds.extend([pickupLat, pickupLng]);
    if (deliveryLat != null && deliveryLng != null)
      bounds.extend([deliveryLat, deliveryLng]);
    if (currentLat != null && currentLng != null)
      bounds.extend([currentLat, currentLng]);
    if (osrmRouteCoords && osrmRouteCoords.length > 1) {
      osrmRouteCoords.forEach((pt) => bounds.extend(pt));
    }

    if (bounds.isValid()) {
      mapInstanceRef.current.flyToBounds(bounds, {
        padding: [55, 55],
        duration: 1.0,
      });
    }
  }, [pickupLat, pickupLng, deliveryLat, deliveryLng, currentLat, currentLng]);

  return (
    <div className={`relative overflow-hidden rounded-2xl border border-border bg-card shadow-lg ${className}`}>
      {/* Click-to-Load Privacy Gate for Third-Party Basemap (Requirement 7) */}
      {!hasMapConsent ? (
        <div className="absolute inset-0 z-[500] bg-neutral-100 dark:bg-neutral-900 flex flex-col items-center justify-center p-6 text-center">
          <div className="h-12 w-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center mb-3">
            <Navigation className="h-6 w-6" />
          </div>
          <h4 className="text-sm sm:text-base font-bold text-foreground">
            Interactive Live Delivery Map
          </h4>
          <p className="text-xs text-muted-foreground max-w-sm mt-1 mb-4 leading-relaxed">
            Viewing this live transit route connects your browser to OpenStreetMap tile servers and OSRM routing, subject to their respective privacy policies.
          </p>
          <button
            type="button"
            onClick={() => {
              setHasMapConsent(true);
              if (typeof window !== "undefined") {
                localStorage.setItem("payent:map_embed_consent", "true");
              }
            }}
            className="px-5 py-2.5 rounded-full bg-neutral-950 text-white dark:bg-white dark:text-neutral-950 text-xs font-bold hover:opacity-90 transition-opacity shadow-md cursor-pointer"
          >
            Load Live Map
          </button>
        </div>
      ) : null}

      <div ref={mapContainerRef} className="w-full h-full min-h-[350px] z-0" />

      <div className="absolute bottom-4 right-4 z-[400] flex flex-col gap-2">
        <button
          type="button"
          onClick={handleCenterOnDriver}
          title={autoFollow ? "Auto-Tracking Active" : "Resume Auto-Tracking"}
          className={`p-2.5 rounded-xl border shadow-md backdrop-blur-md transition-all hover:scale-105 active:scale-95 cursor-pointer flex items-center gap-1.5 ${
            autoFollow
              ? "bg-emerald-500 text-white border-emerald-400"
              : "bg-card/90 hover:bg-card border-border text-foreground"
          }`}
        >
          <LocateFixed className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={handleFitAll}
          title="View Full Route"
          className="p-2.5 rounded-xl bg-card/90 hover:bg-card border border-border text-foreground shadow-md backdrop-blur-md transition-all hover:scale-105 active:scale-95 cursor-pointer"
        >
          <Maximize2 className="h-4 w-4 text-primary" />
        </button>
      </div>

      {/* Top-Left Legend & Auto-Track Pill */}
      <div className="absolute top-4 left-4 z-[400] flex flex-col gap-2">
        <div className="bg-card/90 backdrop-blur-md border border-border rounded-xl px-3 py-2 text-xs flex flex-wrap items-center gap-3 shadow-sm">
          <div className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600 inline-block"></span>
            <span className="text-muted-foreground font-medium">Start</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 animate-pulse inline-block"></span>
            <span className="text-foreground font-medium">Live Bike</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-indigo-600 inline-block"></span>
            <span className="text-muted-foreground font-medium">Destination</span>
          </div>
        </div>

        {!isTerminalStatus && (
          <div className="bg-card/90 backdrop-blur-md border border-border rounded-xl px-3 py-1.5 text-xs flex items-center gap-2 shadow-sm w-fit">
            {currentLat == null || currentLng == null ? (
              <span className="inline-flex items-center gap-1.5 font-semibold text-blue-600 dark:text-blue-400">
                <Radio className="h-3 w-3 animate-pulse" />
                Waiting for Courier GPS
              </span>
            ) : (
              <button
                type="button"
                onClick={autoFollow ? () => setAutoFollow(false) : handleCenterOnDriver}
                className={`inline-flex items-center gap-1.5 font-semibold cursor-pointer ${
                  autoFollow ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600 dark:text-amber-400"
                }`}
              >
                <Radio className={`h-3 w-3 ${autoFollow ? "animate-pulse" : ""}`} />
                {autoFollow ? "Auto-Track ON" : "Auto-Track Paused"}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Bottom-Left Real KM & OSRM Route Card */}
      {routeStats && (
        <div className="absolute bottom-4 left-4 z-[400] bg-card/95 backdrop-blur-md border border-border rounded-2xl px-4 py-2.5 shadow-lg flex items-center gap-4">
          <div>
            <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground block">
              Real Distance
            </span>
            <span className="text-base font-extrabold text-foreground">
              {routeStats.distanceKm} km
            </span>
          </div>
          <div className="h-7 w-px bg-border" />
          <div>
            <span className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground block">
              OSRM ETA
            </span>
            <span className="text-base font-extrabold text-emerald-600 dark:text-emerald-400">
              {routeStats.durationMin} min
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
