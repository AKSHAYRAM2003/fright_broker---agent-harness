import type { ButtonHTMLAttributes, ReactNode } from "react";
import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import type { Tone } from "@/lib/api";

const TONES: Record<Tone, string> = {
  red: "bg-[#fef2f0] text-[#991b1b] border-[#fecaca]",
  amber: "bg-[#fffbeb] text-[#92400e] border-[#fde68a]",
  green: "bg-[#ecfdf5] text-[#065f46] border-[#a7f3d0]",
  blue: "bg-[#eff6ff] text-[#1e40af] border-[#bfdbfe]",
  grey: "bg-[#f5f4f0] text-[#57534e] border-[#e7e5e4]",
};

export const Badge = ({ tone, children }: { tone: Tone; children: ReactNode }) => (
  <span className={`inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-[10.5px] font-bold ${TONES[tone]}`}>{children}</span>
);

const KINDS = {
  main: "bg-[#be3420] text-white border-[#be3420] hover:bg-[#a02b1a]",
  plain: "bg-white text-[#18181b] border-[#d6d3cd] hover:bg-[#f7f6f2]",
  quiet: "shadow-none bg-transparent text-[#57534e] border-transparent hover:bg-[#f5f4f0] hover:text-[#18181b]",
};

export const Button = ({ kind = "plain", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof KINDS }) => (
  <button
    type="button"
    {...rest}
    className={`inline-flex min-h-9 items-center justify-center gap-1.5 rounded-xl border px-3.5 py-1.5 text-xs font-bold shadow-2xs transition-all active:scale-[0.98] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#be3420] disabled:cursor-not-allowed disabled:opacity-50 ${KINDS[kind]} ${className}`}
  />
);

export const Card = ({ title, aside, children, className = "" }: { title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={`@container rounded-2xl border border-[#dfdbd5] bg-white p-3.5 shadow-2xs sm:p-4! ${className}`}>
    {(title || aside) && (
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wider text-[#57534e]">{title}</h3>
        {aside}
      </div>
    )}
    {children}
  </section>
);

export const inputStyle =
  "w-full rounded-xl border border-[#dfdbd5] bg-white px-3 py-2 text-[13px] text-[#18181b] placeholder:text-[#78716c] focus:border-[#be3420] focus:outline-none focus:ring-1 focus:ring-[#be3420]";

export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="block">
    <span className="mb-1 block text-[12px] font-semibold text-[#44403c]">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-[12px] text-[#78716c]">{hint}</span>}
  </label>
);

export const Problem = ({ children }: { children?: ReactNode }) =>
  children ? (
    <p role="alert" className="rounded-xl border border-[#fecaca] bg-[#fef2f0] px-3 py-2 text-[13px] text-[#991b1b]">
      {children}
    </p>
  ) : null;

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="rounded-2xl bg-white border border-dashed border-[#d6d3cd] px-5 py-10 text-center">
    <p className="text-sm font-bold text-[#18181b]">{title}</p>
    {children && <div className="mx-auto mt-1 max-w-[52ch] text-[13px] leading-relaxed text-[#57534e]">{children}</div>}
  </div>
);

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(480px,calc(100vw-24px))] rounded-2xl border border-[#e7e5e4] bg-white p-0 text-[#18181b] shadow-xl backdrop:bg-black/40"
    >
      <div className="flex items-center justify-between border-b border-[#e7e5e4] px-5 py-3">
        <h2 className="text-[15px] font-bold">{title}</h2>
        <Button kind="quiet" onClick={onClose} aria-label="Close" className="px-2">
          <X className="h-4 w-4" />
        </Button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}
