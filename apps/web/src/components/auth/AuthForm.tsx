"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Building2, Eye, EyeOff, KeyRound, Loader2, Lock, Mail, MessageSquare, Sparkles, User } from "lucide-react";
import { AuthShell, icon, muted, Notice } from "@/components/auth/AuthShell";
import { api, useAction, usePoll } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const signup = mode === "signup";
  const [form, setForm] = useState({ business: "", name: "", email: "", password: "", invite: "", code: "" });
  const [codeNeeded, setCodeNeeded] = useState(false);
  const { data: health } = usePoll<{ invite_needed: boolean }>(signup ? "/health" : null, 60000);
  const [remember, setRemember] = useState(false);
  const [show, setShow] = useState(false);
  const [method, setMethod] = useState<"whatsapp" | "email">("email");
  const { busy, error, run } = useAction();

  // Someone who is already signed in goes straight to their loads.
  useEffect(() => {
    if (signup) return;
    let here = true;
    api("/me").then(
      () => here && router.replace("/dashboard"),
      () => {},
    );
    return () => {
      here = false;
    };
  }, [signup, router]);

  const field = (key: keyof typeof form, label: string, autoComplete: string, Icon: typeof Mail, placeholder: string, type = "text") => (
    <div>
      <label htmlFor={key} className="auth-field-label">
        {label}
      </label>
      <div className="auth-input-group" style={{ padding: "0 12px" }}>
        <Icon style={icon} />
        <input
          id={key}
          name={key}
          type={key === "password" && show ? "text" : type}
          required
          minLength={signup && key === "password" ? 10 : undefined}
          autoComplete={autoComplete}
          placeholder={placeholder}
          value={form[key]}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
          className="auth-input"
        />
        {key === "password" && (
          <button
            type="button"
            onClick={() => setShow(!show)}
            aria-label={show ? "Hide password" : "Show password"}
            style={{ background: "none", border: "none", color: "#6f675c", cursor: "pointer", padding: "4px" }}
          >
            {show ? <EyeOff style={icon} /> : <Eye style={icon} />}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <AuthShell
      mode={mode}
      title={signup ? "Deploy your autonomous harness" : "Log in to your harness"}
      subtitle={signup ? "Set up your brokerage. You become the owner, and you can add dispatchers afterwards." : "Open your loads, transporter prices and approvals."}
      other={signup ? { href: "/login", label: "Sign in" } : { href: "/signup", label: "Create an account" }}
    >
          <Notice>{error}</Notice>

          {!signup && (
            <div className="auth-tab-bar" data-active={method}>
              <span className="auth-tab-pill" aria-hidden="true" />
              <button type="button" aria-pressed={method === "whatsapp"} onClick={() => setMethod("whatsapp")} className={`auth-tab-btn ${method === "whatsapp" ? "is-active" : ""}`}>
                <MessageSquare style={{ width: "14px", height: "14px", color: method === "whatsapp" ? "#059669" : "#6f675c" }} />
                WhatsApp OTP
              </button>
              <button type="button" aria-pressed={method === "email"} onClick={() => setMethod("email")} className={`auth-tab-btn ${method === "email" ? "is-active" : ""}`}>
                <Mail style={{ width: "14px", height: "14px", color: method === "email" ? "#070707" : "#6f675c" }} />
                Email &amp; Password
              </button>
            </div>
          )}

          {!signup && method === "whatsapp" ? (
            <div className="auth-form-crossfade" style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
              <div>
                <label htmlFor="phone" className="auth-field-label">
                  WhatsApp or Dispatch Mobile
                </label>
                <div className="auth-input-group" style={{ opacity: 0.6 }}>
                  <span className="auth-input-prefix">+91</span>
                  <input id="phone" type="tel" disabled placeholder="98765 43210" className="auth-input" />
                </div>
              </div>
              <p style={{ ...muted, margin: 0 }}>Signing in with a WhatsApp code is not ready yet. Please use your email and password.</p>
              <button type="button" onClick={() => setMethod("email")} className="auth-submit-btn">
                <span aria-hidden="true" className="btn-curtain" />
                <span className="btn-text">Use Email &amp; Password</span>
                <span className="btn-arrow">→</span>
              </button>
            </div>
          ) : (
            <form
              className="auth-form-crossfade"
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  const { code, ...account } = form;
                  const done = await api<{ ok: boolean }>(signup ? "/signup" : "/login", signup ? account : { email: form.email, password: form.password, remember, code });
                  if (!done.ok) {
                    setCodeNeeded(true);
                    return;
                  }
                  setForm({ ...form, password: "", code: "" }); // the browser keeps this page in memory after moving on
                  router.push("/dashboard");
                });
              }}
              style={{ display: "flex", flexDirection: "column", gap: "1rem" }}
            >
              {signup && health?.invite_needed && (
                <div>
                  {field("invite", "Invite code", "off", KeyRound, "A code works once")}
                  <p style={{ ...muted, margin: "6px 0 0" }}>New businesses join by invitation.</p>
                </div>
              )}
              {signup && (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "1rem" }}>
                  {field("business", "Brokerage / Fleet Name", "organization", Building2, "e.g. Apex Freight Logistics")}
                  {field("name", "Dispatcher / Lead Name", "name", User, "e.g. Rajesh Sharma")}
                </div>
              )}
              {field("email", signup ? "Email" : "Corporate Email", "email", Mail, "dispatcher@logistics.in", "email")}
              {field("password", signup ? "Workspace Master Password" : "Password", signup ? "new-password" : "current-password", Lock, signup ? "Minimum 10 characters" : "••••••••••••", "password")}
              {codeNeeded && (
                <div>
                  {field("code", "Code from your authenticator app", "one-time-code", KeyRound, "6 digits")}
                  <p style={{ ...muted, margin: "6px 0 0" }}>Lost your phone? Type one of your recovery codes instead.</p>
                </div>
              )}
              {signup ? (
                <div style={{ borderRadius: "8px", border: "1px solid #dad5cc", backgroundColor: "#f7f6f4", padding: "14px" }}>
                  <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "4px 8px", fontSize: "12px", textTransform: "uppercase", letterSpacing: "0.1em", color: "#070707", marginBottom: "4px" }}>
                    <span style={{ display: "flex", alignItems: "center", gap: "6px", fontWeight: 700 }}>
                      <Sparkles style={{ width: "14px", height: "14px", color: "#be3420" }} />
                      Margin Floor Rule
                    </span>
                    <span style={{ color: "#047857", fontWeight: 800 }}>₹2,500 / load</span>
                  </div>
                  <p style={{ ...muted, lineHeight: 1.5, margin: 0 }}>Below ₹2,500 or 5% margin, a booking needs your extra confirmation.</p>
                </div>
              ) : (
                <div style={{ ...muted, display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "8px", paddingTop: "4px" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                    <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                    Remember terminal (30 days)
                  </label>
                  <Link href="/forgot" style={{ color: "#57534e" }}>
                    Forgot password?
                  </Link>
                </div>
              )}
              <button type="submit" disabled={busy} className="auth-submit-btn">
                <span aria-hidden="true" className="btn-curtain" />
                <span className="btn-text" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  {busy && <Loader2 className="animate-spin" style={{ width: "16px", height: "16px" }} />}
                  {signup ? (busy ? "Deploying Workspace..." : "Deploy Autonomous Broker") : busy ? "Authenticating..." : "Sign In to Operations"}
                </span>
                {!busy && <span className="btn-arrow">→</span>}
              </button>
            </form>
          )}
    </AuthShell>
  );
}
