"use client";

import React from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

interface AuthShowcaseProps {
  mode: "login" | "signup";
}

const POINTS = [
  "Nothing is booked and no price is promised without your approval.",
  "Every price is checked against the message it came from.",
  "Every decision is saved with the name of who made it.",
];

export const AuthShowcase: React.FC<AuthShowcaseProps> = ({ mode }) => {
  return (
    <div className="auth-showcase-panel">
      {/* Background Tactile Grid */}
      <div className="auth-showcase-grid-bg" />

      {/* Top Header / Brand Logo & Corridor Ping */}
      <div className="auth-showcase-header">
        <Link href="/" className="auth-showcase-logo-link" aria-label="HappyFreight - Return to Home">
          <svg
            data-logo="logo"
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 41 41.4"
            style={{ height: "26px", width: "auto", flexShrink: 0 }}
          >
            <g id="logogram" transform="translate(0, 0.7)">
              <path
                d="M24 0H16V12.0632C15.9663 14.2434 14.1885 16 12.0005 16H0V24H8.68629C10.808 24 12.8429 23.1571 14.3431 21.6569L21.6569 14.3431C23.1571 12.8429 24 10.808 24 8.68629V0Z"
                fill="#ffffff"
              />
              <path
                d="M16 40H24V27.9368C24.0337 25.7566 25.8115 24 27.9995 24H40V16H31.3137C29.192 16 27.1571 16.8429 25.6569 18.3431L18.3431 25.6569C16.8429 27.1571 16 29.192 16 31.3137V40Z"
                fill="#be3420"
              />
            </g>
          </svg>
          <span style={{ fontSize: "18px", fontWeight: "700", letterSpacing: "-0.035em", color: "#ffffff", whiteSpace: "nowrap" }}>
            Happy<span style={{ color: "#be3420" }}>Freight</span>
          </span>
        </Link>
      </div>

      {/* Center Showcase Content */}
      <div style={{ position: "relative", zIndex: 10, margin: "auto 0", padding: "2rem 0" }}>
        <h2
          style={{
            fontSize: "2.15rem",
            fontWeight: "700",
            letterSpacing: "-0.03em",
            lineHeight: 1.15,
            color: "#ffffff",
            margin: "0 0 1rem 0",
            textWrap: "balance",
          }}
        >
          You approve the money.{" "}
          <span style={{ color: "#dfdbd5" }}>{mode === "login" ? "The agent does the chasing." : "The agent asks, compares and follows up."}</span>
        </h2>

        <p
          style={{
            fontSize: "14.5px",
            lineHeight: 1.6,
            color: "#dfdbd5",
            maxWidth: "46ch",
            marginBottom: "2rem",
            textWrap: "pretty",
          }}
        >
          HappyFreight reads freight enquiries, asks your transporters for prices and brings you one card to decide on.
        </p>

        <ul style={{ listStyle: "none", margin: 0, padding: 0, borderTop: "1px solid #262626" }}>
          {POINTS.map((point) => (
            <li key={point} style={{ borderBottom: "1px solid #262626", padding: "12px 0", fontSize: "14px", color: "#ffffff" }}>
              {point}
            </li>
          ))}
        </ul>
      </div>

      {/* Bottom Security Footer */}
      <div
        style={{
          position: "relative",
          zIndex: 10,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "8px 12px",
          borderTop: "1px solid #222222",
          paddingTop: "1.25rem",
          fontSize: "12px",
          fontFamily: "var(--font-suisse, monospace)",
          textTransform: "uppercase",
          letterSpacing: "0.1em",
          color: "#dfdbd5",
        }}
      >
        <Link
          href="/"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "4px",
            color: "#dfdbd5",
            textDecoration: "none",
            transition: "color 0.15s ease",
          }}
        >
          <span>HappyFreight Platform</span>
          <ArrowUpRight style={{ width: "12px", height: "12px" }} />
        </Link>
      </div>
    </div>
  );
};

