import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "@/components/Logo";
import { CONTACT_EMAIL, OPERATOR } from "@/lib/site";

// Same text as docs/privacy-policy.html. Change both together, and keep them true.

export const metadata: Metadata = {
  title: "Privacy policy",
  description: "What HappyFreight collects from WhatsApp messages, who receives it, how long it is kept and how to have it deleted.",
  alternates: { canonical: "/privacy" },
};

const Part = ({ id, title, children }: { id?: string; title: string; children: ReactNode }) => (
  <section id={id} className="mt-10 space-y-3">
    <h2 className="text-[22px] font-bold tracking-[-0.02em]">{title}</h2>
    {children}
  </section>
);

const List = ({ rows }: { rows: [string, string][] }) => (
  <ul className="list-disc space-y-2 pl-5">
    {rows.map(([name, text]) => (
      <li key={name}>
        <strong>{name}:</strong> {text}
      </li>
    ))}
  </ul>
);

const NoAddress = () => (
  <p className="border border-[#fde68a] bg-[#fffbeb] px-4 py-3 text-[#78350f]">A contact address has not been published yet. It will appear here before HappyFreight opens beyond testing.</p>
);

const Email = () => (
  <a href={`mailto:${CONTACT_EMAIL}`} className="text-rust underline underline-offset-4">
    {CONTACT_EMAIL}
  </a>
);

export default function PrivacyPage() {
  return (
    <div className="min-h-dvh bg-white">
      <header className="mx-auto flex max-w-[42rem] items-center px-5 py-4">
        <Link href="/" aria-label="HappyFreight home" className="inline-flex min-h-11 items-center">
          <Logo />
        </Link>
      </header>
      <main className="mx-auto max-w-[42rem] px-5 pb-20 pt-8 text-[17px] leading-relaxed">
        <h1 className="text-[36px] font-extrabold leading-[1.05] tracking-[-0.04em] sm:text-[48px]">HappyFreight privacy policy</h1>
        <p className="mt-3 text-soft">Effective 25 December 2026</p>
        <div className="mt-8 space-y-3">
          <p>HappyFreight helps freight brokers in India arrange trucks over WhatsApp. It is run by {OPERATOR} (“we”). This policy covers messages you exchange with a HappyFreight WhatsApp number.</p>
          <p>HappyFreight is currently in testing, with a small group of people who have agreed to take part.</p>
        </div>

        <Part title="You may be talking to an AI">
          <p>An AI assistant reads your messages and writes many of the replies. A person must approve a booking, a counter-offer, a price quoted to a customer or a payment reminder before it is sent.</p>
        </Part>

        <Part title="What we collect">
          <List
            rows={[
              ["Contact details", "your WhatsApp phone number, and your name or business name."],
              ["Messages", "the text, photos and voice notes you send us, our replies, and when they were sent."],
              ["Load details", "pickup and delivery places, dates, goods, weight, truck type, prices and bookings; for a booked load also the vehicle number, the driver's name, phone number and paper dates, the delivery receipt, and what was marked as paid."],
              ["Records of activity", "what the assistant did and what a person approved or rejected."],
              ["Accounts and demo requests", "if you use our website: your name, business, and email or WhatsApp number. Passwords are stored only in a form that cannot be read back."],
            ]}
          />
          <p>Please do not send ID documents, bank details, passwords or other sensitive information.</p>
        </Part>

        <Part title="How we use it">
          <p>We use this information to answer you, find trucks, compare prices, arrange bookings, keep a record of what was agreed, and find and fix problems. We do not sell it or use it for advertising.</p>
        </Part>

        <Part title="Who receives it">
          <List
            rows={[
              ["The other side of a load", "transporters receive the load details they need to give a price. Shippers and transporters receive the booking details they need."],
              ["Meta (WhatsApp)", "carries the messages, under its own privacy policy."],
              [
                "AI services",
                "OpenRouter and Experiential Labs, and the AI companies they pass requests to, process messages so the assistant can understand and answer them. We remove phone numbers we recognise from text before sending it. Photos and voice notes are sent as they are, so anything visible or spoken in them is included.",
              ],
              ["Cloudflare", "carries incoming messages from WhatsApp to our system."],
              ["Authorities", "only when the law requires it."],
            ]}
          />
          <p>Some of these companies process information outside India.</p>
        </Part>

        <Part title="How long we keep it">
          <p>
            We do not delete information automatically yet. We keep it while it is needed for testing and for the bookings it relates to, or until you ask us to delete it. After we delete it, older backup copies still contain it until newer ones replace them; copies kept in another place are removed after about three days. We may keep what the law requires us to
            keep. The companies above keep information under their own policies.
          </p>
        </Part>

        <Part title="How we protect it">
          <p>We check that incoming messages really come from WhatsApp, and limit who can open our records. No system is completely secure, so we cannot promise that nothing will ever go wrong.</p>
        </Part>

        <Part id="delete" title="Your choices, and how to delete your data">
          <p>You can ask us to show, correct or delete the information we hold about you, or withdraw your consent. You can also raise a complaint. If you are part of a load that is still open, we finish or close it first. Drivers can ask too: we remove their name, phone number, licence date and vehicle number once their trip is over.</p>
          {CONTACT_EMAIL ? (
            <p>
              Email <Email /> from any address and include the WhatsApp number you used. We may send a message to that number to confirm it is yours. We handle these requests by hand and will reply within 30 days.
            </p>
          ) : (
            <NoAddress />
          )}
          <p>You can stop our messages at any time: reply STOP, or block the number in WhatsApp.</p>
        </Part>

        <Part title="Children">
          <p>HappyFreight is for businesses. It is not meant for anyone under 18.</p>
        </Part>

        <Part title="Changes">
          <p>If this policy changes, we will update this page and the date at the top.</p>
        </Part>

        <Part title="Contact">
          <p>{OPERATOR}</p>
          {CONTACT_EMAIL ? <Email /> : <NoAddress />}
        </Part>
      </main>
    </div>
  );
}
