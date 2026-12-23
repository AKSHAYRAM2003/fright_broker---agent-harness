"use client";

import type { ReactNode } from "react";
import { LogOut, Menu, MessageSquarePlus } from "lucide-react";
import type { Me } from "@/lib/api";
import { Badge, Button } from "./ui";

export function DashboardHeader({
  me,
  practice,
  stop,
  onMenu,
  onSimulate,
  onSignOut,
}: {
  me?: Me;
  practice?: boolean;
  stop?: ReactNode;
  onMenu: () => void;
  onSimulate: () => void;
  onSignOut: () => void;
}) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[#e7e5e4] bg-white px-3 sm:px-5">
      <div className="flex min-w-0 items-center gap-2">
        <button type="button" onClick={onMenu} aria-label="Open menu" className="p-1.5 text-[#44403c] md:hidden">
          <Menu className="h-5 w-5" />
        </button>
        <span className="truncate text-sm font-bold text-[#18181b]">{me?.business}</span>
        {practice && <Badge tone="amber">Practice agent</Badge>}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {stop}
        <Button onClick={onSimulate}>
          <MessageSquarePlus className="h-4 w-4" />
          <span className="hidden sm:inline">Send a test message</span>
          <span className="sm:hidden">Test</span>
        </Button>
        {me && (
          <span className="hidden text-right text-[12px] leading-tight lg:block">
            <span className="block font-semibold text-[#18181b]">{me.name}</span>
            <span className="block text-[#57534e]">{me.role === "owner" ? "Owner" : "Dispatcher"}</span>
          </span>
        )}
        <Button kind="quiet" onClick={onSignOut} aria-label="Sign out" title="Sign out" className="px-2">
          <LogOut className="h-4 w-4" />
        </Button>
      </div>
    </header>
  );
}
