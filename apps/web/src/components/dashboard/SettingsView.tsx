"use client";

import { useState } from "react";
import { api, type Colleague, type Me, useAction, usePoll } from "@/lib/api";
import { AccountCard } from "./AccountCard";
import { SafetyCards } from "./Safety";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";
import { WhatsAppCard } from "./WhatsAppCard";

export function SettingsView({ me, onChange }: { me: Me; onChange: () => unknown }) {
  return (
    <div className="space-y-4">
      <h1 className="text-lg font-bold text-[#18181b]">Team and rules</h1>
      <div className="grid items-start gap-4 lg:grid-cols-2!">
        <Rules />
        <WhatsAppCard me={me} />
        <Team me={me} />
        <AccountCard me={me} onChange={onChange} />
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
  const { data, error, refresh } = usePoll<Colleague[]>("/team", 10000);
  const action = useAction(refresh);
  const empty = { name: "", email: "" };
  const [link, setLink] = useState<{ name: string; url: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const show = (name: string, path: string) => {
    setLink({ name, url: `${window.location.origin}${path}` });
    setCopied(false);
  };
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
              <Badge tone={p.role === "owner" ? "blue" : p.joined ? "grey" : "amber"}>{p.role === "owner" ? "Owner" : p.joined ? "Dispatcher" : "Has not joined yet"}</Badge>
              {me.role === "owner" && p.role !== "owner" && (
                <Button kind="quiet" disabled={action.busy} aria-label={`New link for ${p.name}`} onClick={() => void action.run(async () => show(p.name, (await api<{ path: string }>(`/team/${p.id}/link`, {})).path))}>
                  New link
                </Button>
              )}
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
      {link && (
        <div role="status" className="mb-4 space-y-2 rounded-xl border border-[#a7f3d0] bg-[#ecfdf5] p-3 text-[13px]">
          <p>
            Send this link to <strong>{link.name}</strong>, for example on WhatsApp. They choose their own password with it. It works once, for 7 days.
          </p>
          <input readOnly aria-label="Link to pass on" value={link.url} onFocus={(e) => e.target.select()} className={inputStyle} />
          <div className="flex gap-2">
            <Button onClick={() => void navigator.clipboard.writeText(link.url).then(() => setCopied(true))}>{copied ? "Copied" : "Copy link"}</Button>
            <Button kind="quiet" onClick={() => setLink(null)}>
              Done
            </Button>
          </div>
        </div>
      )}
      {me.role === "owner" ? (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(async () => show(form.name, (await api<{ path: string }>("/team", form)).path)).then((ok) => ok && setForm(empty));
          }}
        >
          <h4 className="text-[13px] font-bold">Add a dispatcher</h4>
          <Field label="Name">
            <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={inputStyle} />
          </Field>
          <Field label="Email">
            <input required type="email" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className={inputStyle} />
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
