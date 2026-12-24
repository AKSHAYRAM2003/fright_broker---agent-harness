"use client";

import Link from "next/link";
import { ChartNoAxesColumn, Inbox, MessageSquareText, PanelLeft, Settings2, Truck, X } from "lucide-react";
import { LogoMark } from "@/components/Logo";

export type View = "loads" | "messages" | "transporters" | "analytics" | "settings";

export const VIEWS: { id: View; label: string; icon: typeof Inbox }[] = [
  { id: "loads", label: "Loads", icon: Inbox },
  { id: "messages", label: "Messages", icon: MessageSquareText },
  { id: "transporters", label: "Transporters", icon: Truck },
  { id: "analytics", label: "Analytics", icon: ChartNoAxesColumn },
  { id: "settings", label: "Team and rules", icon: Settings2 },
];

export function DashboardSidebar({
  view,
  counts,
  collapsed,
  open,
  onView,
  onCollapse,
  onClose,
}: {
  view: View;
  counts: Partial<Record<View, number>>;
  collapsed: boolean;
  open: boolean;
  onView: (v: View) => void;
  onCollapse: () => void;
  onClose: () => void;
}) {
  const small = collapsed && !open;
  return (
    <>
      {open && <div onClick={onClose} aria-hidden="true" className="fixed inset-0 z-40 bg-black/50 md:hidden" />}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-60 flex-col border-r border-[#e7e5e4] bg-white transition-[width,translate,visibility] duration-200 ${open ? "" : "max-md:invisible max-md:-translate-x-full"} ${small ? "md:w-[68px]" : ""}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[#e7e5e4] px-4">
          <Link href="/" className="flex items-center gap-2.5" aria-label="HappyFreight home">
            <LogoMark className="h-7 w-7 shrink-0" />
            {!small && <span className="text-[15px] font-extrabold tracking-tight text-[#18181b]">HappyFreight</span>}
          </Link>
          <button type="button" onClick={onClose} aria-label="Close menu" className="p-1.5 text-[#57534e] md:hidden">
            <X className="h-4 w-4" />
          </button>
        </div>
        <nav className="flex flex-1 flex-col gap-1 p-3" aria-label="Main">
          {VIEWS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              title={label}
              aria-label={counts[id] ? `${label}, ${counts[id]} need you` : label}
              aria-current={view === id ? "page" : undefined}
              onClick={() => onView(id)}
              className={`relative flex min-h-10 items-center gap-3 rounded-lg px-3 text-[13px] transition-colors ${small ? "justify-center" : ""} ${
                view === id ? "bg-[#fef2f0] font-bold text-[#991b1b]" : "font-medium text-[#44403c] hover:bg-[#f7f6f2]"
              }`}
            >
              <Icon className="h-[18px] w-[18px] shrink-0" />
              {!small && <span className="flex-1 text-left">{label}</span>}
              {!!counts[id] && (
                <span
                  className={`flex h-5 min-w-5 items-center justify-center rounded-full bg-[#be3420] px-1.5 text-[11px] font-bold text-white ${small ? "absolute right-1 top-0.5 scale-90" : ""}`}
                >
                  {counts[id]}
                </span>
              )}
            </button>
          ))}
        </nav>
        <button
          type="button"
          onClick={onCollapse}
          aria-label={collapsed ? "Widen the menu" : "Narrow the menu"}
          className={`m-3 hidden min-h-9 items-center gap-3 rounded-lg px-3 text-[13px] text-[#57534e] hover:bg-[#f7f6f2] md:flex ${small ? "justify-center" : ""}`}
        >
          <PanelLeft className="h-[18px] w-[18px]" />
          {!small && "Narrow the menu"}
        </button>
      </aside>
    </>
  );
}
