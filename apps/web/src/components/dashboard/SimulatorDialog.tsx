"use client";

import { useState } from "react";
import { api, type Transporter, useAction, usePoll } from "@/lib/api";
import { Button, Dialog, Field, inputStyle, Problem } from "./ui";

const SAMPLE = "Need 32ft MXL from Peenya to Bhiwandi tomorrow 2 PM, 14 MT pharma. Rate 52k.";
const nextYear = new Date().getFullYear() + 1;
const TRUCK = `KA01AB1234, driver Raju 98860 55555. Fitness 10 Mar ${nextYear}, insurance 15 Apr ${nextYear}, permit 20 May ${nextYear}, PUC 25 Jun ${nextYear}, driving licence 30 Jul ${nextYear}`;

export function SimulatorDialog({ onSent, onClose }: { onSent: (loadId: string | null) => void; onClose: () => void }) {
  const { data } = usePoll<Transporter[]>("/transporters", 10000);
  const [who, setWho] = useState("");
  const [phone, setPhone] = useState("+91 90000 11111");
  const [name, setName] = useState("Test shipper");
  const [text, setText] = useState("");
  const { busy, error, run } = useAction();
  return (
    <Dialog title="Send a test message" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => onSent((await api<{ load_id: string | null }>("/simulate", { phone: who || phone, name: who ? "" : name, text })).load_id));
        }}
      >
        <p className="text-[13px] text-[#57534e]">Pretend that someone wrote to you on WhatsApp. Nothing reaches a real phone.</p>
        <Field label="Who is writing?">
          <select value={who} onChange={(e) => setWho(e.target.value)} className={inputStyle}>
            <option value="">A shipper</option>
            {data?.map((t) => (
              <option key={t.id} value={t.phone}>
                {t.business_name} (transporter)
              </option>
            ))}
          </select>
        </Field>
        {!who && (
          <div className="grid gap-3 sm:grid-cols-2!">
            <Field label="Shipper's name">
              <input value={name} onChange={(e) => setName(e.target.value)} className={inputStyle} />
            </Field>
            <Field label="Made-up number">
              <input required type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} className={inputStyle} />
            </Field>
          </div>
        )}
        <Field label="Message">
          <textarea required rows={4} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} className={inputStyle} />
        </Field>
        <div className="-mt-2 flex flex-wrap">
          <Button kind="quiet" onClick={() => setText(who ? "46k final, tolls included" : SAMPLE)}>
            Use an example
          </Button>
          {who && (
            <Button kind="quiet" onClick={() => setText(TRUCK)}>
              Example after booking
            </Button>
          )}
        </div>
        <Problem>{error}</Problem>
        <Button type="submit" kind="main" disabled={busy || !text.trim()} className="w-full">
          Send
        </Button>
      </form>
    </Dialog>
  );
}
