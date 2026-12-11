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
  refresh:
    "M20 7v5h-5M4 17v-5h5M5.1 8a7.5 7.5 0 0 1 12.5-3L20 8m-1.1 8a7.5 7.5 0 0 1-12.5 3L4 16",
  stop: "M7 7h10v10H7z",
  check: "m5 12 4 4L19 6",
  plus: "M12 5v14M5 12h14",
  menu: "M4 6h16M4 12h16M4 18h16",
  inbox: "M4 5h16l2 10v4H2v-4L4 5Zm-2 10h7l1 2h4l1-2h7",
  collections:
    "M3 6h18v12H3zM7 9h.01M17 15h.01M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z",
  orders: "M4 7l8-4 8 4v10l-8 4-8-4V7Zm0 0 8 4 8-4m-8 4v10",
  lost_sales: "M4 4v16h16M7 8l5 4 3-2 5 6m-4 0h4v-4",
  dispatch:
    "M3 6h11v10H3zm11 4h4l3 3v3h-7m-6 2a2 2 0 1 0 0 .01m10-.01a2 2 0 1 0 0 .01",
  management: "M4 9h16v11H4zm5 0V5h6v4M4 13h16m-9-1h2v3h-2z",
  daily: "M5 4h14v16H5zm4 5h6m-6 4h6m-6 4h3",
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
