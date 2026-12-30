"use client";

import { useState } from "react";
import { ArrowLeft, ArrowRight, CirclePlay, IndianRupee, Lightbulb, Search, Trophy, Truck } from "lucide-react";
import { type Alert, api, type Approval, type Desk, type LoadDetail, type LoadSummary, route, rupees, stage, type Tone, useAction, usePoll, when } from "@/lib/api";
import { ApprovalCard } from "./ApprovalCard";
import { MoneyCard, ReceiptCard } from "./DeliveryCard";
import { MessageItem } from "./MessageItem";
import { QueueWalkthroughModal } from "./QueueWalkthroughModal";
import { TripCard } from "./TripCard";
import { Badge, Button, Card, Empty, inputStyle, Problem } from "./ui";

export function AlertRow({ alert, onChange, children }: { alert: Alert; onChange: () => unknown; children?: React.ReactNode }) {
  const { busy, error, run } = useAction(onChange);
  return (
    <li className="rounded-xl border border-[#fde68a] bg-[#fffbeb] px-4 py-3 text-[13px] text-[#78350f]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 flex-1 break-words">
          {alert.load_id && <strong>{alert.load_id}: </strong>}
          {alert.reason} <span className="text-[#92400e]">({when(alert.created_at)})</span>
        </p>
        <div className="flex gap-2">
          {children}
          <Button disabled={busy} onClick={() => void run(() => api(`/alerts/${alert.seq}/close`, {}))}>
            Done
          </Button>
        </div>
      </div>
      <Problem>{error}</Problem>
    </li>
  );
}

const ACCENT: Record<Tone, string> = { red: "#be3420", green: "#047857", amber: "#b45309", blue: "#2563eb", grey: "#78716c" };

/** The queue's own words for what a load needs. The card decides, so nothing is guessed. */
function tag(load: LoadSummary, card?: Approval): { label: string; tone: Tone } {
  if (load.held || !load.waiting) {
    if (load.status === "INQUIRY_INCOMPLETE" && !load.held) return { label: "Incomplete", tone: "amber" };
    if (load.status === "RFQ_DISPATCHED" && !load.held) return { label: "Awaiting Quotes", tone: "blue" };
    return stage(load);
  }
  if (card?.needs_override) return { label: "Floor Alert", tone: "red" };
  if (card?.tool === "book_transporter") return { label: "1-Click Ready", tone: "green" };
  return { label: "Needs you", tone: "red" };
}

const Money = ({ load, card }: { load: LoadSummary; card?: Approval }) => {
  if (load.booked) return <span className="font-bold text-[#047857]">+{rupees(load.booked.margin)}</span>;
  if (load.missing.length) return <span className="font-medium text-[#b45309]">Details needed</span>;
  if (card && typeof card.facts.margin === "number")
    return (
      <span className={`font-bold ${card.needs_override ? "text-[#be3420]" : "text-[#047857]"}`}>
        {rupees(card.facts.margin)} ({card.facts.margin_pct}%)
      </span>
    );
  if (load.best) return <span className="font-medium text-[#2563eb]">Best {rupees(load.best.amount)}</span>;
  return load.asked ? <span className="font-medium text-[#2563eb]">{load.asked} asked</span> : null;
};

const Row = ({ load, card, active, onOpen }: { load: LoadSummary; card?: Approval; active: boolean; onOpen: () => void }) => {
  const t = tag(load, card);
  const accent = ACCENT[t.tone];
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        aria-current={active ? "true" : undefined}
        className={`relative w-full rounded-xl p-3 cursor-pointer transition-all border text-left flex gap-2.5 items-start ${active ? "bg-white shadow-xs ring-2 ring-black/5" : "bg-white/80 hover:bg-white border-[#dfdbd5] hover:border-[#a8a29e] shadow-2xs"}`}
        style={active ? { borderColor: accent, borderLeftWidth: "4px" } : undefined}
      >
        <span aria-hidden="true" className="mt-0.5 w-4 h-4 rounded-full border-2 flex items-center justify-center shrink-0" style={{ borderColor: active ? accent : "#d1d5db" }}>
          {active && <span className="w-2 h-2 rounded-full" style={{ backgroundColor: accent }} />}
        </span>
        <span className="flex-1 min-w-0 flex flex-col gap-1.5">
          <span className="flex items-center justify-between gap-1.5">
            <span className="min-w-0 truncate text-[10.5px] font-medium text-[#57534e]">
              <span className="text-xs font-bold text-[#070707]">#{load.id}</span> • {load.shipper}
            </span>
            <Badge tone={t.tone}>{t.label}</Badge>
          </span>
          <span className="flex items-center gap-1.5 text-xs font-medium text-[#070707]">
            <span className="truncate">{load.origin ?? "Pickup?"}</span>
            <ArrowRight className="w-3 h-3 text-[#78716c] shrink-0" />
            <span className="truncate">{load.destination ?? "Delivery?"}</span>
          </span>
          <span className="flex items-center justify-between gap-2 text-[11px] pt-1 border-t border-[#f5f4f0] text-[#57534e]">
            <span className="truncate">
              {load.weight_tonnes ? `${load.weight_tonnes} MT` : "Payload TBD"} • {load.vehicle_name?.split("(")[0].trim() ?? "Truck TBD"}
            </span>
            <span className="shrink-0">
              <Money load={load} card={card} />
            </span>
          </span>
        </span>
      </button>
    </li>
  );
};

type Filter = "all" | "breaches" | "instant" | "bids" | "incomplete";
const FILTERS: { key: Filter; label: string; active: string }[] = [
  { key: "all", label: "All", active: "text-[#18181b] border-black/[0.08]" },
  { key: "breaches", label: "Breaches", active: "text-[#be3420] border-[#fecaca]" },
  { key: "instant", label: "Instant", active: "text-[#047857] border-[#a7f3d0]" },
  { key: "bids", label: "Bids", active: "text-[#2563eb] border-[#bfdbfe]" },
  { key: "incomplete", label: "Incomplete", active: "text-[#b45309] border-[#fde68a]" },
];

export function LoadsView({
  desk,
  find,
  selected,
  onFind,
  onSelect,
  onChange,
  onSimulate,
  onAddTransporter,
}: {
  desk: Desk;
  find: string;
  selected: string | null;
  onFind: (text: string) => void;
  onSelect: (id: string | null) => void;
  onChange: () => unknown;
  onSimulate?: () => void;
  onAddTransporter: () => void;
}) {
  const [all, setAll] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");
  const [walkthrough, setWalkthrough] = useState(false);
  const word = find.trim().toLowerCase();
  const card = (l: LoadSummary) => desk.approvals.find((a) => a.load_id === l.id);
  const urgent = (l: LoadSummary) => (l.waiting || l.receipt_waiting ? 0 : l.held && l.status !== "CANCELLED" && l.status !== "CLOSED" ? 1 : l.open || l.in_trip ? 2 : l.to_close ? 3 : 4);
  const fits: Record<Filter, (l: LoadSummary) => boolean> = {
    all: (l) => all || !!word || l.status !== "CANCELLED",
    breaches: (l) => !!card(l)?.needs_override,
    instant: (l) => l.waiting && !card(l)?.needs_override,
    bids: (l) => l.open && l.asked > 0 && !l.waiting,
    incomplete: (l) => l.open && l.missing.length > 0,
  };
  const loads = desk.loads
    .filter((l) => fits[filter](l) && [l.id, l.shipper, l.origin, l.destination, l.booked?.name, l.best?.name].join(" ").toLowerCase().includes(word))
    .sort((a, b) => urgent(a) - urgent(b));
  // Stays on the same load when a more urgent one arrives, so the page never swaps under the broker's cursor.
  const [first, setFirst] = useState<string | null>(null);
  if (!first && loads.length) setFirst(loads[0].id);
  const current = selected ?? first;
  const waiting = desk.approvals.length + desk.loads.filter((l) => l.receipt_waiting).length;

  return (
    <div className="flex-1 min-h-0 flex flex-col gap-2 sm:gap-2.5!">
      <div className={`flex flex-wrap items-center justify-between gap-2 shrink-0 ${selected ? "max-md:hidden!" : ""}`}>
        <h1 className="flex items-center gap-2 text-sm sm:text-base! font-bold text-[#18181b]">
          <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ring-4 ${waiting ? "bg-[#be3420] ring-[#fecaca]" : "bg-[#16a34a] ring-[#bbf7d0]"}`} />
          <span className="ml-1">AI Action Queue</span>
          <Badge tone={waiting ? "red" : "green"}>{waiting ? `${waiting} ${waiting === 1 ? "Action" : "Actions"} Required` : "Nothing waiting"}</Badge>
        </h1>
        <button type="button" onClick={() => setWalkthrough(true)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#2563eb] hover:bg-[#1d4ed8] text-white text-xs font-bold shadow-xs transition-all active:scale-95">
          <CirclePlay className="w-4 h-4" /> Watch AI Workflow
        </button>
      </div>
      <QueueWalkthroughModal isOpen={walkthrough} onClose={() => setWalkthrough(false)} />

      {!desk.loads.length ? (
        <Empty title="No loads yet">
          <p>A load opens by itself when a shipper writes. First add the transporters you trust, so the agent has someone to ask for a price.</p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Button onClick={onAddTransporter}>Add a transporter</Button>
            {onSimulate && (
              <Button kind="main" onClick={onSimulate}>
                Send a test message
              </Button>
            )}
          </div>
        </Empty>
      ) : (
        <div className="queue-master-detail-row">
          <div className={`queue-left-list-col ${selected ? "queue-mobile-hide-when-detail-open" : ""}`}>
            <div role="group" aria-label="Show" className="flex items-center gap-1 bg-[#eae7e1]/80 p-1 rounded-xl border border-[#dfdbd5] text-xs overflow-x-auto [scrollbar-width:none] shrink-0">
              {FILTERS.map((f) => {
                const n = desk.loads.filter(fits[f.key]).length;
                return (
                  <button
                    key={f.key}
                    type="button"
                    aria-pressed={filter === f.key}
                    onClick={() => setFilter(f.key)}
                    className={`px-2 py-1 rounded-lg transition-all shrink-0 border ${filter === f.key ? `bg-white font-bold shadow-2xs ${f.active}` : "font-medium text-[#57534e] hover:text-[#070707] border-transparent"}`}
                  >
                    {f.label}
                    {(n > 0 || f.key === "all") && ` (${n})`}
                  </button>
                );
              })}
            </div>
            <div className="relative flex items-center shrink-0">
              <Search className="w-3.5 h-3.5 absolute left-3 text-[#78716c] pointer-events-none" />
              <input value={find} onChange={(e) => onFind(e.target.value)} aria-label="Find a load" placeholder="Filter by ID, city, or carrier..." className={`${inputStyle} pl-8! py-1.5! text-xs!`} />
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto queue-scroll-area pr-1 pb-2">
              <ul className="flex flex-col gap-2">
                {loads.map((l) => (
                  <Row key={l.id} load={l} card={card(l)} active={l.id === current} onOpen={() => onSelect(l.id)} />
                ))}
              </ul>
              {!loads.length && (
                <div className="bg-white border border-[#dfdbd5] rounded-xl p-6 text-center text-xs text-[#57534e]">
                  <p className="mb-2">No loads match this filter</p>
                  <button
                    type="button"
                    onClick={() => {
                      setFilter("all");
                      onFind("");
                    }}
                    className="font-semibold text-[#be3420] hover:underline"
                  >
                    Reset filters
                  </button>
                </div>
              )}
              {filter === "all" && !word && desk.loads.some((l) => l.status === "CANCELLED") && (
                <Button kind="quiet" onClick={() => setAll(!all)}>
                  {all ? "Hide cancelled" : "Show cancelled"}
                </Button>
              )}
            </div>
          </div>
          <div className={`queue-right-detail-col queue-scroll-area ${selected ? "queue-mobile-show-when-detail-open" : "queue-mobile-hidden-default"}`}>
            {current && <LoadPanel key={current} id={current} practice={desk.agent.practice} onChange={onChange} onBack={() => onSelect(null)} />}
          </div>
        </div>
      )}
    </div>
  );
}

const Figure = ({ label, value, note, color = "text-[#070707]", icon }: { label: string; value: string; note: string; color?: string; icon?: React.ReactNode }) => (
  <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 shadow-2xs flex items-start gap-3 min-w-0">
    {icon}
    <dl className="min-w-0">
      <dt className="text-[10px] text-[#57534e] uppercase font-bold tracking-wider">{label}</dt>
      <dd className={`text-lg sm:text-xl! font-bold mt-0.5 ${color}`}>{value}</dd>
      <dd className="text-[11px] text-[#57534e] break-words">{note}</dd>
    </dl>
  </div>
);

/** The route and the money, as the first thing to read. A value that is not known says so. */
function Overview({ load }: { load: LoadDetail }) {
  const card = load.approvals.find((a) => a.status === "pending" && typeof a.facts.margin === "number");
  const price = load.booked ?? load.best;
  const margin = load.booked?.margin ?? card?.facts.margin ?? (load.customer_rate && load.best ? load.customer_rate - load.best.amount : null);
  const low = !load.booked && !!card?.needs_override;
  const place = (label: string, name: string | null) => (
    <div className="min-w-0">
      <p className="text-[9.5px] text-[#57534e] font-bold uppercase tracking-widest mb-0.5">{label}</p>
      <p className="text-sm font-bold text-[#070707] leading-tight break-words">{name ?? "Not known"}</p>
    </div>
  );
  const chip = "px-2.5 py-1 rounded-xl bg-[#f7f6f4] border border-[#dfdbd5] text-[#070707] text-[11px] font-semibold shadow-2xs";
  return (
    <>
      <div className="bg-white rounded-2xl border border-[#dfdbd5] p-3.5 sm:p-4! shadow-2xs flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          {place("Origin", load.origin)}
          <span aria-hidden="true" className="flex items-center gap-1 text-[#be3420] shrink-0">
            <span className="h-0.5 w-6 bg-[#be3420]/30" />
            <Truck className="w-4 h-4" />
            <span className="h-0.5 w-6 bg-[#be3420]/30" />
          </span>
          {place("Destination", load.destination)}
        </div>
        <div className="flex flex-wrap gap-1.5">
          <span className={chip}>{[load.weight_tonnes ? `${load.weight_tonnes} MT` : "Payload TBD", load.material].filter(Boolean).join(" ")}</span>
          <span className={chip}>{load.vehicle_name ?? "Truck TBD"}</span>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3!">
        <Figure
          label={load.booked ? "Shipper pays" : "Shipper Target"}
          value={rupees(load.trip?.customer_rate ?? load.customer_rate)}
          note={load.weight_tonnes && load.customer_rate ? `${rupees(load.customer_rate / load.weight_tonnes)} / MT` : (load.rate_basis ?? "Ask the shipper")}
          icon={<span className="w-8 h-8 rounded-xl bg-[#eff6ff] text-[#2563eb] hidden @lg:flex! items-center justify-center shrink-0"><IndianRupee className="w-4 h-4" /></span>}
        />
        <Figure
          label={load.booked ? "Booked Transporter" : "Best Transporter Quote"}
          value={price ? rupees(price.amount) : "No price yet"}
          note={price?.name ?? `${load.asked} asked`}
          icon={<span className="w-8 h-8 rounded-xl bg-[#f0fdf4] text-[#16a34a] hidden @lg:flex! items-center justify-center shrink-0"><Trophy className="w-4 h-4" /></span>}
        />
        <Figure
          label={load.booked ? "Net Margin" : "Projected Net Margin"}
          value={rupees(margin)}
          note={margin !== null && load.customer_rate ? `${((margin / load.customer_rate) * 100).toFixed(1)}% of the shipper's rate${low ? ", below your floor" : ""}` : "Needs both prices"}
          color={low || (margin ?? 0) < 0 ? "text-[#be3420]" : margin === null ? undefined : "text-[#047857]"}
        />
        <Figure label="Prices Received" value={`${new Set(load.quotes.map((q) => q.name)).size} of ${load.asked}`} note="transporters asked" />
      </div>
    </>
  );
}

const NEEDED: Record<string, string> = { origin: "pickup place", destination: "delivery place", weight_tonnes: "weight", vehicle: "truck type", customer_rate: "rate", pickup: "loading time" };

/** What happens next, read from the saved state. It is not written by AI. */
function next(load: LoadDetail): string | null {
  if (load.held) return null;
  const card = load.approvals.find((a) => a.status === "pending");
  if (card?.tool === "book_transporter") return `${card.facts.transporter} is the suggested transporter at ${rupees(card.facts.amount)}. Nothing is booked or sent until you decide.`;
  if (card) return "The agent has prepared the next step. Nothing is sent until you decide.";
  if (load.receipt_waiting) return "The delivery receipt needs your decision.";
  if (load.open && load.missing.length) return `Waiting for the shipper: ${load.missing.map((m) => NEEDED[m] ?? m.replaceAll("_", " ")).join(", ")}.`;
  if (load.progress?.waiting_for) return `Waiting for: ${load.progress.waiting_for}`;
  if (load.open && load.asked && !load.quotes_open) return `Asked ${load.asked} ${load.asked === 1 ? "transporter" : "transporters"}. Waiting for their prices.`;
  if (load.open && load.quotes_open) return "Prices are in. The agent is waiting for the others before it suggests one.";
  return null;
}

const DECIDED = { executed: ["Approved", "green"], rejected: ["Rejected", "red"], expired: ["Expired", "grey"], pending: ["Waiting", "red"] } as const;

function LoadPanel({ id, practice, onChange, onBack }: { id: string; practice: boolean; onChange: () => unknown; onBack: () => void }) {
  const { data: load, error, refresh } = usePoll<LoadDetail>(`/loads/${id}`, 2000);
  const changed = () => Promise.all([refresh(), onChange()]);
  const action = useAction(changed);
  const [text, setText] = useState("");
  const [cancelling, setCancelling] = useState(false);

  if (!load) return error ? <Problem>{error}</Problem> : <p className="p-4 text-[13px] text-[#57534e]">Opening {id}…</p>;
  const s = stage(load);
  const coming = next(load);
  const decided = load.approvals.filter((a) => a.status !== "pending");
  const details: [string, string][] = [
    ["Shipper", load.shipper],
    ["Weight", load.weight_tonnes ? `${load.weight_tonnes} tonnes` : "Not known"],
    ["Truck", load.vehicle_name ?? "Not known"],
    ["Material", load.material ?? "Not known"],
    ["Loading", load.pickup ?? "Not known"],
    ["Shipper's rate", `${rupees(load.customer_rate)}${load.rate_basis ? `, ${load.rate_basis}` : ""}`],
  ];

  return (
    <div className="@container flex flex-col gap-3 pb-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <button type="button" onClick={onBack} className="mb-1 inline-flex items-center gap-1 text-[13px] font-semibold text-[#57534e] md:hidden!">
            <ArrowLeft className="h-4 w-4" /> Back to Queue
          </button>
          <h2 className="flex flex-wrap items-center gap-2 text-lg font-bold text-[#18181b]">
            {route(load)} <Badge tone={s.tone}>{s.label}</Badge>
          </h2>
          <p className="text-[12px] text-[#57534e]">
            {load.id} · opened {when(load.created_at)}
          </p>
        </div>
        {(load.open || (load.held && (load.in_trip || load.to_close))) && (
          <div className="flex gap-2">
            {load.held && (
              <Button kind="main" disabled={action.busy} onClick={() => void action.run(() => api(`/loads/${id}/resume`, {}))}>
                Resume
              </Button>
            )}
            {cancelling ? (
              <>
                <Button kind="main" disabled={action.busy} onClick={() => void action.run(() => api(`/loads/${id}/cancel`, { note: "" })).then(() => setCancelling(false))}>
                  Yes, cancel it
                </Button>
                <Button onClick={() => setCancelling(false)}>Keep it</Button>
              </>
            ) : (
              load.open && <Button onClick={() => setCancelling(true)}>Cancel load</Button>
            )}
          </div>
        )}
      </div>
      {cancelling && <p className="text-[13px] text-[#57534e]">The agent stops and nobody is messaged. This cannot be undone.</p>}
      <Problem>{error || action.error}</Problem>
      {load.held && (load.open || load.in_trip || load.to_close) && <Problem>Paused: {load.held}</Problem>}

      <Overview load={load} />

      {coming && (
        <div className="bg-[#f5f3ff] rounded-2xl border border-[#ddd6fe] p-3.5 sm:p-4! shadow-2xs flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-3 flex-1 min-w-52">
            <span aria-hidden="true" className="w-8 h-8 rounded-xl bg-[#7c3aed]/15 flex items-center justify-center shrink-0 text-[#7c3aed]">
              <Lightbulb className="w-4 h-4" />
            </span>
            <div className="min-w-0">
              <h3 className="text-[10px] font-bold text-[#6d28d9] uppercase tracking-wider mb-0.5">Dispatch Status</h3>
              <p className="text-xs text-[#374151] leading-relaxed">{coming}</p>
            </div>
          </div>
          {load.approvals.some((a) => a.status === "pending") && (
            <button
              type="button"
              onClick={() => document.getElementById("decision")?.scrollIntoView({ block: "start" })}
              className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#7c3aed] hover:bg-[#6d28d9] text-white text-xs font-bold shadow-xs transition-all active:scale-95"
            >
              Take Action <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      )}

      {load.approvals.filter((a) => a.status === "pending").map((a) => <ApprovalCard key={a.id} card={a} onChange={changed} />)}

      {load.alerts.length > 0 && (
        <ul className="space-y-2">
          {load.alerts.map((a) => (
            <AlertRow key={a.seq} alert={{ ...a, load_id: null }} onChange={changed} />
          ))}
        </ul>
      )}

      {load.settlement && ["DELIVERED", "POD_VERIFIED", "CLOSED"].includes(load.status) && <ReceiptCard load={load} about={load.settlement} practice={practice} onChange={changed} />}

      {load.settlement && <MoneyCard load={load} about={load.settlement} onChange={changed} />}

      {load.progress && <TripCard load={load} trip={load.progress} onChange={changed} />}

      <Card title="Load">
        <dl className="grid gap-x-4 gap-y-3 @sm:grid-cols-2! @2xl:grid-cols-3!">
          {details.map(([label, value]) => (
            <div key={label}>
              <dt className="text-[12px] text-[#57534e]">{label}</dt>
              <dd className="break-words text-[13px] font-semibold text-[#18181b]">{value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card title="Prices from transporters" aside={<span className="text-[12px] text-[#57534e]">{load.asked} asked</span>}>
        {load.quotes.length ? (
          <ul className="divide-y divide-[#f0eee9]">
            {load.quotes.map((q) => (
              <li key={q.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
                <span className="font-semibold text-[#18181b]">{q.name}</span>
                <span className="text-[#44403c]">
                  {rupees(q.amount)}
                  {q.charges ? ` + ${rupees(q.charges)} loading` : ""} · {q.tolls_included === null ? "tolls not mentioned" : q.tolls_included ? "tolls included" : "tolls extra"}
                </span>
                <Badge tone={q.status === "booked" ? "green" : q.status === "open" ? "blue" : "grey"}>{q.status}</Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-[13px] text-[#57534e]">No price yet.</p>
        )}
      </Card>

      <Card title="Conversation">
        <ul className="max-h-[460px] space-y-2 overflow-y-auto">
          {load.messages.map((m) => (
            <MessageItem key={m.id} m={m} />
          ))}
        </ul>
      </Card>

      {(load.open || load.in_trip) && !load.held && (
        <Card title="Tell the agent something">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(() => api(`/loads/${id}/tell`, { text })).then((ok) => ok && setText(""));
            }}
          >
            <input value={text} onChange={(e) => setText(e.target.value)} required maxLength={2000} aria-label="Instruction for the agent" placeholder="Example: ask Sharma if he can load today" className={inputStyle} />
            <Button type="submit" disabled={action.busy || !text.trim()}>
              Send
            </Button>
          </form>
          <p className="mt-2 text-[12px] text-[#57534e]">This never counts as an approval. Money still waits for your decision on a card.</p>
        </Card>
      )}

      {decided.length > 0 && (
        <Card title="Decisions">
          <ul className="divide-y divide-[#f0eee9]">
            {decided.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
                <span>
                  <strong>{a.id}</strong> {a.facts.transporter ?? "Shipper"}, {a.tool === "assign_driver" ? `${a.facts.vehicle_number}, ${a.facts.driver_name}` : rupees(a.facts.amount)}
                  {a.note && <span className="text-[#57534e]"> · {a.note}</span>}
                </span>
                <span className="flex items-center gap-2">
                  {a.decided_by && <span className="text-[#57534e]">by {a.decided_by}</span>}
                  <Badge tone={DECIDED[a.status][1]}>{DECIDED[a.status][0]}</Badge>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <details className="rounded-2xl border border-[#dfdbd5] bg-white p-4 shadow-2xs">
        <summary className="cursor-pointer text-[13px] font-bold text-[#18181b]">
          Everything that happened ({load.events.length})
          <span className="ml-2 font-normal text-[#57534e]">
            AI: {load.usage.calls} calls{load.usage.cost ? `, $${load.usage.cost.toFixed(3)}` : ""}
          </span>
        </summary>
        <ol className="mt-3 space-y-1.5 text-[13px]">
          {load.events.map((e) => (
            <li key={e.seq} className="grid gap-x-3 sm:grid-cols-[130px_1fr]!">
              <time className="text-[12px] text-[#57534e]">{when(e.at)}</time>
              <span className="break-words text-[#18181b]">
                {e.text}
                {e.by && <span className="text-[#57534e]"> · {e.by}</span>}
              </span>
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}
