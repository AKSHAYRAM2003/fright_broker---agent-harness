"use client";

import React from "react";

interface DashboardHeaderProps {
  onOpenSimulator?: () => void;
  onOpenIngest?: () => void;
  onOpenMobileSidebar?: () => void;
  isSidebarCollapsed?: boolean;
}

export const DashboardHeader: React.FC<DashboardHeaderProps> = ({
  onOpenSimulator,
  onOpenIngest,
  onOpenMobileSidebar,
}) => {
  return (
    <header className="w-full h-14 bg-white border-b border-[#e7e5e4] px-3 sm:px-5 lg:px-6 flex items-center justify-between gap-2 sm:gap-3 shrink-0 z-30 select-none shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
      {/* Left: Mobile Drawer Trigger + Search Bar */}
      <div className="flex items-center gap-1.5 sm:gap-2 flex-1 min-w-0 max-w-md lg:max-w-lg">
        {/* Mobile menu trigger: visible only on <md */}
        <button
          onClick={onOpenMobileSidebar}
          type="button"
          aria-label="Open navigation sidebar"
          className="md:hidden p-1.5 -ml-1 rounded-xl text-[#44403c] hover:text-[#18181b] hover:bg-[#f5f4f0] transition-colors shrink-0"
        >
          <span className="material-symbols-outlined text-xl">menu</span>
        </button>

        {/* Global Search Bar */}
        <div className="relative flex-1 min-w-0 flex items-center">
          <span className="material-symbols-outlined absolute left-3 text-[#78716c] pointer-events-none text-base">
            search
          </span>
          <input
            type="text"
            placeholder="Search by Load ID, City, Transporter..."
            className="w-full bg-[#f7f6f2] hover:bg-[#f1efe9] focus:bg-white border border-[#e7e5e4] focus:border-[#be3420] text-[#18181b] placeholder:text-[#a8a29e] pl-9 pr-10 sm:pr-12 py-1.5 sm:py-2 rounded-xl font-sans text-xs focus:outline-none transition-colors shadow-2xs"
          />
          <div className="absolute right-2.5 hidden sm:flex items-center px-1.5 py-0.5 bg-white border border-[#e7e5e4] rounded text-[#71717a] font-sans text-[10px] font-medium shadow-2xs pointer-events-none">
            ⌘K
          </div>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
        {/* Inbound Shipper Load Ingestion Button */}
        <button
          onClick={onOpenIngest}
          type="button"
          className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-xl bg-white hover:bg-[#f7f6f4] text-[#18181b] font-sans text-xs font-semibold transition-all shadow-2xs hover:shadow-xs active:scale-[0.98] border border-[#d6d3cd] hover:border-[#a8a29e]"
        >
          <span className="material-symbols-outlined text-base text-[#be3420]">add_box</span>
          <span className="hidden sm:inline">+ Ingest Load</span>
        </button>

        {/* Simulator Launcher Button (Hidden on tablet/laptop to preserve clean whitespace) */}
        <button
          onClick={onOpenSimulator}
          type="button"
          className="hidden xl:inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-[#e7e5e4] hover:bg-[#f5f4f0] text-[#18181b] font-sans text-xs font-medium transition-colors shadow-2xs hover:shadow-xs active:scale-[0.98]"
        >
          <span className="material-symbols-outlined text-base text-[#4f46e5]">terminal</span>
          <span>Simulator</span>
        </button>

        {/* Tenant Selector Dropdown (Hidden on mobile) */}
        <button
          type="button"
          className="hidden md:flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 sm:py-2 rounded-xl bg-white border border-[#e7e5e4] hover:bg-[#f5f4f0] text-[#18181b] transition-colors shadow-2xs"
        >
          <span className="material-symbols-outlined text-base text-[#d97706]">domain</span>
          <span className="font-sans text-xs text-[#18181b] font-medium max-w-[110px] lg:max-w-[160px] truncate">
            Sharma Logistics
          </span>
          <span className="material-symbols-outlined text-sm text-[#a1a1aa]">expand_more</span>
        </button>

        {/* Notifications Icon with Badge */}
        <button
          type="button"
          aria-label="Notifications"
          className="relative p-2 rounded-xl bg-white border border-[#e7e5e4] hover:bg-[#f5f4f0] text-[#52525b] transition-colors shadow-2xs"
        >
          <span className="material-symbols-outlined text-base">notifications</span>
          <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-[#be3420] text-white font-sans text-[9px] font-bold">
            3
          </span>
        </button>

        {/* User Profile Avatar */}
        <div className="relative flex items-center pl-0.5">
          <div className="relative flex items-center justify-center w-8 h-8 rounded-full bg-[#f5f4f0] border border-[#e7e5e4] font-sans text-xs font-bold text-[#18181b]">
            AR
            <span className="absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full bg-[#047857] border-2 border-white"></span>
          </div>
        </div>
      </div>
    </header>
  );
};
