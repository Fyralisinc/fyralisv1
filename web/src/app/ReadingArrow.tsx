export function ReadingArrow({
  direction = "external",
}: {
  direction?: "back" | "external" | "down";
}) {
  return (
    <svg
      className="reading-arrow"
      viewBox="0 0 24 24"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d={
          direction === "back"
            ? "M19 12H5m6-6-6 6 6 6"
            : direction === "down"
              ? "M12 5v14m-6-6 6 6 6-6"
              : "M6 18 18 6M7 6h11v11"
        }
      />
    </svg>
  );
}
