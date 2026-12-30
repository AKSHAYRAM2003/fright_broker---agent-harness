"use client";

import Link from "next/link";
import { useState } from "react";
import { Loader2, Lock, Mail } from "lucide-react";
import { AuthShell, icon, muted, Notice } from "@/components/auth/AuthShell";
import { api, useAction } from "@/lib/api";

const PAGES = {
  password: { title: "Choose your password", subtitle: "Only you will know it. Use at least 10 characters.", button: "Save password", done: "Your password is saved. You can sign in with it now." },
  forgot: { title: "Forgot your password?", subtitle: "We send you a link to choose a new one.", button: "Send me a link", done: "" },
  confirm: { title: "Confirm your email", subtitle: "One click, so we know that we can reach you.", button: "Confirm my email", done: "Thank you. Your email is confirmed." },
};

/** The pages that links in our messages open. The secret is after the # in the address, so it never reaches a server's logs. */
export function LinkForm({ page }: { page: keyof typeof PAGES }) {
  const { title, subtitle, button, done } = PAGES[page];
  const [text, setText] = useState("");
  const [finished, setFinished] = useState("");
  const { busy, error, run } = useAction();

  const send = async () => {
    const token = window.location.hash.slice(1);
    if (page === "forgot") {
      const { mail } = await api<{ mail: boolean }>("/password/forgot", { email: text });
      setFinished(
        mail
          ? "If this email has an account, a link is on its way. It works for one hour. Look in your spam folder too."
          : "This service does not send emails yet. If you are a dispatcher, ask your owner for a new link. If you are the owner, contact whoever gave you your invite code.",
      );
      return;
    }
    await api(page === "password" ? "/password" : "/confirm", page === "password" ? { token, password: text } : { token });
    setFinished(done);
  };

  return (
    <AuthShell mode="login" title={title} subtitle={subtitle} other={{ href: "/login", label: "Sign in" }}>
      <Notice>{error}</Notice>
      {finished ? (
        <div role="status" style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <p style={{ ...muted, fontSize: "14px", lineHeight: 1.6, margin: 0 }}>{finished}</p>
          <Link href={page === "confirm" ? "/dashboard" : "/login"} className="auth-submit-btn" style={{ textDecoration: "none" }}>
            <span aria-hidden="true" className="btn-curtain" />
            <span className="btn-text">{page === "confirm" ? "Open my loads" : "Go to sign in"}</span>
            <span className="btn-arrow">→</span>
          </Link>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void run(send);
          }}
          style={{ display: "flex", flexDirection: "column", gap: "1rem" }}
        >
          {page !== "confirm" && (
            <div>
              <label htmlFor="value" className="auth-field-label">
                {page === "forgot" ? "Email" : "New password"}
              </label>
              <div className="auth-input-group" style={{ padding: "0 12px" }}>
                {page === "forgot" ? <Mail style={icon} /> : <Lock style={icon} />}
                <input
                  id="value"
                  required
                  type={page === "forgot" ? "email" : "password"}
                  autoComplete={page === "forgot" ? "email" : "new-password"}
                  minLength={page === "password" ? 10 : undefined}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  className="auth-input"
                />
              </div>
            </div>
          )}
          <button type="submit" disabled={busy} className="auth-submit-btn">
            <span aria-hidden="true" className="btn-curtain" />
            <span className="btn-text" style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              {busy && <Loader2 className="animate-spin" style={{ width: "16px", height: "16px" }} />}
              {button}
            </span>
            {!busy && <span className="btn-arrow">→</span>}
          </button>
        </form>
      )}
    </AuthShell>
  );
}
