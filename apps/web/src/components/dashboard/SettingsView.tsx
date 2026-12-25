"use client";

import { useState } from "react";
import { api, type Me, useAction, usePoll } from "@/lib/api";
import { SafetyCards } from "./Safety";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";

export function SettingsView({ me }: { me: Me }) {
  return (
    <div className="space-y-4">
      <h1 className="text-lg font-bold text-[#18181b]">Team and rules</h1>
      <div className="grid items-start gap-4 lg:grid-cols-2!">
        <Rules />
        <Team me={me} />
        <SafetyCards me={me} />
      </div>
    </div>
  );
}

function Rules() {
  const { data, error, refresh } = usePoll<{ id: string; text: string }[]>("/notes", 10000);
  const action = useAction(refresh);
  const [text, setText] = useState("");
  return (
    <Card title="Standing instructions">
      <p className="mb-3 text-[13px] text-[#57534e]">The agent sees these on every load. They cannot approve money.</p>
      <ul className="mb-3 divide-y divide-[#f0eee9]">
        {data?.map((n) => (
          <li key={n.id} className="flex items-center justify-between gap-2 py-2 text-[13px]">
            <span className="break-words">{n.text}</span>
            <Button kind="quiet" disabled={action.busy} aria-label={`Remove: ${n.text}`} onClick={() => void action.run(() => api(`/notes/${n.id}`, undefined, "DELETE"))}>
              Remove
            </Button>
          </li>
        ))}
      </ul>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run(() => api("/notes", { text })).then((ok) => ok && setText(""));
        }}
      >
        <input required value={text} maxLength={500} onChange={(e) => setText(e.target.value)} aria-label="New instruction" placeholder="Example: never use open trucks for pharma" className={inputStyle} />
        <Button type="submit" disabled={action.busy}>
          Add
        </Button>
      </form>
      <div className="mt-3">
        <Problem>{error || action.error}</Problem>
      </div>
    </Card>
  );
}

function Team({ me }: { me: Me }) {
  const { data, error, refresh } = usePoll<Omit<Me, "business">[]>("/team", 10000);
  const action = useAction(refresh);
  const empty = { name: "", email: "", password: "" };
  const [form, setForm] = useState(empty);
  const [leaving, setLeaving] = useState("");
  return (
    <Card title="People">
      <ul className="mb-4 divide-y divide-[#f0eee9]">
        {data?.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
            <span className="min-w-0">
              <strong>{p.name}</strong> <span className="break-all text-[#57534e]">{p.email}</span>
            </span>
            <span className="flex items-center gap-2">
              <Badge tone={p.role === "owner" ? "blue" : "grey"}>{p.role === "owner" ? "Owner" : "Dispatcher"}</Badge>
              {me.role === "owner" && p.role !== "owner" && (
                <Button
                  kind={leaving === p.id ? "main" : "quiet"}
                  disabled={action.busy}
                  aria-label={leaving === p.id ? `Yes, remove ${p.name}` : `Remove ${p.name}`}
                  onClick={() => (leaving === p.id ? void action.run(() => api(`/team/${p.id}`, undefined, "DELETE")) : setLeaving(p.id))}
                >
                  {leaving === p.id ? "Yes, remove" : "Remove"}
                </Button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {me.role === "owner" ? (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(() => api("/team", form)).then((ok) => ok && setForm(empty));
          }}
        >
          <h4 className="text-[13px] font-bold">Add a dispatcher</h4>
          <Field label="Name">
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputStyle} />
          </Field>
          <Field label="Email">
            <input required type="email" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={inputStyle} />
          </Field>
          <Field label="First password" hint="At least 10 characters. Tell it to them yourself; no email is sent.">
            <input required type="password" autoComplete="new-password" minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className={inputStyle} />
          </Field>
          <Button type="submit" disabled={action.busy}>
            Add dispatcher
          </Button>
        </form>
      ) : (
        <p className="text-[13px] text-[#57534e]">Only the owner can add or remove people.</p>
      )}
      <div className="mt-3">
        <Problem>{error || action.error}</Problem>
      </div>
    </Card>
  );
}
