import type { Metadata } from "next";
import { SITE_URL } from "@/lib/site";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: "HappyFreight | Autonomous Freight Operations Harness",
  description:
    "Autonomous AI agents for Indian freight corridors — reading WhatsApp messages, asking transporters for prices, and sending no price until the broker says yes.",
  keywords: [
    "Enterprise AI",
    "Agentic Workflows",
    "Autonomous Operations",
    "Freight Broker AI",
    "Logistics Automation",
    "HappyFreight",
  ],
  authors: [{ name: "HappyFreight" }],
  openGraph: {
    title: "HappyFreight | Autonomous Freight Operations Harness",
    description:
      "Autonomous AI agents for Indian freight corridors — reading WhatsApp messages, asking transporters for prices, and sending no price until the broker says yes.",
    url: "/",
    siteName: "HappyFreight",
    images: [
      {
        url: "/images/cdn/hero_still.png",
        width: 1200,
        height: 630,
        alt: "HappyFreight Autonomous Operations Harness",
      },
    ],
    locale: "en_US",
    type: "website",
  },
  icons: {
    icon: [
      { url: "/favicon.svg", type: "image/svg+xml" },
      { url: "/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/favicon.ico", sizes: "any" },
    ],
    shortcut: "/favicon.svg",
    apple: [
      { url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
    ],
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      data-theme="light"
      data-mode="light"
      suppressHydrationWarning
      className="scroll-smooth antialiased"
    >
      <head>
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
        <link
          rel="icon"
          href="/favicon-32x32.png"
          sizes="32x32"
          type="image/png"
        />
        <link rel="icon" href="/favicon.ico" sizes="any" />
        <link
          rel="apple-touch-icon"
          href="/apple-touch-icon.png"
          sizes="180x180"
        />
      </head>
      <body suppressHydrationWarning>{children}</body>
    </html>
  );
}
