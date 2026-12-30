"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { AlertCircle, ShieldCheck } from "lucide-react";
import { AuthShowcase } from "@/components/auth/AuthShowcase";
import { BrandLogo } from "@/components/BrandLogo";

export const muted = { fontSize: "12.5px", color: "#57534e" };
export const icon = { width: "16px", height: "16px", color: "#6f675c", flexShrink: 0 };

export const Notice = ({ children }: { children?: string }) => (
  <div role="alert" className={`auth-expand-panel ${children ? "is-open" : ""}`} style={{ marginBottom: children ? "1.25rem" : 0 }}>
    <div className="auth-expand-inner">
      {children && (
        <div className="auth-alert-banner is-error">
          <AlertCircle style={{ ...icon, marginTop: "2px", color: "#ef4444" }} />
          <span>{children}</span>
        </div>
      )}
    </div>
  </div>
);

/** The frame around every sign-in page. */
export function AuthShell({ mode, title, subtitle, other, children }: { mode: "login" | "signup"; title: string; subtitle: string; other: { href: string; label: string }; children: ReactNode }) {
  return (
    <div className="auth-wrapper">
      <AuthShowcase mode={mode} />
      <div className="auth-form-panel">
        <div className="auth-top-bar">
          <Link href="/" className="auth-brand-link" aria-label="HappyFreight - Return to Home">
            <BrandLogo className="h-6 sm:h-7 w-auto" />
          </Link>
          <Link href={other.href} className="auth-nav-link">
            <span className="auth-nav-text">{other.label}</span>
            <span className="auth-nav-arrow" aria-hidden="true">
              →
            </span>
          </Link>
        </div>

        <div className={`auth-form-container ${mode === "signup" ? "auth-form-container-wide" : ""}`}>
          <h1 className="auth-title">{title}</h1>
          <p className="auth-subtitle">{subtitle}</p>
          {children}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderTop: "1px solid rgba(218, 213, 204, 0.7)",
            paddingTop: "1.25rem",
            fontSize: "12px",
            textTransform: "uppercase",
            letterSpacing: "0.1em",
            color: "#57534e",
          }}
        >
          <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <ShieldCheck style={{ width: "16px", height: "16px", color: "#059669" }} />
            Every booking waits for you
          </span>
          <Link href="/privacy" style={{ color: "#57534e", textDecoration: "none" }}>
            Privacy Policy
          </Link>
        </div>
      </div>
    </div>
  );
}
