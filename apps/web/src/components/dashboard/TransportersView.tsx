"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { api, type Transporter, useAction, usePoll } from "@/lib/api";
import { Badge, Button, Dialog, Empty, Field, inputStyle, Problem } from "./ui";

export function TransportersView({ adding, onAdding }: { adding: boolean; onAdding: (open: boolean) => void }) {
  const { data, error, refresh } = usePoll<Transporter[]>("/transporters", 10000);
  const [editing, setEditing] = useState<Transporter | null>(null);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-[#18181b]">Transporters</h1>
          <p className="text-[13px] text-[#57534e]">The agent only asks people on this list, and only for routes they serve.</p>
        </div>
        <Button kind="main" onClick={() => onAdding(true)}>
          <Plus className="h-4 w-4" /> Add transporter
        </Button>
      </div>
      <Problem>{error}</Problem>
      {data && !data.length && <Empty title="No transporters yet">Add the ones you already trust. Vehicle papers are not checked by the app yet, so check them yourself.</Empty>}
      <ul className="divide-y divide-[#f0eee9] overflow-hidden rounded-xl border border-[#e7e5e4] bg-white empty:hidden">
        {data?.map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <div className="min-w-48 flex-1">
              <p className="text-sm font-bold text-[#18181b]">{t.business_name}</p>
              <p className="text-[13px] text-[#57534e]">
                {t.contact_name} · {t.phone}
              </p>
            </div>
            <p className="flex min-w-40 flex-1 flex-wrap gap-1.5">
              {t.lanes.map((l) => (
                <Badge key={l} tone="grey">
                  {l}
                </Badge>
              ))}
            </p>
            <Badge tone={t.active ? "green" : "amber"}>{t.active ? "Active" : "Paused"}</Badge>
            <Button onClick={() => setEditing(t)} aria-label={`Edit ${t.business_name}`}>
              Edit
            </Button>
          </li>
        ))}
      </ul>
      {(adding || editing) && (
        <Editor
          key={editing?.id ?? "new"}
          t={editing}
          onSaved={refresh}
          onClose={() => {
            setEditing(null);
            onAdding(false);
          }}
        />
      )}
    </div>
  );
}

function Editor({ t, onSaved, onClose }: { t: Transporter | null; onSaved: () => unknown; onClose: () => void }) {
  const [form, setForm] = useState({ name: t?.business_name ?? "", contact: t?.contact_name ?? "", phone: t?.phone ?? "", lanes: t?.lanes.join(", ") ?? "", active: !t || !!t.active });
  const { busy, error, run } = useAction(onSaved);
  const set = (key: "name" | "contact" | "phone" | "lanes") => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });
  return (
    <Dialog title={t ? `Edit ${t.business_name}` : "Add a transporter"} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          const body = { ...form, lanes: form.lanes.split(",") };
          void run(() => (t ? api(`/transporters/${t.id}`, body, "PATCH") : api("/transporters", body))).then((ok) => ok && onClose());
        }}
      >
        <Field label="Business name">
          <input required value={form.name} onChange={set("name")} className={inputStyle} />
        </Field>
        <Field label="Contact person">
          <input value={form.contact} onChange={set("contact")} className={inputStyle} />
        </Field>
        <Field label="WhatsApp number" hint={t ? "The number decides who a message is from, so it cannot be changed. Add a new transporter instead." : undefined}>
          <input required type="tel" disabled={!!t} value={form.phone} onChange={set("phone")} placeholder="+91 …" className={`${inputStyle} disabled:bg-[#f5f4f0]`} />
        </Field>
        <Field label="Routes they serve" hint="FROM-TO, separated by commas. Example: BLR-BHW, BLR-PUN">
          <input required value={form.lanes} onChange={set("lanes")} className={inputStyle} />
        </Field>
        {t && (
          <label className="flex items-center gap-2 text-[13px]">
            <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} className="h-4 w-4 accent-[#be3420]" />
            The agent may ask them for prices
          </label>
        )}
        <Problem>{error}</Problem>
        <Button type="submit" kind="main" disabled={busy} className="w-full">
          Save
        </Button>
      </form>
    </Dialog>
  );
}
