"use client";

import { useEffect, useState } from "react";
import { AnalyticsView } from "@/components/dashboard/AnalyticsView";
import { DispatchView, ShippersView } from "@/components/dashboard/BoardViews";
import { DashboardHeader } from "@/components/dashboard/DashboardHeader";
import { DashboardSidebar, type View } from "@/components/dashboard/DashboardSidebar";
import { LoadsView } from "@/components/dashboard/LoadsView";
import { MessagesView } from "@/components/dashboard/MessagesView";
import { PauseButton, StopBanner } from "@/components/dashboard/Safety";
import { SettingsView } from "@/components/dashboard/SettingsView";
import { SimulatorDialog } from "@/components/dashboard/SimulatorDialog";
import { TopStatsBar } from "@/components/dashboard/TopStatsBar";
import { TransportersView } from "@/components/dashboard/TransportersView";
import { Problem } from "@/components/dashboard/ui";
import { api, type Desk, type Me, toLogin, usePoll } from "@/lib/api";

export default function DashboardPage() {
  const { data: me, refresh: refreshMe } = usePoll<Me>("/me", 60000);
  const { data: desk, error, refresh } = usePoll<Desk>("/desk");
  const [view, setView] = useState<View>("loads");
  const [selected, setSelected] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [find, setFind] = useState("");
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
  const waiting = desk ? desk.approvals.length + desk.loads.filter((l) => l.receipt_waiting).length : 0;
  const trips = desk?.loads.filter((l) => l.in_trip).length;
  const booked = desk?.loads.filter((l) => l.booked && l.status !== "CANCELLED").length ?? 0;
  const engine = desk && {
    label: desk.paused ? "Paused" : desk.agent.problem || !desk.agent.running ? "Stopped" : desk.agent.practice ? "Practice" : "Online",
    ok: !desk.paused && !desk.agent.problem && desk.agent.running,
    booked,
    total: desk.loads.filter((l) => l.status !== "CANCELLED").length,
  };

  return (
    <div data-view="dashboard" className="h-dvh overflow-hidden bg-surface font-sans text-on-surface antialiased flex">
      <DashboardSidebar
        activeView={view}
        badges={{ loads: waiting, dispatch: trips, messages: loose.length }}
        engine={engine}
        onSelectView={go}
        isMobileOpen={menu}
        onCloseMobile={() => setMenu(false)}
        isCollapsed={collapsed}
        onToggleCollapse={() => setCollapsed(!collapsed)}
      />
      <div className={`flex-1 h-dvh flex flex-col min-w-0 overflow-hidden transition-[padding] duration-300 ${collapsed ? "md:pl-[76px]!" : "md:pl-64!"}`}>
        <DashboardHeader
          me={me}
          practice={desk?.agent.practice}
          stop={desk && !desk.paused && <PauseButton onChange={refresh} />}
          waiting={waiting + loose.length}
          find={find}
          onFind={(text) => {
            setFind(text);
            if (view !== "loads") go("loads");
          }}
          onMenu={() => setMenu(true)}
          onSimulate={desk?.agent.whatsapp === "simulated" ? () => setSimulating(true) : undefined}
          onWaiting={() => go(!waiting && loose.length ? "messages" : "loads")}
          onSignOut={() => void api("/logout", {}).finally(toLogin)}
        />
        <main className={`flex-1 min-h-0 flex flex-col px-3.5 sm:px-5! lg:px-6! py-2.5 gap-2.5 ${view === "loads" ? "overflow-hidden" : "overflow-y-auto"}`}>
          {desk && <StopBanner paused={desk.paused} limit={loose.find((a) => a.kind === "daily_limit")} onChange={refresh} />}
          <Problem>{error || desk?.agent.problem}</Problem>
          {desk?.agent.whatsapp === "disconnected" && <Problem>WhatsApp is not connected, so no messages come in or go out. The owner can connect it in Team and rules.</Problem>}
          {desk?.system.map((p) => <Problem key={p}>{p}</Problem>)}
          {!desk && !error && <p className="text-[13px] text-[#57534e]">Opening your loads…</p>}
          {desk && view !== "transporters" && view !== "settings" && (
            <div className={view === "loads" && !selected ? "" : "max-md:hidden!"}>
              <TopStatsBar desk={desk} />
            </div>
          )}
          {desk && view === "loads" && (
            <LoadsView
              desk={desk}
              find={find}
              onFind={setFind}
              selected={selected}
              onSelect={setSelected}
              onChange={refresh}
              onSimulate={desk.agent.whatsapp === "simulated" ? () => setSimulating(true) : undefined}
              onAddTransporter={() => {
                go("transporters");
                setAdding(true);
              }}
            />
          )}
          {desk && view === "messages" && <MessagesView simulated={desk.agent.whatsapp === "simulated"} alerts={loose} onChange={refresh} onOpenLoad={openLoad} />}
          {desk && view === "transporters" && <TransportersView adding={adding} onAdding={setAdding} />}
          {desk && view === "dispatch" && <DispatchView loads={desk.loads} onOpen={openLoad} />}
          {desk && view === "crm" && <ShippersView loads={desk.loads} onOpen={openLoad} />}
          {desk && view === "analytics" && <AnalyticsView />}
          {me && view === "settings" && <SettingsView me={me} onChange={refreshMe} />}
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
