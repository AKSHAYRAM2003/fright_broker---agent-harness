"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type Me = { id: string; name: string; email: string; role: "owner" | "dispatcher"; business: string; two_step: boolean; email_confirmed: boolean };

export type Colleague = Pick<Me, "id" | "name" | "email" | "role"> & { joined: boolean };

export type WhatsAppState =
  | { state: "simulated" | "disconnected"; possible: boolean }
  | { state: "connected"; possible: boolean; number: string; name: string; connected_at: string; templates: { name: string; status: string }[]; only: string[] };

export type Message = {
  seq: number;
  id: string;
  load_id: string | null;
  who: "shipper" | "transporter";
  name: string;
  direction: "in" | "out";
  text: string;
  status: string;
  send_after: string | null;
  at: string;
  media: "image" | "voice" | null;
  media_status: string | null;
  could_be?: string[];
};

export type LoadSummary = {
  id: string;
  status: string;
  shipper_id: string;
  shipper: string;
  origin: string | null;
  destination: string | null;
  weight_tonnes: number | null;
  vehicle_name: string | null;
  material: string | null;
  pickup: string | null;
  customer_rate: number | null;
  rate_basis: string | null;
  held: string | null;
  open: boolean;
  in_trip: boolean;
  to_close: boolean;
  receipt_waiting: boolean;
  missing: string[];
  asked: number;
  quotes_open: number;
  best: { name: string; amount: number } | null;
  /** The transporter who has the load. Set from booking on. */
  booked: { name: string; amount: number; margin: number } | null;
  waiting: boolean;
  created_at: string;
};

export type Approval = {
  id: string;
  load_id: string;
  tool: "book_transporter" | "send_counter_offer" | "send_customer_quote" | "assign_driver" | "remind_shipper";
  status: "pending" | "executed" | "rejected" | "expired";
  note: string | null;
  decided_by: string | null;
  needs_override: boolean;
  warnings: string[];
  created_at: string;
  sources: Message[];
  facts: {
    transporter?: string;
    amount: number; // not on an assignment card, which has no money on it
    quoted?: number;
    charges?: number;
    customer_rate?: number | null;
    best_transporter_cost?: number | null;
    margin?: number | null;
    margin_pct?: number;
    advance?: number;
    balance?: number;
    vehicle_number?: string;
    driver_name?: string;
    driver_phone?: string;
    papers?: Record<string, string>;
    expected_delivery?: string | null;
    due?: string;
    messages: { to: string; name: string; text: string }[];
  };
};

export type Alert = { seq: number; load_id: string | null; kind: string; reason: string; created_at: string };

export type Pause = { by: string; at: string };

export type SafetyState = {
  paused: Pause | null;
  used: { tokens: number; cost: number };
  limit: { tokens: number; cost: number };
  limit_reached: boolean;
  history: { seq: number; at: string; by: string | null; kind: "sending_paused" | "sending_resumed" | "person_deleted" | "driver_deleted"; contact: string | null }[];
};

export type SystemState = {
  problems: string[];
  /** null in practice mode, where no backups are made. */
  backup: { last: string | null; second: boolean; same_disk: boolean } | null;
  encrypted: boolean;
  errors: { at: string; what: string }[];
};

export type Person = { id: string; kind: "shipper" | "transporter" | "driver"; name: string; phone: string; deleting: boolean; why_not: string | null };

export type Desk = {
  loads: LoadSummary[];
  approvals: Approval[];
  alerts: Alert[];
  agent: { practice: boolean; running: boolean; problem: string | null; whatsapp: "simulated" | "connected" | "disconnected" };
  /** What is wrong with the app itself. Empty for a dispatcher, who cannot fix it. */
  system: string[];
  paused: Pause | null;
  totals: { open: number; booked: number; margin: number };
};

/** How a booked trip is going. Every value comes from a message or from a person, never from a guess. */
export type Progress = {
  stages: { name: string; at: string | null }[];
  details: { field: string; label: string; value: string | null; message_id: string | null; by: string | null; ai: boolean; date: boolean; expired: boolean }[];
  problems: string[];
  phones: string[];
  waiting_for: string | null;
  ask_at: string | null;
};

type Seen = { id: string; text: string; at: string; name: string; has_file: number };

export type Proof = {
  message_id: string;
  status: "review" | "verified" | "accepted" | "refused" | "replaced";
  problems: string[];
  read: string[];
  note: string | null;
  decided_by: string | null;
  message: Seen;
};

export type MoneyLine = {
  line: "advance" | "balance" | "shipper";
  label: string;
  rule: string;
  owed: number;
  paid: number;
  left: number;
  due_at: string | null;
  status: "paid" | "due" | "not_due";
  entries: { id: string; amount: number; paid_on: string; note: string | null; above_owed: boolean; entered_by: string; removed_by: string | null; removed_at: string | null; removed_why: string | null }[];
};

/** The receipt, what is owed and paid, and closing. Paid means that a person here said so. */
export type Settlement = {
  proofs: Proof[];
  damage: { message_id: string; note: string | null; decided_at: string | null; message: Seen }[];
  money: MoneyLine[];
  tds: number;
  can_close: boolean;
  closed: { at: string; by: string | null; by_hand: boolean; note: string | null; unpaid: Record<string, number> } | null;
};

export type Group = { best: { name: string; loads: number; revenue: number; margin: number }[]; too_few: number };

export type Figures = {
  enough: number;
  loads: number;
  stages: { status: string; loads: number }[];
  booked: number;
  closed: number;
  cancelled: number;
  revenue: number;
  cost: number;
  margin: number;
  margin_pct: number | null;
  first_price: { loads: number; minutes: number | null };
  to_booking: { loads: number; minutes: number | null };
  lanes: Group;
  transporters: Group;
  now: Record<"shippers" | "transporters", { due: number; later: number; loads: number }> & { receipt_missing: number; receipt_to_decide: number };
};

export type LoadDetail = LoadSummary & {
  usage: { calls: number; tokens: number; cost: number };
  messages: Message[];
  quotes: { id: string; name: string; amount: number; charges: number; tolls_included: number | null; status: string; created_at: string }[];
  approvals: Approval[];
  alerts: Alert[];
  trip: { id: string; name: string; amount: number; customer_rate: number; margin: number } | null;
  progress: Progress | null;
  settlement: Settlement | null;
  events: { seq: number; kind: string; at: string; by: string | null; text: string }[];
};

export type Transporter = { id: string; business_name: string; contact_name: string; phone: string; lanes: string[]; active: number };

/** A full page load on purpose: it clears the signed-out person's loads from memory. */
export function toLogin() {
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/login");
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export async function api<T = { ok: true }>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { "X-HappyFreight": "1", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("No connection. Check your network.", 0);
  }
  const data = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as T;
  const detail = data?.detail;
  throw new ApiError(
    typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((d: { loc: string[]; msg: string }) => `${d.loc.at(-1)}: ${d.msg}`).join(". ")
        : "HappyFreight is not answering right now. Please try again in a minute.",
    response.status,
  );
}

/** Reads a path now and every few seconds. Old data stays on screen, with the error, if a later read fails. */
export function usePoll<T>(path: string | null, every = 2500) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const asked = useRef(0);
  const shown = useRef(0);

  const refresh = useCallback(async () => {
    if (!path) return;
    const turn = ++asked.current;
    const show = (next: (old: { path: string | null; data?: T }) => { path: string; data?: T; error?: string }) => {
      if (turn < shown.current) return; // a slow old answer must not replace a newer one
      shown.current = turn;
      setState(next);
    };
    try {
      const data = await api<T>(path);
      show(() => ({ path, data }));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        toLogin();
        return;
      }
      show((old) => ({ path, data: old.path === path ? old.data : undefined, error: (e as Error).message }));
    }
  }, [path]);

  useEffect(() => {
    const look = () => {
      if (!document.hidden) void refresh();
    };
    look();
    const timer = setInterval(look, every);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [refresh, every]);

  const mine = state.path === path;
  return { data: mine ? state.data : undefined, error: mine ? state.error : undefined, refresh };
}

/** Runs one action at a time and keeps its error to show beside the button. */
export function useAction(after?: () => unknown) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (work: () => Promise<unknown>) => {
    if (busy) return false;
    setBusy(true);
    setError("");
    try {
      await work();
      await after?.();
      return true;
    } catch (e) {
      setError((e as Error).message);
      await after?.();
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, run };
}

export const rupees = (n: number | null | undefined) =>
  n === null || n === undefined ? "Not known" : `${n < 0 ? "−" : ""}₹${Math.abs(n).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

export const when = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

export const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });

/** Today in India, as a form wants it. */
export const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

export const route = (l: { origin: string | null; destination: string | null }) => `${l.origin ?? "Pickup?"} → ${l.destination ?? "Delivery?"}`;

export type Tone = "red" | "amber" | "green" | "blue" | "grey";

export const STAGES: Record<string, string> = {
  BOOKED: "Booked",
  DRIVER_ASSIGNED: "Driver assigned",
  LOADING_COMPLETED: "Loaded",
  IN_TRANSIT: "On the way",
  DELIVERED: "Delivered",
  POD_VERIFIED: "Receipt verified",
  CLOSED: "Closed",
};

export function stage(l: LoadSummary): { label: string; tone: Tone } {
  if (l.status === "CANCELLED") return { label: "Cancelled", tone: "grey" };
  if (l.held) return { label: "Paused", tone: "red" };
  if (l.waiting || l.receipt_waiting) return { label: "Needs you", tone: "red" };
  const known: Record<string, { label: string; tone: Tone }> = {
    INQUIRY_RECEIVED: { label: "New enquiry", tone: "blue" },
    INQUIRY_INCOMPLETE: { label: "Details missing", tone: "amber" },
    RFQ_DISPATCHED: { label: "Waiting for prices", tone: "blue" },
    QUOTES_RECEIVED: { label: "Prices in", tone: "blue" },
  };
  if (STAGES[l.status]) return { label: STAGES[l.status], tone: l.status === "CLOSED" ? "grey" : "green" };
  return known[l.status] ?? { label: l.status.replaceAll("_", " ").toLowerCase(), tone: "grey" };
}
