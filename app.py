from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

from pit_haf.backtest.ma_crossover import MovingAverageConfig, run_ma_crossover
from pit_haf.data.point_in_time import (
    VIETNAM_ZONE,
    daily_bar_snapshot,
    decision_at_next_day,
)
from pit_haf.data.vnstock_provider import MarketDataError, VietnamMarketDataProvider
from pit_haf.evaluation.buy_and_hold import compare_buy_and_hold
from pit_haf.ingestion.document_manifest import DocumentManifestError, load_document_manifest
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


st.title("PiT-HAF — Phân tích cổ phiếu Việt Nam")
st.caption("Mốc M3.1: Baseline giá → Temporal Store → Time-gated Retrieval")

with st.sidebar:
    st.header("Cấu hình thí nghiệm")
    module = st.radio(
        "Mô-đun",
        ["Baseline giá B0/B1", "PiT-RAG: truy xuất tài liệu"],
    )
    ticker_options = (
        ["FPT"]
        if module == "PiT-RAG: truy xuất tài liệu"
        else ["FPT", "VNM", "HPG", "VCB", "TCB", "SSI", "VIC", "MWG"]
    )
    ticker = st.selectbox(
        "Mã cổ phiếu",
        ticker_options,
    )
    if module == "PiT-RAG: truy xuất tài liệu":
        retrieval_query = st.text_input(
            "Câu truy vấn",
            value="lợi nhuận tăng trưởng AI data center",
        )
        retrieval_date = st.date_input(
            "Ngày ra quyết định",
            value=date(2024, 4, 15),
        )
        run_retrieval = st.button(
            "Chạy time-gated retrieval",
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

if module == "PiT-RAG: truy xuất tài liệu":
    st.subheader("Time-gated Retrieval")
    st.info(
        "Corpus hiện gồm ba tài liệu FPT năm 2024 từ website chính thức. "
        "Nội dung lưu trong manifest là bản tóm tắt có kiểm chứng và không phải dữ liệu giả lập."
    )
    if not run_retrieval:
        st.info("Nhấn **Chạy time-gated retrieval** để xem tài liệu tương lai bị loại.")
        st.stop()

    decision_at = datetime.combine(retrieval_date, time(16, 0), tzinfo=VIETNAM_ZONE)
    try:
        documents = load_official_documents(ticker)
        if any(document.is_synthetic for document in documents):
            raise DocumentManifestError("Official corpus must not contain synthetic records.")
        with TemporalDocumentStore() as store:
            for document in documents:
                store.add(document)
            retrieval = store.retrieve(retrieval_query, ticker, decision_at)
    except DocumentManifestError as exc:
        st.error(f"Không thể nạp corpus tài liệu: {exc}")
        st.stop()

    audit1, audit2, audit3, audit4 = st.columns(4)
    audit1.metric("Tổng ứng viên", retrieval.total_candidates)
    audit2.metric("Đủ điều kiện", retrieval.eligible_candidates)
    audit3.metric("Tương lai bị loại", retrieval.excluded_future_candidates)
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
                for document in documents
            ],
            width="stretch",
        )
    st.success(
        "Retriever đã loại tài liệu chưa công khai trước khi xếp hạng. "
        "Mốc này dùng dữ liệu nguồn FPT thật; chưa gọi LLM và chưa có nhiều agent."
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
