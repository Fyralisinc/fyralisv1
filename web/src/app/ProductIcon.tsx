import type { CSSProperties } from "react";

const paths = {
  home: "m4 10 8-6 8 6v9a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z",
  goals: "M16 4H5v16M5 5h13l-3 4 3 4H5",
  updates: "M5 5h14v14H5zM9 9h6M9 13h6M9 17h3",
  chat: "M7 18H4V5h16v11H9l-4 4v-4M8 9h8M8 12h5",
  close: "m6 6 12 12M18 6 6 18",
  back: "M19 12H5m6-6-6 6 6 6",
  forward: "M5 12h14m-6-6 6 6-6 6",
  chevron: "m6 9 6 6 6-6",
  external: "m6 18 12-12M7 6h11v11",
  history: "M4 6v5h5M4 11a8 8 0 1 1 2 7M12 7v5l3 2",
  document: "M14 3H6v18h12V7l-4-4v5h4M9 12h6M9 16h6",
  send: "M12 19V5m-6 6 6-6 6 6",
  stop: "M7 7h10v10H7z",
  check: "m5 12 4 4L19 6",
} as const;

/** One optical grid and stroke for all task controls. Labels carry meaning. */
export function ProductIcon({
  name,
  size = 18,
  className = "",
}: {
  name: keyof typeof paths;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      className={`product-icon ${className}`}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      style={{ "--icon-size": `${size}px` } as CSSProperties}
    >
      <path d={paths[name]} />
    </svg>
  );
}

/** The existing F identity, drawn rather than dependent on a fallback typeface. */
export function FyralisMark({ size = 22 }: { size?: number }) {
  return (
    <svg
      className="fyralis-mark"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M6 4h13v2H8.5v5H17v2H8.5v7H6z" />
    </svg>
  );
}
