"use client";

import { useState } from "react";
import { AlertTriangle } from "lucide-react";
import { api, day, type LoadDetail, type MoneyLine, type Proof, type Settlement, today, rupees, useAction, when } from "@/lib/api";
import { Original } from "./MessageItem";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";

type Props = { load: LoadDetail; about: Settlement; onChange: () => unknown };

const PROOF: Record<Proof["status"], [string, "red" | "green" | "grey"]> = {
  review: ["Look at this", "red"],
  verified: ["Verified by the app", "green"],
  accepted: ["Accepted by you", "green"],
  refused: ["New one asked for", "grey"],
  replaced: ["Newer one used", "grey"],
};

function Photo({ proof }: { proof: Proof }) {
  const read = [...new Set(proof.read)];
  return (
    <div className="space-y-2 text-[13px]">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={PROOF[proof.status][1]}>{proof.status === "accepted" && proof.decided_by ? `Accepted by ${proof.decided_by}` : PROOF[proof.status][0]}</Badge>
        <span className="text-[12px] text-[#57534e]">
          {proof.message.name} · {proof.message_id} · {when(proof.message.at)}
        </span>
      </div>
      {proof.message.has_file ? <Original m={{ ...proof.message, media: "image" }} /> : <p className="text-[#57534e]">The photo is not kept any more.</p>}
      {proof.problems.length > 0 && (
        <ul className="space-y-1 text-[#78350f]">
          {proof.problems.map((p) => (
            <li key={p} className="flex gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {p}
            </li>
          ))}
        </ul>
      )}
      {proof.note && <p className="text-[#57534e]">Note: {proof.note}</p>}
      {read.length > 0 && (
        <details>
          <summary className="cursor-pointer text-[12px] font-semibold text-[#44403c]">{read.length > 1 ? "What the AI read. The two readings differ" : "What the AI read"}</summary>
          <div className={`mt-2 grid gap-2 ${read.length > 1 ? "@sm:grid-cols-2!" : ""}`}>
            {read.map((r) => (
              <p key={r} className="whitespace-pre-wrap break-words rounded-lg border border-[#e7e5e4] bg-[#faf9f7] px-3 py-2">
                {r}
              </p>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}

function Practice({ load, run, busy }: { load: LoadDetail; run: ReturnType<typeof useAction>["run"]; busy: boolean }) {
  const kinds = { clean: "Clean", damaged: "Damaged", unclear: "Not clear" };
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-[#f0eee9] pt-3 text-[13px] text-[#57534e]">
      Practice: pretend a photo arrives
      {Object.entries(kinds).map(([kind, label]) => (
        <Button key={kind} disabled={busy} onClick={() => void run(() => api(`/loads/${load.id}/practice-receipt`, { kind }))}>
          {label}
        </Button>
      ))}
    </div>
  );
}

export function ReceiptCard({ load, about, onChange, practice }: Props & { practice: boolean }) {
  const { busy, error, run } = useAction(onChange);
  const [note, setNote] = useState("");
  const waiting = about.proofs.filter((p) => p.status === "review");
  const damage = about.damage.filter((d) => !d.decided_at);
  const newest = waiting.at(-1);
  const deciding = load.to_close && (!!newest || (damage.length > 0 && load.status === "POD_VERIFIED"));
  const shown = [...about.proofs].reverse();
  const send = (path: string, body: object) => void run(() => api(`/loads/${load.id}/receipt/${path}`, body)).then((ok) => ok && setNote(""));
  return (
    <Card title="Delivery receipt" aside={load.status === "DELIVERED" ? <Badge tone={deciding ? "red" : "amber"}>{deciding ? "Needs you" : "Waiting for the photo"}</Badge> : <Badge tone="green">Receipt in order</Badge>}>
      <div className="space-y-4">
        {load.status === "DELIVERED" && !newest && (
          <p className="text-[13px] text-[#44403c]">The agent asks {load.trip?.name ?? "the transporter"} for a photo of the signed and stamped receipt. If it is clean, the app verifies it. If there is any doubt, you decide here.</p>
        )}
        {damage.length > 0 && (
          <div className="rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-2.5 text-[13px] text-[#78350f]">
            <p className="font-semibold">Damage, shortage or a rejection was mentioned</p>
            <ul className="mt-1 space-y-1">
              {damage.map((d) => (
                <li key={d.message_id} className="whitespace-pre-wrap break-words">
                  {d.message.name} ({d.message_id}): {about.proofs.some((p) => p.message_id === d.message_id) ? "on the photo of the receipt" : d.message.text}
                </li>
              ))}
            </ul>
          </div>
        )}
        {shown[0] && <Photo proof={shown[0]} />}
        {shown.length > 1 && (
          <details>
            <summary className="cursor-pointer text-[13px] font-semibold text-[#44403c]">Earlier photos ({shown.length - 1})</summary>
            <div className="mt-3 space-y-5">
              {shown.slice(1).map((p) => (
                <Photo key={p.message_id} proof={p} />
              ))}
            </div>
          </details>
        )}
        {deciding && (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              send("accept", { message_id: newest?.message_id ?? null, note, damage_seen: damage.map((d) => d.message_id) });
            }}
          >
            <Field label="Your note" hint={newest ? "Needed to accept. With “Ask for a new photo”, the agent uses it to say what was wrong." : "What was agreed about the damage"}>
              <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} className={inputStyle} />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" kind="main" disabled={busy || note.trim().length < 3}>
                {newest ? "Accept this receipt" : "Damage is settled"}
              </Button>
              {newest && (
                <Button disabled={busy} onClick={() => send("again", { message_id: newest.message_id, note })}>
                  Ask for a new photo
                </Button>
              )}
            </div>
          </form>
        )}
        <Problem>{error}</Problem>
        {practice && load.status === "DELIVERED" && <Practice load={load} run={run} busy={busy} />}
      </div>
    </Card>
  );
}

function PayForm({ load, line, onChange, onDone }: { load: LoadDetail; line: MoneyLine; onChange: () => unknown; onDone: () => void }) {
  const [amount, setAmount] = useState(line.left ? String(line.left) : "");
  const [paidOn, setPaidOn] = useState(today());
  const [note, setNote] = useState("");
  const [above, setAbove] = useState(false);
  const [paidBefore] = useState(line.paid); // what the person saw: a payment saved meanwhile by someone else stops this one
  const { busy, error, run } = useAction(onChange);
  const more = Number(amount) > line.left;
  return (
    <form
      className="mt-3 space-y-3 rounded-lg border border-[#e7e5e4] bg-[#faf9f7] p-3"
      onSubmit={(e) => {
        e.preventDefault();
        void run(() => api(`/loads/${load.id}/payments`, { line: line.line, amount: Number(amount), paid_on: paidOn, note, paid_before: paidBefore, above_owed: more && above })).then((ok) => ok && onDone());
      }}
    >
      <div className="grid gap-3 @md:grid-cols-3!">
        <Field label="Amount (₹)">
          <input required type="number" inputMode="decimal" min="0.01" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} className={inputStyle} />
        </Field>
        <Field label="Day it was paid">
          <input required type="date" max={today()} value={paidOn} onChange={(e) => setPaidOn(e.target.value)} className={inputStyle} />
        </Field>
        <Field label="Note (optional)">
          <input value={note} maxLength={120} placeholder="Example: NEFT, ends 4471" onChange={(e) => setNote(e.target.value)} className={inputStyle} />
        </Field>
      </div>
      <p className="text-[12px] text-[#57534e]">This only writes it down. The app does not move money. Do not enter account, card or UPI numbers.</p>
      {more && (
        <label className="flex items-start gap-2 text-[13px]">
          <input type="checkbox" checked={above} onChange={(e) => setAbove(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[#be3420]" />
          This is more than the {rupees(line.left)} still owed. It is right.
        </label>
      )}
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <Button type="submit" kind="main" disabled={busy || !Number(amount) || (more && !above)}>
          Save
        </Button>
        <Button disabled={busy} onClick={onDone}>
          Back
        </Button>
      </div>
    </form>
  );
}

function Remove({ path, onChange }: { path: string; onChange: () => unknown }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const { busy, error, run } = useAction(onChange);
  if (!open)
    return (
      <Button kind="quiet" onClick={() => setOpen(true)}>
        Correct
      </Button>
    );
  return (
    <form
      className="w-full space-y-2 py-1"
      onSubmit={(e) => {
        e.preventDefault();
        void run(() => api(path, { note }));
      }}
    >
      <Field label="What was wrong?" hint="This entry is crossed out and stays in the history. Then enter the right one.">
        <input autoFocus required minLength={3} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} className={inputStyle} />
      </Field>
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy || note.trim().length < 3}>
          Remove this entry
        </Button>
        <Button disabled={busy} onClick={() => setOpen(false)}>
          Back
        </Button>
      </div>
    </form>
  );
}

const STATUS = { paid: ["Paid", "green"], due: ["Due", "red"], not_due: ["Not due yet", "grey"] } as const;

function MoneyRow({ load, line, onChange }: { load: LoadDetail; line: MoneyLine; onChange: () => unknown }) {
  const [paying, setPaying] = useState(false);
  return (
    <li className="py-3 text-[13px]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold text-[#18181b]">
            {line.label} <Badge tone={STATUS[line.status][1]}>{STATUS[line.status][0]}</Badge>
          </p>
          <p className="text-[12px] text-[#57534e]">
            {line.rule}
            {line.due_at && `: ${line.line === "shipper" ? day(line.due_at.slice(0, 10)) : when(line.due_at)}`}
          </p>
        </div>
        <div className="sm:text-right!">
          <p className="text-[15px] font-semibold tabular-nums text-[#18181b]">{rupees(line.owed)}</p>
          {line.paid > 0 && (
            <p className="text-[12px] tabular-nums text-[#57534e]">
              {rupees(line.paid)} paid, {rupees(line.left)} left
            </p>
          )}
        </div>
      </div>
      {line.entries.length > 0 && (
        <ul className="mt-2 space-y-1 border-l-2 border-[#f0eee9] pl-3">
          {line.entries.map((e) => (
            <li key={e.id} className="flex flex-wrap items-center justify-between gap-x-2 text-[#44403c]">
              <span className="min-w-0 break-words">
                <span className={e.removed_at ? "text-[#57534e] line-through" : ""}>
                  {rupees(e.amount)} on {day(e.paid_on)}, entered by {e.entered_by}
                  {e.note && `. ${e.note}`}
                  {e.above_owed && ". More than was owed"}
                </span>
                {e.removed_at && <span className="block text-[12px] text-[#57534e]">Removed by {e.removed_by}: {e.removed_why}</span>}
              </span>
              {!e.removed_at && <Remove path={`/loads/${load.id}/payments/${e.id}/remove`} onChange={onChange} />}
            </li>
          ))}
        </ul>
      )}
      {paying ? (
        <PayForm load={load} line={line} onChange={onChange} onDone={() => setPaying(false)} />
      ) : line.left > 0 ? (
        <Button className="mt-2" onClick={() => setPaying(true)} aria-label={`Mark ${line.label} as paid`}>
          Mark as paid
        </Button>
      ) : null}
    </li>
  );
}

export function MoneyCard({ load, about, onChange }: Props) {
  const [closing, setClosing] = useState(false);
  const [why, setWhy] = useState("");
  const { busy, error, run } = useAction(onChange);
  const c = about.closed;
  const unpaid = c ? about.money.filter((l) => c.unpaid[l.line]) : [];
  return (
    <Card title="Payments" aside={c && <Badge tone="green">Load closed</Badge>}>
      <p className="text-[13px] text-[#57534e]">A record you keep by hand. The app never pays, and a message that says “paid” changes nothing here.</p>
      <ul className="divide-y divide-[#f0eee9]">
        {about.money.map((l) => (
          <MoneyRow key={l.line} load={load} line={l} onChange={onChange} />
        ))}
      </ul>
      {about.tds > 0 && <p className="text-[12px] text-[#57534e]">1% TDS ({rupees(about.tds)}) is held back from the transporter&apos;s price.</p>}
      {c && (
        <p className="mt-3 text-[13px] text-[#44403c]">
          {c.by_hand ? `Closed by ${c.by}` : "Closed by the app: receipt verified and everything paid"} on {when(c.at)}.{c.note && ` ${c.note}`}
          {unpaid.length > 0 && ` Unpaid at that time: ${unpaid.map((l) => `${l.label} ${rupees(c.unpaid[l.line])}`).join(", ")}.`}
        </p>
      )}
      {about.can_close && (
        <div className="mt-3 border-t border-[#f0eee9] pt-3">
          {closing ? (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => api(`/loads/${load.id}/close`, { note: why }));
              }}
            >
              <Field label="Why are you closing it now?" hint="Reminders stop. Whatever is unpaid or not verified is written in the history.">
                <input autoFocus value={why} maxLength={300} onChange={(e) => setWhy(e.target.value)} className={inputStyle} />
              </Field>
              <div className="flex gap-2">
                <Button type="submit" kind="main" disabled={busy || why.trim().length < 3}>
                  Close this load
                </Button>
                <Button disabled={busy} onClick={() => setClosing(false)}>
                  Back
                </Button>
              </div>
            </form>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={() => setClosing(true)}>Close by hand…</Button>
              <span className="text-[12px] text-[#57534e]">The load closes by itself once the receipt is verified and everything is paid.</span>
            </div>
          )}
          <Problem>{error}</Problem>
        </div>
      )}
    </Card>
  );
}
