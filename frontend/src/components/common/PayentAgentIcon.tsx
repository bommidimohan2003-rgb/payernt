import React from "react";

export interface PayentAgentIconProps {
  size?: number | string;
  className?: string;
  showAccent?: boolean;
  alt?: string;
  color?: string;
}

/**
 * paYent Cloud-Into-Message AI Agent Symbol
 * - Distinct 3-lobe fluffy cloud silhouette with speech bubble chat pointer
 * - Zero background box/circle (pure standalone vector glyph)
 * - Three conversational message dots inside the cloud
 * - Vibrant emerald live node accent (#10B981)
 * - Generously padded in 24x24 viewBox with 0% clipping
 */
export function PayentAgentIcon({
  size,
  className = "",
  showAccent = true,
  alt = "Payent AI Agent",
  color,
}: PayentAgentIconProps) {
  const hasDimensionClass = /\b(w-|h-)\S+/.test(className);
  const effectiveSize = size !== undefined ? size : (hasDimensionClass ? undefined : 24);
  const pixelSize = typeof effectiveSize === "number" ? `${effectiveSize}px` : effectiveSize;

  return (
    <svg
      width={pixelSize}
      height={pixelSize}
      viewBox="0 0 24 24"
      fill="none"
      overflow="visible"
      xmlns="http://www.w3.org/2000/svg"
      className={`shrink-0 select-none overflow-visible ${className}`}
      role="img"
      aria-label={alt}
    >
      {/* Cloud into Message Speech Bubble Contour - Zero Clipping Geometry */}
      <path
        d="M 17.5 16.5 H 9 L 4.5 20.2 L 6.8 16.5 C 4.0 15.5 3.8 11.0 7.8 9.8 C 8.8 3.8 15.2 3.8 16.2 9.8 C 20.2 11.0 20.0 15.5 17.5 16.5 Z"
        stroke={color || "currentColor"}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="currentColor"
        fillOpacity="0.2"
      />

      {/* 3 Conversational Message Dots inside the Cloud Belly */}
      <circle cx="8.5" cy="12.5" r="1.3" fill={color || "currentColor"} />
      <circle cx="12" cy="12.5" r="1.3" fill={color || "currentColor"} />
      <circle
        cx="15.5"
        cy="12.5"
        r="1.3"
        fill={showAccent ? "#10B981" : (color || "currentColor")}
      />
    </svg>
  );
}

export default PayentAgentIcon;
