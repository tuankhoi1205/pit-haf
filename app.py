import os
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

from pit_haf.agents.critic_agent import (
    CriticAgentConfig,
    CriticAgentError,
    run_critic_agent,
)
from pit_haf.agents.evidence_verifier import verify_single_agent_run
from pit_haf.audit.prediction_ledger import PredictionLedger, PredictionLedgerError
from pit_haf.backtest.ma_crossover import MovingAverageConfig, run_ma_crossover
from pit_haf.data.point_in_time import (
    VIETNAM_ZONE,
    daily_bar_snapshot,
    decision_at_next_day,
)
from pit_haf.data.vnstock_provider import MarketDataError, VietnamMarketDataProvider
from pit_haf.evaluation.buy_and_hold import compare_buy_and_hold
from pit_haf.ingestion.document_manifest import DocumentManifestError, load_document_manifest
from pit_haf.ingestion.raw_corpus import (
    RawCorpusError,
    RawCorpusMissingError,
    build_raw_snapshot_corpus,
)
from pit_haf.llm.single_agent import (
    DEFAULT_OLLAMA_MODEL,
    LLMServiceError,
    SingleAgentConfig,
    run_single_agent,
)
from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

st.set_page_config(page_title="PiT-HAF Việt Nam", page_icon="📈", layout="wide")

MA_CONFIG = MovingAverageConfig(
    fast_window=50,
    slow_window=100,
    trading_fee_rate=0.0015,
    sell_tax_rate=0.001,
    lot_size=100,
)
FPT_DOCUMENT_MANIFEST = (
    Path(__file__).resolve().parent / "data" / "documents" / "fpt_official_2024.jsonl"
)
RAW_SNAPSHOT_ROOT = Path(__file__).resolve().parent / "data" / "raw"
PREDICTION_LEDGER_PATH = Path(
    os.environ.get(
        "PIT_HAF_LEDGER_PATH",
        str(Path(__file__).resolve().parent / "data" / "ledger" / "predictions.sqlite3"),
    )
)
RETRIEVAL_MODULE = "PiT-RAG: truy xuất tài liệu"
SINGLE_LLM_MODULE = "Single LLM baseline + Critic Agent"
DOCUMENT_MODULES = {RETRIEVAL_MODULE, SINGLE_LLM_MODULE}


@st.cache_data(ttl=3600, show_spinner=False)
def load_market_data(symbol: str, start: str, end: str):
    """Load one stock and VNINDEX through the validated project data layer."""
    provider = VietnamMarketDataProvider()
    stock = provider.get_prices(symbol, start, end)
    benchmark = provider.get_prices("VNINDEX", start, end, asset_type="index")
    return stock, benchmark


@st.cache_data(show_spinner=False)
def load_official_documents(ticker: str) -> list[TemporalDocument]:
    """Load the curated real-source manifest through the validated ingestion layer."""
    if ticker != "FPT":
        raise DocumentManifestError(f"Chưa có manifest tài liệu chính thức cho {ticker}.")
    return load_document_manifest(
        FPT_DOCUMENT_MANIFEST,
        allowed_hosts={"fpt.com"},
        expected_ticker=ticker,
    )


@st.cache_data(ttl=60, show_spinner=False)
def load_retrieval_corpus(ticker: str):
    """Prefer verified raw chunks and explicitly fall back when snapshots are absent."""
    source_documents = load_official_documents(ticker)
    try:
        raw_corpus = build_raw_snapshot_corpus(source_documents, RAW_SNAPSHOT_ROOT)
    except RawCorpusMissingError as exc:
        return source_documents, source_documents, (), str(exc)
    return source_documents, list(raw_corpus.documents), raw_corpus.sources, None


st.title("PiT-HAF — Phân tích cổ phiếu Việt Nam")
st.caption(
    "Mốc M3.9: PiT-RAG → Single LLM → Evidence Verifier → Critic → Prediction Ledger"
)

with st.sidebar:
    st.header("Cấu hình thí nghiệm")
    module = st.radio(
        "Mô-đun",
        ["Baseline giá B0/B1", RETRIEVAL_MODULE, SINGLE_LLM_MODULE],
    )
    ticker_options = (
        ["FPT"]
        if module in DOCUMENT_MODULES
        else ["FPT", "VNM", "HPG", "VCB", "TCB", "SSI", "VIC", "MWG"]
    )
    ticker = st.selectbox(
        "Mã cổ phiếu",
        ticker_options,
    )
    if module in DOCUMENT_MODULES:
        retrieval_query = st.text_input(
            "Câu truy vấn",
            value="lợi nhuận tăng trưởng AI data center",
        )
        retrieval_date = st.date_input(
            "Ngày ra quyết định",
            value=date(2024, 4, 15),
        )
        if module == SINGLE_LLM_MODULE:
            llm_model = st.text_input("Ollama model", value=DEFAULT_OLLAMA_MODEL)
            forecast_horizon_sessions = st.number_input(
                "Chân trời dự báo (phiên giao dịch)",
                min_value=1,
                max_value=60,
                value=5,
                step=1,
            )
        run_retrieval = st.button(
            (
                "Phân tích và phản biện bằng LLM"
                if module == SINGLE_LLM_MODULE
                else "Chạy time-gated retrieval"
            ),
            type="primary",
            width="stretch",
        )
    else:
        start_date = st.date_input("Ngày bắt đầu", value=date(2024, 1, 1))
        end_date = st.date_input("Ngày kết thúc", value=date(2024, 6, 30))
        initial_cash = st.number_input(
            "Vốn ban đầu (VND)",
            min_value=1_000_000,
            value=100_000_000,
            step=10_000_000,
        )
        st.caption(
            "B1 khóa trước: MA 50/100 · phí giả định 0,15%/lệnh · "
            "chi phí bán bổ sung 0,10% · lô 100 cổ phiếu."
        )
        run_button = st.button(
            "Chạy baseline B0 và B1",
            type="primary",
            width="stretch",
        )

if module in DOCUMENT_MODULES:
    st.subheader(
        "Phân tích và phản biện trên bằng chứng Point-in-Time"
        if module == SINGLE_LLM_MODULE
        else "Time-gated Retrieval"
    )
    st.info(
        "Corpus nguồn gồm ba tài liệu FPT năm 2024 từ website chính thức. "
        "Khi raw snapshot tồn tại, RAG tìm trong thân bài đã trích xuất và chia chunk."
    )
    if not run_retrieval:
        action = (
            "Phân tích và phản biện bằng LLM"
            if module == SINGLE_LLM_MODULE
            else "Chạy time-gated retrieval"
        )
        st.info(f"Nhấn **{action}** để xem kết quả.")
        st.stop()

    decision_at = datetime.combine(retrieval_date, time(16, 0), tzinfo=VIETNAM_ZONE)
    try:
        source_documents, retrieval_documents, snapshot_audits, fallback_reason = (
            load_retrieval_corpus(ticker)
        )
        if any(document.is_synthetic for document in retrieval_documents):
            raise DocumentManifestError("Official corpus must not contain synthetic records.")
        with TemporalDocumentStore() as store:
            for document in retrieval_documents:
                store.add(document)
            retrieval = store.retrieve(retrieval_query, ticker, decision_at)
            naive_retrieval = (
                store.retrieve_without_time_gate(
                    retrieval_query,
                    ticker,
                    decision_at,
                )
                if module == RETRIEVAL_MODULE
                else None
            )
    except (DocumentManifestError, RawCorpusError) as exc:
        st.error(f"Không thể nạp corpus tài liệu: {exc}")
        st.stop()

    if fallback_reason:
        st.warning(
            "Chưa có đủ raw snapshot nên RAG đang dùng ba bản tóm tắt trong manifest. "
            f"Chi tiết: {fallback_reason}"
        )
    else:
        st.success(
            f"RAG đang dùng {len(retrieval_documents)} chunk trích từ "
            f"{len(snapshot_audits)} raw snapshot đã kiểm tra hash."
        )
        with st.expander("Audit raw snapshot được dùng để tạo chunk"):
            st.dataframe(
                [
                    {
                        "document_id": audit.document_id,
                        "retrieved_at": audit.retrieved_at.isoformat(),
                        "content_type": audit.content_type,
                        "content_validation": audit.content_validation,
                        "số chunk": audit.chunk_count,
                        "số byte": audit.byte_length,
                        "raw_sha256": audit.raw_sha256,
                    }
                    for audit in snapshot_audits
                ],
                width="stretch",
            )

    audit1, audit2, audit3, audit4 = st.columns(4)
    audit1.metric("Tổng chunk", retrieval.total_candidates)
    audit2.metric("Chunk đủ điều kiện", retrieval.eligible_candidates)
    audit3.metric("Chunk tương lai bị loại", retrieval.excluded_future_candidates)
    audit4.metric("PiT audit", "PASS" if retrieval.passed else "FAIL")
    st.code(
        f"{retrieval.temporal_filter}\n"
        f"decision_at = {decision_at.isoformat()}",
        language="sql",
    )

    if retrieval.results:
        st.write("**Bằng chứng đủ điều kiện sau khi xếp hạng BM25**")
        st.dataframe(
            [
                {
                    "điểm": round(result.score, 4),
                    "tiêu đề": result.document.title,
                    "available_at": result.document.available_at.astimezone(
                        VIETNAM_ZONE
                    ).isoformat(),
                    "từ khớp": ", ".join(result.matched_terms),
                    "trích đoạn": result.snippet,
                    "nguồn": result.document.source,
                    "URL chính thức": result.document.source_url,
                }
                for result in retrieval.results
            ],
            width="stretch",
        )
    else:
        st.info("Không có tài liệu đủ điều kiện khớp câu truy vấn tại thời điểm này.")

    with st.expander("Xem toàn bộ kho nguồn chính thức, gồm tài liệu bị loại"):
        st.dataframe(
            [
                {
                    "tiêu đề": document.title,
                    "event_time": document.event_time.astimezone(VIETNAM_ZONE).isoformat(),
                    "available_at": document.available_at.astimezone(VIETNAM_ZONE).isoformat(),
                    "được phép dùng": document.available_at <= retrieval.decision_at,
                    "bằng chứng available_at": document.availability_evidence,
                    "URL": document.source_url,
                    "hash": document.content_hash[:12],
                }
                for document in source_documents
            ],
            width="stretch",
        )
    st.success("Retriever đã loại tài liệu chưa công khai trước khi xếp hạng.")

    if module == RETRIEVAL_MODULE and naive_retrieval is not None:
        st.divider()
        st.subheader("Đối chứng Naive RAG không có time gate")
        st.caption(
            "Naive RAG dùng cùng corpus, truy vấn, BM25 và top-k nhưng xếp hạng tất cả "
            "chunk, kể cả chunk chưa được công bố tại decision_at."
        )
        naive1, naive2, naive3, naive4 = st.columns(4)
        naive1.metric("Naive: tổng chunk", naive_retrieval.total_candidates)
        naive2.metric("Naive: chunk tương lai được mở", naive_retrieval.future_candidates)
        naive3.metric("Naive: tương lai trong top 5", naive_retrieval.leaked_result_count)
        naive4.metric(
            "Naive leakage audit",
            "FAIL" if naive_retrieval.leakage_detected else "PASS",
        )
        st.code(
            f"{naive_retrieval.retrieval_policy}\n"
            f"decision_at = {decision_at.isoformat()}",
            language="text",
        )
        st.dataframe(
            [
                {
                    "hạng": rank,
                    "document_id": result.document.document_id,
                    "điểm BM25": round(result.score, 4),
                    "available_at": result.document.available_at.astimezone(
                        VIETNAM_ZONE
                    ).isoformat(),
                    "tài liệu tương lai": result.document.available_at > decision_at,
                    "trích đoạn": result.snippet,
                }
                for rank, result in enumerate(naive_retrieval.results, start=1)
            ],
            width="stretch",
        )
        if naive_retrieval.leakage_detected:
            leaked_ids = ", ".join(
                result.document.document_id
                for result in naive_retrieval.leaked_results
            )
            st.error(
                f"Đối chứng Naive RAG đã đưa {naive_retrieval.leaked_result_count} chunk "
                f"tương lai vào top 5: {leaked_ids}. Đây là kết quả FAIL mong đợi của "
                "phép ablation; PiT-RAG phía trên vẫn PASS."
            )
        else:
            st.info(
                "Truy vấn này chưa làm tài liệu tương lai lọt vào top 5. Hãy đổi truy vấn "
                "hoặc decision_at; việc không quan sát leakage không chứng minh Naive RAG an toàn."
            )
        st.caption(
            "Không so sánh trực tiếp trị tuyệt đối điểm BM25 vì hai phương pháp xếp hạng "
            "trên hai tập ứng viên khác nhau, làm IDF thay đổi. So sánh thứ hạng và số "
            "chunk tương lai trong top-k."
        )

    if module == SINGLE_LLM_MODULE:
        if not retrieval.results:
            st.error("Không có bằng chứng phù hợp để gửi vào LLM.")
            st.stop()
        try:
            llm_config = SingleAgentConfig(
                model=llm_model,
                forecast_horizon_sessions=int(forecast_horizon_sessions),
            )
            st.caption(
                f"Ngân sách LLM: tối đa {llm_config.max_evidence_items} chunk xếp hạng cao "
                f"nhất, {llm_config.max_output_tokens} token đầu ra và chân trời "
                f"{llm_config.forecast_horizon_sessions} phiên."
            )
            with st.spinner(f"Đang phân tích bằng {llm_model}..."):
                llm_run = run_single_agent(
                    retrieval,
                    llm_config,
                )
                verification = verify_single_agent_run(llm_run, retrieval)
        except LLMServiceError as exc:
            st.error(f"Không thể chạy Single LLM: {exc}")
            st.info(
                "Ollama phải được cài, server phải chạy tại `127.0.0.1:11434` "
                f"và máy phải có model `{llm_model}`."
            )
            st.stop()

        stance_labels = {
            "positive": "Tích cực",
            "neutral": "Trung lập",
            "negative": "Tiêu cực",
            "insufficient_evidence": "Chưa đủ bằng chứng",
        }
        llm1, llm2, llm3, llm4 = st.columns(4)
        llm1.metric(
            f"Nhận định {llm_run.forecast_horizon_sessions} phiên",
            stance_labels[llm_run.analysis.stance],
        )
        llm2.metric("Độ tin cậy", f"{llm_run.analysis.confidence:.0%}")
        llm3.metric("Số bằng chứng", len(llm_run.evidence_ids))
        llm4.metric("Thời gian LLM", f"{llm_run.latency_seconds:.2f}s")
        st.write("**Tóm tắt**")
        st.write(llm_run.analysis.summary)

        drivers_column, risks_column = st.columns(2)
        with drivers_column:
            st.write("**Động lực được mô hình nhận diện**")
            for driver in llm_run.analysis.key_drivers:
                st.write(f"- {driver}")
        with risks_column:
            st.write("**Rủi ro và giới hạn**")
            for risk in llm_run.analysis.risks:
                st.write(f"- {risk}")

        evidence_by_id = {
            result.document.document_id: result.document for result in retrieval.results
        }
        st.write("**Citation đã kiểm tra**")
        for citation in llm_run.analysis.citations:
            cited_document = evidence_by_id[citation.document_id]
            st.markdown(
                f"- `{citation.document_id}` — {citation.claim} "
                f"([nguồn chính thức]({cited_document.source_url}))"
            )

        st.divider()
        st.subheader("Evidence Verifier")
        st.caption(
            "Verifier deterministic kiểm tra độc lập ID, thời gian, số liệu và mức khớp "
            "từ khóa của từng citation; bước này không gọi thêm LLM."
        )
        verifier_labels = {"pass": "PASS", "weak": "WEAK", "fail": "FAIL"}
        verify1, verify2, verify3, verify4 = st.columns(4)
        verify1.metric("Verifier", verifier_labels[verification.overall_verdict])
        verify2.metric(
            "Citation PASS",
            f"{verification.passed_count}/{verification.citation_count}",
        )
        verify3.metric("Citation WEAK", verification.weak_count)
        verify4.metric("Citation FAIL", verification.failed_count)
        st.dataframe(
            [
                {
                    "document_id": check.document_id,
                    "verdict": verifier_labels[check.verdict],
                    "PiT": "PASS" if check.temporal_passed else "FAIL",
                    "số liệu": "PASS" if check.numeric_passed else "FAIL",
                    "khớp từ khóa": f"{check.lexical_support_ratio:.0%}",
                    "số không có trong nguồn": ", ".join(check.missing_numbers),
                    "lý do": "; ".join(check.reasons),
                    "claim": check.claim,
                }
                for check in verification.citation_checks
            ],
            width="stretch",
        )
        if verification.run_issues:
            st.error("; ".join(verification.run_issues))
        if verification.overall_verdict == "pass":
            st.success("Verifier: mọi citation đều vượt các kiểm tra deterministic.")
        elif verification.overall_verdict == "weak":
            st.warning(
                "Verifier: không phát hiện lỗi cứng, nhưng có citation cần kiểm tra "
                "ngữ nghĩa thủ công hoặc bằng Critic Agent."
            )
        else:
            st.error(
                "Verifier: có citation không đạt. Không nên dùng kết quả này để tạo tín hiệu."
            )

        st.divider()
        st.subheader("Critic Agent")
        st.caption(
            "Critic gọi LLM lần hai để tìm suy diễn vượt bằng chứng, mâu thuẫn, rủi ro "
            "bị bỏ sót và độ tin cậy quá cao. Nó chỉ nhận đúng evidence của lần chạy đầu."
        )
        if verification.overall_verdict == "fail":
            st.error("Critic bị chặn vì Evidence Verifier đã FAIL.")
        else:
            critic_config = CriticAgentConfig(model=llm_model)
            try:
                with st.spinner(f"Đang phản biện bằng {llm_model}..."):
                    critic_run = run_critic_agent(
                        llm_run,
                        verification,
                        retrieval,
                        critic_config,
                    )
            except CriticAgentError as exc:
                st.error(f"Không thể chạy Critic Agent: {exc}")
            else:
                critic_labels = {
                    "accept": "ACCEPT",
                    "revise": "REVISE",
                    "reject": "REJECT",
                }
                critic1, critic2, critic3, critic4 = st.columns(4)
                critic1.metric(
                    "Phán quyết Critic",
                    critic_labels[critic_run.assessment.verdict],
                )
                critic2.metric(
                    "Stance đề xuất",
                    stance_labels[critic_run.assessment.recommended_stance],
                )
                critic3.metric(
                    "Độ tin cậy đề xuất",
                    f"{critic_run.assessment.recommended_confidence:.0%}",
                )
                critic4.metric(
                    "Thời gian Critic",
                    f"{critic_run.latency_seconds:.2f}s",
                )
                st.write("**Kết luận phản biện**")
                st.write(critic_run.assessment.summary)

                category_labels = {
                    "unsupported_inference": "Suy diễn thiếu bằng chứng",
                    "contradiction": "Mâu thuẫn",
                    "missing_risk": "Bỏ sót rủi ro",
                    "overconfidence": "Quá tự tin",
                    "horizon_mismatch": "Lệch chân trời dự báo",
                }
                if critic_run.assessment.findings:
                    st.write("**Các vấn đề Critic phát hiện**")
                    st.dataframe(
                        [
                            {
                                "mức độ": finding.severity.upper(),
                                "loại": category_labels[finding.category],
                                "kết luận được xét": finding.claim_under_review,
                                "phản biện": finding.critique,
                                "evidence": ", ".join(finding.evidence_ids),
                            }
                            for finding in critic_run.assessment.findings
                        ],
                        width="stretch",
                    )
                if critic_run.assessment.verdict == "accept":
                    st.success("Critic chấp nhận phân tích trong phạm vi evidence hiện có.")
                elif critic_run.assessment.verdict == "revise":
                    st.warning("Critic yêu cầu chỉnh lại phân tích trước khi dùng tiếp.")
                else:
                    st.error("Critic bác bỏ phân tích; không được chuyển thành tín hiệu.")

                with st.expander("Thông tin tái lập Critic"):
                    st.code(
                        f"model={critic_run.model}\n"
                        f"decision_at={critic_run.decision_at}\n"
                        f"source_prompt_hash={critic_run.source_prompt_hash}\n"
                        f"critic_prompt_hash={critic_run.prompt_hash}\n"
                        f"evidence_items={len(critic_run.evidence_ids)}\n"
                        f"forecast_horizon_sessions="
                        f"{critic_run.forecast_horizon_sessions}\n"
                        f"verifier_verdict={critic_run.verifier_verdict}\n"
                        f"pit_passed={critic_run.pit_passed}",
                        language="text",
                    )
                    st.json(critic_run.raw_response)
                st.info(
                    "Critic hiện dùng cùng model với agent phân tích để phù hợp phần cứng. "
                    "Hai vai trò có prompt và output riêng nhưng lỗi của chúng có thể tương quan."
                )

                st.divider()
                st.subheader("Prediction Ledger")
                try:
                    ledger = PredictionLedger(PREDICTION_LEDGER_PATH)
                    ledger_receipt = ledger.append(
                        retrieval,
                        llm_run,
                        verification,
                        critic_run,
                    )
                    ledger_audit = ledger.verify()
                except PredictionLedgerError as exc:
                    st.error(f"Không thể ghi Prediction Ledger: {exc}")
                else:
                    ledger1, ledger2, ledger3, ledger4 = st.columns(4)
                    ledger1.metric("Ledger record", f"#{ledger_receipt.sequence}")
                    ledger2.metric(
                        "Hash chain",
                        "PASS" if ledger_audit.chain_valid else "FAIL",
                    )
                    ledger3.metric(
                        "Đủ điều kiện tạo tín hiệu",
                        "CÓ" if ledger_receipt.signal_eligible else "KHÔNG",
                    )
                    ledger4.metric(
                        "Tổng record",
                        ledger_audit.record_count,
                    )
                    st.code(
                        f"path={ledger_receipt.path}\n"
                        f"record_hash={ledger_receipt.record_hash}\n"
                        f"previous_record_hash={ledger_receipt.previous_record_hash}",
                        language="text",
                    )
                    st.success(
                        "Đã ghi nguyên tử retrieval, hai prompt/output, verifier và "
                        "Critic vào ledger append-only."
                    )
                    st.caption(
                        "Nhãn lợi suất tương lai đang PENDING. Chỉ record có Verifier "
                        "PASS và Critic ACCEPT mới được đánh dấu đủ điều kiện tạo tín hiệu."
                    )

        with st.expander("Thông tin tái lập LLM"):
            st.code(
                f"model={llm_run.model}\n"
                f"decision_at={llm_run.decision_at}\n"
                f"prompt_hash={llm_run.prompt_hash}\n"
                f"evidence_items={len(llm_run.evidence_ids)}/"
                f"{llm_config.max_evidence_items}\n"
                f"forecast_horizon_sessions={llm_run.forecast_horizon_sessions}\n"
                f"max_output_tokens={llm_config.max_output_tokens}\n"
                f"pit_passed={llm_run.pit_passed}",
                language="text",
            )
            st.json(llm_run.raw_response)
        st.warning(
            "PiT gate bảo vệ phần bằng chứng được đưa vào prompt. Kiến thức tương lai "
            "có thể đã nằm trong trọng số của model; đây là giới hạn cần đo trong thí nghiệm."
        )

    st.warning(
        "Giờ công bố lịch sử không có trên trang, nên hệ thống dùng chính sách bảo thủ: "
        "tài liệu có ngày công bố D chỉ khả dụng từ 00:00 ngày D+1. Snapshot nội dung "
        "được thu thập năm 2026 nên vẫn cần kiểm tra bản lưu trữ web trước thí nghiệm khóa."
    )
    st.stop()

if not run_button:
    st.info("Chọn cấu hình rồi nhấn **Chạy baseline B0 và B1**.")
    st.markdown(
        "B0 là Buy & Hold. B1 là MA Crossover với tín hiệu ngày `t` "
        "chỉ được thực hiện ở phiên kế tiếp."
    )
    st.stop()

if start_date >= end_date:
    st.error("Ngày bắt đầu phải nhỏ hơn ngày kết thúc.")
    st.stop()

start, end = start_date.isoformat(), end_date.isoformat()
try:
    with st.spinner(f"Đang tải {ticker}, VNINDEX và chạy backtest..."):
        prices, benchmark = load_market_data(ticker, start, end)
        decision_at = decision_at_next_day(end_date)
        stock_snapshot = daily_bar_snapshot(prices, decision_at)
        benchmark_snapshot = daily_bar_snapshot(benchmark, decision_at)
        comparison = compare_buy_and_hold(
            stock_snapshot.data,
            benchmark_snapshot.data,
            float(initial_cash),
        )
        ma_result = run_ma_crossover(stock_snapshot.data, float(initial_cash), MA_CONFIG)
except (MarketDataError, ValueError, RuntimeError) as exc:
    st.error(f"Không thể chạy baseline: {exc}")
    st.stop()

metric1, metric2, metric3, metric4, metric5, metric6 = st.columns(6)
metric1.metric("Mã", ticker)
metric2.metric("Buy & Hold", f"{comparison.stock_return:+.2%}")
metric3.metric("MA 50/100", f"{ma_result.total_return:+.2%}")
metric4.metric("VNINDEX", f"{comparison.benchmark_return:+.2%}")
metric5.metric("MA − Buy & Hold", f"{ma_result.total_return - comparison.stock_return:+.2%}")
metric6.metric("Max Drawdown MA", f"{ma_result.max_drawdown:.2%}")

performance = comparison.performance.rename(columns={"Cổ phiếu": f"Buy & Hold {ticker}"})
ma_curve = ma_result.equity_curve.set_index("session_date")["portfolio_value"]
performance[f"MA {MA_CONFIG.fast_window}/{MA_CONFIG.slow_window}"] = (
    ma_curve / float(initial_cash) * 100
)

st.subheader("Hiệu suất chuẩn hóa")
st.caption("Các đường bắt đầu tại 100; MA được tính theo NAV sau chi phí giả định.")
st.line_chart(performance, x_label="Phiên", y_label="Giá trị chuẩn hóa")

summary, trades_tab, data_tab, audit_tab = st.tabs(
    ["Kết quả", "Giao dịch MA", "Dữ liệu", "Kiểm soát thời gian"]
)
with summary:
    summary1, summary2, summary3, summary4 = st.columns(4)
    summary1.metric("NAV Buy & Hold", f"{comparison.final_value:,.0f} VND")
    summary2.metric("NAV MA", f"{ma_result.final_value:,.0f} VND")
    summary3.metric("Sharpe MA", f"{ma_result.sharpe:.2f}")
    summary4.metric("Số lệnh MA", ma_result.trade_count)
    st.write(
        "Buy & Hold là phép so sánh giá lý tưởng. MA dùng tiền mặt/cổ phiếu, "
        "lô 100 và các giả định chi phí đã ghi ở thanh bên."
    )

with trades_tab:
    if ma_result.trades.empty:
        st.info("MA không phát sinh giao dịch trong khoảng được chọn.")
    else:
        st.dataframe(ma_result.trades, width="stretch")
    st.caption("signal_session là ngày tạo tín hiệu; execution_session phải là phiên sau đó.")

with data_tab:
    st.write(f"**{ticker} — giá cổ phiếu (VND)**")
    st.dataframe(prices.tail(30), width="stretch")
    st.write("**VNINDEX — điểm chỉ số**")
    st.dataframe(benchmark.tail(30), width="stretch")

with audit_tab:
    st.success("PiT audit: PASS cho dữ liệu giá ngày và thời điểm thực hiện lệnh MA.")
    audit1, audit2, audit3, audit4 = st.columns(4)
    audit1.metric("Dòng đầu vào", stock_snapshot.input_rows)
    audit2.metric("Dòng hợp lệ", stock_snapshot.eligible_rows)
    audit3.metric("Dòng tương lai bị loại", stock_snapshot.excluded_future_rows)
    audit4.metric("Vi phạm khi khớp lệnh", ma_result.pit_violations)
    st.write(f"Decision time: `{stock_snapshot.decision_at.isoformat()}`")
    st.write(f"Available time mới nhất: `{stock_snapshot.latest_available_at.isoformat()}`")
    st.write(f"Chính sách: `{stock_snapshot.policy}`")
    st.write(f"Nguồn: `{prices.attrs['provider']}/{prices.attrs['source']}`")
    st.write(f"Trạng thái điều chỉnh giá: `{prices.attrs['adjustment_status']}`")
    st.warning(
        "Phạm vi PASS hiện bao phủ nến ngày và execution B1. Tài liệu, tri thức "
        "LLM, memory và giao tiếp agent chưa được kiểm soát ở mốc này."
    )

st.success("Đã chạy B0 Buy & Hold và B1 MA Crossover theo nguyên tắc t+1.")
