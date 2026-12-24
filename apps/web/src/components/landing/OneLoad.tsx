import type { ReactNode } from "react";

/* One made-up load. Its messages, checks and card follow evals/scenarios.py and `python -m harness.cli`,
   so change them here if the product starts to behave differently. */

const Said = ({ who, children }: { who: string; children: ReactNode }) => (
  <figure className="w-fit max-w-[34rem] rounded-xl border border-[#d6d3cd] bg-white px-3.5 py-2.5">
    <figcaption className="text-[13px] font-semibold text-soft">{who}</figcaption>
    <div className="text-[16px] leading-snug">{children}</div>
  </figure>
);

const Sent = ({ to, children }: { to: string; children: ReactNode }) => (
  <figure className="ml-auto w-fit max-w-[34rem] rounded-xl border border-[#a7f3d0] bg-[#ecfdf5] px-3.5 py-2.5">
    <figcaption className="text-[13px] font-semibold text-[#065f46]">HappyFreight to {to}</figcaption>
    <div className="text-[16px] leading-snug">{children}</div>
  </figure>
);

const Slip = ({ rows }: { rows: [string, string | null][] }) => (
  <dl className="mt-4 border-t border-line text-[15px]">
    {rows.map(([label, value]) => (
      <div key={label} className="flex justify-between gap-4 border-b border-line py-2">
        <dt className="text-soft">{label}</dt>
        <dd className={`text-right font-semibold ${value ? "" : "text-rust"}`}>{value ?? "Missing"}</dd>
      </div>
    ))}
  </dl>
);

const Step = ({ time, title, body, slip, children }: { time: string; title: string; body: string; slip?: [string, string | null][]; children: ReactNode }) => (
  <li className="lp-step">
    <time className="lp-stone">{time}</time>
    <div className="lp-people space-y-3">{children}</div>
    <div className="lp-agent">
      <h3 className="text-[20px] font-bold leading-tight tracking-[-0.02em] sm:text-[22px]">{title}</h3>
      <p className="mt-1.5 max-w-[46ch] text-[16px] leading-relaxed text-soft">{body}</p>
      {slip && <Slip rows={slip} />}
    </div>
  </li>
);

const WAVE = [5, 9, 14, 8, 18, 22, 12, 7, 16, 24, 19, 10, 6, 13, 20, 15, 8, 11, 17, 9, 5, 12, 7, 4];

const VoiceNote = () => (
  <>
    <svg viewBox="0 0 150 28" className="my-1.5 h-7 w-[180px] max-w-full text-soft" role="img" aria-label="Voice note, 4 seconds">
      <path fill="currentColor" d="M2 5v18l14-9z" />
      {WAVE.map((h, i) => (
        <rect key={i} x={26 + i * 5} y={14 - h / 2} width="2.5" height={h} fill="currentColor" />
      ))}
    </svg>
    <p className="text-[14px] text-soft">
      Heard as: <span lang="hi-Latn">“46,000 final, toll shamil hai”</span>
    </p>
  </>
);

const PhotoOfSlip = () => (
  <svg viewBox="0 0 240 130" className="my-1.5 w-[240px] max-w-full" role="img" aria-label="Photo of a handwritten slip: Bhiwandi, 14 ton, 49,500 total, toll extra">
    <rect width="240" height="130" fill="#8a7f74" />
    <g transform="rotate(-3 120 65)">
      <rect x="22" y="14" width="196" height="104" fill="#fdfcf7" />
      <path d="M22 44h196M22 68h196M22 92h196" stroke="#b9cfe4" />
      <g fill="#1e3a8a" fontFamily="'Segoe Print','Bradley Hand','Comic Sans MS',cursive" fontSize="18">
        <text x="34" y="39">Bhiwandi, 14 ton</text>
        <text x="34" y="64" fontWeight="700">49,500 total</text>
        <text x="34" y="88">toll extra</text>
      </g>
    </g>
  </svg>
);

const Money = ({ label, children }: { label: string; children: ReactNode }) => (
  <div>
    <dt className="text-[13px] text-soft">{label}</dt>
    <dd className="text-[17px] font-semibold tabular-nums">{children}</dd>
  </div>
);

const Card = () => (
  <div className="rounded-xl border-2 border-rust bg-white">
    <div className="border-b border-[#e7e5e4] px-4 py-3.5 sm:px-6">
      <h3 className="text-[20px] font-bold leading-tight tracking-[-0.02em] sm:text-[24px]">Book Sharma for ₹46,000?</h3>
      <p className="mt-0.5 text-[14px] text-soft">Peenya to Bhiwandi, 6 Jan, 2 PM</p>
    </div>
    <div className="space-y-5 p-4 sm:p-6">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        <div>
          <dt className="text-[13px] text-soft">Your margin</dt>
          <dd className="text-[17px] font-bold tabular-nums text-[#065f46]">₹6,000 (11.54%)</dd>
        </div>
        <Money label="Shipper pays">₹52,000</Money>
        <Money label="Transporter gets">₹46,000</Money>
        <Money label="Advance">₹32,200</Money>
      </dl>
      <ul className="space-y-1 border border-[#fde68a] bg-[#fffbeb] px-3.5 py-2.5 text-[15px] leading-snug text-[#78350f]">
        <li>The transporter’s price was read from a voice note by AI. Listen to it before approving.</li>
        <li>Vehicle papers have not been checked.</li>
      </ul>
      <div>
        <h4 className="mb-2 text-[14px] font-bold">Exactly what will be sent</h4>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <div className="rounded-xl border border-[#a7f3d0] bg-[#ecfdf5] px-3.5 py-2.5 text-[15px] leading-snug">
            <p className="text-[13px] font-semibold text-[#065f46]">To Sharma</p>
            Namaste Sharma Ji, booking confirmed: Peenya to Bhiwandi, loading 6 Jan, 2 PM. Rate ₹46,000 (tolls included). Please send the vehicle number and driver’s name and phone.
          </div>
          <div className="rounded-xl border border-[#a7f3d0] bg-[#ecfdf5] px-3.5 py-2.5 text-[15px] leading-snug">
            <p className="text-[13px] font-semibold text-[#065f46]">To the shipper</p>
            Namaste, your load Peenya to Bhiwandi is booked. Loading: 6 Jan, 2 PM. We will share vehicle and driver details soon.
          </div>
        </div>
      </div>
      <fieldset>
        <legend className="mb-2.5 text-[15px] font-bold">Try it. What would you say?</legend>
        <div className="flex flex-wrap gap-4">
          <label className="lp-choice">
            <input type="radio" name="decision" id="say-yes" />
            Book and send
          </label>
          <label className="lp-choice">
            <input type="radio" name="decision" id="say-no" />
            Reject
          </label>
        </div>
      </fieldset>
    </div>
  </div>
);

const Result = ({ when, title, children }: { when: "none" | "yes" | "no"; title: string; children: ReactNode }) => (
  <div className="lp-result" data-for={when}>
    <p className="text-[24px] font-extrabold leading-tight tracking-[-0.03em] sm:text-[32px]">{title}</p>
    <p className="mt-1.5 max-w-[52ch] text-[16px] leading-relaxed text-soft">{children}</p>
  </div>
);

export const OneLoad = () => (
  <section aria-labelledby="one-load">
    <div className="mx-auto max-w-6xl px-4 pb-10 pt-14 sm:px-8 sm:pb-14 sm:pt-24">
      <h2 id="one-load" className="max-w-[18ch] text-[34px] font-extrabold leading-[1.02] tracking-[-0.04em] sm:text-[56px]">
        Follow one load to the gate
      </h2>
      <p className="mt-4 max-w-[56ch] text-[17px] leading-relaxed text-soft">This is an example. The people, messages and prices are made up, but each step is what HappyFreight is built to do.</p>
    </div>

    <div className="lp-road">
      <ol className="space-y-14 pb-14 sm:space-y-20 sm:pb-20">
        <Step
          time="10:02"
          title="It saves what is there and spots what is not"
          body="The shipper left out the weight and the truck, so HappyFreight asks. No transporter hears about the load until it knows both."
          slip={[
            ["Route", "Peenya to Bhiwandi"],
            ["Loading", "6 Jan, 2 PM"],
            ["Goods", "Pharma"],
            ["Shipper’s rate", "₹52,000"],
            ["Weight", null],
            ["Truck", null],
          ]}
        >
          <Said who="Shipper">Need truck Peenya to Bhiwandi 6 Jan 2 PM, pharma, rate 52k</Said>
          <Sent to="the shipper">Namaste ji! How many tonnes is it, and which truck do you need (32ft MXL, 10 wheeler)?</Sent>
        </Step>
        <Step time="10:09" title="It asks your transporters for prices" body="It only writes to people on your own list, and looks for those who run this route. They see the load, not the shipper’s rate.">
          <Said who="Shipper">14 ton, 32ft MXL</Said>
          <Sent to="Sharma and Patil">Peenya to Bhiwandi, 32ft multi-axle, pharma, 14 tonnes, loading 6 Jan, 2 PM. Please reply with your best freight rate and vehicle availability.</Sent>
        </Step>
        <Step time="10:15" title="“Batata hu” is not a price" body="So no price is saved, and it asks again. If someone stays silent after two messages, it stops chasing and tells you.">
          <Said who="Patil">
            <span lang="hi-Latn">ok bhai gaadi hai, batata hu</span>
          </Said>
          <Sent to="Patil">Namaste ji, please share your total rate in full digits.</Sent>
        </Step>
        <Step
          time="10:21"
          title="It listens to voice notes"
          body="Each voice note is read twice. If the two readings do not agree on a number, it asks the sender to type it."
          slip={[["Sharma", "₹46,000, tolls included"]]}
        >
          <Said who="Sharma">
            <VoiceNote />
          </Said>
        </Step>
        <Step
          time="10:34"
          title="It reads photos, then compares"
          body="It waits up to 30 minutes for others to answer, so you see the best price and not just the first one."
          slip={[
            ["Sharma", "₹46,000, tolls included"],
            ["Patil", "₹49,500, tolls extra"],
          ]}
        >
          <Said who="Patil">
            <PhotoOfSlip />
          </Said>
        </Step>
      </ol>

      <div className="lp-try relative">
        <div className="relative mx-auto max-w-[56rem]">
          <Card />
          <div className="lp-gate mt-6" aria-hidden="true">
            <div className="gate-stripes" />
          </div>
          <div role="status" className="relative border-x-[10px] border-transparent bg-paper py-6 sm:min-h-[150px]">
            <Result when="none" title="The load stops here until you decide.">
              The booking step is locked in the software. The AI cannot open it. Only you, or someone you have added, can.
            </Result>
            <Result when="yes" title="Booked. Both sides are told, once.">
              The trip is saved with your name on the decision. If a price or a detail had changed while you were reading, the card would have expired instead.
            </Result>
            <Result when="no" title="Nothing is booked. Nobody is told.">
              That price is closed and cannot be proposed again. HappyFreight reads your reason and plans the next step.
            </Result>
          </div>
        </div>
      </div>
    </div>
  </section>
);
