import React, { useEffect, useRef, useState, useContext } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import {
  Heart,
  MapPin,
  Package,
  ShoppingBag,
  ShoppingCart,
  Loader2,
} from "lucide-react";
import { useWishlist } from "@/hooks/useWishlist";
import { useAuth } from "@/hooks/useAuth";
import { CartContext } from "@/hooks/useCart";
import { toast } from "sonner";
import type { Product } from "@/types";
import { cn } from "@/lib/utils";
import { formatProductLocation, isProductAvailable } from "@/utils/formatters";

export interface RentalProductCardProps {
  product: Product;
  className?: string;
  priority?: boolean;
  variant?: "default" | "compact" | "explore" | "portrait";
}

function getProductBrand(product: Product): string {
  if (product.brand && product.brand.trim()) return product.brand.trim();
  const title = product.title || product.name || "";
  const firstWord = title.trim().split(/\s+/)[0];
  const knownBrands = [
    "Sony",
    "Apple",
    "Canon",
    "DJI",
    "RED",
    "Fujifilm",
    "Nikon",
    "Blackmagic",
    "Rode",
    "GoPro",
    "Panasonic",
    "Sennheiser",
    "MacBook",
    "Dell",
    "HP",
    "Lenovo",
    "Asus",
    "Bose",
    "Shure",
  ];
  const matched = knownBrands.find(
    (b) => b.toLowerCase() === firstWord.toLowerCase(),
  );
  if (matched) return matched;
  if (product.category) {
    return product.category.charAt(0).toUpperCase() + product.category.slice(1);
  }
  return "Tech Gear";
}

export function RentalProductCard({
  product,
  className,
  priority = false,
  variant = "default",
}: RentalProductCardProps) {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { has, toggle } = useWishlist();
  const productId = String(product.id);
  const isWishlisted = has(productId);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const imgContainerRef = useRef<HTMLDivElement | null>(null);
  const [isInView, setIsInView] = useState(priority);
  const [imageLoaded, setImageLoaded] = useState(false);
  const [imageError, setImageError] = useState(false);
  const isCompact = variant === "compact";
  const isExplore = variant === "explore";
  const isPortrait = variant === "portrait";

  const cartCtx = useContext(CartContext);
  const cartItems = cartCtx?.cartItems || [];
  const addToCart = cartCtx?.addToCart;

  const [isAddingToCart, setIsAddingToCart] = useState(false);

  const isInCart = cartItems.some(
    (it) => it.product_id === productId || String(it.id) === productId,
  );

  const price = Number(product.daily_rate || product.price || 0);
  const title = product.title || product.name || "Rental Product";
  const location = formatProductLocation(product);
  const isAvailable = isProductAvailable(product);
  const rawImageUrl =
    product.image || (Array.isArray(product.images) && product.images[0]) || "";
  const imageUrl = typeof rawImageUrl === "string" ? rawImageUrl.trim() : "";
  const showFallbackPlaceholder = !imageUrl || imageError;

  const handleCartClick = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();

    // 1. Auth check: if logged out, redirect to login preserving intended path
    if (!user) {
      toast.info("Please log in to add items to your rental cart.", {
        action: {
          label: "Log In",
          onClick: () => {
            const currentPath =
              typeof window !== "undefined"
                ? window.location.pathname + window.location.search
                : "/explore";
            navigate({
              to: "/login",
              search: { redirect: currentPath } as Record<string, string>,
            });
          },
        },
      });
      return;
    }

    // 2. Prevent repeated rapid clicks from creating duplicate requests
    if (isAddingToCart) return;

    // 3. Duplicate check: prevent duplicate cart entries for same product
    if (isInCart) {
      toast.info(`${title} is already in your cart.`, {
        action: {
          label: "View Cart",
          onClick: () => navigate({ to: "/cart" }),
        },
      });
      return;
    }

    // 4. Add to cart using live backend API
    if (addToCart) {
      setIsAddingToCart(true);
      try {
        const ok = await addToCart(productId);
        if (ok) {
          toast.success(`Added ${title} to your rental cart!`, {
            action: {
              label: "View Cart",
              onClick: () => navigate({ to: "/cart" }),
            },
          });
        }
      } catch (err: unknown) {
        const errObj = err as { message?: string };
        toast.error(errObj?.message || "Failed to add to cart.");
      } finally {
        setIsAddingToCart(false);
      }
    } else {
      navigate({ to: "/product/$id", params: { id: productId } });
    }
  };

  useEffect(() => {
    if (priority || isInView) return;
    const node = imgContainerRef.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      setIsInView(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setIsInView(true);
          observer.disconnect();
        }
      },
      { rootMargin: "80px 0px", threshold: 0.05 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [priority, isInView]);

  useEffect(() => {
    setImageError(false);
    if (!isInView || !imageUrl) {
      setImageLoaded(false);
      return;
    }
    const img = imgRef.current;
    if (img && img.complete) {
      if (img.naturalWidth > 0) {
        setImageLoaded(true);
      } else {
        setImageError(true);
        setImageLoaded(true);
      }
    } else {
      setImageLoaded(false);
    }
  }, [imageUrl, isInView]);

  const handleWishlistToggle = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();

    if (!user) {
      toast.error("Please log in to add items to your wishlist", {
        action: {
          label: "Log In",
          onClick: () => navigate({ to: "/login" }),
        },
      });
      return;
    }

    const nextState = !isWishlisted;
    const succeeded = await toggle(productId);
    if (!succeeded) {
      toast.error("Failed to update wishlist. Please try again.");
      return;
    }
    if (nextState) {
      toast.success("Added to Wishlist");
    } else {
      toast.info("Removed from Wishlist");
    }
  };

  // =========================================================================
  // PORTRAIT VARIANT: Compact Height + Image Reaching Available Space
  // Exact 1:1 Match to Sneaker Reference Image:
  // - Outer dark shell with thick border frame (rounded-[24px] sm:rounded-[26px], p-1.5 sm:p-2)
  // - Inner white image panel with ALL 4 CORNERS ROUNDED (rounded-[18px] sm:rounded-[20px])
  // - Product photography fills the panel (w-full h-full object-contain, p-1.5 sm:p-2)
  // - Top-right dark circular wishlist button with white outline heart (44x44 hitbox)
  // - Clean: NO status pill / NO tags cluttering the image
  // - Bottom info panel: White bold title, muted grey brand
  // - Bottom action row: Prominent daily price (₹... /day), white squircle Rent button with custom bag+arrow icon
  // =========================================================================
  if (isPortrait) {
    const brand = getProductBrand(product);
    const shortDescription =
      (product.description && product.description.trim()) ||
      `${brand} equipment ready for daily and flexible rental.`;
    return (
      <article
        data-testid={`portrait-product-card-${productId}`}
        className={cn(
          "group relative flex flex-col w-[200px] sm:w-[216px] md:w-[228px] rounded-2xl border border-neutral-200/80 dark:border-neutral-800/80 bg-white/75 dark:bg-[#1E1E1E]/75 backdrop-blur-sm overflow-hidden select-none shrink-0 snap-start shadow-xs hover:shadow-md hover:border-neutral-300 dark:hover:border-neutral-700 transition-[box-shadow,border-color] duration-200 cursor-pointer",
          className,
        )}
      >
        <Link
          to="/product/$id"
          params={{ id: productId }}
          preload="intent"
          className="flex flex-col h-full w-full focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white rounded-2xl"
          aria-label={`View details for ${title}`}
        >
          {/* Top Image Panel */}
          <div
            ref={imgContainerRef}
            className="relative w-full h-[132px] sm:h-[144px] bg-neutral-100 dark:bg-[#262626] flex items-center justify-center overflow-hidden shrink-0"
          >
            {showFallbackPlaceholder ? (
              <div className="flex flex-col items-center justify-center gap-1 text-neutral-400">
                <Package className="h-7 w-7 stroke-[1.75]" aria-hidden="true" />
                <span className="text-[10px] font-medium leading-none">
                  No photo
                </span>
              </div>
            ) : (
              <img
                ref={imgRef}
                src={isInView ? imageUrl : undefined}
                alt={title}
                loading={priority ? "eager" : "lazy"}
                decoding="async"
                onLoad={() => setImageLoaded(true)}
                onError={() => {
                  if (!isInView) return;
                  setImageError(true);
                  setImageLoaded(true);
                }}
                className={cn(
                  "w-full h-full object-cover object-center transition-[opacity,transform] duration-500 ease-out group-hover:scale-105",
                  imageLoaded ? "opacity-100 scale-100" : "opacity-0 scale-[0.98]",
                )}
              />
            )}
          </div>

          {/* Overlapping Rounded Info Sheet (subtle translucent glass over image edge) */}
          <div className="relative -mt-5 rounded-t-2xl bg-white/82 dark:bg-[#1E1E1E]/82 backdrop-blur-md border-t border-white/60 dark:border-white/10 px-3 pt-2.5 pb-3 flex-1 flex flex-col justify-between text-left">
            <div>
              <h3 className="text-[13px] sm:text-sm font-bold text-neutral-950 dark:text-white truncate leading-snug">
                {title}
              </h3>

              {/* Two small bordered metadata tags */}
              <div className="mt-1 flex items-center gap-1 flex-wrap">
                <span className="px-1.5 py-0.5 rounded-md border border-neutral-300/80 dark:border-neutral-700/80 text-[9px] font-medium text-neutral-700 dark:text-neutral-300 uppercase tracking-wide truncate max-w-[90px]">
                  {brand}
                </span>
                <span className="px-1.5 py-0.5 rounded-md border border-neutral-300/80 dark:border-neutral-700/80 text-[9px] font-medium text-neutral-700 dark:text-neutral-300 uppercase tracking-wide truncate max-w-[100px]">
                  {location || (isAvailable ? "Available" : "Booked")}
                </span>
              </div>

              {/* Short 2-line description */}
              <p className="mt-1.5 text-[11px] text-neutral-500 dark:text-neutral-400 line-clamp-2 leading-snug">
                {shortDescription}
              </p>
            </div>

            {/* Bottom Row: PRICE label + value on left, Add to cart button on right */}
            <div className="mt-2.5 pt-0.5 flex items-end justify-between gap-2">
              <div className="min-w-0 tabular-nums">
                <span className="block text-[8px] font-semibold uppercase tracking-wider text-neutral-400 dark:text-neutral-500">
                  Price
                </span>
                <div className="flex items-baseline gap-0.5 mt-0.5">
                  <span className="text-sm sm:text-[15px] font-extrabold text-neutral-950 dark:text-white tracking-tight leading-none">
                    ₹{price.toLocaleString("en-IN")}
                  </span>
                  <span className="text-[9px] text-neutral-500 dark:text-neutral-400 font-medium">
                    /day
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={handleCartClick}
                disabled={isAddingToCart}
                aria-label={
                  isInCart
                    ? `${title} is in your cart - View Cart`
                    : `Add ${title} to rental cart`
                }
                className="px-3 py-1.5 rounded-lg bg-neutral-950 hover:bg-neutral-800 dark:bg-white dark:hover:bg-neutral-200 text-white dark:text-neutral-950 text-[11px] font-semibold inline-flex items-center justify-center gap-1 transition-colors cursor-pointer shadow-xs focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white shrink-0 disabled:opacity-75"
              >
                {isAddingToCart ? (
                  <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                ) : (
                  <span>{isInCart ? "In Cart" : "Add to cart"}</span>
                )}
              </button>
            </div>
          </div>
        </Link>

        {/* Wishlist Button: Elevated circle at Top-Right of inner light panel (44x44px interaction hitbox) */}
        <button
          type="button"
          onClick={handleWishlistToggle}
          aria-pressed={isWishlisted}
          aria-label={
            isWishlisted
              ? `Remove ${title} from wishlist`
              : `Add ${title} to wishlist`
          }
          className="group/wish absolute top-2 right-2 sm:top-2.5 sm:right-2.5 z-20 flex h-11 w-11 min-h-[44px] min-w-[44px] items-center justify-center rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 cursor-pointer"
        >
          <span
            aria-hidden="true"
            className={cn(
              "flex h-7 w-7 sm:h-7.5 sm:w-7.5 items-center justify-center rounded-full transition-colors shadow-sm",
              isWishlisted
                ? "bg-[#1E1E1E] text-white"
                : "bg-[#1E1E1E]/90 hover:bg-[#1E1E1E] text-white",
            )}
          >
            <Heart
              className={cn(
                "h-3.5 w-3.5 sm:h-4 sm:w-4 transition-colors stroke-[2]",
                isWishlisted ? "fill-white text-white" : "text-white",
              )}
              aria-hidden="true"
            />
          </span>
        </button>
      </article>
    );
  }

  // =========================================================================
  // STANDARD OVERLAY VARIANTS: default, compact, explore (Browse & Other Pages)
  // Preserved for Phase 1-4 Test Parity & Multi-Page Consistency
  // =========================================================================
  return (
    <article
      className={cn(
        "group relative bg-neutral-100 dark:bg-[#1E1E1E] border border-neutral-200/90 dark:border-neutral-700/80 hover:border-neutral-400 dark:hover:border-neutral-500 transition-colors duration-200 shadow-xs overflow-hidden select-none",
        isCompact || isExplore ? "rounded-xl sm:rounded-2xl" : "rounded-2xl",
        className,
      )}
    >
      <Link
        to="/product/$id"
        params={{ id: productId }}
        preload="intent"
        className={cn(
          "relative flex w-full flex-col justify-end overflow-hidden focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white",
          isExplore
            ? "aspect-square rounded-xl sm:rounded-2xl"
            : isCompact
              ? "aspect-[5/4] sm:aspect-[3/2] rounded-xl"
              : "aspect-[4/3] rounded-2xl",
        )}
        aria-label={`View details for ${title}`}
      >
        {/* Static neutral backdrop while image loads */}
        {!imageLoaded && !showFallbackPlaceholder && (
          <div ref={imgContainerRef} className="absolute inset-0 bg-neutral-200/80 dark:bg-[#262626]" />
        )}

        {showFallbackPlaceholder ? (
          <div
            className={cn(
              "absolute inset-x-0 flex flex-col items-center justify-center gap-0.5 text-neutral-600 dark:text-neutral-400",
              isExplore
                ? "top-8 bottom-[46%]"
                : "top-8 bottom-[58%] sm:bottom-[50%]",
            )}
          >
            <Package
              className={cn(
                "stroke-[1.75]",
                isCompact ? "h-5 w-5 sm:h-6 sm:w-6" : "h-6 w-6",
              )}
              aria-hidden="true"
            />
            <span className="text-[10px] sm:text-xs font-medium leading-none">
              No photo
            </span>
          </div>
        ) : (
          <img
            ref={imgRef}
            src={isInView ? imageUrl : undefined}
            alt={title}
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            onLoad={() => setImageLoaded(true)}
            onError={() => {
              if (!isInView) return;
              setImageError(true);
              setImageLoaded(true);
            }}
            className={cn(
              "absolute inset-0 h-full w-full object-cover object-center transition-[opacity,transform] duration-500 ease-out",
              imageLoaded ? "opacity-100 scale-100" : "opacity-0 scale-[0.98]",
            )}
          />
        )}

        {/* Genuine Availability Status Pill */}
        <div
          aria-label={`Status: ${isAvailable ? "Available" : "Unavailable"}`}
          className={cn(
            "pointer-events-none absolute z-10 inline-flex items-center gap-1.5 rounded-full backdrop-blur-md border shadow-xs font-medium leading-none tracking-tight",
            isExplore
              ? "top-2 left-2 px-2 py-0.5 text-[9px] sm:text-[10px]"
              : "top-2 left-2 px-2 py-0.5 sm:px-2.5 sm:py-1 text-[10px] sm:text-[11px]",
            isAvailable
              ? "bg-neutral-950/75 text-white border-white/15"
              : "bg-neutral-950/85 text-neutral-300 border-white/15",
          )}
        >
          <span
            className={cn(
              "h-1.5 w-1.5 rounded-full shrink-0",
              isAvailable ? "bg-emerald-400" : "bg-rose-400",
            )}
            aria-hidden="true"
          />
          <span>{isAvailable ? "Available" : "Unavailable"}</span>
        </div>

        {/* Overlaid Product Information (Strictly NO fake ratings, discounts, or condition badges) */}
        {isExplore ? (
          <div className="relative z-10 w-full bg-gradient-to-t from-black/92 via-black/72 to-transparent px-2.5 pt-8 pb-2 sm:px-3 sm:pt-9 sm:pb-2.5 flex flex-col gap-0.5">
            <h3 className="text-xs sm:text-[13px] font-semibold text-white line-clamp-1 break-words leading-snug drop-shadow-[0_1px_1px_rgba(0,0,0,0.65)] group-hover:text-neutral-200 transition-colors">
              {title}
            </h3>

            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] text-white/90 min-w-0">
              <MapPin
                className="h-2.5 w-2.5 sm:h-3 sm:w-3 shrink-0 stroke-[1.75]"
                aria-hidden="true"
              />
              <span className="truncate">{location}</span>
            </div>

            <div className="flex items-end justify-between gap-1.5 pt-0.5">
              <div className="flex items-baseline gap-0.5 font-sans tabular-nums whitespace-nowrap text-white">
                <span className="text-xs sm:text-[13px] font-semibold">
                  ₹{price.toLocaleString("en-IN")}
                </span>
                <span className="text-[9px] sm:text-[10px] font-normal text-white/80">
                  /day
                </span>
              </div>

              {/* Cart Symbol on Bottom-Right */}
              <button
                type="button"
                onClick={handleCartClick}
                disabled={isAddingToCart}
                aria-label={
                  isInCart
                    ? `${title} is in your cart - View Cart`
                    : `Add ${title} to rental cart`
                }
                className="h-7 w-7 sm:h-7.5 sm:w-7.5 rounded-full sm:rounded-[10px] bg-white hover:bg-neutral-100 active:scale-95 text-neutral-950 flex items-center justify-center transition-all cursor-pointer shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-white shrink-0 disabled:opacity-75"
              >
                {isAddingToCart ? (
                  <Loader2
                    className="h-3.5 w-3.5 animate-spin text-neutral-950"
                    aria-hidden="true"
                  />
                ) : (
                  <ShoppingCart
                    className="h-3.5 w-3.5 stroke-[2] text-neutral-950"
                    aria-hidden="true"
                  />
                )}
              </button>
            </div>
          </div>
        ) : isCompact ? (
          <div className="relative z-10 w-full bg-gradient-to-t from-black/92 via-black/72 to-transparent px-2.5 pt-7 pb-2 sm:px-3 sm:pt-9 sm:pb-2.5 flex flex-col gap-0.5">
            <h3 className="text-xs sm:text-[13px] font-semibold text-white line-clamp-1 sm:line-clamp-2 break-words leading-snug drop-shadow-[0_1px_1px_rgba(0,0,0,0.65)] group-hover:text-neutral-200 transition-colors">
              {title}
            </h3>

            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] text-white/85 min-w-0">
              <MapPin
                className="h-3 w-3 shrink-0 stroke-[1.75]"
                aria-hidden="true"
              />
              <span className="truncate">{location}</span>
            </div>

            <div className="flex items-baseline gap-0.5 font-sans tabular-nums whitespace-nowrap pt-0.5">
              <span className="text-xs sm:text-sm font-semibold text-white">
                ₹{price.toLocaleString("en-IN")}
              </span>
              <span className="text-[10px] sm:text-[11px] font-normal text-white/80">
                /day
              </span>
            </div>
          </div>
        ) : (
          <div className="relative z-10 w-full bg-gradient-to-t from-black/92 via-black/72 to-transparent px-2.5 pt-8 pb-2 sm:px-3 sm:pt-10 sm:pb-2.5 flex flex-col gap-0.5">
            <h3 className="text-xs sm:text-sm font-semibold text-white line-clamp-1 leading-snug drop-shadow-[0_1px_1px_rgba(0,0,0,0.65)] group-hover:text-neutral-200 transition-colors">
              {title}
            </h3>

            <div className="flex items-center justify-between gap-2 min-w-0 pt-0.5">
              <div className="flex items-center gap-1 text-[11px] sm:text-xs text-white/85 min-w-0">
                <MapPin
                  className="h-3 w-3 sm:h-3.5 sm:w-3.5 shrink-0 stroke-[1.75]"
                  aria-hidden="true"
                />
                <span className="truncate">{location}</span>
              </div>

              <div className="flex items-baseline gap-1 font-sans tabular-nums whitespace-nowrap shrink-0 text-white">
                <span className="hidden sm:inline text-[11px] text-white/75 font-medium">
                  Daily Rental ·
                </span>
                <span className="text-xs sm:text-sm font-semibold">
                  ₹{price.toLocaleString("en-IN")}
                </span>
                <span className="text-[10px] sm:text-[11px] font-normal text-white/80">
                  / day
                </span>
              </div>
            </div>
          </div>
        )}
      </Link>

      {/* Wishlist Button (Heart) - 44x44px hit target across mobile & desktop */}
      {isCompact || isExplore ? (
        <button
          type="button"
          onClick={handleWishlistToggle}
          aria-pressed={isWishlisted}
          aria-label={
            isWishlisted
              ? `Remove ${title} from wishlist`
              : `Add ${title} to wishlist`
          }
          className="group/wish absolute top-0.5 right-0.5 sm:top-1 sm:right-1 z-20 flex h-11 w-11 min-h-[44px] min-w-[44px] items-center justify-center rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white cursor-pointer"
        >
          <span
            aria-hidden="true"
            className="flex h-7 w-7 sm:h-8 sm:w-8 items-center justify-center rounded-full bg-white/95 dark:bg-[#1E1E1E]/95 backdrop-blur-md border border-neutral-200/90 dark:border-neutral-700/80 text-neutral-800 dark:text-neutral-200 group-hover/wish:border-neutral-400 dark:group-hover/wish:border-neutral-500 group-hover/wish:text-neutral-950 dark:group-hover/wish:text-white transition-colors shadow-xs"
          >
            <Heart
              className={cn(
                "h-3.5 w-3.5 sm:h-4 sm:w-4 transition-colors stroke-[1.75]",
                isWishlisted
                  ? "fill-neutral-950 dark:fill-white text-neutral-950 dark:text-white"
                  : "text-neutral-700 dark:text-neutral-300",
              )}
              aria-hidden="true"
            />
          </span>
        </button>
      ) : (
        <button
          type="button"
          onClick={handleWishlistToggle}
          aria-pressed={isWishlisted}
          aria-label={
            isWishlisted
              ? `Remove ${title} from wishlist`
              : `Add ${title} to wishlist`
          }
          className="group/wish absolute top-1 right-1 sm:top-1.5 sm:right-1.5 z-20 flex h-11 w-11 min-h-[44px] min-w-[44px] items-center justify-center rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-neutral-950 dark:focus-visible:ring-white cursor-pointer"
        >
          <span
            aria-hidden="true"
            className="flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-white/95 dark:bg-[#1E1E1E]/95 backdrop-blur-md border border-neutral-200/90 dark:border-neutral-700/80 text-neutral-800 dark:text-neutral-200 group-hover/wish:border-neutral-400 dark:group-hover/wish:border-neutral-500 group-hover/wish:text-neutral-950 dark:group-hover/wish:text-white transition-colors shadow-xs"
          >
            <Heart
              className={cn(
                "h-4 w-4 transition-colors stroke-[1.75]",
                isWishlisted
                  ? "fill-neutral-950 dark:fill-white text-neutral-950 dark:text-white"
                  : "text-neutral-700 dark:text-neutral-300",
              )}
              aria-hidden="true"
            />
          </span>
        </button>
      )}
    </article>
  );
}

export function RentalProductCardSkeleton({
  variant = "default",
}: {
  variant?: "default" | "compact" | "explore" | "portrait";
}) {
  if (variant === "portrait") {
    return (
      <div className="w-[200px] sm:w-[216px] md:w-[228px] rounded-2xl border border-neutral-200/80 dark:border-neutral-800/80 bg-white/75 dark:bg-[#1E1E1E]/75 overflow-hidden shadow-xs flex flex-col shrink-0 snap-start select-none">
        <div className="w-full h-[132px] sm:h-[144px] bg-neutral-200/80 dark:bg-neutral-800/80 shrink-0" />
        <div className="relative -mt-5 rounded-t-2xl bg-white/82 dark:bg-[#1E1E1E]/82 px-3 pt-2.5 pb-3 space-y-2">
          <div className="h-3.5 w-3/4 rounded-md bg-neutral-200 dark:bg-neutral-700/70" />
          <div className="flex gap-1">
            <div className="h-3.5 w-12 rounded-md bg-neutral-200/80 dark:bg-neutral-700/60" />
            <div className="h-3.5 w-14 rounded-md bg-neutral-200/80 dark:bg-neutral-700/60" />
          </div>
          <div className="h-6 w-full rounded-md bg-neutral-100 dark:bg-neutral-800/60" />
          <div className="flex items-end justify-between gap-2 pt-0.5">
            <div className="h-5 w-14 rounded-md bg-neutral-200 dark:bg-neutral-700/70" />
            <div className="h-7 w-20 rounded-lg bg-neutral-200 dark:bg-neutral-700/70" />
          </div>
        </div>
      </div>
    );
  }

  if (variant === "explore") {
    return (
      <div className="relative w-full aspect-square rounded-xl sm:rounded-2xl bg-neutral-100/90 dark:bg-[#1E1E1E] border border-neutral-200/90 dark:border-neutral-700/80 overflow-hidden shadow-xs flex flex-col justify-end px-2.5 pb-2 sm:px-3 sm:pb-2.5 gap-1 animate-shimmer select-none">
        <div className="h-3.5 w-3/4 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
        <div className="h-2.5 w-1/2 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
        <div className="flex items-center justify-between gap-1.5 pt-0.5">
          <div className="h-3.5 w-16 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
          <div className="h-7 w-7 sm:h-7.5 sm:w-7.5 rounded-full sm:rounded-[10px] bg-neutral-200/90 dark:bg-[#282828]" />
        </div>
      </div>
    );
  }

  if (variant === "compact") {
    return (
      <div className="relative w-full aspect-[5/4] sm:aspect-[3/2] rounded-xl bg-neutral-100/90 dark:bg-[#1E1E1E] border border-neutral-200/90 dark:border-neutral-700/80 overflow-hidden shadow-xs flex flex-col justify-end px-2.5 pb-2 sm:px-3 sm:pb-2.5 gap-1.5 animate-shimmer select-none">
        <div className="h-3.5 w-3/4 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
        <div className="flex items-center justify-between gap-2">
          <div className="h-3 w-1/2 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
          <div className="h-3.5 w-16 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
        </div>
      </div>
    );
  }

  return (
    <div className="relative w-full aspect-[4/3] rounded-2xl bg-neutral-100/90 dark:bg-[#1E1E1E] border border-neutral-200/90 dark:border-neutral-700/80 overflow-hidden shadow-xs flex flex-col justify-end px-3 pb-2.5 gap-1.5 animate-shimmer select-none">
      <div className="h-4 w-3/4 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
      <div className="flex items-center justify-between gap-2">
        <div className="h-3 w-1/3 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
        <div className="h-3.5 w-20 rounded-md bg-neutral-200/90 dark:bg-[#282828]" />
      </div>
    </div>
  );
}
