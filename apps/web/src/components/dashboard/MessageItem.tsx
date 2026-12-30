/* eslint-disable @next/next/no-img-element -- private files behind sign-in; the image optimiser must not cache them */
import { type Message, when } from "@/lib/api";

const STATUS: Record<string, string> = {
  queued: "Waiting to go out",
  waiting: "Waiting for their reply, then it goes out",
  sending: "Sending",
  sent: "Sent",
  delivered: "Delivered",
  read: "Read",
  failed: "Not delivered",
  cancelled: "Cancelled, not sent",
  unknown: "May not have gone out",
};

/** The original file, so a price read by AI can be checked against what was really sent. */
export const Original = ({ m }: { m: Pick<Message, "id" | "name" | "media"> }) =>
  m.media === "image" ? (
    <a href={`/api/media/${m.id}`} target="_blank" rel="noreferrer">
      <img src={`/api/media/${m.id}`} alt={`Photo from ${m.name}`} className="my-1.5 max-h-52 rounded-lg border border-[#e7e5e4]" />
    </a>
  ) : m.media === "voice" ? (
    <audio controls preload="none" src={`/api/media/${m.id}`} className="my-1.5 h-9 w-full max-w-72" />
  ) : null;

export const MessageItem = ({ m }: { m: Message }) => {
  const out = m.direction === "out";
  return (
    <li className={`flex ${out ? "justify-end" : ""}`}>
      <div className={`max-w-[85%] rounded-xl border px-3 py-2 ${out ? "border-[#a7f3d0] bg-[#ecfdf5]" : "border-[#e7e5e4] bg-[#faf9f7]"}`}>
        <p className="text-[12px] text-[#57534e]">
          <span className="font-semibold text-[#18181b]">{out ? `To ${m.name}` : m.name}</span> · {m.id} · {when(m.at)}
        </p>
        <Original m={m} />
        <p className="whitespace-pre-wrap break-words text-[13px] leading-relaxed text-[#18181b]">
          {m.media_status === "waiting" ? "Being read…" : m.text}
        </p>
        {out && m.status !== "sent" && (
          <p className={`mt-1 text-[12px] font-semibold ${["delivered", "read"].includes(m.status) ? "text-[#57534e]" : "text-[#92400e]"}`}>
            {STATUS[m.status] ?? m.status}
            {m.status === "queued" && m.send_after ? ` after ${when(m.send_after)}` : ""}
          </p>
        )}
      </div>
    </li>
  );
};
