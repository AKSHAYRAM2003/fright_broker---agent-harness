import Link from "next/link";
import { Logo } from "@/components/Logo";

const POINTS = [
  "Nothing is booked and no price is promised without your approval.",
  "Every price is checked against the message it came from.",
  "Every decision is saved with the name of who made it.",
];

/** The side panel on wide screens. */
export const AuthShowcase = ({ mode }: { mode: "login" | "signup" }) => (
  <div className="auth-showcase-panel">
    <div className="p-10 lg:p-12">
      <Link href="/" aria-label="HappyFreight home">
        <Logo />
      </Link>
    </div>
    <div className="px-10 lg:px-12">
      <p className="max-w-[12ch] text-[clamp(2.25rem,4vw,3.75rem)] font-extrabold leading-[0.98] tracking-[-0.045em]">
        {mode === "login" ? "The gate opens when you say so." : "It chases the rates. You approve the booking."}
      </p>
      <ul className="mt-8 max-w-[44ch] space-y-3 text-[15px] leading-relaxed">
        {POINTS.map((point) => (
          <li key={point}>{point}</li>
        ))}
      </ul>
    </div>
    <div className="gate-stripes mt-10 h-9 border-y-[6px] border-white" aria-hidden="true" />
  </div>
);
