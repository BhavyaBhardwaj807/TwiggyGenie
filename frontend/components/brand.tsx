import Link from "next/link";
export function Mark({ size = 40 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="currentColor"
      aria-hidden="true"
      className="mark"
    >
      <path d="M3 23Q3 21 6 21H42Q45 21 45 23Q42 40 24 40T3 23M15 41h18q2 4-2 4H17q-4 0-2-4M26 1Q27 11 36 11Q27 13 26 20Q24 13 16 11Q24 11 26 1M12 8q0 6 6 7-6 0-6 6-1-6-6-6 5-1 6-7M39 2q0 4 4 5-4 0-4 5-1-5-5-5 4-1 5-5" />
      <path
        d="M10 26q1 5 7 7"
        stroke="#fff"
        strokeWidth="2.4"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}
export function Brand() {
  return (
    <Link href="/" className="brand">
      <Mark size={36} />
      <span>
        Twiggy <em>Genie</em>
      </span>
    </Link>
  );
}
