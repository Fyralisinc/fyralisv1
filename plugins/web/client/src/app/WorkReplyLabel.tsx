export function SavedReplyLabel() {
  return (
    <span className="saved-reply-label">
      <svg
        aria-hidden="true"
        width="15"
        height="15"
        viewBox="0 0 16 16"
        fill="none"
      >
        <circle cx="8" cy="8" r="6.5" stroke="currentColor" />
        <path
          d="m4.8 8 2 2L11.3 6"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      Reply saved
    </span>
  );
}
