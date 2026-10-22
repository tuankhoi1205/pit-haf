import React from "react";
import { AgentMemo } from "@/lib/api";
import { Activity, ShieldAlert, FileText, CheckCircle2 } from "lucide-react";

interface SpecialistCardsProps {
  memos: AgentMemo[];
  auditRecord: any;
}

export default function SpecialistCards({ memos, auditRecord }: SpecialistCardsProps) {
  const techMemo = memos.find((m) => m.agent_name.includes("Technical"));
  const riskMemo = memos.find((m) => m.agent_name.includes("Risk"));

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
      {/* 1. Market/Technical Agent */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-blue-600" />
            <h4 className="font-bold text-slate-800 text-sm">Market / Technical Agent</h4>
          </div>
          {techMemo && (
            <span
              className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                techMemo.action === "BUY"
                  ? "bg-emerald-100 text-emerald-800"
                  : techMemo.action === "SELL"
                  ? "bg-rose-100 text-rose-800"
                  : "bg-amber-100 text-amber-800"
              }`}
            >
              {techMemo.action} ({Math.round(techMemo.confidence * 100)}%)
            </span>
          )}
        </div>

        {techMemo ? (
          <div>
            <p className="text-xs text-slate-600 mb-4 leading-relaxed bg-slate-50 p-3 rounded-lg border border-slate-100">
              {techMemo.summary}
            </p>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="bg-slate-50 p-2 rounded border border-slate-100">
                <span className="text-slate-400 block text-[10px]">SMA (20 / 50)</span>
                <span className="font-semibold text-slate-700">
                  {techMemo.key_metrics.sma_20?.toLocaleString()} / {techMemo.key_metrics.sma_50?.toLocaleString()}
                </span>
              </div>
              <div className="bg-slate-50 p-2 rounded border border-slate-100">
                <span className="text-slate-400 block text-[10px]">RSI(14) & MACD</span>
                <span className="font-semibold text-slate-700">
                  {techMemo.key_metrics.rsi_14?.toFixed(1)} | {techMemo.key_metrics.macd?.toFixed(2)}
                </span>
              </div>
            </div>
            <div className="mt-3 text-[11px] text-slate-400">
              Bằng chứng: {techMemo.evidence_timestamps.join(", ")}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-400">Chưa có bản ghi kỹ thuật.</p>
        )}
      </div>

      {/* 2. Risk/Uncertainty Agent */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-indigo-600" />
            <h4 className="font-bold text-slate-800 text-sm">Risk & Uncertainty Agent</h4>
          </div>
          {riskMemo && (
            <span
              className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                riskMemo.action === "BUY"
                  ? "bg-emerald-100 text-emerald-800"
                  : riskMemo.action === "SELL"
                  ? "bg-rose-100 text-rose-800"
                  : "bg-amber-100 text-amber-800"
              }`}
            >
              {riskMemo.action} ({Math.round(riskMemo.confidence * 100)}%)
            </span>
          )}
        </div>

        {riskMemo ? (
          <div>
            <p className="text-xs text-slate-600 mb-4 leading-relaxed bg-slate-50 p-3 rounded-lg border border-slate-100">
              {riskMemo.summary}
            </p>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="bg-slate-50 p-2 rounded border border-slate-100">
                <span className="text-slate-400 block text-[10px]">Biến động năm (20D)</span>
                <span className="font-semibold text-slate-700">
                  {((riskMemo.key_metrics.annualized_volatility_20d || 0) * 100).toFixed(1)}%
                </span>
              </div>
              <div className="bg-slate-50 p-2 rounded border border-slate-100">
                <span className="text-slate-400 block text-[10px]">Sụt giảm từ đỉnh</span>
                <span className="font-semibold text-slate-700">
                  {((riskMemo.key_metrics.current_drawdown || 0) * 100).toFixed(1)}%
                </span>
              </div>
            </div>
            <div className="mt-3 text-[11px] text-slate-400">
              Bằng chứng: {riskMemo.evidence_timestamps.join(", ")}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-400">Chưa có bản ghi rủi ro.</p>
        )}
      </div>

      {/* 3. Evidence Verifier Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm hover:shadow-md transition">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <FileText className="w-5 h-5 text-emerald-600" />
            <h4 className="font-bold text-slate-800 text-sm">Evidence Verifier & Audit</h4>
          </div>
          <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 flex items-center gap-1">
            <CheckCircle2 className="w-3 h-3" />
            100% Khả dụng
          </span>
        </div>

        <div className="space-y-2 text-xs">
          <p className="text-slate-600 bg-slate-50 p-3 rounded-lg border border-slate-100 leading-relaxed">
            Kiểm tra ràng buộc thời gian: <code>available_at &le; as_of_time</code>.
            Tất cả nến ngày đều được đóng trước mốc quyết định.
          </p>
          {auditRecord && (
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-100 space-y-1 text-slate-600 font-mono text-[11px]">
              <div className="flex justify-between">
                <span>Số nến đầu vào:</span>
                <span className="font-bold text-slate-800">{auditRecord.total_input_bars}</span>
              </div>
              <div className="flex justify-between">
                <span>Số nến được duyệt:</span>
                <span className="font-bold text-emerald-700">{auditRecord.allowed_bars}</span>
              </div>
              <div className="flex justify-between">
                <span>Số nến tương lai bị chặn:</span>
                <span className="font-bold text-rose-700">{auditRecord.blocked_bars}</span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-1">
                <span>Phiên gần nhất:</span>
                <span className="font-bold text-slate-800">{auditRecord.latest_available_bar || "N/A"}</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
