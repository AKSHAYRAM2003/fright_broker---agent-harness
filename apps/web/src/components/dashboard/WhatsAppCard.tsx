"use client";

import { useState } from "react";
import { api, type Me, useAction, usePoll, when, type WhatsAppState } from "@/lib/api";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";

const TEMPLATE: Record<string, string> = { hf_rate_request: "Rate request", hf_message_waiting: "“You have a message, please reply”" };
const REVIEW: Record<string, { label: string; tone: "green" | "amber" | "red" }> = {
  APPROVED: { label: "Approved", tone: "green" },
  PENDING: { label: "Meta is checking", tone: "amber" },
  REJECTED: { label: "Refused by Meta", tone: "red" },
  PAUSED: { label: "Paused by Meta", tone: "red" },
  DISABLED: { label: "Switched off by Meta", tone: "red" },
  NOT_ACCEPTED: { label: "Could not be handed in", tone: "red" },
};
const split = (text: string) => text.split(/[\n,]/).map((n) => n.trim()).filter(Boolean);

export function WhatsAppCard({ me }: { me: Me }) {
  const { data, error, refresh } = usePoll<WhatsAppState>("/whatsapp", 10000);
  const action = useAction(refresh);
  const owner = me.role === "owner";
  const [leaving, setLeaving] = useState(false);
  const state = data?.state;
  return (
    <Card
      title="WhatsApp"
      aside={state && <Badge tone={state === "connected" ? "green" : state === "disconnected" ? "red" : "grey"}>{state === "connected" ? "Connected" : state === "disconnected" ? "Not connected" : "Simulated"}</Badge>}
    >
      {data?.state === "connected" ? (
        <div className="space-y-3 text-[13px]">
          <p>
            <strong>{data.number}</strong> {data.name} <span className="text-[#57534e]">since {when(data.connected_at)}</span>
          </p>
          <div>
            <p className="mb-1 text-[#57534e]">After 24 hours of silence, WhatsApp takes only these approved messages:</p>
            <ul className="divide-y divide-[#f0eee9]">
              {data.templates.map((t) => (
                <li key={t.name} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  {TEMPLATE[t.name] ?? t.name}
                  <Badge tone={REVIEW[t.status]?.tone ?? "amber"}>{REVIEW[t.status]?.label ?? t.status.toLowerCase().replaceAll("_", " ")}</Badge>
                </li>
              ))}
            </ul>
          </div>
          {owner && (
            <>
              <TestList key={data.only.join()} only={data.only} busy={action.busy} save={(only) => void action.run(() => api("/whatsapp", { only }, "PATCH"))} />
              <div className="flex flex-wrap gap-2">
                <Button disabled={action.busy} onClick={() => void action.run(() => api("/whatsapp/check", {}))}>
                  Check with Meta again
                </Button>
                <Button
                  kind={leaving ? "main" : "quiet"}
                  disabled={action.busy}
                  onClick={() => (leaving ? void action.run(() => api("/whatsapp", undefined, "DELETE")).then(() => setLeaving(false)) : setLeaving(true))}
                >
                  {leaving ? "Yes, stop using this number" : "Disconnect"}
                </Button>
              </div>
            </>
          )}
        </div>
      ) : data ? (
        <div className="space-y-3 text-[13px]">
          <p className="text-[#57534e]">
            {state === "disconnected"
              ? "No messages come in or go out. Connect a number to carry on."
              : "Messages are made up here and reach nobody. Connect your WhatsApp Business number to work with real people."}
          </p>
          {!data.possible ? (
            <p className="text-[#57534e]">This service is not set up for real WhatsApp yet.</p>
          ) : owner ? (
            <Connect busy={action.busy} connect={(form) => void action.run(() => api("/whatsapp", form))} />
          ) : (
            <p className="text-[#57534e]">Only the owner can connect a number.</p>
          )}
        </div>
      ) : null}
      <div className="mt-3">
        <Problem>{error || action.error}</Problem>
      </div>
    </Card>
  );
}

function Connect({ busy, connect }: { busy: boolean; connect: (form: object) => void }) {
  const [form, setForm] = useState({ number_id: "", account_id: "", token: "", only: "" });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        connect({ ...form, only: split(form.only) });
      }}
    >
      <Field label="Phone number ID" hint="From your Meta app, under WhatsApp, API setup. It is not the phone number itself.">
        <input required inputMode="numeric" autoComplete="off" value={form.number_id} onChange={set("number_id")} className={inputStyle} />
      </Field>
      <Field label="WhatsApp Business account ID" hint="On the same page.">
        <input required inputMode="numeric" autoComplete="off" value={form.account_id} onChange={set("account_id")} className={inputStyle} />
      </Field>
      <Field label="Access token" hint="A permanent one from a system user. It is saved encrypted and never shown again.">
        <input required type="password" autoComplete="off" value={form.token} onChange={set("token")} className={inputStyle} />
      </Field>
      <Field label="Only these phone numbers (optional)" hint="For a first try: one per line. Everybody else is ignored until you empty this list.">
        <textarea rows={2} value={form.only} onChange={set("only")} placeholder="+91 98000 00000" className={inputStyle} />
      </Field>
      <Button type="submit" kind="main" disabled={busy}>
        {busy ? "Checking with Meta…" : "Connect WhatsApp"}
      </Button>
    </form>
  );
}

function TestList({ only, busy, save }: { only: string[]; busy: boolean; save: (only: string[]) => void }) {
  const [text, setText] = useState(only.join("\n"));
  return (
    <form
      className="space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        save(split(text));
      }}
    >
      <Field label="Only these phone numbers" hint={only.length ? "Everybody else is ignored." : "The list is empty, so everybody can write and be written to."}>
        <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} className={inputStyle} />
      </Field>
      <Button type="submit" disabled={busy || split(text).join() === only.join()}>
        Save list
      </Button>
    </form>
  );
}
