import type { Metadata } from "next";
import { LinkForm } from "@/components/auth/LinkForm";

export const metadata: Metadata = { title: "Forgot password", robots: { index: false }, referrer: "no-referrer" };

export default function Page() {
  return <LinkForm page="forgot" />;
}
