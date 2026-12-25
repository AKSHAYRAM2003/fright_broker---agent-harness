"use client";

import { useState } from "react";
import { type Figures, type Group, rupees, STAGES, today, usePoll } from "@/lib/api";
import { Button, Card, Empty, Field, inputStyle, Problem } from "./ui";

const NAMES: Record<string, string> = {
  ...STAGES,
  INQUIRY_RECEIVED: "New enquiry",
  INQUIRY_INCOMPLETE: "Details missing",
  RFQ_DISPATCHED: "Waiting for prices",
  QUOTES_RECEIVED: "Prices in",
  PENDING_BROKER_APPROVAL: "Waiting for approval",
  CANCELLED: "Cancelled",
};

const loads = (n: number) => `${n} ${n === 1 ? "load" : "loads"}`;
const time = (m: number) => (m < 60 ? `${m} min` : m < 1440 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${Math.floor(m / 1440)} d ${Math.round((m % 1440) / 60)} h`);
const before = (days: number) => new Date(new Date(`${today()}T00:00:00Z`).getTime() - days * 86400000).toISOString().slice(0, 10);

const Figure = ({ label, value, from }: { label: string; value: string | null; from: string }) => (
  <div className="bg-white px-4 py-3">
    <dt className="text-[12px] text-[#57534e]">{label}</dt>
    <dd className={value === null ? "text-[13px] font-semibold text-[#57534e]" : "text-xl font-bold text-[#18181b]"}>{value ?? "Not enough loads yet"}</dd>
    <dd className="text-[12px] text-[#57534e]">{from}</dd>
  </div>
);

const Grid = ({ wide, children }: { wide: string; children: React.ReactNode }) => (
  <dl className={`grid gap-px overflow-hidden rounded-xl border border-[#e7e5e4] bg-[#e7e5e4] sm:grid-cols-2! ${wide}`}>{children}</dl>
);

/** One bar per stage. Every value is written beside its bar, so nothing depends on colour or on hovering. */
const Stages = ({ stages }: { stages: Figures["stages"] }) => {
  const most = Math.max(...stages.map((s) => s.loads));
  return (
    <ul className="space-y-2.5">
      {stages.map((s) => (
        <li key={s.status} className="grid grid-cols-[130px_1fr_28px] items-center gap-3 text-[13px] sm:grid-cols-[170px_1fr_32px]!">
          <span className="text-[#44403c]">{NAMES[s.status] ?? s.status}</span>
          <span aria-hidden="true" className="h-3">
            <span className="block h-full rounded-r bg-[#78716c]" style={{ width: `${(s.loads / most) * 100}%` }} />
          </span>
          <span className="text-right font-semibold tabular-nums text-[#18181b]">{s.loads}</span>
        </li>
      ))}
    </ul>
  );
};

const Best = ({ title, group, enough }: { title: string; group: Group; enough: number }) => (
  <Card title={title}>
    {group.best.length ? (
      <ol className="divide-y divide-[#f0eee9]">
        {group.best.map((g) => (
          <li key={g.name} className="flex flex-wrap items-baseline justify-between gap-x-3 py-2 text-[13px]">
            <span className="min-w-0 break-words font-semibold text-[#18181b]">{g.name}</span>
            <span className="text-[#44403c]">
              {rupees(g.margin)} margin, {loads(g.loads)}
            </span>
          </li>
        ))}
      </ol>
    ) : (
      <p className="text-[13px] text-[#57534e]">Not enough loads yet. This needs at least {enough} booked loads on the same one.</p>
    )}
    {group.best.length > 0 && group.too_few > 0 && <p className="mt-2 text-[12px] text-[#57534e]">{group.too_few} more left out, with fewer than {enough} loads each.</p>}
  </Card>
);

export function AnalyticsView() {
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const query = new URLSearchParams({ ...(since && { since }), ...(until && { until }) }).toString();
  const { data: f, error } = usePoll<Figures>(`/analytics${query && `?${query}`}`, 15000);
  const ranges: [string, string][] = [
    ["Last 7 days", before(6)],
    ["Last 30 days", before(29)],
    ["All loads", ""],
  ];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <h2 className="mr-auto text-lg font-bold text-[#18181b]">Analytics</h2>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Period">
          {ranges.map(([label, from]) => (
            <Button
              key={label}
              aria-pressed={since === from && !until}
              className={since === from && !until ? "border-[#18181b]!" : ""}
              onClick={() => {
                setSince(from);
                setUntil("");
              }}
            >
              {label}
            </Button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-2 max-sm:w-full!">
          <Field label="From">
            <input type="date" value={since} max={until || today()} onChange={(e) => setSince(e.target.value)} className={inputStyle} />
          </Field>
          <Field label="To">
            <input type="date" value={until} min={since} max={today()} onChange={(e) => setUntil(e.target.value)} className={inputStyle} />
          </Field>
        </div>
      </div>
      <Problem>{error}</Problem>
      {f && (
        <>
          <Card title="To settle now">
            <p className="mb-3 text-[12px] text-[#57534e]">All loads that are not closed, whatever dates you choose above.</p>
            <Grid wide="xl:grid-cols-4!">
              <Figure label="Shippers owe you, due" value={rupees(f.now.shippers.due)} from={`${rupees(f.now.shippers.later)} more not due yet, ${loads(f.now.shippers.loads)}`} />
              <Figure label="You owe transporters, due" value={rupees(f.now.transporters.due)} from={`${rupees(f.now.transporters.later)} more not due yet, ${loads(f.now.transporters.loads)}`} />
              <Figure label="Delivery receipts missing" value={String(f.now.receipt_missing)} from="Delivered, no photo yet" />
              <Figure label="Receipts you must look at" value={String(f.now.receipt_to_decide)} from="Waiting for your decision" />
            </Grid>
          </Card>
          {f.loads === 0 ? (
            <Empty title={since || until ? "No loads came in on these days" : "No loads yet"}>Figures appear here once shippers write. They come only from your own loads.</Empty>
          ) : (
            <>
              <Grid wide="xl:grid-cols-3!">
                <Figure label="Loads" value={String(f.loads)} from={`${f.booked} booked, ${f.closed} closed, ${f.cancelled} cancelled`} />
                <Figure label="Shippers pay" value={rupees(f.revenue)} from={`From ${loads(f.booked)} booked`} />
                <Figure label="Transporters cost" value={rupees(f.cost)} from={`From ${loads(f.booked)} booked`} />
                <Figure label="Margin" value={rupees(f.margin)} from={f.margin_pct === null ? `Percent needs ${f.enough} booked loads` : `${f.margin_pct}% of what shippers pay`} />
                <Figure label="Enquiry to first price" value={f.first_price.minutes === null ? null : time(f.first_price.minutes)} from={`${f.first_price.minutes === null ? `Needs ${f.enough}, has` : "Middle value of"} ${loads(f.first_price.loads)}`} />
                <Figure label="Enquiry to booking" value={f.to_booking.minutes === null ? null : time(f.to_booking.minutes)} from={`${f.to_booking.minutes === null ? `Needs ${f.enough}, has` : "Middle value of"} ${loads(f.to_booking.loads)}`} />
              </Grid>
              <Card title="Loads by stage">
                <Stages stages={f.stages} />
              </Card>
              <div className="grid items-start gap-4 lg:grid-cols-2!">
                <Best title="Best routes" group={f.lanes} enough={f.enough} />
                <Best title="Best transporters" group={f.transporters} enough={f.enough} />
              </div>
              <p className="text-[12px] text-[#57534e]">Loads are counted by the day the enquiry came. Cancelled loads are not in the money figures.</p>
            </>
          )}
        </>
      )}
    </div>
  );
}
