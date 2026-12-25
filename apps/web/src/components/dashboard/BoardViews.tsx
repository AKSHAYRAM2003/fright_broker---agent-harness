"use client";

import type { ReactNode } from "react";
import { type LoadSummary, route, rupees, stage, when } from "@/lib/api";
import { Badge, Empty } from "./ui";

const Board = ({ icon, title, columns, children }: { icon: string; title: string; columns: string[]; children: ReactNode }) => (
  <section className="bg-white border border-[#dfdbd5] rounded-2xl p-4 sm:p-5! shadow-2xs flex flex-col gap-4 animate-fadeIn">
    <h1 className="flex items-center gap-2 text-base font-bold text-[#18181b]">
      <span aria-hidden="true" className="material-symbols-outlined text-xl text-[#be3420]">
        {icon}
      </span>
      {title}
    </h1>
    <div className="overflow-x-auto rounded-xl border border-[#e7e5e4]">
      <table className="w-full text-left text-xs">
        <thead className="bg-[#f7f6f4] text-[10.5px] uppercase tracking-wider text-[#57534e]">
          <tr>
            {columns.map((c) => (
              <th key={c} className="whitespace-nowrap p-3 font-bold">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#e7e5e4]">{children}</tbody>
      </table>
    </div>
  </section>
);

const Open = ({ load, onOpen }: { load: LoadSummary; onOpen: (id: string) => void }) => (
  <button type="button" onClick={() => onOpen(load.id)} className="font-bold text-[#be3420] underline-offset-2 hover:underline">
    {load.id}
  </button>
);

/** Every booked load, with the transporter and the margin that were approved. */
export function DispatchView({ loads, onOpen }: { loads: LoadSummary[]; onOpen: (id: string) => void }) {
  const booked = loads.filter((l) => l.booked && l.status !== "CANCELLED");
  if (!booked.length) return <Empty title="No booked loads yet">A load comes here once you approve a booking.</Empty>;
  return (
    <Board icon="local_shipping" title={`Live Dispatch Board (${booked.filter((l) => l.in_trip).length} active)`} columns={["Load", "Corridor lane", "Vehicle", "Transporter", "Milestone", "Net margin"]}>
      {booked.map((l) => {
        const s = stage(l);
        return (
          <tr key={l.id} className="hover:bg-[#faf9f7]">
            <td className="p-3">
              <Open load={l} onOpen={onOpen} />
            </td>
            <td className="p-3 font-semibold text-[#18181b]">{route(l)}</td>
            <td className="p-3">{l.vehicle_name ?? "Not known"}</td>
            <td className="p-3 font-semibold">{l.booked?.name}</td>
            <td className="p-3">
              <Badge tone={s.tone}>{s.label}</Badge>
            </td>
            <td className="whitespace-nowrap p-3 font-bold text-[#047857]">{rupees(l.booked?.margin)}</td>
          </tr>
        );
      })}
    </Board>
  );
}

/** Shippers, grouped from the loads they sent. */
export function ShippersView({ loads, onOpen }: { loads: LoadSummary[]; onOpen: (id: string) => void }) {
  const shippers = [...Map.groupBy(loads, (l) => l.shipper_id)];
  if (!shippers.length) return <Empty title="No shippers yet">A shipper comes here with their first load.</Empty>;
  return (
    <Board icon="corporate_fare" title={`Shippers (${shippers.length})`} columns={["Shipper", "Loads", "Booked", "Margin earned", "Last load", "Opened"]}>
      {shippers.map(([id, theirs]) => {
        const booked = theirs.filter((l) => l.booked && l.status !== "CANCELLED");
        return (
          <tr key={id} className="hover:bg-[#faf9f7]">
            <td className="p-3 font-bold text-[#18181b]">{theirs[0].shipper}</td>
            <td className="p-3">{theirs.length}</td>
            <td className="p-3">{booked.length}</td>
            <td className="p-3 font-bold text-[#047857]">{rupees(booked.reduce((sum, l) => sum + (l.booked?.margin ?? 0), 0))}</td>
            <td className="p-3">
              <Open load={theirs[0]} onOpen={onOpen} /> {route(theirs[0])}
            </td>
            <td className="whitespace-nowrap p-3 text-[#57534e]">{when(theirs[0].created_at)}</td>
          </tr>
        );
      })}
    </Board>
  );
}
