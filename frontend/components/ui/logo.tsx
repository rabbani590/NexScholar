import { cn } from "@/lib/utils";

/** The mark: an N whose diagonal carries on past the frame. Inherits text colour; the stroke that goes beyond is gold. */
function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden className={cn("size-8", className)}>
      <path d="M7 26V8M25 24V6" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      <path d="M7 8l18 16 4 3.6" stroke="var(--gold)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
function Logo({ className, markClassName }: { className?: string; markClassName?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-serif text-xl font-semibold tracking-tight", className)}>
      <LogoMark className={cn("size-7", markClassName)} />
      NexScholar
    </span>
  );
}

export { Logo, LogoMark };
