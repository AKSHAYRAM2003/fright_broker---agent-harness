"use client";

import { useState } from "react";
import { CirclePause, Play } from "lucide-react";
import { type Alert, api, type Me, type Pause, type Person, type SafetyState, type SystemState, useAction, usePoll, when } from "@/lib/api";
import { Badge, Button, Card, Dialog, Field, inputStyle, Problem } from "./ui";

/** Shown above every screen while something stops the agent. */
export function StopBanner({ paused, limit, onChange }: { paused: Pause | null; limit?: Alert; onChange: () => unknown }) {
  const { busy, error, run } = useAction(onChange);
  if (!paused) return limit ? <p className="rounded-xl border border-[#fde68a] bg-[#fffbeb] px-4 py-3 text-[13px] text-[#92400e]">{limit.reason}</p> : null;
  return (
    <section role="status" className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-xl bg-[#991b1b] px-4 py-3 text-white">
      <CirclePause className="h-6 w-6 shrink-0" aria-hidden="true" />
      <div className="min-w-56 flex-1">
        <p className="text-sm font-bold">Everything is paused</p>
        <p className="text-[13px]">
          {paused.by} paused it on {when(paused.at)}. No message goes out, not even ones you approve, and the AI does not run. New messages are still saved.
        </p>
        {error && <p role="alert" className="mt-1 text-[13px] font-semibold">{error}</p>}
      </div>
      <Button disabled={busy} onClick={() => void run(() => api("/resume", {}))}>
        <Play className="h-4 w-4" /> Resume
      </Button>
    </section>
  );
}

export function PauseButton({ onChange }: { onChange: () => unknown }) {
  const { busy, error, run } = useAction(onChange);
  return (
    <Button disabled={busy} title={error || "Stop all messages and the AI at once"} aria-label="Pause everything" onClick={() => void run(() => api("/pause", {}))}>
      <CirclePause className="h-4 w-4 text-[#be3420]" />
      <span className="hidden 2xl:inline!">{error ? "Pausing failed. Try again" : "Pause everything"}</span>
    </Button>
  );
}

const share = (used: number, limit: number) => Math.min(100, Math.round((used / limit) * 100));

export function SafetyCards({ me }: { me: Me }) {
  const { data, error } = usePoll<SafetyState>("/safety", 10000);
  return (
    <>
      <Card title="AI use today" aside={data?.limit_reached && <Badge tone="amber">Limit reached</Badge>}>
        <p className="mb-3 text-[13px] text-[#57534e]">At the limit, loads wait and carry on by themselves after midnight. Free models report no cost, so tokens count too.</p>
        {data && (
          <div className="space-y-3">
            <Meter label="Cost" text={`$${data.used.cost.toFixed(2)} of $${data.limit.cost.toFixed(2)}`} percent={share(data.used.cost, data.limit.cost)} />
            <Meter label="Tokens" text={`${data.used.tokens.toLocaleString("en-IN")} of ${data.limit.tokens.toLocaleString("en-IN")}`} percent={share(data.used.tokens, data.limit.tokens)} />
          </div>
        )}
        <Problem>{error}</Problem>
      </Card>
      {me.role === "owner" && <SystemCard />}
      <Card title="Delete a person's data">
        <p className="mb-3 text-[13px] text-[#57534e]">When a shipper, transporter or driver asks you to delete what you hold about them.</p>
        {me.role === "owner" ? <DeletePerson /> : <p className="text-[13px] text-[#57534e]">Only the owner can do this.</p>}
      </Card>
      <Card title="Pauses and deletions">
        {data && !data.history.length && <p className="text-[13px] text-[#57534e]">None yet.</p>}
        <ul className="divide-y divide-[#f0eee9]">
          {data?.history.map((h) => (
            <li key={h.seq} className="flex flex-wrap justify-between gap-2 py-2 text-[13px]">
              <span>
                <strong>{h.by}</strong> {h.kind === "sending_paused" ? "paused everything" : h.kind === "sending_resumed" ? "resumed" : h.kind === "driver_deleted" ? "deleted a driver's details" : `deleted the data of ${h.contact}`}
              </span>
              <span className="text-[#57534e]">{when(h.at)}</span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

/** Whether the data is safe, in words an owner can act on. */
function SystemCard() {
  const { data, error } = usePoll<SystemState>("/system", 30000);
  const backup = data?.backup;
  const rows: [string, string, boolean][] = data
    ? [
        ["Last backup", !backup ? "Not made in practice mode" : backup.last ? when(backup.last) : "None yet", !backup || !!backup.last],
        ["Second copy", !backup ? "Not made in practice mode" : !backup.second ? "None. Set BACKUP_TO to another disk" : backup.same_disk ? "Yes, but on the same disk" : "Yes, on another disk", !backup || (backup.second && !backup.same_disk)],
        ["People's data", data.encrypted ? "Encrypted" : "Not encrypted", data.encrypted],
      ]
    : [];
  return (
    <Card title="System" aside={data && <Badge tone={data.problems.length ? "red" : "green"}>{data.problems.length ? "Needs attention" : "Working"}</Badge>}>
      {data?.problems.map((p) => <Problem key={p}>{p}</Problem>)}
      <dl className="divide-y divide-[#f0eee9] text-[13px]">
        {rows.map(([name, value, good]) => (
          <div key={name} className="flex flex-wrap justify-between gap-2 py-2">
            <dt className="font-semibold text-[#44403c]">{name}</dt>
            <dd className={good ? "text-[#57534e]" : "font-semibold text-[#92400e]"}>{value}</dd>
          </div>
        ))}
      </dl>
      {data && data.errors.length > 0 && (
        <details className="mt-2 text-[13px]">
          <summary className="cursor-pointer font-semibold text-[#44403c]">Errors inside the app, last 7 days ({data.errors.length})</summary>
          <ul className="mt-1 text-[#57534e]">
            {data.errors.map((e) => (
              <li key={e.at + e.what} className="break-words py-1">
                {when(e.at)}: {e.what}
              </li>
            ))}
          </ul>
        </details>
      )}
      <Problem>{error}</Problem>
    </Card>
  );
}

function Meter({ label, text, percent }: { label: string; text: string; percent: number }) {
  return (
    <div>
      <p className="mb-1 flex justify-between text-[13px]">
        <span className="font-semibold text-[#44403c]">{label}</span>
        <span className="tabular-nums text-[#57534e]">{text}</span>
      </p>
      <div role="progressbar" aria-label={label} aria-valuenow={percent} aria-valuetext={text} className="h-2 overflow-hidden rounded-full bg-[#f0eee9]">
        <div className={`h-full rounded-full ${percent >= 100 ? "bg-[#be3420]" : percent >= 80 ? "bg-[#d97706]" : "bg-[#059669]"}`} style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

function DeletePerson() {
  const { data, error, refresh } = usePoll<Person[]>("/people", 10000);
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState<Person | null>(null);
  const digits = search.replace(/\D/g, "");
  const found = search.trim() ? (data ?? []).filter((p) => p.name.toLowerCase().includes(search.trim().toLowerCase()) || (digits.length > 2 && p.phone.includes(digits))) : [];
  return (
    <>
      <Field label="Find them by name or number">
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} className={inputStyle} />
      </Field>
      <ul className="mt-2 divide-y divide-[#f0eee9]">
        {found.slice(0, 8).map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
            <span className="min-w-0 flex-1">
              <strong>{p.name}</strong> <span className="text-[#57534e]">{ { shipper: "Shipper", transporter: "Transporter", driver: "Driver" }[p.kind] }{p.phone && ` · ${p.phone}`}</span>
              {p.why_not && <span className="block text-[#92400e]">{p.why_not}</span>}
            </span>
            <Button disabled={!!p.why_not || p.deleting} aria-label={`Delete the data of ${p.name}`} onClick={() => setChosen(p)}>
              {p.deleting ? "Being deleted…" : "Delete…"}
            </Button>
          </li>
        ))}
      </ul>
      {search.trim() && data && !found.length && <p className="mt-2 text-[13px] text-[#57534e]">Nobody found.</p>}
      <Problem>{error}</Problem>
      {chosen && <ConfirmDelete person={chosen} onDone={refresh} onClose={() => setChosen(null)} />}
    </>
  );
}

function ConfirmDelete({ person, onDone, onClose }: { person: Person; onDone: () => unknown; onClose: () => void }) {
  const [typed, setTyped] = useState("");
  const { busy, error, run } = useAction(onDone);
  const end = person.phone.slice(-4) || person.name;
  return (
    <Dialog title={`Delete the data of ${person.name}?`} onClose={onClose}>
      <form
        className="space-y-4 text-[13px]"
        onSubmit={(e) => {
          e.preventDefault();
          void run(() => api(`/people/${person.id}`, undefined, "DELETE")).then((ok) => ok && onClose());
        }}
      >
        <p className="font-semibold text-[#991b1b]">This cannot be undone.</p>
        <p>
          <strong>Removed:</strong>{" "}
          {person.kind === "driver"
            ? "the driver's name, number, licence date and vehicle number on his trips, photos that show them, and what the activity log says about them."
            : "their name, number, every message to and from them, photos, voice notes, delivery receipts of their loads, and what the activity log says about them."}
        </p>
        <p>
          <strong>Kept:</strong> prices, payments, routes and dates of their loads, without their name, and a record that you deleted them today.
        </p>
        <p>Backups made before now still have their data until newer ones replace them.</p>
        <Field label={`To go ahead, type ${person.phone ? `the last 4 digits of ${person.phone}` : person.name}`}>
          <input required inputMode={person.phone ? "numeric" : "text"} autoComplete="off" maxLength={end.length} value={typed} onChange={(e) => setTyped(e.target.value)} className={inputStyle} />
        </Field>
        <Problem>{error}</Problem>
        <Button type="submit" kind="main" disabled={busy || typed !== end} className="w-full">
          Delete for good
        </Button>
      </form>
    </Dialog>
  );
}
