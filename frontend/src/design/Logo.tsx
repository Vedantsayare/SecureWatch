/** The mark: a watch dial drawn with two hairline arcs and one hand. */
export function Mark({ size = 20 }: { size?: number }) {
  return (
    <svg
      viewBox="0 0 20 20"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      aria-hidden="true"
      className="text-accent"
    >
      <path d="M10 1.8a8.2 8.2 0 1 1-7.1 4.1" />
      <path d="M10 5.6a4.4 4.4 0 0 1 3.8 6.6" />
      <path d="M10 10 5.9 5.9" />
    </svg>
  );
}

export function Wordmark({ large }: { large?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2 text-ink">
      <Mark size={large ? 24 : 18} />
      <span className={large ? "text-title font-semibold" : "text-base font-semibold"}>SecureWatch</span>
    </span>
  );
}
