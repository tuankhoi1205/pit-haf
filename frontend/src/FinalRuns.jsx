import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, Loader2 } from "lucide-react";

const SPLITS = [
  ["test", "Test 2025"],
  ["validation", "Validation 2024"],
];
const ARMS = {
  HAF_pit_hierarchical: "HAF đầy đủ",
  A5_no_verifier: "HAF, bỏ bước kiểm chứng",
  A7_no_statement_tool: "HAF, bỏ dòng báo cáo tài chính",
  L2_pit_single_agent: "Một agent, có cổng thời gian",
  L1_naive_lexical_rag: "RAG đơn giản, có cổng thời gian",
  D2_ungated_rag: "RAG đơn giản, không có cổng thời gian",
  L0_llm_no_retrieval: "LLM không có bằng chứng",
  Q3_momentum_20: "Đà giá 20 phiên (không dùng LLM)",
  Q4_logistic_price: "Hồi quy logistic trên giá (không dùng LLM)",
};
const ROLES = {
  fundamental: "Chuyên gia cơ bản",
  news: "Chuyên gia tin tức",
  technical: "Chuyên gia kỹ thuật",
};
const STANCES = {
  positive: ["Nghiêng tăng", "up"],
  negative: ["Nghiêng giảm", "down"],
  neutral: ["Trung tính", "none"],
  insufficient: ["Không đủ bằng chứng", "none"],
};
const VERDICTS = {
  supported: ["Được giữ", "ok"],
  unsupported: ["Bị loại: bằng chứng không nói", "bad"],
  contradicted: ["Bị loại: trái với bằng chứng", "bad"],
};
const RISKS = {
  elevated: "Rủi ro cao",
  normal: "Rủi ro bình thường",
  insufficient: "Không đủ bằng chứng",
};
const REASONS = {
  none: "model không nêu lý do",
  missing_evidence: "thiếu bằng chứng",
  unresolved_conflict: "bằng chứng trái chiều",
  verification_failure: "không qua kiểm chứng",
  low_confidence: "độ tin thấp",
  model_failure: "lỗi mô hình",
};
const DIRECTIONS = {
  UP: ["Tăng", "▲"],
  DOWN: ["Giảm", "▼"],
  ABSTAIN: ["Không kết luận", "–"],
};
const QUESTIONS = {
  RQ1: "Tỉ lệ đoạn trích lẽ ra chưa được dùng, khi bỏ cổng thời gian",
  RQ2: "Macro-F1 của HAF trừ một agent, trên mẫu cả hai cùng trả lời",
  RQ3: "Tỉ lệ nhận định thiếu căn cứ của HAF trừ bản bỏ kiểm chứng (nhãn AI)",
};
const KINDS = {
  annual_report: "Báo cáo thường niên",
  financial_statement: "Báo cáo tài chính",
};
const headerOf = (text) =>
  text.replace(/^(annual_report|financial_statement)/, (k) => KINDS[k]);
// The IDs stand as buttons after the claim, so the copy the model wrote at its end is dropped.
const claimText = (text) =>
  text.replace(
    /(?:\s*[[(]\s*(?:[RNF]\d+|T)(?:\s*[,;]\s*(?:[RNF]\d+|T))*\s*[\])])+\.?$/,
    "",
  );
const num = (x, digits = 3) =>
  x == null
    ? "—"
    : x.toLocaleString("vi-VN", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
const pct = (x, digits = 1) => (x == null ? "—" : `${num(x * 100, digits)}%`);
const day = (s) =>
  s ? String(s).slice(0, 10).split("-").reverse().join("/") : "";
const verdictOf = (correct) =>
  correct == null ? "không kết luận" : correct ? "đúng" : "sai";

function Cited({ ids, known, onPick }) {
  return (
    <span className="haf-cited">
      {ids.map((id) =>
        known.has(id) ? (
          <button type="button" key={id} onClick={() => onPick(id)}>
            {id}
          </button>
        ) : (
          <span key={id} className="haf-unknown" title="ID không có thật">
            {id}?
          </span>
        ),
      )}
    </span>
  );
}

function Board({ samples, chosen, onChoose }) {
  const months = [...new Set(samples.map((s) => s.month))].sort();
  const tickers = [...new Set(samples.map((s) => s.ticker))].sort();
  const at = new Map(samples.map((s) => [`${s.ticker}|${s.month}`, s]));
  return (
    <div className="table-scroll haf-board">
      <table>
        <caption className="sr-only">
          Dự đoán của HAF theo doanh nghiệp và tháng
        </caption>
        <thead>
          <tr>
            <th scope="col">Mã</th>
            {months.map((m) => (
              <th scope="col" key={m}>
                {m.slice(5)}/{m.slice(2, 4)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tickers.map((t) => (
            <tr key={t}>
              <th scope="row">{t}</th>
              {months.map((m) => {
                const s = at.get(`${t}|${m}`);
                if (!s)
                  return (
                    <td key={m}>
                      <span className="haf-missing" title="Không có mẫu" />
                    </td>
                  );
                const [word, arrow] = DIRECTIONS[s.direction];
                const state =
                  s.correct == null ? "none" : s.correct ? "ok" : "bad";
                return (
                  <td key={m}>
                    <button
                      type="button"
                      className={`haf-cell ${state}`}
                      aria-pressed={chosen === s.sample_id}
                      aria-label={`${t} tháng ${m}: HAF nói ${word}, thực tế ${DIRECTIONS[s.label][0]}, ${verdictOf(s.correct)}`}
                      onClick={() => onChoose(s.sample_id)}
                    >
                      {arrow}
                      <i>{s.correct == null ? "" : s.correct ? "✓" : "✗"}</i>
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Specialist({ item, known, onPick }) {
  const [stance, tone] = STANCES[item.stance] || STANCES.insufficient;
  return (
    <article className="haf-card">
      <header>
        <h4>{ROLES[item.role]}</h4>
        <span className={`haf-tag ${tone}`}>{stance}</span>
      </header>
      <p>{item.summary || "Không có câu trả lời hợp lệ."}</p>
      <ul>
        {item.claims.map((c, n) => {
          const [text, mark] = VERDICTS[c.verdict] || [
            "Bị loại: không có phán quyết",
            "bad",
          ];
          return (
            <li key={n}>
              {claimText(c.text)}{" "}
              <Cited ids={c.cited} known={known} onPick={onPick} />
              <span className={`haf-verdict ${mark}`}>
                {mark === "ok" ? "✓" : "✗"} {text}
              </span>
            </li>
          );
        })}
      </ul>
    </article>
  );
}

function Sample({ data, onStep }) {
  const [picked, setPicked] = useState("");
  const list = useRef(null);
  const known = useMemo(() => new Set(data.evidence.map((e) => e.id)), [data]);
  const pick = (id) => {
    setPicked(id);
    list.current
      ?.querySelector(`[data-evidence="${id}"]`)
      ?.scrollIntoView({ block: "nearest" });
  };
  const { haf } = data;
  const roles = data.specialists.map((s) => s.role);
  return (
    <div className="haf-sample">
      <div className="haf-verdict-bar">
        <div>
          <small>HAF dự đoán</small>
          <b>
            {DIRECTIONS[haf.direction][1]} {DIRECTIONS[haf.direction][0]}
          </b>
          <span>
            {haf.direction === "ABSTAIN"
              ? `Lý do: ${REASONS[haf.abstain_reason] || haf.abstain_reason}`
              : `Độ tin model tự báo: ${pct(haf.confidence, 0)}`}
          </span>
        </div>
        <div>
          <small>Thực tế sau 5 phiên</small>
          <b>
            {DIRECTIONS[data.label][1]} {pct(data.label_return, 2)}
          </b>
          <span>
            {day(data.label_window[0])} – {day(data.label_window.at(-1))}
          </span>
        </div>
        <div>
          <small>Kết quả</small>
          <b
            className={
              haf.correct == null ? "" : haf.correct ? "haf-good" : "haf-wrong"
            }
          >
            {haf.correct == null
              ? "Không tính"
              : haf.correct
                ? "✓ Đúng"
                : "✗ Sai"}
          </b>
          <span>Quyết định lúc 16:00 ngày {day(data.decision_at)}</span>
        </div>
        <div className="haf-step">
          <button
            type="button"
            className="icon-button"
            aria-label="Mẫu trước"
            onClick={() => onStep(-1)}
          >
            <ChevronLeft size={18} />
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Mẫu sau"
            onClick={() => onStep(1)}
          >
            <ChevronRight size={18} />
          </button>
        </div>
      </div>
      <div className="haf-layout">
        <ol className="haf-steps">
          <li>
            <h3>
              Chuyên gia đọc bằng chứng, bước kiểm chứng xét từng nhận định
            </h3>
            <div className="haf-cards">
              {data.specialists.map((s) => (
                <Specialist key={s.role} item={s} known={known} onPick={pick} />
              ))}
              {Object.keys(ROLES)
                .filter((r) => !roles.includes(r))
                .map((r) => (
                  <article className="haf-card" key={r}>
                    <header>
                      <h4>{ROLES[r]}</h4>
                      <span className="haf-tag none">Không chạy</span>
                    </header>
                    <p>Không có bằng chứng qua cổng thời gian.</p>
                  </article>
                ))}
            </div>
          </li>
          <li>
            <h3>Kiểm soát rủi ro</h3>
            {data.risk ? (
              <article className="haf-card">
                <header>
                  <h4>{RISKS[data.risk.level] || data.risk.level}</h4>
                </header>
                <ul>
                  {data.risk.risks.map((r, n) => (
                    <li key={n}>
                      {claimText(r.text)}{" "}
                      <Cited ids={r.cited} known={known} onPick={pick} />
                    </li>
                  ))}
                  {data.risk.conflicts.map((c, n) => (
                    <li key={`c${n}`}>Mâu thuẫn: {c}</li>
                  ))}
                </ul>
              </article>
            ) : (
              <p className="footnote">Không có câu trả lời.</p>
            )}
          </li>
          <li>
            <h3>Quyết định cuối</h3>
            <article className="haf-card">
              <p>{haf.summary || "Không có tóm tắt."}</p>
              <ul>
                {haf.claims.map((c, n) => (
                  <li key={n}>
                    {claimText(c.text)}{" "}
                    <Cited ids={c.cited} known={known} onPick={pick} />
                    {!c.valid && (
                      <span className="haf-verdict bad">
                        ✗ Trích ID không có thật
                      </span>
                    )}
                    {c.missing_numbers.length > 0 && (
                      <span className="haf-verdict warn">
                        ! Không thấy {c.missing_numbers.join("; ")} trong dòng
                        được trích
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </article>
          </li>
        </ol>
        <aside className="haf-evidence" aria-label="Bằng chứng HAF đã đọc">
          <h3>Bằng chứng đã đọc ({data.evidence.length} dòng)</h3>
          <p className="footnote">
            Bấm vào mã như R1 ở bên cạnh để tìm dòng tương ứng.
          </p>
          <div className="haf-evidence-list" ref={list}>
            {data.evidence.map((e) => (
              <div
                key={e.id}
                data-evidence={e.id}
                className={`haf-line ${picked === e.id ? "picked" : ""}`}
              >
                <strong>{e.id}</strong>
                <small>
                  {headerOf(e.header)}
                  {e.available_at &&
                    e.id[0] === "R" &&
                    ` · khả dụng từ ${day(e.available_at)}`}
                </small>
                <p>{e.text}</p>
                {e.pdf && (
                  <a
                    href={`/api/documents/${encodeURIComponent(e.version_id)}/raw#page=${e.page || 1}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink size={13} /> Mở PDF, trang {e.page || 1}
                  </a>
                )}
              </div>
            ))}
          </div>
        </aside>
      </div>
      <div className="haf-arms">
        <h3>Các nhánh khác trên cùng mẫu</h3>
        <ul>
          {data.arms
            .filter((a) => a.arm !== "HAF_pit_hierarchical")
            .map((a) => (
              <li key={a.arm}>
                <span>{ARMS[a.arm] || a.arm}</span>
                <b>
                  {DIRECTIONS[a.direction][1]} {DIRECTIONS[a.direction][0]}
                </b>
                <small>
                  {verdictOf(a.correct)}
                  {a.arm === "D2_ungated_rag" &&
                    a.ungated_shown > 0 &&
                    ` · đọc ${a.ungated_shown} đoạn chưa qua cổng thời gian`}
                </small>
              </li>
            ))}
        </ul>
      </div>
      <p className="footnote">
        Lượt chạy {data.run.id} · {data.run.model} · Ollama{" "}
        {data.run.server_version} · HAF dùng {data.run.calls} lượt gọi model.
      </p>
    </div>
  );
}

export default function FinalRuns({ api, Panel, Notice }) {
  const [sets, setSets] = useState(null);
  const [setId, setSetId] = useState("main");
  const [split, setSplit] = useState("test");
  const [board, setBoard] = useState(null);
  const [chosen, setChosen] = useState("");
  const [sample, setSample] = useState(null);
  const [error, setError] = useState("");
  const [sampleError, setSampleError] = useState("");
  const top = useRef(null);

  useEffect(() => {
    api("research/final-runs")
      .then((d) => setSets(d.sets))
      .catch((e) => setError(e.message));
  }, [api]);
  useEffect(() => {
    let live = true;
    setBoard(null);
    setSample(null);
    setError("");
    api(`research/final-runs/${setId}/${split}`)
      .then((d) => {
        if (!live) return;
        setBoard(d);
        setChosen(d.samples[0]?.sample_id || "");
      })
      .catch((e) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [api, setId, split]);
  useEffect(() => {
    if (!board || !chosen) return undefined;
    let live = true;
    setSampleError("");
    api(
      `research/final-runs/${board.set.id}/${board.split}/${encodeURIComponent(chosen)}`,
    )
      .then((d) => live && setSample(d))
      .catch((e) => {
        if (!live) return;
        setSample(null);
        setSampleError(e.message);
      });
    return () => {
      live = false;
    };
  }, [api, board, chosen]);

  const haf = board?.arms.find((a) => a.arm === "HAF_pit_hierarchical");
  const tally = (value) =>
    board.samples.filter((s) => s.correct === value).length;
  const step = (by) => {
    const all = board.samples;
    const at = all.findIndex((s) => s.sample_id === chosen);
    setChosen(all[(at + by + all.length) % all.length].sample_id);
  };
  const choose = (id) => {
    setChosen(id);
    top.current?.scrollIntoView({ block: "start" });
  };
  const active = board?.samples.find((s) => s.sample_id === chosen);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Dự báo của HAF</h1>
          <p>
            Kết quả đã khóa và niêm phong. Trang này chỉ đọc bản lưu, không gọi
            lại model.
          </p>
        </div>
      </div>
      <div className="reliability-toolbar haf-toolbar">
        <div className="reliability-modes" role="group" aria-label="Phiên bản">
          {(sets || [{ id: "main", title: "Bản chính" }]).map((s) => (
            <button
              type="button"
              key={s.id}
              className="button button-small"
              aria-pressed={setId === s.id}
              onClick={() => setSetId(s.id)}
            >
              {s.title}
            </button>
          ))}
        </div>
        <div
          className="reliability-modes"
          role="group"
          aria-label="Tập dữ liệu"
        >
          {SPLITS.map(([value, text]) => (
            <button
              type="button"
              key={value}
              className="button button-small"
              aria-pressed={split === value}
              onClick={() => setSplit(value)}
            >
              {text}
            </button>
          ))}
        </div>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {!board && !error && (
        <p className="reliability-loading" role="status">
          <Loader2 size={17} className="spin" /> Đang kiểm tra niêm phong và mở
          kết quả…
        </p>
      )}
      {board && (
        <>
          <Notice>
            Balanced accuracy của HAF ở đây là {num(haf.balanced_accuracy)}, còn
            đoán ngẫu nhiên là 0,5. Đây là kết quả nghiên cứu, không phải khuyến
            nghị đầu tư.
          </Notice>
          <Panel
            title="Dự đoán theo doanh nghiệp và tháng"
            subtitle={`${board.samples.length} mẫu: ${tally(true)} đúng, ${tally(false)} sai, ${tally(null)} không kết luận. Bấm vào một ô để xem HAF đã đọc gì và lập luận thế nào.`}
          >
            <Board samples={board.samples} chosen={chosen} onChoose={choose} />
            <p className="haf-legend">
              <span>▲ dự đoán tăng</span>
              <span>▼ dự đoán giảm</span>
              <span>– không kết luận</span>
              <span>✓ đúng</span>
              <span>✗ sai</span>
              <span>ô trống: không có mẫu</span>
            </p>
          </Panel>
          <div ref={top} className="haf-anchor" />
          <Panel
            title={
              active
                ? `${active.ticker}, tháng ${active.month.slice(5)}/${active.month.slice(0, 4)}`
                : "Chi tiết mẫu"
            }
            subtitle="Từ bằng chứng tới quyết định, dựng lại từ câu trả lời đã lưu."
          >
            <div className="structured-body">
              {sampleError && <Notice tone="error">{sampleError}</Notice>}
              {sample ? (
                <Sample key={sample.sample_id} data={sample} onStep={step} />
              ) : (
                !sampleError && (
                  <p className="reliability-loading" role="status">
                    <Loader2 size={17} className="spin" /> Đang mở mẫu…
                  </p>
                )
              )}
            </div>
          </Panel>
          <Panel
            title="So với các nhánh khác"
            subtitle="Số của lượt đánh giá đã niêm phong. Balanced accuracy và Macro-F1 chỉ tính trên mẫu có trả lời."
          >
            <div className="table-scroll haf-metrics">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Nhánh</th>
                    <th scope="col">Tỉ lệ trả lời</th>
                    <th scope="col">Balanced accuracy</th>
                    <th scope="col">Macro-F1</th>
                    <th scope="col">Lợi suất sau phí</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.keys(ARMS)
                    .map((k) => board.arms.find((a) => a.arm === k))
                    .filter(Boolean)
                    .map((a) => (
                      <tr
                        key={a.arm}
                        className={
                          a.arm === "HAF_pit_hierarchical" ? "haf-own" : ""
                        }
                      >
                        <th scope="row">{ARMS[a.arm]}</th>
                        <td>{pct(a.coverage)}</td>
                        <td>{num(a.balanced_accuracy)}</td>
                        <td>{num(a.macro_f1)}</td>
                        <td>{pct(a.net_return)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Panel>
          {board.split === "test" && (
            <Panel
              title="Câu hỏi nghiên cứu"
              subtitle="Khoảng tin cậy 95%, bootstrap theo khối tháng."
            >
              <dl className="haf-questions">
                {Object.entries(QUESTIONS).map(([key, text]) => {
                  const q = board.questions[key];
                  return (
                    <div key={key}>
                      <dt>
                        <b>{key}</b> {text}
                      </dt>
                      <dd>
                        {q?.estimate == null ? (
                          "Không đo ở bản này."
                        ) : (
                          <>
                            <b>{num(q.estimate)}</b> [{num(q.low)};{" "}
                            {num(q.high)}] ·{" "}
                            {q.conclusion === "difference"
                              ? "có khác biệt"
                              : "chưa kết luận"}
                          </>
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </Panel>
          )}
          <p className="footnote">Lượt đánh giá: {board.evaluation}</p>
        </>
      )}
    </>
  );
}
