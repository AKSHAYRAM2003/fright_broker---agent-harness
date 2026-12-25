"use client";

import type { ReactNode } from "react";
import { Activity, AlertTriangle, TrendingUp, Truck } from "lucide-react";
import { NumberRoll } from "@/components/stageshow/NumberRoll";
import { type Desk, rupees } from "@/lib/api";

const LOOK = {
  blue: { box: "bg-[#eff6ff] border-[#bfdbfe]", icon: "bg-[#2563eb]", label: "text-[#1e40af]", value: "text-[#1e3a8a]", unit: "text-[#2563eb]", chip: "bg-[#dbeafe] text-[#1d4ed8] border-[#bfdbfe]", foot: "border-[#bfdbfe]/60 text-[#1d4ed8]" },
  orange: { box: "bg-[#fff7ed] border-[#fed7aa]", icon: "bg-[#ea580c]", label: "text-[#9a3412]", value: "text-[#7c2d12]", unit: "text-[#c2410c]", chip: "bg-[#ffedd5] text-[#c2410c] border-[#fed7aa]", foot: "border-[#fed7aa]/60 text-[#9a3412]" },
  red: { box: "bg-[#fef2f2] border-[#fecaca]", icon: "bg-[#be3420]", label: "text-[#991b1b]", value: "text-[#7f1d1d]", unit: "text-[#be3420]", chip: "bg-[#fef2f0] text-[#be3420] border-[#fecaca]", foot: "border-[#fecaca]/60 text-[#991b1b]" },
  green: { box: "bg-[#f0fdf4] border-[#bbf7d0]", icon: "bg-[#16a34a]", label: "text-[#166534]", value: "text-[#14532d]", unit: "text-[#166534]", chip: "bg-[#dcfce7] text-[#166534] border-[#bbf7d0]", foot: "border-[#bbf7d0]/60 text-[#166534]" },
};

const Dot = ({ color, children }: { color: string; children: ReactNode }) => (
  <span className="flex items-center gap-1">
    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: color }} />
    {children}
  </span>
);

function Kpi({ look, Icon, label, value, prefix, unit, chip, children }: { look: keyof typeof LOOK; Icon: typeof Truck; label: string; value: number; prefix?: string; unit?: string; chip?: string | false; children: ReactNode }) {
  const c = LOOK[look];
  return (
    <div className={`border rounded-2xl p-3 sm:p-3.5! shadow-2xs flex flex-col justify-between ${c.box}`}>
      <div className="flex items-start justify-between gap-1.5">
        <div className="flex items-center gap-2 min-w-0">
          <div className={`w-8 h-8 rounded-xl text-white flex items-center justify-center shadow-xs shrink-0 ${c.icon}`}>
            <Icon className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <span className={`font-sans text-[10px] sm:text-[11px]! uppercase tracking-wider font-bold block leading-none ${c.label}`}>{label}</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className={`font-sans text-xl sm:text-2xl! font-bold tracking-tight leading-none ${c.value}`}>
                <NumberRoll value={value} prefix={prefix} />
              </span>
              {unit && <span className={`font-sans text-[11px] font-medium hidden xl:inline! ${c.unit}`}>{unit}</span>}
            </div>
          </div>
        </div>
        {chip && <span className={`hidden xl:inline-flex! px-2 py-0.5 border rounded-full font-sans text-[10px] font-bold shrink-0 ${c.chip}`}>{chip}</span>}
      </div>
      <div className={`mt-2 pt-2 border-t flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[10px] font-semibold ${c.foot}`}>{children}</div>
    </div>
  );
}

const indiaDay = (at: string | number) => new Date(at).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

/** Every number is counted from the broker's own loads. */
export function TopStatsBar({ desk }: { desk: Desk }) {
  const { loads, approvals, totals } = desk;
  const count = (test: (l: Desk["loads"][number]) => boolean) => loads.filter(test).length;
  const newest = loads.length ? indiaDay(Math.max(...loads.map((l) => Date.parse(l.created_at)))) : "";
  const today = count((l) => indiaDay(l.created_at) === newest);
  const isToday = newest === new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const pricing = loads.filter((l) => l.open && l.quotes_open);
  const breaches = approvals.filter((a) => a.needs_override).length;
  const receipts = count((l) => l.receipt_waiting);
  const booked = loads.filter((l) => l.booked && l.status !== "CANCELLED");
  const paid = booked.reduce((sum, l) => sum + (l.booked?.amount ?? 0) + (l.booked?.margin ?? 0), 0);
  const pct = paid ? (booked.reduce((sum, l) => sum + (l.booked?.margin ?? 0), 0) / paid) * 100 : 0;
  return (
    <section aria-label="Your numbers" className="grid grid-cols-2 lg:grid-cols-4! gap-2.5 sm:gap-3! w-full shrink-0">
      <Kpi look="blue" Icon={Truck} label="Active Shipments" value={count((l) => l.open || l.in_trip)} unit="loads" chip={isToday && `+${today} today`}>
        <Dot color="#2563eb">{count((l) => l.status === "IN_TRANSIT")} in-transit</Dot>
        <Dot color="#3b82f6">{count((l) => l.status === "LOADING_COMPLETED")} loaded</Dot>
        <Dot color="#93c5fd">{totals.open} not booked</Dot>
      </Kpi>
      <Kpi look="orange" Icon={Activity} label="Quotes Under Review" value={pricing.reduce((sum, l) => sum + l.quotes_open, 0)} unit="prices">
        <Dot color="#ea580c">{pricing.length} with prices</Dot>
        <Dot color="#fdba74">{count((l) => l.open && l.asked > 0 && !l.quotes_open)} awaiting</Dot>
      </Kpi>
      <Kpi look="red" Icon={AlertTriangle} label="Action Items" value={approvals.length + receipts} unit="decisions" chip={approvals.length + receipts > 0 && "Action needed"}>
        <Dot color="#be3420">{breaches} low margin</Dot>
        <Dot color="#047857">{approvals.length - breaches} ready</Dot>
        <Dot color="#b45309">{receipts} receipts</Dot>
      </Kpi>
      <Kpi look="green" Icon={TrendingUp} label="Gross Margin Locked" value={totals.margin} prefix="₹" chip={totals.booked > 0 && `${totals.booked} booked`}>
        {totals.booked ? (
          <>
            <span>Avg / Dispatch:</span>
            <span className="font-bold text-[#14532d]">
              {rupees(totals.margin / totals.booked)} | {pct.toFixed(1)}%
            </span>
          </>
        ) : (
          <span>Nothing booked yet</span>
        )}
      </Kpi>
    </section>
  );
}
