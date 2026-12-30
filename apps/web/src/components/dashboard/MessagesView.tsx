"use client";

import { api, type Alert, type Message, useAction, usePoll } from "@/lib/api";
import { AlertRow } from "./LoadsView";
import { MessageItem } from "./MessageItem";
import { Button, Card, Empty, Problem } from "./ui";

export function MessagesView({ simulated, alerts, onChange, onOpenLoad }: { simulated: boolean; alerts: Alert[]; onChange: () => unknown; onOpenLoad: (id: string) => void }) {
  const { data, error, refresh } = usePoll<Message[]>("/messages");
  const { busy, error: failed, run } = useAction(() => Promise.all([refresh(), onChange()]));
  const lost = data?.filter((m) => m.load_id === null) ?? [];
  const threads = new Map<string, Message[]>();
  for (const m of data ?? []) if (m.load_id) threads.set(m.load_id, [m, ...(threads.get(m.load_id) ?? [])]);

  return (
    <div className="space-y-4">
      <h1 className="text-lg font-bold text-[#18181b]">Messages</h1>
      <Problem>{error || failed}</Problem>
      {alerts.length > 0 && (
        <ul className="space-y-2">
          {alerts.map((a) => (
            <AlertRow key={a.seq} alert={a} onChange={onChange} />
          ))}
        </ul>
      )}
      {lost.length > 0 && (
        <Card title="Which load is this about?">
          <div className="space-y-4">
            {lost.map((m) => (
              <ul key={m.id} className="space-y-2">
                <MessageItem m={m} />
                <li className="flex flex-wrap items-center gap-2 text-[13px] text-[#57534e]">
                  {m.could_be?.length ? "Put it on" : "This person is not part of any load right now."}
                  {m.could_be?.map((id) => (
                    <Button key={id} disabled={busy} onClick={() => void run(() => api(`/messages/${m.id}/place`, { load_id: id }))}>
                      {id}
                    </Button>
                  ))}
                </li>
              </ul>
            ))}
          </div>
        </Card>
      )}
      {data && !data.length && <Empty title="No messages yet">{simulated ? "WhatsApp is simulated for now. Use “Test message” to write as a shipper or a transporter." : "What people write to your WhatsApp number appears here."}</Empty>}
      {[...threads].map(([id, messages]) => (
        <Card
          key={id}
          title={id}
          aside={
            <Button kind="quiet" onClick={() => onOpenLoad(id)}>
              Open load
            </Button>
          }
        >
          <ul className="max-h-[420px] space-y-2 overflow-y-auto">
            {messages.map((m) => (
              <MessageItem key={m.id} m={m} />
            ))}
          </ul>
        </Card>
      ))}
    </div>
  );
}
