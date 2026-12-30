"use client";

import React from "react";
import { CountUp } from "@/components/CountUp";

export const PlatformDeepDive: React.FC = () => {
  return (
    <div data-mode="light" className="hr-landing font-body text-hr-ink-strong">
      <section id="platform" className="scroll-mt-24 bg-hr-stone">
        <div aria-hidden="true" className="h-px bg-hr-lumen"></div>
        <div className="mx-auto max-w-[1440px] px-5 py-16 md:px-12 md:py-[120px]">
          <div>
            <h2 className="mb-12 max-w-[20ch] font-body text-[29px] leading-none tracking-[-0.02em] text-hr-canvas md:mb-[72px] md:text-[46px]">
              We protect the margins that matter most.
            </h2>
          </div>
          <div className="grid grid-cols-1 gap-px border border-[#a59a8d] hrlight:border-hr-stone bg-[#a59a8d] hrlight:bg-hr-stone md:grid-cols-3">
            <div className="bg-hr-signal p-[30px_20px] md:p-[44px_36px]">
              <div className="mb-4 flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.04em] text-hr-concrete md:mb-7">
                <span
                  aria-hidden="true"
                  className="inline-block shrink-0 bg-hr-rust"
                  style={{ width: "7px", height: "7px" }}
                ></span>
                Deterministic
              </div>
              <h3 className="mb-2.5 font-body text-[20px] leading-[1.15] tracking-[-0.01em] text-hr-canvas md:mb-4 md:text-[21px]">
                Every load, step by step
              </h3>
              <p className="text-[14px] leading-[1.65] text-hr-ink-6 md:text-[14.5px]">
                Built for the chaos of Indian freight. A load moves only through allowed
                steps, and no truck is assigned until its papers are in date and you agree.
              </p>
            </div>
            <div className="bg-hr-signal p-[30px_20px] md:p-[44px_36px]">
              <div className="mb-4 flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.04em] text-hr-concrete md:mb-7">
                <span
                  aria-hidden="true"
                  className="inline-block shrink-0 bg-hr-rust"
                  style={{ width: "7px", height: "7px" }}
                ></span>
                Guardrails
              </div>
              <h3 className="mb-2.5 font-body text-[20px] leading-[1.15] tracking-[-0.01em] text-hr-canvas md:mb-4 md:text-[21px]">
                No price without your yes
              </h3>
              <p className="text-[14px] leading-[1.65] text-hr-ink-6 md:text-[14.5px]">
                An approval covers one price, one load and one transporter. If anything
                changes, the agent has to ask again. A thin margin is shown before you decide.
              </p>
            </div>
            <div className="bg-hr-signal p-[30px_20px] md:p-[44px_36px]">
              <div className="mb-4 flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.04em] text-hr-concrete md:mb-7">
                <span
                  aria-hidden="true"
                  className="inline-block shrink-0 bg-hr-rust"
                  style={{ width: "7px", height: "7px" }}
                ></span>
                Supervision
              </div>
              <h3 className="mb-2.5 font-body text-[20px] leading-[1.15] tracking-[-0.01em] text-hr-canvas md:mb-4 md:text-[21px]">
                Broker action queue
              </h3>
              <p className="text-[14px] leading-[1.65] text-hr-ink-6 md:text-[14.5px]">
                The agent follows up by itself and tells you when a transporter is silent, a
                truck is late or somebody asks for you. You approve with one click.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-px border border-t-0 border-[#a59a8d] hrlight:border-hr-stone bg-[#a59a8d] hrlight:bg-hr-stone md:grid-cols-4">
            <div className="bg-hr-signal p-[26px_20px] md:p-[34px_36px]">
              <div className="font-body text-[34px] tracking-[0.005em] text-hr-canvas md:text-[40px]">
                <CountUp value={3} />
              </div>
              <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.1em] text-hr-ink-6 md:mt-2.5">
                Languages, also mixed
              </div>
            </div>
            <div className="bg-hr-signal p-[26px_20px] md:p-[34px_36px]">
              <div className="font-body text-[34px] tracking-[0.005em] text-hr-canvas md:text-[40px]">
                <CountUp value={100} suffix="%" />
              </div>
              <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.1em] text-hr-ink-6 md:mt-2.5">
                Of prices need your yes
              </div>
            </div>
            <div className="bg-hr-signal p-[26px_20px] md:p-[34px_36px]">
              <div className="font-body text-[34px] tracking-[0.005em] text-hr-canvas md:text-[40px]">
                <CountUp value={2500} prefix="₹" />
              </div>
              <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.1em] text-hr-ink-6 md:mt-2.5">
                Profit floor to start with
              </div>
            </div>
            <div className="bg-hr-signal p-[26px_20px] md:p-[34px_36px]">
              <div className="font-body text-[34px] tracking-[0.005em] text-hr-canvas md:text-[40px]">
                <CountUp value={13} />
              </div>
              <div className="mt-2 font-mono text-[10px] uppercase tracking-[0.1em] text-hr-ink-6 md:mt-2.5">
                Load stages followed
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
