"use client";

import { type ReactNode, useEffect, useRef } from "react";
import type { Me } from "@/lib/api";
import { Badge } from "./ui";

const square = "rounded-xl bg-white border border-[#e7e5e4] hover:bg-[#f5f4f0] transition-colors shadow-2xs";
const Icon = ({ name, className = "" }: { name: string; className?: string }) => (
  <span aria-hidden="true" className={`material-symbols-outlined text-base ${className}`}>
    {name}
  </span>
);

export function DashboardHeader({
  me,
  practice,
  stop,
  waiting,
  find,
  onFind,
  onMenu,
  onSimulate,
  onWaiting,
  onSignOut,
}: {
  me?: Me;
  practice?: boolean;
  stop?: ReactNode;
  waiting: number;
  find: string;
  onFind: (text: string) => void;
  onMenu: () => void;
  /** Only while WhatsApp is simulated. */
  onSimulate?: () => void;
  onWaiting: () => void;
  onSignOut: () => void;
}) {
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        box.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const initials = me?.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();

  return (
    <header className="w-full h-14 bg-white border-b border-[#e7e5e4] px-3 sm:px-5! lg:px-6! flex items-center justify-between gap-2 sm:gap-3! shrink-0 z-30 shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
      <div className="flex items-center gap-1.5 sm:gap-2! flex-1 min-w-0 max-w-md lg:max-w-lg!">
        <button onClick={onMenu} type="button" aria-label="Open menu" className="md:hidden! p-1.5 -ml-1 rounded-xl text-[#44403c] hover:text-[#18181b] hover:bg-[#f5f4f0] transition-colors shrink-0">
          <Icon name="menu" className="text-xl" />
        </button>
        <div className="relative flex-1 min-w-0 flex items-center">
          <Icon name="search" className="absolute left-3 text-[#78716c] pointer-events-none" />
          <input
            ref={box}
            type="search"
            value={find}
            onChange={(e) => onFind(e.target.value)}
            aria-label="Search loads"
            placeholder="Search by Load ID, City, Transporter..."
            className="w-full bg-[#f7f6f2] hover:bg-[#f1efe9] focus:bg-white border border-[#e7e5e4] focus:border-[#be3420] text-[#18181b] placeholder:text-[#78716c] pl-9 pr-3 lg:pr-12! py-1.5 sm:py-2! rounded-xl font-sans text-xs focus:outline-none transition-colors shadow-2xs"
          />
          <kbd className="absolute right-2.5 hidden lg:flex! items-center px-1.5 py-0.5 bg-white border border-[#e7e5e4] rounded text-[#71717a] font-sans text-[10px] font-medium shadow-2xs pointer-events-none">⌘K</kbd>
        </div>
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2! shrink-0">
        {practice && (
          <span className="hidden xl:inline!">
            <Badge tone="amber">Practice agent</Badge>
          </span>
        )}
        {stop}
        {onSimulate && (
          <button
            onClick={onSimulate}
            type="button"
            title="Pretend that a shipper or a transporter wrote to you"
            aria-label="Send a test message"
            className="inline-flex items-center gap-1.5 px-2.5 sm:px-3! py-1.5 sm:py-2! rounded-xl bg-white hover:bg-[#f7f6f4] text-[#18181b] font-sans text-xs font-semibold transition-all shadow-2xs active:scale-[0.98] border border-[#d6d3cd] hover:border-[#a8a29e]"
          >
            <Icon name="add_box" className="text-[#be3420]" />
            <span className="hidden sm:inline!">Test message</span>
          </button>
        )}
        <span className="hidden lg:flex! items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-[#e7e5e4] shadow-2xs">
          <Icon name="domain" className="text-[#d97706]" />
          <span className="font-sans text-xs text-[#18181b] font-medium max-w-[160px] truncate">{me?.business}</span>
        </span>
        <button type="button" onClick={onWaiting} aria-label={waiting ? `${waiting} waiting for you` : "Nothing is waiting for you"} title="Waiting for you" className={`relative flex p-2 text-[#52525b] ${square}`}>
          <Icon name="notifications" />
          {waiting > 0 && <span className="absolute -top-1 -right-1 flex h-4 min-w-4 px-0.5 items-center justify-center rounded-full bg-[#be3420] text-white font-sans text-[9px] font-bold">{waiting}</span>}
        </button>
        {me && (
          <span title={`${me.name}, ${me.role}`} className="hidden sm:flex! items-center justify-center w-8 h-8 rounded-full bg-[#f5f4f0] border border-[#e7e5e4] font-sans text-xs font-bold text-[#18181b]">
            {initials}
          </span>
        )}
        <button type="button" onClick={onSignOut} aria-label="Sign out" title="Sign out" className={`flex p-2 text-[#52525b] ${square}`}>
          <Icon name="logout" />
        </button>
      </div>
    </header>
  );
}
