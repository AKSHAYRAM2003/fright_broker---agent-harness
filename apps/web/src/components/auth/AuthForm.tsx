"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AlertCircle, Eye, EyeOff, Loader2 } from "lucide-react";
import { AuthShowcase } from "@/components/auth/AuthShowcase";
import { HappyRobotLogo } from "@/components/HappyRobotLogo";
import { api, useAction, usePoll } from "@/lib/api";

const small = { fontSize: "12.5px", color: "#57534e" };

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const signup = mode === "signup";
  const [form, setForm] = useState({ business: "", name: "", email: "", password: "", invite: "" });
  const { data: health } = usePoll<{ invite_needed: boolean }>(signup ? "/health" : null, 60000);
  const [remember, setRemember] = useState(false);
  const [show, setShow] = useState(false);
  const { busy, error, run } = useAction();

  const field = (key: keyof typeof form, label: string, autoComplete: string, type = "text") => (
    <div>
      <label htmlFor={key} className="auth-field-label">
        {label}
      </label>
      <div className="auth-input-group" style={{ padding: "0 12px" }}>
        <input
          id={key}
          name={key}
          type={key === "password" && show ? "text" : type}
          required
          minLength={signup && key === "password" ? 10 : undefined}
          autoComplete={autoComplete}
          value={form[key]}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
          className="auth-input"
        />
        {key === "password" && (
          <button
            type="button"
            onClick={() => setShow(!show)}
            aria-label={show ? "Hide password" : "Show password"}
            style={{ background: "none", border: "none", color: "#57534e", cursor: "pointer", padding: "8px" }}
          >
            {show ? <EyeOff size={16} /> : <Eye size={16} />}
          </button>
        )}
      </div>
    </div>
  );

  return (
    <div className="auth-wrapper">
      <AuthShowcase mode={mode} />
      <div className="auth-form-panel">
        <div className="auth-top-bar">
          <Link href="/" className="auth-brand-link" aria-label="HappyFreight home">
            <HappyRobotLogo className="h-6 sm:h-7 w-auto" />
          </Link>
          <Link href={signup ? "/login" : "/signup"} className="auth-nav-link">
            <span className="auth-nav-text">{signup ? "Sign in" : "Create an account"}</span>
            <span className="auth-nav-arrow" aria-hidden="true">
              →
            </span>
          </Link>
        </div>
        <div className="auth-form-container">
          <h1 className="auth-title">{signup ? "Set up your brokerage" : "Sign in"}</h1>
          <p className="auth-subtitle">{signup ? "You become the owner. You can add dispatchers afterwards." : "Open your loads and approvals."}</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                await api(signup ? "/signup" : "/login", signup ? form : { email: form.email, password: form.password, remember });
                router.push("/dashboard");
              });
            }}
            style={{ display: "flex", flexDirection: "column", gap: "1rem" }}
          >
            {signup && health?.invite_needed && (
              <div>
                {field("invite", "Invite code", "off")}
                <p style={{ ...small, margin: "6px 0 0" }}>New businesses join by invitation. A code works once.</p>
              </div>
            )}
            {signup && field("business", "Business name", "organization")}
            {signup && field("name", "Your name", "name")}
            {field("email", "Email", "email", "email")}
            {field("password", "Password", signup ? "new-password" : "current-password", "password")}
            {signup ? (
              <p style={{ ...small, margin: 0 }}>At least 10 characters.</p>
            ) : (
              <label style={{ ...small, display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                Keep me signed in for 30 days
              </label>
            )}
            {error && (
              <div role="alert" className="auth-alert-banner is-error">
                <AlertCircle size={16} style={{ flexShrink: 0, marginTop: "2px" }} />
                <span>{error}</span>
              </div>
            )}
            <button type="submit" disabled={busy} className="auth-submit-btn">
              <span aria-hidden="true" className="btn-curtain" />
              <span className="btn-text" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                {busy && <Loader2 size={16} className="animate-spin" />}
                {signup ? "Create account" : "Sign in"}
              </span>
              {!busy && <span className="btn-arrow">→</span>}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
