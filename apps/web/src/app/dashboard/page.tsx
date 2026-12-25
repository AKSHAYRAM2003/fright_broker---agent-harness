"use client";

import { useEffect, useState } from "react";
import { AnalyticsView } from "@/components/dashboard/AnalyticsView";
import { DashboardHeader } from "@/components/dashboard/DashboardHeader";
import { DashboardSidebar, type View } from "@/components/dashboard/DashboardSidebar";
import { LoadsView } from "@/components/dashboard/LoadsView";
import { MessagesView } from "@/components/dashboard/MessagesView";
import { PauseButton, StopBanner } from "@/components/dashboard/Safety";
import { SettingsView } from "@/components/dashboard/SettingsView";
import { SimulatorDialog } from "@/components/dashboard/SimulatorDialog";
import { TransportersView } from "@/components/dashboard/TransportersView";
import { Problem } from "@/components/dashboard/ui";
import { api, type Desk, type Me, toLogin, usePoll } from "@/lib/api";

export default function DashboardPage() {
  const { data: me } = usePoll<Me>("/me", 60000);
  const { data: desk, error, refresh } = usePoll<Desk>("/desk");
  const [view, setView] = useState<View>("loads");
  const [selected, setSelected] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [menu, setMenu] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setCollapsed((c) => !c);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const go = (next: View) => {
    setView(next);
    setMenu(false);
  };
  const openLoad = (id: string) => {
    setSelected(id);
    go("loads");
  };
  const loose = desk?.alerts.filter((a) => !a.load_id) ?? [];
  const troubled = new Set([...(desk?.approvals ?? []), ...(desk?.alerts ?? [])].flatMap((x) => (x.load_id ? [x.load_id] : [])));

  return (
    <div className="flex h-dvh flex-col bg-[#f9f8f6] font-sans">
      <DashboardSidebar
        view={view}
        counts={{ loads: troubled.size, messages: loose.length }}
        collapsed={collapsed}
        open={menu}
        onView={go}
        onCollapse={() => setCollapsed(!collapsed)}
        onClose={() => setMenu(false)}
      />
      <div className={`flex min-h-0 flex-1 flex-col transition-[padding] duration-200 ${collapsed ? "md:pl-[68px]" : "md:pl-60"}`}>
        <DashboardHeader
          me={me}
          practice={desk?.agent.practice}
          stop={desk && !desk.paused && <PauseButton onChange={refresh} />}
          onMenu={() => setMenu(true)}
          onSimulate={() => setSimulating(true)}
          onSignOut={() => void api("/logout", {}).finally(toLogin)}
        />
        <main className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3 sm:p-5">
          {desk && <StopBanner paused={desk.paused} limit={loose.find((a) => a.kind === "daily_limit")} onChange={refresh} />}
          <Problem>{error || desk?.agent.problem}</Problem>
          {desk?.system.map((p) => <Problem key={p}>{p}</Problem>)}
          {!desk && !error && <p className="text-[13px] text-[#57534e]">Opening your loads…</p>}
          {desk && view === "loads" && (
            <LoadsView
              desk={desk}
              selected={selected}
              onSelect={setSelected}
              onChange={refresh}
              onSimulate={() => setSimulating(true)}
              onAddTransporter={() => {
                go("transporters");
                setAdding(true);
              }}
            />
          )}
          {desk && view === "messages" && <MessagesView alerts={loose} onChange={refresh} onOpenLoad={openLoad} />}
          {desk && view === "transporters" && <TransportersView adding={adding} onAdding={setAdding} />}
          {desk && view === "analytics" && <AnalyticsView />}
          {me && view === "settings" && <SettingsView me={me} />}
        </main>
      </div>
      {simulating && (
        <SimulatorDialog
          onClose={() => setSimulating(false)}
          onSent={(id) => {
            setSimulating(false);
            void refresh();
            if (id) openLoad(id);
            else go("messages");
          }}
        />
      )}
    </div>
  );
}
