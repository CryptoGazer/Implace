import { useMemo } from "react";

import { qrSvgPath } from "@/lib/qr";

/** A QR code drawn in the page (src/lib/qr.ts): no library and no service sees the link. */
export function QrCode({ text, size = 200, label }: { text: string; size?: number; label: string }) {
  const { path, size: modules } = useMemo(() => qrSvgPath(text), [text]);
  return (
    <svg
      className="memo-qr"
      viewBox={`0 0 ${modules} ${modules}`}
      width={size}
      height={size}
      role="img"
      aria-label={label}
      shapeRendering="crispEdges"
    >
      <rect width={modules} height={modules} fill="#fff" />
      <path d={path} fill="currentColor" />
    </svg>
  );
}
