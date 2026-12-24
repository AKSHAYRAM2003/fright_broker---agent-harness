import Link from "next/link";
import { Logo } from "@/components/Logo";
import { OneLoad } from "@/components/landing/OneLoad";
import "./landing.css";

const RULES = [
  {
    light: "#15803d",
    title: "It does by itself",
    items: [
      "Reads text, photos and voice notes, including mixed Hindi and English",
      "Asks the shipper for the route, weight or truck if it is missing",
      "Asks your transporters for prices and reminds them, twice at most",
      "Compares the prices and proposes one",
    ],
  },
  {
    light: "#f5b700",
    title: "It asks you first",
    items: [
      "Booking a transporter",
      "Making a counter-offer",
      "Sending a price to a shipper",
      "What to do when nobody replies or a message is unclear",
      "A margin under ₹2,500 or 5% needs a second yes from you",
    ],
  },
  {
    light: "#be3420",
    title: "It is not allowed to",
    items: [
      "Hold or move money",
      "Tell a shipper what the transporter charges, or a transporter what the shipper pays",
      "Mention your margin. Its own messages are checked before they go out",
      "Save a price that is not in a real message",
      "Write to people between 9 at night and 8 in the morning, unless you approve the message",
    ],
  },
];

const QUESTIONS: [string, React.ReactNode][] = [
  ["Do my shippers and transporters install anything?", "No. They keep writing on WhatsApp as they do now. You approve on a web page that works on your phone."],
  ["What if it reads something wrong?", "It can. That is why the card shows the original message next to the price, and warns you when a price came from a photo or voice note."],
  ["What if the AI stops working?", "The load waits, you are told, and it tries again. Nothing is booked in the meantime."],
  ["What happens after the booking?", "It asks the transporter for the vehicle, driver and paper dates, follows the trip, and asks for the delivery receipt. You approve the vehicle and decide on any unclear receipt. It reminds you what is due, but it never moves money: you pay, and you mark it as paid. This is still early testing."],
  [
    "Who sees the messages?",
    <>
      You and the people you add. AI companies also process them so that HappyFreight can understand them.{" "}
      <Link href="/privacy" className="underline underline-offset-4">
        Read the privacy policy
      </Link>
      .
    </>,
  ],
  ["Can I use it for real loads today?", "Not yet. HappyFreight is in early testing with practice loads. No brokerage runs real loads on it so far."],
];

const link = "inline-flex min-h-12 items-center";

export default function Home() {
  return (
    <div className="lp overflow-x-clip">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-10 focus:bg-white focus:px-4 focus:py-3 focus:font-semibold">
        Skip to content
      </a>
      <div className="on-rust bg-rust text-white [--logo-bar:var(--color-marigold)]">
        <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-8 sm:py-5">
          <Link href="/" aria-label="HappyFreight home" className={link}>
            <Logo />
          </Link>
          <Link href="/login" className={`${link} px-1 text-[16px] font-semibold underline-offset-4 hover:underline`}>
            Sign in
          </Link>
        </header>
      </div>

      <main id="main">
        <section className="on-rust bg-rust text-white">
          <div className="mx-auto max-w-6xl px-4 pb-14 pt-12 sm:px-8 sm:pb-24 sm:pt-24">
          <h1 className="text-balance text-[clamp(3rem,7.6vw,5.6rem)] font-extrabold leading-[0.95] tracking-[-0.055em]">
            <span className="block">It chases the rates.</span> <span className="block">You approve the booking.</span>
          </h1>
          <div className="mt-8 grid gap-8 sm:mt-14 md:grid-cols-[minmax(0,1fr)_auto] md:items-end md:gap-16">
            <p className="max-w-[54ch] text-[18px] leading-relaxed sm:text-[20px]">
              For small freight brokers in India. HappyFreight is an AI that reads the WhatsApp messages your shippers and transporters send, asks for what is missing, collects prices, and brings you one booking to
              say yes or no to.
            </p>
            <div className="md:w-[19rem]">
              <Link href="/signup" className={`${link} w-full justify-center bg-white px-6 text-[17px] font-bold text-ink hover:bg-[#f9f8f6]`}>
                Create an account
              </Link>
              <p className="mt-3 text-[15px] leading-snug">In early testing, with practice loads only. You may need an invite code.</p>
            </div>
          </div>
          </div>
        </section>

        <OneLoad />

        <section aria-labelledby="rules" className="mx-auto max-w-6xl px-4 pt-16 sm:px-8 sm:pt-28">
          <h2 id="rules" className="max-w-[16ch] text-[34px] font-extrabold leading-[1.02] tracking-[-0.04em] sm:text-[56px]">
            What it may do, and what it may not
          </h2>
          <div className="mt-10 grid gap-12 md:grid-cols-3 md:gap-10">
            {RULES.map(({ light, title, items }) => (
              <div key={title}>
                <h3 className="flex items-center gap-3 text-[22px] font-bold tracking-[-0.02em]">
                  <span aria-hidden="true" className="h-5 w-5 shrink-0 rounded-full border-2 border-ink" style={{ background: light }} />
                  {title}
                </h3>
                <ul className="mt-4 border-t border-line text-[16px] leading-snug">
                  {items.map((item) => (
                    <li key={item} className="border-b border-line py-3">
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>

        <section aria-labelledby="questions" className="mx-auto max-w-6xl px-4 py-20 sm:px-8 sm:py-28">
          <h2 id="questions" className="text-[34px] font-extrabold leading-[1.02] tracking-[-0.04em] sm:text-[56px]">
            Before you try it
          </h2>
          <dl className="mt-10 grid gap-x-16 gap-y-9 md:grid-cols-2">
            {QUESTIONS.map(([question, answer]) => (
              <div key={question}>
                <dt className="text-[19px] font-bold leading-snug tracking-[-0.015em]">{question}</dt>
                <dd className="mt-1.5 max-w-[54ch] text-[16px] leading-relaxed text-soft">{answer}</dd>
              </div>
            ))}
          </dl>
        </section>
      </main>

      <footer className="on-rust bg-road text-white [--logo-bar:var(--color-marigold)]">
        <div className="mx-auto max-w-6xl px-4 pb-8 pt-14 sm:px-8 sm:pt-20">
          <div className="flex flex-col gap-7 md:flex-row md:items-end md:justify-between">
            <div>
              <h2 className="text-[34px] font-extrabold leading-[1.02] tracking-[-0.04em] sm:text-[48px]">Try it with a practice load</h2>
              <p className="mt-3 max-w-[52ch] text-[17px] leading-relaxed">Write as a shipper, answer as a transporter, and see the card arrive. Practice messages never reach a real phone.</p>
            </div>
            <Link href="/signup" className={`${link} shrink-0 justify-center bg-white px-8 text-[17px] font-bold text-ink hover:bg-[#f9f8f6]`}>
              Create an account
            </Link>
          </div>
          <div className="mt-14 flex flex-wrap items-center justify-between gap-x-8 gap-y-2 border-t border-white/30 pt-5 text-[15px]">
            <Logo />
            <nav aria-label="Footer" className="flex gap-7">
              <Link href="/login" className={`${link} underline-offset-4 hover:underline`}>
                Sign in
              </Link>
              <Link href="/privacy" className={`${link} underline-offset-4 hover:underline`}>
                Privacy
              </Link>
            </nav>
          </div>
        </div>
      </footer>
    </div>
  );
}
