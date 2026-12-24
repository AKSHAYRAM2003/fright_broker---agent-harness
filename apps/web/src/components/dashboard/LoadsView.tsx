"use client";

import { useState } from "react";
import { ArrowLeft, Search } from "lucide-react";
import { type Alert, api, type Desk, type LoadDetail, type LoadSummary, route, rupees, stage, useAction, usePoll, when } from "@/lib/api";
import { ApprovalCard } from "./ApprovalCard";
import { MoneyCard, ReceiptCard } from "./DeliveryCard";
import { MessageItem } from "./MessageItem";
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

const Row = ({ load, active, onOpen }: { load: LoadSummary; active: boolean; onOpen: () => void }) => {
  const s = stage(load);
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        aria-current={active ? "true" : undefined}
        className={`w-full rounded-xl border px-3.5 py-3 text-left transition-colors ${active ? "border-[#be3420] bg-[#fffaf9]" : "border-[#e7e5e4] bg-white hover:border-[#a8a29e]"}`}
      >
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-[12px] text-[#57534e]">
            <strong className="text-[#18181b]">{load.id}</strong> · {load.shipper}
          </span>
          <Badge tone={s.tone}>{s.label}</Badge>
        </span>
        <span className="mt-1 block truncate text-sm font-bold text-[#18181b]">{route(load)}</span>
        <span className="mt-1 flex justify-between gap-2 text-[12px] text-[#57534e]">
          <span className="truncate">{[load.weight_tonnes && `${load.weight_tonnes} T`, load.vehicle_name].filter(Boolean).join(" · ") || "Details not known yet"}</span>
          <span className="shrink-0">{load.best ? `Best ${rupees(load.best.amount)}` : load.asked ? `${load.asked} asked` : ""}</span>
        </span>
      </button>
    </li>
  );
};

export function LoadsView({
  desk,
  selected,
  onSelect,
  onChange,
  onSimulate,
  onAddTransporter,
}: {
  desk: Desk;
  selected: string | null;
  onSelect: (id: string | null) => void;
  onChange: () => unknown;
  onSimulate: () => void;
  onAddTransporter: () => void;
}) {
  const [find, setFind] = useState("");
  const [all, setAll] = useState(false);
  const word = find.trim().toLowerCase();
  const urgent = (l: LoadSummary) => (l.waiting || l.receipt_waiting ? 0 : l.held && l.status !== "CANCELLED" && l.status !== "CLOSED" ? 1 : l.open || l.in_trip ? 2 : l.to_close ? 3 : 4);
  const loads = desk.loads
    .filter((l) => (all || word || l.status !== "CANCELLED") && [l.id, l.shipper, l.origin, l.destination, l.best?.name].join(" ").toLowerCase().includes(word))
    .sort((a, b) => urgent(a) - urgent(b));
  // Stays on the same load when a more urgent one arrives, so the page never swaps under the broker's cursor.
  const [first, setFirst] = useState<string | null>(null);
  if (!first && loads.length) setFirst(loads[0].id);
  const current = selected ?? first;
  const facts: [string, string | number][] = [
    ["Open loads", desk.totals.open],
    ["Waiting for you", desk.approvals.length + desk.loads.filter((l) => l.receipt_waiting).length],
    ["Booked", desk.totals.booked],
    ["Margin on booked loads", rupees(desk.totals.margin)],
  ];

  if (!desk.loads.length)
    return (
      <Empty title="No loads yet">
        <p>A load opens by itself when a shipper writes. First add the transporters you trust, so the agent has someone to ask for a price.</p>
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          <Button onClick={onAddTransporter}>Add a transporter</Button>
          <Button kind="main" onClick={onSimulate}>
            Send a test message
          </Button>
        </div>
      </Empty>
    );

  return (
    <div className="space-y-4">
      <div className={selected ? "max-lg:hidden" : ""}>
      <dl className="grid gap-px overflow-hidden rounded-xl border border-[#e7e5e4] bg-[#e7e5e4] max-lg:grid-cols-2 lg:grid-cols-4">
        {facts.map(([label, value]) => (
          <div key={label} className="bg-white px-4 py-3">
            <dt className="text-[12px] text-[#57534e]">{label}</dt>
            <dd className="text-xl font-bold text-[#18181b]">{value}</dd>
          </div>
        ))}
      </dl>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
        <div className={`space-y-2.5 ${selected ? "max-lg:hidden" : ""}`}>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#78716c]" />
            <input value={find} onChange={(e) => setFind(e.target.value)} aria-label="Find a load" placeholder="Find by place, shipper or load" className={`${inputStyle} pl-9!`} />
          </div>
          <ul className="space-y-2">
            {loads.map((l) => (
              <Row key={l.id} load={l} active={l.id === current} onOpen={() => onSelect(l.id)} />
            ))}
          </ul>
          {!loads.length && <p className="px-1 text-[13px] text-[#57534e]">No load matches.</p>}
          {!word && desk.loads.some((l) => l.status === "CANCELLED") && (
            <Button kind="quiet" onClick={() => setAll(!all)}>
              {all ? "Hide cancelled" : "Show cancelled"}
            </Button>
          )}
        </div>
        <div className={`min-w-0 ${selected ? "" : "max-lg:hidden"}`}>
          {current && <LoadPanel key={current} id={current} practice={desk.agent.practice} onChange={onChange} onBack={() => onSelect(null)} />}
        </div>
      </div>
    </div>
  );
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <button type="button" onClick={onBack} className="mb-1 inline-flex items-center gap-1 text-[13px] font-semibold text-[#57534e] lg:hidden">
            <ArrowLeft className="h-4 w-4" /> All loads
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

      {load.trip && (
        <Card title={`Booked: ${load.trip.name}`} aside={<Badge tone="green">{load.trip.id}</Badge>}>
          <p className="text-[13px] text-[#44403c]">
            Transporter gets {rupees(load.trip.amount)}, shipper pays {rupees(load.trip.customer_rate)}. Your margin is <strong>{rupees(load.trip.margin)}</strong>.
          </p>
        </Card>
      )}

      <Card title="Load">
        <dl className="grid gap-x-4 gap-y-3 sm:grid-cols-2 xl:grid-cols-3">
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

      <details className="rounded-xl border border-[#e7e5e4] bg-white p-4">
        <summary className="cursor-pointer text-[13px] font-bold text-[#18181b]">
          Everything that happened ({load.events.length})
          <span className="ml-2 font-normal text-[#57534e]">
            AI: {load.usage.calls} calls{load.usage.cost ? `, $${load.usage.cost.toFixed(3)}` : ""}
          </span>
        </summary>
        <ol className="mt-3 space-y-1.5 text-[13px]">
          {load.events.map((e) => (
            <li key={e.seq} className="grid gap-x-3 sm:grid-cols-[130px_1fr]">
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
