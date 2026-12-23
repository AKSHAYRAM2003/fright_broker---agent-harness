"use client";

import React, { useState, useMemo } from "react";
import { LoadItem } from "@/types/load";
import { QueueWalkthroughModal } from "@/components/dashboard/QueueWalkthroughModal";
import { NumberRoll } from "@/components/stageshow/NumberRoll";
import {
  CheckCircle2,
  AlertTriangle,
  Clock,
  ArrowRight,
  ArrowLeft,
  X,
  Send,
  MessageSquare,
  ShieldCheck,
  TrendingUp,
  Search,
  HelpCircle,
  Copy,
  DollarSign,
  MapPin,
  Trophy,
  Lightbulb,
  Zap,
} from "lucide-react";

interface ActionQueueSectionProps {
  loads: LoadItem[];
  onApproveLoad: (loadId: string) => void;
  onCounterLoad: (loadId: string, counterAmount: number) => void;
  onSendClarification: (loadId: string) => void;
  onDismissLoad: (loadId: string) => void;
  onOpenIngest?: () => void;
}

export const ActionQueueSection: React.FC<ActionQueueSectionProps> = ({
  loads,
  onApproveLoad,
  onCounterLoad,
  onSendClarification,
  onDismissLoad,
  onOpenIngest,
}) => {
  const [activeFilter, setActiveFilter] = useState<
    "all" | "margin" | "instant" | "dispatching" | "incomplete"
  >("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedLoadId, setSelectedLoadId] = useState<string | null>(null);
  const [mobileDetailOpen, setMobileDetailOpen] = useState(false);
  const [counterOpen, setCounterOpen] = useState(false);
  const [counterAmount, setCounterAmount] = useState<string>("₹46,000");
  const [walkthroughOpen, setWalkthroughOpen] = useState(false);
  const [copiedId, setCopiedId] = useState(false);

  // Filter loads
  const filteredLoads = useMemo(() => {
    return loads.filter((load) => {
      if (activeFilter === "all" && load.status === "DISMISSED") return false;
      if (activeFilter === "margin" && (!load.isMarginFloorAlert || load.status !== "DECISION_REQUIRED")) return false;
      if (activeFilter === "instant" && (load.isMarginFloorAlert || !load.isInstantBookReady || load.status !== "DECISION_REQUIRED")) return false;
      if (activeFilter === "dispatching" && load.status !== "DISPATCHING_RFQS") return false;
      if (activeFilter === "incomplete" && load.status !== "INCOMPLETE") return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        if (
          !load.id.toLowerCase().includes(q) &&
          !load.shipperName.toLowerCase().includes(q) &&
          !load.origin.toLowerCase().includes(q) &&
          !load.destination.toLowerCase().includes(q) &&
          !(load.bestQuote?.carrierName.toLowerCase().includes(q) ?? false)
        ) {
          return false;
        }
      }

      return true;
    });
  }, [loads, activeFilter, searchQuery]);

  const activeSelectedLoad = useMemo(() => {
    if (selectedLoadId) {
      const match = loads.find((l) => l.id === selectedLoadId);
      if (match) return match;
    }
    return filteredLoads[0] || loads[0] || null;
  }, [loads, selectedLoadId, filteredLoads]);

  const counts = useMemo(() => {
    const active = loads.filter((l) => l.status !== "DISMISSED");
    return {
      all: active.length,
      margin: active.filter((l) => l.isMarginFloorAlert && l.status === "DECISION_REQUIRED").length,
      instant: active.filter((l) => l.isInstantBookReady && !l.isMarginFloorAlert && l.status === "DECISION_REQUIRED").length,
      dispatching: active.filter((l) => l.status === "DISPATCHING_RFQS").length,
      incomplete: active.filter((l) => l.status === "INCOMPLETE").length,
    };
  }, [loads]);

  const activeDecisionsCount = counts.margin + counts.instant + counts.incomplete;

  const handleCopyId = (id: string) => {
    navigator.clipboard?.writeText(id);
    setCopiedId(true);
    setTimeout(() => setCopiedId(false), 2000);
  };

  const handleSendCounter = () => {
    if (!activeSelectedLoad) return;
    const num = parseInt(counterAmount.replace(/[^\d]/g, ""), 10) || 46000;
    onCounterLoad(activeSelectedLoad.id, num);
    setCounterOpen(false);
  };

  return (
    <div className="flex flex-col flex-1 min-h-0 w-full overflow-hidden gap-2 sm:gap-2.5">
      {/* ── TOP SECTION BAR (Shrink-0) ────────────────────────────────── */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1 shrink-0">
        <div className="flex items-center gap-2 sm:gap-2.5">
          <span className="relative flex h-2.5 w-2.5">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#be3420] opacity-60" />
            <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-[#be3420]" />
          </span>
          <h2 className="font-sans text-sm sm:text-base text-[#18181b] font-bold tracking-tight">
            AI Action Queue
          </h2>
          <span className="px-2 py-0.5 rounded-full bg-[#fef2f0] text-[#be3420] border border-[#fecaca] font-sans text-[11px] font-bold">
            {activeDecisionsCount} Actions Required
          </span>

          <button
            onClick={onOpenIngest}
            type="button"
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white hover:bg-[#f7f6f4] text-[#18181b] border border-[#d6d3cd] hover:border-[#a8a29e] font-sans text-xs font-semibold shadow-2xs transition-all active:scale-95 ml-1"
          >
            <span className="material-symbols-outlined text-sm text-[#be3420]">add_box</span>
            <span>+ Ingest Indent</span>
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setWalkthroughOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#2563eb] hover:bg-[#1d4ed8] text-white font-sans text-xs font-bold transition-all active:scale-95 shadow-2xs"
          >
            <span className="material-symbols-outlined text-sm">play_circle</span>
            <span>Watch AI Workflow</span>
          </button>
        </div>
      </div>

      {/* ── MASTER-DETAIL WORKSPACE: Fills 100% remaining height ──────── */}
      <div className="queue-master-detail-row">
        {/* ============================================================= */}
        {/* LEFT COLUMN: Master List of Cards                             */}
        {/* ============================================================= */}
        <div
          className={`queue-left-list-col ${
            mobileDetailOpen ? "queue-mobile-hide-when-detail-open" : ""
          }`}
        >
          {/* Filter Pills (Shrink-0) */}
          <div className="flex items-center gap-1 bg-[#eae7e1]/80 p-1 rounded-xl border border-[#dfdbd5] font-sans text-xs overflow-x-auto no-scrollbar shrink-0">
            {[
              { key: "all", label: `All (${counts.all})`, activeText: "text-[#18181b]", activeBorder: "border-black/[0.08]" },
              { key: "margin", label: "Breaches", count: counts.margin, activeText: "text-[#be3420]", activeBorder: "border-[#fecaca]" },
              { key: "instant", label: "Instant", count: counts.instant, activeText: "text-[#047857]", activeBorder: "border-[#a7f3d0]" },
              { key: "dispatching", label: `Bids (${counts.dispatching})`, activeText: "text-[#2563eb]", activeBorder: "border-[#bfdbfe]" },
              { key: "incomplete", label: "Incomplete", count: counts.incomplete, activeText: "text-[#b45309]", activeBorder: "border-[#fde68a]" },
            ].map((tab) => (
              <button
                key={tab.key}
                onClick={() => setActiveFilter(tab.key as typeof activeFilter)}
                type="button"
                className={`px-2 py-1 rounded-lg transition-all shrink-0 flex items-center gap-1 font-medium ${
                  activeFilter === tab.key
                    ? `bg-white ${tab.activeText} font-bold shadow-2xs border ${tab.activeBorder}`
                    : "text-[#78716c] hover:text-[#070707] border border-transparent"
                }`}
              >
                <span>{tab.label}</span>
                {"count" in tab && (tab.count ?? 0) > 0 && (
                  <span className="w-4 h-4 rounded-full bg-current/10 text-[10px] font-bold flex items-center justify-center">
                    {tab.count}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Quick Search in Queue (Shrink-0) */}
          <div className="relative flex items-center shrink-0">
            <Search className="w-3.5 h-3.5 absolute left-3 text-[#78716c] pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter by ID, city, or carrier..."
              className="w-full bg-white border border-[#dfdbd5] pl-8 pr-7 py-1.5 rounded-xl text-xs font-sans text-on-surface placeholder:text-[#a8a29e] focus:outline-none focus:border-primary transition-colors"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2 text-[#78716c] hover:text-[#070707] text-xs p-1"
              >
                ✕
              </button>
            )}
          </div>

          {/* Small Cards Independent Scroll Area */}
          <div className="flex-1 min-h-0 overflow-y-auto queue-scroll-area flex flex-col gap-2 pr-1 pb-2">
            {filteredLoads.length === 0 ? (
              <div className="bg-white border border-[#dfdbd5] rounded-xl p-6 text-center flex flex-col items-center justify-center gap-2">
                <span className="material-symbols-outlined text-2xl text-[#a8a29e]">inbox</span>
                <p className="text-xs text-[#78716c] font-sans font-medium">No loads match this filter</p>
                <button
                  type="button"
                  onClick={() => {
                    setActiveFilter("all");
                    setSearchQuery("");
                  }}
                  className="text-xs text-primary font-semibold hover:underline"
                >
                  Reset filters
                </button>
              </div>
            ) : (
              filteredLoads.map((load) => {
                const isSelected = activeSelectedLoad?.id === load.id;
                const isMarginAlert = load.isMarginFloorAlert && load.status === "DECISION_REQUIRED";
                const isInstantReady = load.isInstantBookReady && load.status === "DECISION_REQUIRED";
                const isBooked = load.status === "BOOKED";
                const isIncomplete = load.status === "INCOMPLETE";
                const isDispatching = load.status === "DISPATCHING_RFQS";

                const isNegativeMargin = (load.netMarginInr ?? 0) < 0;
                const marginDeltaStr = isNegativeMargin
                  ? `-₹${Math.abs(load.netMarginInr || 0).toLocaleString("en-IN")}`
                  : `+₹${(load.netMarginInr || 0).toLocaleString("en-IN")}`;
                const marginPct = load.netMarginPct ? ` (${load.netMarginPct.toFixed(1)}%)` : "";

                const accentColor = isMarginAlert
                  ? "#be3420"
                  : isInstantReady || isBooked
                  ? "#047857"
                  : isIncomplete
                  ? "#b45309"
                  : "#2563eb";

                return (
                  <article
                    key={load.id}
                    onClick={() => {
                      setSelectedLoadId(load.id);
                      setMobileDetailOpen(true);
                    }}
                    className={`relative rounded-xl p-3 cursor-pointer transition-all border text-left flex gap-2.5 items-start ${
                      isSelected
                        ? "bg-white shadow-xs ring-2 ring-black/5"
                        : "bg-white/80 hover:bg-white border-[#dfdbd5] hover:border-[#a8a29e] shadow-2xs"
                    }`}
                    style={
                      isSelected
                        ? { borderColor: accentColor, borderLeftWidth: "4px" }
                        : {}
                    }
                  >
                    {/* Radio Button Selector */}
                    <div
                      className="mt-0.5 w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0 transition-all"
                      style={{ borderColor: isSelected ? accentColor : "#d1d5db" }}
                    >
                      {isSelected && (
                        <div
                          className="w-2 h-2 rounded-full"
                          style={{ backgroundColor: accentColor }}
                        />
                      )}
                    </div>

                    {/* Content */}
                    <div className="flex-1 min-w-0 flex flex-col gap-1.5">
                      {/* Row 1: ID + Status Pill */}
                      <div className="flex items-center justify-between gap-1.5">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="font-sans text-xs font-bold text-[#070707] truncate">
                            {load.id}
                          </span>
                          <span className="text-[10px] text-[#78716c] font-medium truncate">
                            • {load.shipperName.split("(")[0].trim()}
                          </span>
                        </div>

                        {isMarginAlert && (
                          <span className="px-1.5 py-0.5 rounded-full bg-[#fef2f0] text-[#be3420] border border-[#fecaca] text-[10px] font-bold shrink-0">
                            Floor Alert
                          </span>
                        )}
                        {isInstantReady && (
                          <span className="px-1.5 py-0.5 rounded-full bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] text-[10px] font-bold shrink-0">
                            1-Click Ready
                          </span>
                        )}
                        {isIncomplete && (
                          <span className="px-1.5 py-0.5 rounded-full bg-[#fef3c7] text-[#b45309] border border-[#fde68a] text-[10px] font-bold shrink-0">
                            Incomplete
                          </span>
                        )}
                        {isDispatching && (
                          <span className="px-1.5 py-0.5 rounded-full bg-[#eff6ff] text-[#2563eb] border border-[#bfdbfe] text-[10px] font-bold shrink-0 animate-pulse">
                            Awaiting Quotes
                          </span>
                        )}
                        {isBooked && (
                          <span className="px-1.5 py-0.5 rounded-full bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] text-[10px] font-bold shrink-0">
                            Booked
                          </span>
                        )}
                      </div>

                      {/* Row 2: Route + Distance */}
                      <div className="flex items-center justify-between text-xs text-[#070707]">
                        <div className="flex items-center gap-1.5 font-medium truncate">
                          <span>{load.origin.split("(")[0].trim()}</span>
                          <ArrowRight className="w-3 h-3 text-[#78716c] shrink-0" />
                          <span>{load.destination.split("(")[0].trim()}</span>
                        </div>

                        <div className="flex items-center gap-1 text-[11px] text-[#78716c] shrink-0 ml-1">
                          <MapPin className="w-3 h-3 text-[#9ca3af]" />
                          <span>{load.distanceKm.split(" ")[0]} km</span>
                        </div>
                      </div>

                      {/* Row 3: Cargo & Margin Snippet */}
                      <div className="flex items-center justify-between text-[11px] pt-1 border-t border-[#f5f4f0] text-[#78716c]">
                        <span className="truncate">
                          {load.weightTonnes ? `${load.weightTonnes} MT` : "Payload TBD"} •{" "}
                          {load.vehicleDisplay.split("(")[0].trim()}
                        </span>

                        {isMarginAlert && (
                          <span className="text-[#be3420] font-bold shrink-0 ml-1">
                            ₹{load.bestQuote?.quoteInr.toLocaleString("en-IN")} ({marginDeltaStr})
                          </span>
                        )}
                        {isInstantReady && (
                          <span className="text-[#047857] font-bold shrink-0 ml-1">
                            +₹{load.netMarginInr?.toLocaleString("en-IN")}{marginPct}
                          </span>
                        )}
                        {isIncomplete && (
                          <span className="text-[#b45309] font-medium shrink-0 ml-1">
                            Action Needed
                          </span>
                        )}
                        {isDispatching && (
                          <span className="text-[#2563eb] font-medium shrink-0 ml-1">
                            {load.matchedCarriers.length} Carriers
                          </span>
                        )}
                        {isBooked && (
                          <span className="text-[#047857] font-bold shrink-0 ml-1">
                            LR #{load.bookedDetails?.lrNumber.slice(-4)}
                          </span>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </div>

        {/* ============================================================= */}
        {/* RIGHT COLUMN: Full Detail Panel with Independent Scroll       */}
        {/* ============================================================= */}
        <div
          className={`queue-right-detail-col queue-scroll-area ${
            mobileDetailOpen
              ? "queue-mobile-show-when-detail-open animate-slideInRight"
              : "queue-mobile-hidden-default"
          }`}
        >
          {/* Mobile-Only (<md) Top Navigation Bar (Close / Back to Queue) */}
          <div className="md:hidden flex items-center justify-between bg-white border border-[#dfdbd5] px-3.5 py-2.5 rounded-xl shadow-xs sticky top-0 z-20 backdrop-blur shrink-0 mb-2">
            <button
              type="button"
              onClick={() => setMobileDetailOpen(false)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#f7f6f4] hover:bg-[#eae7e1] text-[#18181b] border border-[#dfdbd5] text-xs font-bold active:scale-95 transition-all shadow-2xs"
            >
              <ArrowLeft className="w-3.5 h-3.5 text-primary" />
              <span>← Back to Queue</span>
            </button>

            <span className="font-sans text-xs font-bold text-[#070707] truncate max-w-[130px]">
              {activeSelectedLoad?.id}
            </span>

            <button
              type="button"
              onClick={() => setMobileDetailOpen(false)}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#f7f6f4] hover:bg-[#eae7e1] text-[#78716c] hover:text-[#070707] border border-[#dfdbd5] text-xs font-semibold"
              title="Close Details"
            >
              <X className="w-3.5 h-3.5" />
              <span>Close</span>
            </button>
          </div>

          {activeSelectedLoad ? (
            <div className="flex flex-col gap-3 pb-3">
              {/* 1. Detail Card Top Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                <div className="flex flex-wrap items-center gap-2">
                  {/* Status Indicator */}
                  {activeSelectedLoad.isMarginFloorAlert && activeSelectedLoad.status === "DECISION_REQUIRED" && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 bg-[#fef2f0] text-[#be3420] border border-[#fecaca] rounded-full text-[11px] font-bold uppercase tracking-wider">
                      <span className="h-1.5 w-1.5 rounded-full bg-[#be3420] animate-ping" />
                      Critical Margin Floor Alert
                    </span>
                  )}
                  {activeSelectedLoad.isInstantBookReady && activeSelectedLoad.status === "DECISION_REQUIRED" && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] rounded-full text-[11px] font-bold uppercase tracking-wider">
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#047857]" />
                      1-Click Fast-Track Ready
                    </span>
                  )}
                  {activeSelectedLoad.status === "DISPATCHING_RFQS" && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 bg-[#eff6ff] text-[#2563eb] border border-[#bfdbfe] rounded-full text-[11px] font-bold uppercase tracking-wider animate-pulse">
                      <span className="h-1.5 w-1.5 rounded-full bg-[#2563eb] animate-ping" />
                      Broadcasting RFQs • Awaiting Bids
                    </span>
                  )}
                  {activeSelectedLoad.status === "INCOMPLETE" && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 bg-[#fef3c7] text-[#b45309] border border-[#fde68a] rounded-full text-[11px] font-bold uppercase tracking-wider">
                      <HelpCircle className="w-3.5 h-3.5 text-[#b45309]" />
                      Incomplete Indent
                    </span>
                  )}
                  {activeSelectedLoad.status === "BOOKED" && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] rounded-full text-[11px] font-bold uppercase tracking-wider">
                      <ShieldCheck className="w-3.5 h-3.5 text-[#047857]" />
                      Trip Confirmed • FSM: Locked
                    </span>
                  )}

                  <span className="text-sm font-bold text-[#070707]">
                    {activeSelectedLoad.id}
                  </span>

                  <button
                    type="button"
                    onClick={() => handleCopyId(activeSelectedLoad.id)}
                    className="p-1 text-[#78716c] hover:text-[#070707] rounded"
                    title="Copy Load ID"
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                  {copiedId && (
                    <span className="text-[10px] text-[#047857] font-semibold">Copied!</span>
                  )}

                  <span className="px-2 py-0.5 rounded-lg bg-white text-[#78716c] text-[11px] font-medium border border-[#dfdbd5]">
                    {activeSelectedLoad.shipperName}
                  </span>
                </div>

                <div className="flex items-center gap-1 text-xs font-bold text-primary">
                  <Clock className="w-3.5 h-3.5" />
                  <span>{activeSelectedLoad.slaRemaining || "SLA: 08:00 remaining"}</span>
                </div>
              </div>

              {/* 2. Corridor Route Block with Distance Truck Icon */}
              <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 sm:p-4 shadow-2xs">
                <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3">
                  <div className="flex flex-1 items-center gap-2 sm:gap-3 min-w-0">
                    {/* Origin */}
                    <div className="flex flex-col min-w-0">
                      <span className="text-[9px] text-[#78716c] font-bold uppercase tracking-widest mb-0.5">
                        Origin Hub
                      </span>
                      <span className="text-xs sm:text-sm font-bold text-[#070707] leading-tight truncate">
                        {activeSelectedLoad.origin.split("(")[0].trim()}
                      </span>
                      {activeSelectedLoad.origin.includes("(") && (
                        <span className="text-[10px] sm:text-[11px] text-[#78716c] truncate">
                          ({activeSelectedLoad.origin.split("(")[1]?.replace(")", "")})
                        </span>
                      )}
                      <span className="text-[10px] text-[#a8a29e] truncate">{activeSelectedLoad.originHub}</span>
                    </div>

                    {/* Corridor Distance Track with TRUCK ICON */}
                    <div className="flex-1 flex flex-col items-center gap-0.5 px-1 sm:px-2 min-w-[75px] max-w-[140px]">
                      <span className="text-xs font-bold text-primary tracking-tight">
                        {activeSelectedLoad.distanceKm}
                      </span>
                      <div className="flex items-center gap-1 text-primary my-0.5 w-full justify-center">
                        <span className="h-0.5 flex-1 max-w-[32px] bg-primary/30" />
                        <span className="material-symbols-outlined text-base">local_shipping</span>
                        <span className="h-0.5 flex-1 max-w-[32px] bg-primary/30" />
                      </div>
                      <span className="text-[10px] text-[#78716c] font-medium text-center truncate w-full">
                        {activeSelectedLoad.corridor}
                      </span>
                    </div>

                    {/* Destination */}
                    <div className="flex flex-col min-w-0">
                      <span className="text-[9px] text-[#78716c] font-bold uppercase tracking-widest mb-0.5">
                        Destination Hub
                      </span>
                      <span className="text-xs sm:text-sm font-bold text-[#070707] leading-tight truncate">
                        {activeSelectedLoad.destination.split("(")[0].trim()}
                      </span>
                      {activeSelectedLoad.destination.includes("(") && (
                        <span className="text-[10px] sm:text-[11px] text-[#78716c] truncate">
                          ({activeSelectedLoad.destination.split("(")[1]?.replace(")", "")})
                        </span>
                      )}
                      <span className="text-[10px] text-[#a8a29e] truncate">{activeSelectedLoad.destinationHub}</span>
                    </div>
                  </div>

                  {/* Cargo and Equipment Badges */}
                  <div className="flex flex-wrap items-center gap-1.5 xl:border-l xl:border-[#eae7e1] xl:pl-3.5 pt-2 xl:pt-0 border-t xl:border-t-0 border-[#f5f4f0]">
                    <span className="px-2.5 py-1 rounded-xl bg-[#f7f6f4] border border-[#dfdbd5] text-[#070707] text-[11px] font-semibold shadow-2xs">
                      {activeSelectedLoad.weightTonnes ? `${activeSelectedLoad.weightTonnes} MT` : "Payload TBD"}{" "}
                      {activeSelectedLoad.materialType}
                    </span>
                    <span className="px-2.5 py-1 rounded-xl bg-[#f7f6f4] border border-[#dfdbd5] text-[#070707] text-[11px] font-semibold shadow-2xs">
                      {activeSelectedLoad.vehicleDisplay}
                    </span>
                    <span className="px-2.5 py-1 rounded-xl bg-[#ecfdf5] border border-[#a7f3d0] text-[#047857] text-[11px] font-semibold">
                      FASTag Linked
                    </span>
                  </div>
                </div>
              </div>

              {/* 3. 2x2 Financial Metric Cards */}
              {activeSelectedLoad.status !== "INCOMPLETE" && (
                <div className="grid grid-cols-2 gap-2.5 sm:gap-3">
                  {/* Shipper Target */}
                  <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs">
                    <div className="flex items-start gap-3">
                      <div className="w-8 h-8 rounded-xl bg-[#eff6ff] flex items-center justify-center shrink-0">
                        <DollarSign className="w-4 h-4 text-[#2563eb]" />
                      </div>
                      <div className="flex flex-col min-w-0">
                        <span className="text-[10px] text-[#78716c] uppercase font-bold tracking-wider">
                          Shipper Target
                        </span>
                        <span className="text-lg sm:text-xl font-bold text-[#070707] mt-0.5">
                          ₹{activeSelectedLoad.targetRateInr?.toLocaleString("en-IN")}
                        </span>
                        <span className="text-[10px] text-[#78716c]">
                          {activeSelectedLoad.weightTonnes
                            ? `₹${Math.round((activeSelectedLoad.targetRateInr || 50000) / activeSelectedLoad.weightTonnes).toLocaleString("en-IN")} / MT`
                            : "All inclusive"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Best Transporter Quote */}
                  <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs">
                    <div className="flex items-start gap-3">
                      <div className="w-8 h-8 rounded-xl bg-[#f0fdf4] flex items-center justify-center shrink-0">
                        <Trophy className="w-4 h-4 text-[#16a34a]" />
                      </div>
                      <div className="flex flex-col min-w-0">
                        <span className="text-[10px] text-[#78716c] uppercase font-bold tracking-wider">
                          Best Transporter Quote
                        </span>
                        <span className="text-lg sm:text-xl font-bold text-[#070707] mt-0.5">
                          ₹{(activeSelectedLoad.bestQuote?.quoteInr || 48500).toLocaleString("en-IN")}
                        </span>
                        <span className="text-[10px] text-[#78716c] truncate">
                          {activeSelectedLoad.bestQuote?.carrierName || "Ghatge Patil Transports"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Projected Net Margin */}
                  <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs">
                    <div className="flex flex-col">
                      <span className="text-[10px] text-[#78716c] uppercase font-bold tracking-wider">
                        Projected Net Margin
                      </span>
                      <span
                        className={`text-lg sm:text-xl font-bold mt-0.5 ${
                          activeSelectedLoad.isMarginFloorAlert ? "text-[#be3420]" : "text-[#047857]"
                        }`}
                      >
                        <NumberRoll value={activeSelectedLoad.netMarginInr ?? 1500} prefix="₹" /> (
                        <NumberRoll value={activeSelectedLoad.netMarginPct ?? 3.0} decimals={1} suffix="%" />)
                      </span>
                      <span className="text-[10px] text-[#78716c]">
                        {activeSelectedLoad.isMarginFloorAlert ? "−₹1,000 vs Min Floor" : "+₹2,000 over Target"}
                      </span>
                    </div>
                  </div>

                  {/* Market Spot Benchmark */}
                  <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs">
                    <div className="flex flex-col">
                      <span className="text-[10px] text-[#78716c] uppercase font-bold tracking-wider">
                        Market Spot Benchmark
                      </span>
                      <span className="text-lg sm:text-xl font-bold text-[#047857] mt-0.5">
                        ₹{(activeSelectedLoad.spotBenchmarkInr || 47200).toLocaleString("en-IN")}
                      </span>
                      <span className="text-[10px] text-[#047857] font-semibold">
                        {activeSelectedLoad.aiConfidence || "94% AI Confidence"}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* 4. AI Dispatch Synthesis with Take Action Button */}
              {activeSelectedLoad.aiSynthesis && (
                <div className="bg-[#f5f3ff] rounded-2xl border border-[#ddd6fe] p-3.5 sm:p-4 shadow-2xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div className="flex items-start gap-3 flex-1 min-w-0">
                    <div className="w-8 h-8 rounded-xl bg-[#7c3aed]/15 flex items-center justify-center shrink-0 mt-0.5 text-[#7c3aed]">
                      <Lightbulb className="w-4 h-4" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <span className="text-[10px] font-bold text-[#7c3aed] uppercase tracking-wider block mb-0.5">
                        AI Dispatch Synthesis
                      </span>
                      <p className="text-xs text-[#374151] leading-relaxed">
                        {activeSelectedLoad.aiSynthesis}
                      </p>
                    </div>
                  </div>

                  {/* Prominent Purple "Take Action →" button matching reference */}
                  {(activeSelectedLoad.isMarginFloorAlert || activeSelectedLoad.isInstantBookReady) &&
                    activeSelectedLoad.status === "DECISION_REQUIRED" && (
                      <button
                        type="button"
                        onClick={() =>
                          activeSelectedLoad.isInstantBookReady
                            ? onApproveLoad(activeSelectedLoad.id)
                            : setCounterOpen(!counterOpen)
                        }
                        className="shrink-0 flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#7c3aed] hover:bg-[#6d28d9] text-white font-sans text-xs font-bold shadow-xs hover:shadow-sm transition-all active:scale-95 whitespace-nowrap self-end sm:self-auto"
                      >
                        <span>Take Action</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    )}
                </div>
              )}

              {/* 5. Incomplete Indent Specifications Warning */}
              {activeSelectedLoad.status === "INCOMPLETE" && (
                <div className="bg-white rounded-2xl border border-[#fde68a] p-3.5 shadow-2xs">
                  <div className="flex items-center gap-2 font-bold text-[#b45309] mb-2 text-xs">
                    <AlertTriangle className="w-4 h-4" />
                    <span>Incomplete Specifications Received</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5 mb-2.5">
                    {(activeSelectedLoad.missingFields || ["Total Weight (MT)", "Truck Body"]).map(
                      (field, idx) => (
                        <span
                          key={idx}
                          className="px-2 py-0.5 rounded-lg bg-[#fffbeb] text-[#b45309] border border-[#fde68a] font-semibold text-[11px]"
                        >
                          ⚠️ Missing: {field}
                        </span>
                      )
                    )}
                  </div>
                  <p className="italic text-[#78716c] text-xs bg-[#fffbeb] p-2.5 rounded-xl border border-[#fde68a]/60 leading-relaxed">
                    &quot;{activeSelectedLoad.clarificationDraft || "Namaste team, please confirm MT weight and truck body type."}&quot;
                  </p>
                </div>
              )}

              {/* 6. Matched Fleet Carriers Overview */}
              {activeSelectedLoad.matchedCarriers.length > 0 && activeSelectedLoad.status !== "BOOKED" && (
                <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs">
                  <span className="text-[10px] text-[#78716c] uppercase font-bold tracking-wider block mb-2">
                    Matched Fleet Transporters ({activeSelectedLoad.matchedCarriers.length} Carriers Contacted):
                  </span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {activeSelectedLoad.matchedCarriers.map((carrier) => (
                      <div
                        key={carrier.id}
                        className="p-2.5 rounded-xl bg-[#f7f6f4] border border-[#dfdbd5] flex items-center justify-between text-xs"
                      >
                        <div className="flex flex-col min-w-0">
                          <span className="font-bold text-[#070707] truncate">{carrier.name}</span>
                          <span className="text-[10px] text-[#78716c]">{carrier.phone}</span>
                        </div>
                        <span className="text-[10px] font-semibold text-[#047857] bg-[#ecfdf5] px-1.5 py-0.5 rounded border border-[#a7f3d0] shrink-0">
                          {carrier.rating}★ Match
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 7. Booked Trip Information */}
              {activeSelectedLoad.status === "BOOKED" && activeSelectedLoad.bookedDetails && (
                <div className="bg-[#ecfdf5] border-2 border-[#a7f3d0] rounded-2xl p-4 shadow-2xs flex flex-col gap-3">
                  <div className="flex items-center justify-between border-b border-[#a7f3d0]/60 pb-2">
                    <div>
                      <span className="text-[10px] text-[#047857] uppercase font-bold tracking-wider">
                        Official Lorry Receipt
                      </span>
                      <h4 className="text-base font-bold text-[#047857]">
                        LR #{activeSelectedLoad.bookedDetails.lrNumber}
                      </h4>
                    </div>
                    <div className="text-right">
                      <span className="text-[10px] text-[#047857] uppercase font-bold">
                        Locked Gross Margin
                      </span>
                      <p className="text-base font-bold text-[#047857]">
                        +₹{activeSelectedLoad.bookedDetails.netMarginInr.toLocaleString("en-IN")}
                      </p>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                    <div>
                      <span className="text-[10px] text-[#78716c]">Carrier:</span>
                      <p className="font-bold text-[#070707] truncate">
                        {activeSelectedLoad.bookedDetails.carrierName}
                      </p>
                    </div>
                    <div>
                      <span className="text-[10px] text-[#78716c]">Vehicle No:</span>
                      <p className="font-bold text-[#070707]">
                        {activeSelectedLoad.bookedDetails.vehicleNo}
                      </p>
                    </div>
                    <div>
                      <span className="text-[10px] text-[#78716c]">Driver:</span>
                      <p className="font-bold text-[#070707]">
                        {activeSelectedLoad.bookedDetails.driverName}
                      </p>
                    </div>
                    <div>
                      <span className="text-[10px] text-[#78716c]">Driver Phone:</span>
                      <p className="font-bold text-[#070707]">
                        {activeSelectedLoad.bookedDetails.driverPhone}
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {/* 8. Human Action Control Center */}
              <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 sm:p-4 shadow-2xs flex flex-col gap-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold text-[#78716c] uppercase tracking-wider">
                    Recommended Human Operator Action:
                  </span>
                  <span className="text-[11px] text-[#78716c]">
                    Driver: {activeSelectedLoad.bestQuote?.driverName || "Suresh Y."} (
                    {activeSelectedLoad.bestQuote?.driverPhone || "+91 97412 XXXXX"})
                  </span>
                </div>

                {/* Case A: Critical Margin Floor Alert */}
                {activeSelectedLoad.isMarginFloorAlert && activeSelectedLoad.status === "DECISION_REQUIRED" && (
                  <div className="flex flex-col gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setCounterOpen(!counterOpen)}
                        className="flex-1 min-w-[220px] h-11 px-4 rounded-xl bg-[#be3420] hover:bg-[#a82c19] text-white font-sans text-xs font-bold shadow-xs hover:shadow-sm transition-all active:scale-[0.98] flex items-center justify-center gap-2"
                      >
                        <MessageSquare className="w-4 h-4 text-white" />
                        <span>Counter Transporter @ ₹46,000 (81% Win Rate)</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => alert(`Shipper rate hike requested for ${activeSelectedLoad.id} (+₹2,000)!`)}
                        className="h-11 px-3.5 rounded-xl bg-white hover:bg-[#f7f6f4] text-[#18181b] border border-[#d6d3cd] hover:border-[#18181b] font-sans text-xs font-semibold shadow-2xs transition-all active:scale-[0.98] flex items-center justify-center gap-1.5"
                      >
                        <TrendingUp className="w-4 h-4 text-[#78716c]" />
                        <span>Request Shipper Hike (+₹2,000)</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => onApproveLoad(activeSelectedLoad.id)}
                        className="h-11 px-3.5 rounded-xl bg-[#f7f6f4] hover:bg-[#eae7e1] text-[#78716c] hover:text-[#070707] font-sans text-xs font-semibold transition-all border border-[#dfdbd5]"
                      >
                        <span>Manual Accept @ ₹48,500</span>
                      </button>
                    </div>

                    {counterOpen && (
                      <div className="p-3 bg-[#fef2f0] border border-[#fecaca] rounded-xl flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 animate-fadeIn">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-[#be3420]">
                            Custom WhatsApp Counter Rate:
                          </span>
                          <input
                            type="text"
                            value={counterAmount}
                            onChange={(e) => setCounterAmount(e.target.value)}
                            className="bg-white border border-[#dfdbd5] px-3 py-1.5 rounded-lg text-xs font-bold text-[#070707] w-28 focus:outline-none focus:border-[#be3420]"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={handleSendCounter}
                          className="h-9 px-4 rounded-lg bg-[#be3420] hover:bg-[#a82c19] text-white font-sans text-xs font-bold shadow-2xs transition-all active:scale-95 flex items-center justify-center gap-1.5"
                        >
                          <Send className="w-3.5 h-3.5" />
                          <span>Dispatch Counter via WhatsApp</span>
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Case B: 1-Click Fast-Track Ready */}
                {activeSelectedLoad.isInstantBookReady && activeSelectedLoad.status === "DECISION_REQUIRED" && (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onApproveLoad(activeSelectedLoad.id)}
                      className="flex-1 min-w-[220px] h-12 px-6 rounded-xl bg-[#047857] hover:bg-[#036045] text-white font-sans text-sm font-bold shadow-xs hover:shadow-sm transition-all active:scale-[0.98] flex items-center justify-center gap-2"
                    >
                      <Zap className="w-4 h-4 text-white" />
                      <span>1-Click Book Now — Confirm Trip & Lock Gross Margin</span>
                    </button>

                    <button
                      type="button"
                      className="h-12 px-4 rounded-xl bg-white hover:bg-[#f7f6f4] text-[#18181b] border border-[#d6d3cd] font-sans text-xs font-semibold shadow-2xs transition-all"
                    >
                      <span>View All Bids</span>
                    </button>
                  </div>
                )}

                {/* Case C: Incomplete Indent */}
                {activeSelectedLoad.status === "INCOMPLETE" && (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onSendClarification(activeSelectedLoad.id)}
                      className="flex-1 min-w-[220px] h-11 px-4 rounded-xl bg-[#be3420] hover:bg-[#a82c19] text-white font-sans text-xs font-bold shadow-xs hover:shadow-sm transition-all active:scale-[0.98] flex items-center justify-center gap-2"
                    >
                      <Send className="w-4 h-4 text-white" />
                      <span>Send WhatsApp Clarification Draft to Shipper</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => alert("Manual message editing enabled.")}
                      className="h-11 px-4 rounded-xl bg-white hover:bg-[#f7f6f4] text-[#18181b] border border-[#d6d3cd] font-sans text-xs font-semibold shadow-2xs transition-all"
                    >
                      <span>Edit Draft</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        onDismissLoad(activeSelectedLoad.id);
                        setMobileDetailOpen(false);
                      }}
                      className="h-11 px-4 rounded-xl text-[#78716c] hover:text-[#be3420] font-sans text-xs font-medium hover:bg-[#fef2f0] transition-colors"
                    >
                      <span>Dismiss Inquiry</span>
                    </button>
                  </div>
                )}

                {/* Case D: Dispatching RFQs */}
                {activeSelectedLoad.status === "DISPATCHING_RFQS" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-[#f7f6f4] rounded-xl border border-[#dfdbd5]">
                    <div className="flex items-center gap-2 text-xs font-semibold text-primary">
                      <span className="material-symbols-outlined text-base animate-spin">sync</span>
                      <span>
                        Auto-polling WhatsApp responses from {activeSelectedLoad.matchedCarriers.length} carriers...
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        onDismissLoad(activeSelectedLoad.id);
                        setMobileDetailOpen(false);
                      }}
                      className="px-3 py-1.5 text-xs text-[#78716c] hover:text-[#070707] font-medium underline"
                    >
                      Cancel Broadcast
                    </button>
                  </div>
                )}

                {/* Case E: Booked Trip */}
                {activeSelectedLoad.status === "BOOKED" && (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs text-[#047857] font-semibold flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4" />
                      Digital LR generated and dispatched to driver and transporter.
                    </span>

                    <button
                      type="button"
                      onClick={() => alert(`Digital LR #${activeSelectedLoad.bookedDetails?.lrNumber} slip downloaded.`)}
                      className="h-10 px-4 rounded-xl bg-white hover:bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] font-sans text-xs font-bold shadow-2xs transition-all active:scale-95"
                    >
                      View Digital LR Slip
                    </button>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="bg-white border border-[#dfdbd5] rounded-xl p-12 text-center flex flex-col items-center justify-center gap-3">
              <span className="material-symbols-outlined text-3xl text-[#a8a29e]">touch_app</span>
              <h3 className="text-base font-bold text-[#070707]">Select a Load to Inspect</h3>
              <p className="text-xs text-[#78716c] max-w-sm">
                Click on any card on the left to review its corridor details, financial metrics, and AI recommendations.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Guided Stageshow AI Action Queue Walkthrough Modal */}
      <QueueWalkthroughModal
        isOpen={walkthroughOpen}
        onClose={() => setWalkthroughOpen(false)}
      />
    </div>
  );
};
