// Two gate posts and a raised barrier, read as an H. --logo-bar sets the barrier colour.
export const LogoMark = ({ className = "" }: { className?: string }) => (
  <svg viewBox="0 0 32 32" className={className} aria-hidden="true" focusable="false">
    <path fill="currentColor" d="M3 3h7v26H3zM22 3h7v26h-7z" />
    <path fill="var(--logo-bar, #be3420)" d="M10 16.5 22 9.5v6L10 22.5z" />
  </svg>
);

export const Logo = ({ className = "" }: { className?: string }) => (
  <span className={`inline-flex items-center gap-2.5 text-[18px] font-extrabold tracking-[-0.03em] ${className}`}>
    <LogoMark className="h-6 w-6 shrink-0" />
    HappyFreight
  </span>
);
