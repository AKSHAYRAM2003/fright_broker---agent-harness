"use client";

import { useState } from "react";
import { Check } from "lucide-react";
import { api, day, type LoadDetail, type Progress, STAGES, useAction, when } from "@/lib/api";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";

const NEXT: Record<string, [string, string]> = {
  DRIVER_ASSIGNED: ["loaded", "Mark as loaded"],
  LOADING_COMPLETED: ["on_the_way", "Mark as on the way"],
  IN_TRANSIT: ["delivered", "Mark as delivered"],
};

function Line({ stages, now }: { stages: Progress["stages"]; now: string }) {
  const found = stages.findIndex((s) => s.name === now);
  const at = found < 0 ? stages.length - 1 : found; // the receipt and the money come after the last stage of the trip
  return (
    <ol className="grid gap-2 @md:grid-cols-5!">
      {stages.map((s, i) => (
        <li key={s.name} aria-current={i === at ? "step" : undefined} className={`flex gap-2 border-[#e7e5e4] @max-md:items-center! @md:flex-col! @md:border-t-2! @md:pt-2! ${i <= at ? "@md:border-[#065f46]" : ""}`}>
          <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${i <= at ? "border-[#065f46] bg-[#065f46] text-white" : "border-[#d6d3cd] bg-white"}`}>
            {i <= at && <Check className="h-3 w-3" />}
          </span>
          <span className="text-[13px]">
            <span className={i === at ? "font-bold text-[#18181b]" : i < at ? "font-semibold text-[#44403c]" : "text-[#57534e]"}>{STAGES[s.name]}</span>
            {s.at && <span className="block text-[12px] text-[#57534e]">{when(s.at)}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

/** Changes made here are saved under the broker's name. The app checks every value again. */
function Edit({ load, trip, onDone, onChange }: { load: LoadDetail; trip: Progress; onDone: () => void; onChange: () => unknown }) {
  const loaded = !["BOOKED", "DRIVER_ASSIGNED"].includes(load.status);
  const [start] = useState<Record<string, string>>(() => Object.fromEntries(trip.details.map((d) => [d.field, d.value ?? ""])));
  const [values, setValues] = useState(start);
  const { busy, error, run } = useAction(onChange);
  const changed = Object.fromEntries(Object.entries(values).filter(([k, v]) => v.trim() && v !== start[k]));
  const set = (field: string, value: string) => setValues({ ...values, [field]: value });
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void run(() => api(`/loads/${load.id}/trip`, changed)).then((ok) => ok && onDone());
      }}
    >
      <div className="grid gap-3 @sm:grid-cols-2! @2xl:grid-cols-3!">
        {trip.details
          .filter((d) => !loaded || ["driver_phone", "expected_delivery"].includes(d.field))
          .map((d) => (
            <Field key={d.field} label={d.date && d.field !== "expected_delivery" ? `${d.label} valid till` : d.label}>
              <input
                type={d.date ? "date" : d.field === "driver_phone" ? "tel" : "text"}
                value={values[d.field]}
                maxLength={d.field === "driver_name" ? 40 : 20}
                onChange={(e) => set(d.field, e.target.value)}
                className={inputStyle}
              />
            </Field>
          ))}
      </div>
      {trip.phones.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-[13px] text-[#44403c]">
          Numbers the transporter sent:
          {trip.phones.map((p) => (
            <Button key={p} onClick={() => set("driver_phone", p)}>
              Use {p}
            </Button>
          ))}
        </div>
      )}
      <p className="text-[12px] text-[#57534e]">
        {loaded
          ? "The goods are on this truck, so the vehicle and driver cannot change."
          : `Another vehicle needs its own papers, and another driver his own licence and phone.${load.status === "DRIVER_ASSIGNED" ? " Any change here except the delivery day needs your approval again." : ""}`}
      </p>
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <Button type="submit" kind="main" disabled={busy || !Object.keys(changed).length}>
          Save
        </Button>
        <Button disabled={busy} onClick={onDone}>
          Back
        </Button>
      </div>
    </form>
  );
}

export function TripCard({ load, trip, onChange }: { load: LoadDetail; trip: Progress; onChange: () => unknown }) {
  const [editing, setEditing] = useState(false);
  const { busy, error, run } = useAction(onChange);
  const next = NEXT[load.status];
  return (
    <Card title="Trip" aside={load.in_trip && !editing && <Button onClick={() => setEditing(true)}>Add or correct details</Button>}>
      <div className="space-y-5">
        <Line stages={trip.stages} now={load.status} />
        {trip.waiting_for && (
          <p className="text-[13px] text-[#44403c]">
            <strong className="text-[#18181b]">Waiting for:</strong> {trip.waiting_for}.
            {trip.ask_at && new Date(trip.ask_at) > new Date() && <span className="text-[#57534e]"> The agent asks again {when(trip.ask_at)} if there is no news.</span>}
          </p>
        )}
        {trip.problems.length > 0 && <Problem>{trip.problems.join(" ")}</Problem>}
        {editing ? (
          <Edit load={load} trip={trip} onChange={onChange} onDone={() => setEditing(false)} />
        ) : (
          <dl className="grid gap-x-4 gap-y-3 @sm:grid-cols-2! @2xl:grid-cols-3!">
            {trip.details.map((d) => (
              <div key={d.field}>
                <dt className="text-[12px] text-[#57534e]">{d.date && d.field !== "expected_delivery" ? `${d.label} valid till` : d.label}</dt>
                <dd className={`break-words text-[13px] ${d.expired ? "font-bold text-[#991b1b]" : d.value ? "font-semibold text-[#18181b]" : "text-[#57534e]"}`}>
                  {d.value ? (d.date ? day(d.value) : d.value) : "Not received"} {d.expired && <Badge tone="red">Expired</Badge>}
                </dd>
                {d.value && (
                  <dd className="text-[12px] text-[#57534e]">
                    {d.by ? `Entered by ${d.by}` : `From message ${d.message_id}`}
                    {d.ai && ", read by AI. Check the original"}
                  </dd>
                )}
              </div>
            ))}
          </dl>
        )}
        {next && !editing && (
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={busy} onClick={() => void run(() => api(`/loads/${load.id}/stage`, { stage: next[0] }))}>
              {next[1]}
            </Button>
            <span className="text-[12px] text-[#57534e]">Use this when they told you by phone. It cannot be undone.</span>
          </div>
        )}
        <Problem>{error}</Problem>
      </div>
    </Card>
  );
}
