import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { OPERATOR, SITE_URL } from "@/lib/site";
import "./globals.css";

// Geist, under the SIL Open Font License (fonts/OFL.txt). The second file adds ₹ and accented letters.
const geist = localFont({
  src: "./fonts/geist-latin.woff2",
  weight: "100 900",
  variable: "--font-geist",
  declarations: [{ prop: "unicode-range", value: "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215" }],
});
const geistExtra = localFont({
  src: "./fonts/geist-latin-ext.woff2",
  weight: "100 900",
  variable: "--font-geist-extra",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+0100-0130, U+0132-0151, U+0154-02BA, U+20A0-20AB, U+20AD-20C0" }],
});

const title = "HappyFreight: WhatsApp loads, priced and ready for your approval";
const description =
  "For small freight brokers in India. HappyFreight reads WhatsApp messages from shippers and transporters, collects prices and brings you a booking to approve. In early testing.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: title, template: `%s | ${OPERATOR}` },
  description,
  applicationName: OPERATOR,
  openGraph: { title, description, url: "/", siteName: OPERATOR, locale: "en_IN", type: "website" },
  twitter: { card: "summary_large_image", title, description },
};

export const viewport: Viewport = { themeColor: "#be3420", colorScheme: "light" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" className={`${geist.variable} ${geistExtra.variable} antialiased`}>
      <body>{children}</body>
    </html>
  );
}
