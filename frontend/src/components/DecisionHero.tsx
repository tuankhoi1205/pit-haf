import React from "react";
import { AgentDecisionResponse } from "@/lib/api";
import { ShieldCheck, AlertTriangle, CheckCircle2, TrendingUp, TrendingDown, PauseCircle } from "lucide-react";

interface DecisionHeroProps {
  decision: AgentDecisionResponse | null;
  loading: boolean;
}

export default function DecisionHero({ decision, loading }: DecisionHeroProps) {
  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center shadow-sm animate-pulse">
        <p className="text-slate-500 font-medium">Đang điều phối các tác tử AI phân tích dữ liệu Point-in-Time...</p>
      </div>
    );
  }

  if (!decision) return null;

  const isBuy = decision.final_action === "BUY";
  const isSell = decision.final_action === "SELL";
  const isHold = decision.final_action === "HOLD";

  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
        {/* Recommendation Badge */}
        <div className="flex flex-col items-center justify-center p-6 rounded-xl border border-slate-100 bg-slate-50 text-center">
          <span className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">
            Khuyến nghị từ Synthesizer
          </span>
          <div
            className={`w-full py-4 px-6 rounded-xl text-white font-black text-2xl tracking-wider shadow-md flex items-center justify-center gap-2 ${
              isBuy
                ? "bg-gradient-to-r from-emerald-500 to-teal-600"
                : isSell
                ? "bg-gradient-to-r from-rose-500 to-red-600"
                : "bg-gradient-to-r from-amber-500 to-yellow-600"
            }`}
          >
            {isBuy && <TrendingUp className="w-7 h-7" />}
            {isSell && <TrendingDown className="w-7 h-7" />}
            {isHold && <PauseCircle className="w-7 h-7" />}
            {decision.final_action}
          </div>

          <div className="w-full mt-4">
            <div className="flex justify-between text-xs font-semibold text-slate-600 mb-1">
              <span>Độ tin cậy</span>
              <span>{(decision.confidence * 100).toFixed(0)}%</span>
            </div>
            <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
              <div
                className={`h-2 rounded-full transition-all duration-500 ${
                  isBuy ? "bg-emerald-500" : isSell ? "bg-rose-500" : "bg-amber-500"
                }`}
                style={{ width: `${Math.min(decision.confidence * 100, 100)}%` }}
              />
            </div>
          </div>
        </div>

        {/* Synthesizer Rationale */}
        <div className="lg:col-span-2">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-xs font-bold px-2 py-0.5 rounded bg-blue-100 text-blue-700">
              Mã: {decision.symbol}
            </span>
            <span className="text-xs font-medium text-slate-400">
              Mốc quyết định: {decision.as_of_time.replace("T", " ")}
            </span>
          </div>

          <h3 className="text-lg font-bold text-slate-900 mb-2">
            Lập luận Tổng hợp (Synthesizer Rationale)
          </h3>
          <p className="text-sm text-slate-600 leading-relaxed bg-slate-50 border border-slate-200 p-4 rounded-xl">
            {decision.rationale}
          </p>

          <div className="mt-3 flex items-center gap-2 text-xs">
            {decision.audit_passed ? (
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                {decision.audit_notes}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 font-semibold text-rose-700 bg-rose-50 border border-rose-200 px-3 py-1 rounded-full">
                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                {decision.audit_notes}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
