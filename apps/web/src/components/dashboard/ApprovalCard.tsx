"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Check } from "lucide-react";
import { api, type Approval, day, rupees, useAction, when } from "@/lib/api";
import { MessageItem } from "./MessageItem";
import { Badge, Button, inputStyle, Problem } from "./ui";

const heading = ({ tool, facts: f }: Approval) =>
  tool === "assign_driver"
    ? `Send ${f.vehicle_number} with driver ${f.driver_name}?`
    : tool === "remind_shipper"
    ? `Remind the shipper about ${rupees(f.amount)}?`
    : tool === "book_transporter"
    ? `Book ${f.transporter} for ${rupees(f.amount)}?`
    : tool === "send_counter_offer"
      ? `Offer ${f.transporter} ${rupees(f.amount)}?`
      : `Quote the shipper ${rupees(f.amount)}?`;

const YES = { book_transporter: "Book and send", send_counter_offer: "Send offer", send_customer_quote: "Send price", assign_driver: "Assign and tell the shipper", remind_shipper: "Send reminder" };
const PAPERS: Record<string, string> = { fitness: "Fitness (RC)", insurance: "Insurance", permit: "Permit", puc: "PUC", licence: "Driving licence" };

function numbers({ tool, facts: f }: Approval): [string, string][] {
  if (tool === "assign_driver")
    return [
      ["Transporter", f.transporter ?? ""],
      ["Driver's phone", f.driver_phone ?? ""],
      ...Object.entries(f.papers ?? {}).map(([paper, till]): [string, string] => [`${PAPERS[paper]} valid till`, day(till)]),
      ["Expected delivery", f.expected_delivery ? day(f.expected_delivery) : "Not known"],
    ];
  if (tool === "remind_shipper")
    return [
      ["Shipper still owes", rupees(f.amount)],
      ["Was due", f.due ? day(f.due) : ""],
    ];
  if (tool === "send_customer_quote")
    return [
      ["Shipper pays", rupees(f.amount)],
      ["Best transporter cost", rupees(f.best_transporter_cost)],
    ];
  return [
    ["Shipper pays", rupees(f.customer_rate)],
    ["Transporter gets", rupees(f.amount)],
    ...(f.quoted ? [["They asked for", rupees(f.quoted)] as [string, string]] : []),
    ...(f.charges ? [["Loading charges", rupees(f.charges)] as [string, string]] : []),
    ...(f.advance ? ([
          ["Advance / balance", `${rupees(f.advance)} / ${rupees(f.balance)}`],
          ["Tax held back (TDS)", rupees(f.amount - f.advance - (f.balance ?? 0))],
        ] as [string, string][]) : []),
  ];
}

export function ApprovalCard({ card, onChange }: { card: Approval; onChange: () => unknown }) {
  const [accept, setAccept] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  const [settled, setSettled] = useState(false);
  // A new price replaces the card in the same place. A click meant for the old card must not approve the new one.
  useEffect(() => {
    const timer = setTimeout(() => setSettled(true), 1200);
    return () => clearTimeout(timer);
  }, []);
  const { busy, error, run } = useAction(onChange);
  const f = card.facts;
  const decide = (approve: boolean) => run(() => api(`/approvals/${card.id}/decision`, { approve, override: approve && accept, note: approve ? "" : note }));

  return (
    <section aria-label={heading(card)} id="decision" className="@container scroll-mt-3 rounded-2xl border-2 border-[#be3420] bg-white shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#e7e5e4] px-4 py-3">
        <div>
          <h3 className="text-base font-bold text-[#18181b]">{heading(card)}</h3>
          <p className="text-[12px] text-[#57534e]">
            {card.id} · asked {when(card.created_at)}
          </p>
        </div>
        <Badge tone="red">Waiting for you</Badge>
      </div>

      <div className="space-y-4 p-4">
        <dl className="grid gap-x-4 gap-y-3 grid-cols-2 @lg:grid-cols-3! @3xl:grid-cols-5!">
          {card.tool !== "assign_driver" && card.tool !== "remind_shipper" && <div>
            <dt className="text-[12px] text-[#57534e]">Your margin</dt>
            <dd className={`text-lg font-bold ${card.needs_override ? "text-[#991b1b]" : "text-[#065f46]"}`}>
              {rupees(f.margin)}
              {f.margin_pct !== undefined && <span className="ml-1 text-[13px] font-semibold">({f.margin_pct}%)</span>}
            </dd>
          </div>}
          {numbers(card).map(([label, value]) => (
            <div key={label}>
              <dt className="text-[12px] text-[#57534e]">{label}</dt>
              <dd className="text-[15px] font-semibold text-[#18181b]">{value}</dd>
            </div>
          ))}
        </dl>

        {card.warnings.length > 0 && (
          <ul className="space-y-1.5 rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-2.5 text-[13px] text-[#78350f]">
            {card.warnings.map((w) => (
              <li key={w} className="flex gap-2">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                {w}
              </li>
            ))}
          </ul>
        )}

        {card.sources.length > 0 && (
          <div>
            <h4 className="mb-1.5 text-[12px] font-bold text-[#44403c]">What they wrote</h4>
            <ul className="space-y-2">
              {card.sources.map((m) => (
                <MessageItem key={m.id} m={m} />
              ))}
            </ul>
          </div>
        )}

        <div>
          <h4 className="mb-1.5 text-[12px] font-bold text-[#44403c]">Exactly what will be sent</h4>
          <ul className="space-y-2">
            {f.messages.map((m) => (
              <li key={m.to} className="rounded-xl border border-[#a7f3d0] bg-[#ecfdf5] px-3 py-2">
                <p className="text-[12px] font-semibold text-[#065f46]">To {m.name}</p>
                <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-[#18181b]">{m.text}</p>
              </li>
            ))}
          </ul>
        </div>

        <Problem>{error}</Problem>

        {rejecting ? (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              void decide(false);
            }}
          >
            <label className="block text-[12px] font-semibold text-[#44403c]" htmlFor={`note-${card.id}`}>
              Why not? The agent reads this. (optional)
            </label>
            <input id={`note-${card.id}`} autoFocus value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} className={inputStyle} />
            <div className="flex gap-2">
              <Button type="submit" kind="main" disabled={busy}>
                Reject
              </Button>
              <Button disabled={busy} onClick={() => setRejecting(false)}>
                Back
              </Button>
            </div>
          </form>
        ) : (
          <div className="space-y-3">
            {card.needs_override && (
              <label className="flex items-start gap-2 text-[13px] text-[#18181b]">
                <input type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[#be3420]" />
                This is below my margin limit. I want it anyway.
              </label>
            )}
            <div className="flex flex-wrap gap-2">
              <Button kind="main" disabled={busy || !settled || (card.needs_override && !accept)} onClick={() => void decide(true)}>
                <Check className="h-4 w-4" />
                {busy ? "Working…" : YES[card.tool]}
              </Button>
              <Button disabled={busy} onClick={() => setRejecting(true)}>
                Reject
              </Button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
