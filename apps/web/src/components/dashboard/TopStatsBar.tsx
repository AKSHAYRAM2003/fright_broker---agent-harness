"use client";

import React from "react";
import { DashboardStats } from "@/types/load";
import { NumberRoll } from "@/components/stageshow/NumberRoll";
import { TrendingUp, Zap, AlertTriangle, ShieldCheck, Truck, Activity } from "lucide-react";

interface TopStatsBarProps {
  stats?: Partial<DashboardStats>;
}

export const TopStatsBar: React.FC<TopStatsBarProps> = ({ stats }) => {
  const activeShipments = stats?.activeShipments ?? 34;
  const inTransit = stats?.inTransit ?? 22;
  const loading = stats?.loading ?? 8;
  const unassigned = stats?.unassigned ?? 4;
  const quotesUnderReview = stats?.quotesUnderReview ?? 6;
  const avgResponseTime = stats?.avgResponseTime ?? "3.8m";
  const actionItemsHitl = stats?.actionItemsHitl ?? 6;
  const marginBreaches = stats?.marginBreaches ?? 2;
  const readyToLock = stats?.readyToLock ?? 2;
  const payloadDeficits = stats?.payloadDeficits ?? 2;
  const grossMarginLocked = stats?.grossMarginLocked ?? 218500;
  const avgMarginPerDispatch = stats?.avgMarginPerDispatch ?? 6820;
  const avgMarginPct = stats?.avgMarginPct ?? 11.8;

  return (
    <section
      aria-label="Operational Key Performance Indicators"
      className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-3 w-full shrink-0 select-none"
    >
      {/* KPI 1: Active Shipments (Soft Blue) */}
      <div className="relative overflow-hidden bg-[#eff6ff] border border-[#bfdbfe] rounded-2xl p-3 sm:p-3.5 shadow-2xs flex flex-col justify-between group transition-all">
        <div className="flex items-start justify-between gap-1.5">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-[#2563eb] text-white flex items-center justify-center shadow-xs shrink-0">
              <Truck className="w-4 h-4" />
            </div>
            <div>
              <span className="font-sans text-[10px] sm:text-[11px] text-[#1e40af] uppercase tracking-wider font-bold block leading-none">
                Active Shipments
              </span>
              <div className="flex items-baseline gap-1 mt-1">
                <span className="font-sans text-xl sm:text-2xl font-bold tracking-tight text-[#1e3a8a] leading-none">
                  <NumberRoll value={activeShipments} />
                </span>
                <span className="font-sans text-[11px] text-[#3b82f6] font-medium hidden sm:inline">
                  loads on corridor
                </span>
              </div>
            </div>
          </div>
          <span className="inline-flex items-center gap-0.5 px-2 py-0.5 bg-[#dbeafe] text-[#1d4ed8] border border-[#bfdbfe] rounded-full font-sans text-[10px] font-bold shrink-0">
            +4 today
          </span>
        </div>

        {/* Sub-status tags */}
        <div className="mt-2 pt-2 border-t border-[#bfdbfe]/60 flex items-center gap-2.5 text-[10px] text-[#2563eb] font-semibold">
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#2563eb]" />
            {inTransit} in-transit
          </span>
          <span className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#3b82f6]" />
            {loading} loading
          </span>
          <span className="flex items-center gap-1 text-[#60a5fa]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#93c5fd]" />
            {unassigned} unassigned
          </span>
        </div>
      </div>

      {/* KPI 2: Quotes Under Review (Soft Amber/Orange) */}
      <div className="relative overflow-hidden bg-[#fff7ed] border border-[#fed7aa] rounded-2xl p-3 sm:p-3.5 shadow-2xs flex flex-col justify-between group transition-all">
        <div className="flex items-start justify-between gap-1.5">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-[#ea580c] text-white flex items-center justify-center shadow-xs shrink-0">
              <Activity className="w-4 h-4" />
            </div>
            <div>
              <span className="font-sans text-[10px] sm:text-[11px] text-[#9a3412] uppercase tracking-wider font-bold block leading-none">
                Quotes Under Review
              </span>
              <div className="flex items-baseline gap-1 mt-1">
                <span className="font-sans text-xl sm:text-2xl font-bold tracking-tight text-[#7c2d12] leading-none">
                  <NumberRoll value={quotesUnderReview} />
                </span>
                <span className="font-sans text-[11px] text-[#ea580c] font-medium hidden sm:inline">
                  live biddings
                </span>
              </div>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-[#ffedd5] text-[#c2410c] border border-[#fed7aa] rounded-full font-sans text-[10px] font-bold shrink-0">
            <Zap className="w-3 h-3 text-[#ea580c]" />
            {avgResponseTime} resp
          </span>
        </div>

        {/* Mini Bars Rhythm */}
        <div className="mt-2 pt-2 border-t border-[#fed7aa]/60 flex items-end justify-between gap-1 h-3.5">
          <div className="flex-1 bg-[#ea580c]/30 h-1.5 rounded-xs" />
          <div className="flex-1 bg-[#ea580c]/40 h-2 rounded-xs" />
          <div className="flex-1 bg-[#ea580c]/55 h-3 rounded-xs" />
          <div className="flex-1 bg-[#ea580c]/70 h-2.5 rounded-xs" />
          <div className="flex-1 bg-[#ea580c] h-3.5 rounded-xs animate-pulse" />
        </div>
      </div>

      {/* KPI 3: Action Items HITL (Soft Red/Terracotta Alert) */}
      <div className="relative overflow-hidden bg-[#fef2f2] border border-[#fecaca] rounded-2xl p-3 sm:p-3.5 shadow-2xs flex flex-col justify-between group transition-all">
        <div className="flex items-start justify-between gap-1.5">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-[#be3420] text-white flex items-center justify-center shadow-xs shrink-0">
              <AlertTriangle className="w-4 h-4" />
            </div>
            <div>
              <span className="font-sans text-[10px] sm:text-[11px] text-[#991b1b] uppercase tracking-wider font-bold block leading-none">
                Action Items (HITL)
              </span>
              <div className="flex items-baseline gap-1 mt-1">
                <span className="font-sans text-xl sm:text-2xl font-bold tracking-tight text-[#7f1d1d] leading-none">
                  <NumberRoll value={actionItemsHitl} />
                </span>
                <span className="font-sans text-[11px] text-[#be3420] font-medium hidden sm:inline">
                  interventions
                </span>
              </div>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-[#fef2f0] text-[#be3420] border border-[#fecaca] rounded-full font-sans text-[10px] font-bold shrink-0">
            Action needed
          </span>
        </div>

        {/* Sub-status counts */}
        <div className="mt-2 pt-2 border-t border-[#fecaca]/60 flex items-center justify-between text-[10px] font-bold font-sans">
          <span className="text-[#be3420] flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#be3420]" />
            {marginBreaches} Margin
          </span>
          <span className="text-[#047857] flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#047857]" />
            {readyToLock} Ready
          </span>
          <span className="text-[#b45309] flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-[#b45309]" />
            {payloadDeficits} Deficit
          </span>
        </div>
      </div>

      {/* KPI 4: Gross Margin Locked (Soft Emerald Green) */}
      <div className="relative overflow-hidden bg-[#f0fdf4] border border-[#bbf7d0] rounded-2xl p-3 sm:p-3.5 shadow-2xs flex flex-col justify-between group transition-all">
        <div className="flex items-start justify-between gap-1.5">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-[#16a34a] text-white flex items-center justify-center shadow-xs shrink-0">
              <TrendingUp className="w-4 h-4" />
            </div>
            <div>
              <span className="font-sans text-[10px] sm:text-[11px] text-[#166534] uppercase tracking-wider font-bold block leading-none">
                Gross Margin Locked
              </span>
              <div className="flex items-baseline gap-1 mt-1">
                <span className="font-sans text-xl sm:text-2xl font-bold tracking-tight text-[#14532d] leading-none">
                  <NumberRoll value={grossMarginLocked} prefix="₹" />
                </span>
              </div>
            </div>
          </div>
          <span className="inline-flex items-center gap-0.5 px-2 py-0.5 bg-[#dcfce7] text-[#15803d] border border-[#bbf7d0] rounded-full font-sans text-[10px] font-bold shrink-0">
            +12.4%
          </span>
        </div>

        {/* Avg dispatch margin */}
        <div className="mt-2 pt-2 border-t border-[#bbf7d0]/60 flex items-center justify-between text-[10px] text-[#166534] font-medium font-sans">
          <span>Avg / Dispatch:</span>
          <span className="font-bold text-[#14532d]">
            ₹{avgMarginPerDispatch.toLocaleString("en-IN")}{" "}
            <span className="text-[#16a34a]">| {avgMarginPct}%</span>
          </span>
        </div>
      </div>
    </section>
  );
};
