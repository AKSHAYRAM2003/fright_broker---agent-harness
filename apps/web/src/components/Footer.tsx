import React from "react";
import Link from "next/link";

const COLUMNS = [
  { title: "Product", links: [["How it works", "/#platform-diagram"], ["Safety", "/#platform"], ["Corridors", "/#case-studies"], ["Freight types", "/#verticals"]] },
  { title: "Your account", links: [["Sign in", "/login"], ["Create an account", "/signup"], ["Console", "/dashboard"]] },
  { title: "Connect", links: [["Book a demo", "/#hero-agent"]] },
];
const PROMISES = ["YOU APPROVE EVERY PRICE", "NOBODY IS BOOKED WITHOUT YOU", "YOUR DATA IS YOURS TO DELETE"];

function FooterLink({ label, href }: { label: string; href: string }) {
  return (
    <Link className="group relative inline-flex w-fit text-[13px] no-underline transition-colors hover:text-hr-ink-strong text-hr-ink-2" href={href}>
      {label}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-1 left-0 h-px w-full origin-right scale-x-0 bg-current transition-transform duration-300 ease-[cubic-bezier(0.33,0,0.15,1)] group-hover:origin-left group-hover:scale-x-100"
      />
    </Link>
  );
}

const heading = "mb-3.5 font-mono text-[10px] uppercase tracking-[0.16em] text-hr-ink-7 hrlight:text-hr-carbon";

export const Footer: React.FC = () => {
  return (
    <footer className="hr-hover-dim overflow-x-clip border-y border-hr-line bg-hr-surface-2 text-hr-ink-4">
      <div className="mx-auto max-w-[1440px] px-5 md:px-12">
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-[1.1fr_1fr_1fr_1fr_1.3fr]">
          <div className="flex items-center justify-center border-b border-hr-line p-10 sm:col-span-2 md:col-span-1 md:border-b-0 md:border-r">
              <svg
                viewBox="0 0 40 40"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                role="img"
                aria-label="HappyFreight"
                className="h-16 w-auto text-hr-ink-strong md:h-20"
              >
                <path
                  d="M24 0H16V12.0632C15.9663 14.2434 14.1885 16 12.0005 16H0V24H8.68629C10.808 24 12.8429 23.1571 14.3431 21.6569L21.6569 14.3431C23.1571 12.8429 24 10.808 24 8.68629V0Z"
                  fill="currentColor"
                />
                <path
                  d="M16 40H24V27.9368C24.0337 25.7566 25.8115 24 27.9995 24H40V16H31.3137C29.192 16 27.1571 16.8429 25.6569 18.3431L18.3431 25.6569C16.8429 27.1571 16 29.192 16 31.3137V40Z"
                  fill="currentColor"
                />
              </svg>
          </div>
          {COLUMNS.map((column) => (
            <div key={column.title} className="border-b border-hr-line p-6 md:border-b-0 md:border-r md:p-7">
              <div className={heading}>{column.title}</div>
              <div className="flex flex-col gap-[11px] font-body">
                {column.links.map(([label, href]) => (
                  <FooterLink key={label} label={label} href={href} />
                ))}
              </div>
            </div>
          ))}
          <div className="flex flex-col">
            <div className="p-6 md:p-7">
              <span className="mb-4 block h-[5px] w-[5px] bg-hr-rust" aria-hidden="true" />
              <p className="max-w-[22ch] font-body text-[13px] leading-[1.3] text-hr-ink-strong">Freight, handled on WhatsApp.</p>
              <p className="mt-1.5 max-w-[24ch] font-body text-[13px] leading-[1.45] text-hr-ink-3">The agent does the asking. You make the decisions.</p>
            </div>
            <div className="relative p-6 md:p-7">
              <span aria-hidden="true" className="pointer-events-none absolute left-0 top-0 h-px w-[200vw] bg-hr-line" />
              <div className={heading}>Policies</div>
              <FooterLink label="Privacy policy" href="/privacy" />
            </div>
          </div>
        </div>
      </div>
      <div className="border-t border-hr-line">
        <div className="mx-auto flex max-w-[1440px] flex-col gap-4 px-5 py-4 md:flex-row md:items-center md:justify-between md:px-12">
          <div className="font-body text-[11px] tracking-[0.04em] text-hr-ink-4 hrlight:text-hr-carbon">© 2026 HappyFreight</div>
          <div className="flex flex-wrap items-center gap-2">
            {PROMISES.map((p) => (
              <span key={p} className="border border-hr-line px-[11px] py-[5px] font-body text-[10px] tracking-[0.06em] text-[#6f675c] hrlight:text-hr-carbon">
                {p}
              </span>
            ))}
          </div>
        </div>
      </div>
    </footer>
  );
};
