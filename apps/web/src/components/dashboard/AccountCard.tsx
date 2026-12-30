"use client";

import { useState } from "react";
import { api, type Me, useAction } from "@/lib/api";
import { Badge, Button, Card, Field, inputStyle, Problem } from "./ui";

type Started = { key: string; uri: string; qr: string };

/** Your own password and the second step at sign-in. */
export function AccountCard({ me, onChange }: { me: Me; onChange: () => unknown }) {
  const action = useAction(onChange);
  const [password, setPassword] = useState("");
  const [started, setStarted] = useState<Started | null>(null);
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const [change, setChange] = useState({ old: "", new: "" });
  const [saved, setSaved] = useState(false);

  return (
    <Card title="Your sign-in" aside={<Badge tone={me.two_step ? "green" : "amber"}>{me.two_step ? "Two steps" : "Password only"}</Badge>}>
      <div className="space-y-4 text-[13px]">
        {!me.email_confirmed && <p className="text-[#92400e]">Your email is not confirmed yet. Open the link we sent to {me.email}.</p>}
        {recovery ? (
          <div className="space-y-2">
            <p>
              <strong>Two steps are on.</strong> Write these recovery codes down now; they are not shown again. Each works once, if you lose your phone.
            </p>
            <ul className="grid grid-cols-2 gap-1 rounded-xl bg-[#f7f6f2] p-3 font-mono">
              {recovery.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
            <Button onClick={() => setRecovery(null)}>I have written them down</Button>
          </div>
        ) : started ? (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(async () => {
                setRecovery((await api<{ recovery: string[] }>("/two-step/on", { code })).recovery);
                setStarted(null);
                setCode("");
              });
            }}
          >
            <p>Scan this with an authenticator app, such as Google Authenticator. On this phone, open it with the link instead.</p>
            {/* eslint-disable-next-line @next/next/no-img-element -- made for this person a moment ago; nothing to optimise */}
            <img src={`data:image/svg+xml,${encodeURIComponent(started.qr)}`} alt="QR code for your authenticator app" className="h-44 w-44 rounded-xl border border-[#e7e5e4]" />
            <p className="break-all text-[12px] text-[#57534e]">
              <a href={started.uri} className="font-semibold underline">
                Open in my app
              </a>
              , or type this key: <span className="font-mono">{started.key}</span>
            </p>
            <Field label="Code from the app">
              <input required inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} className={inputStyle} />
            </Field>
            <div className="flex gap-2">
              <Button type="submit" kind="main" disabled={action.busy}>
                Turn on
              </Button>
              <Button kind="quiet" onClick={() => setStarted(null)}>
                Not now
              </Button>
            </div>
          </form>
        ) : (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(async () => {
                if (me.two_step) await api("/two-step/off", { password });
                else setStarted(await api<Started>("/two-step/start", { password }));
                setPassword("");
              });
            }}
          >
            <p className="text-[#57534e]">
              {me.two_step ? "Signing in needs your password and a code from your phone." : "With two steps, somebody who learns your password still cannot get in without your phone."}
            </p>
            <Field label="Your current password">
              <input required type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputStyle} />
            </Field>
            <Button type="submit" disabled={action.busy}>
              {me.two_step ? "Turn off two steps" : "Set up two steps"}
            </Button>
          </form>
        )}
        <form
          className="space-y-2 border-t border-[#f0eee9] pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            setSaved(false);
            void action.run(() => api("/password/change", change)).then((ok) => {
              if (!ok) return;
              setChange({ old: "", new: "" });
              setSaved(true);
            });
          }}
        >
          <h4 className="font-bold">Change your password</h4>
          <Field label="Old password">
            <input required type="password" autoComplete="current-password" value={change.old} onChange={(e) => setChange({ ...change, old: e.target.value })} className={inputStyle} />
          </Field>
          <Field label="New password" hint="At least 10 characters. You are signed out on your other devices.">
            <input required type="password" autoComplete="new-password" minLength={10} value={change.new} onChange={(e) => setChange({ ...change, new: e.target.value })} className={inputStyle} />
          </Field>
          <Button type="submit" disabled={action.busy}>
            Change password
          </Button>
          {saved && <p role="status">Your password is changed.</p>}
        </form>
        <Problem>{action.error}</Problem>
      </div>
    </Card>
  );
}
