import { cn } from "@/lib/utils";

/**
 * The mark: an N drawn as a small research network. Three findings are joined; the fourth, in gold, lies beyond the frame.
 * Lines and nodes take the text colour, so the mark works on light and dark. Files for use elsewhere are in public/brand.
 */
function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden className={cn("size-8", className)}>
      <path d="M8 25V9l15 16V9.5" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="8" cy="25" r="3.5" fill="currentColor" />
      <circle cx="8" cy="9" r="3.5" fill="currentColor" />
      <circle cx="23" cy="25" r="3.5" fill="currentColor" />
      <circle cx="25" cy="6.5" r="4.5" fill="var(--brand-gold)" />
    </svg>
  );
}

function Logo({
  className,
  markClassName,
  tagline = false,
}: {
  className?: string;
  markClassName?: string;
  tagline?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-heading text-xl font-bold tracking-tight", className)}>
      <LogoMark className={cn("size-7", markClassName)} />
      <span>
        NexScholar
        {tagline ? (
          <span className="block font-sans text-xs font-medium tracking-normal opacity-80">
            Research Beyond Limits.
          </span>
        ) : null}
      </span>
    </span>
  );
}

export { Logo, LogoMark };
