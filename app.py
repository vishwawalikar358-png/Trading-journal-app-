import streamlit as st
import pandas as pd
import datetime

st.set_page_config(
    page_title="Trading Journal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom dark slate theme styling
st.markdown(
    """
    &lt;style&gt;
    .stApp {
        background-color: #0f172a;
        color: #f8fafc;
    }
    [data-testid="stSidebar"] {
        background-color: #1e293b;
    }
    &lt;/style&gt;
    """,
    unsafe_allow_html=True,
)

SETUPS = ["Breakout", "Pullback", "VWAP Rejection", "Gap Fill", "Reversal", "Other"]


def get_default_trades() -&gt; pd.DataFrame:
    data = [
        {
            "id": 1,
            "date": datetime.date(2026, 6, 1),
            "symbol": "AAPL",
            "side": "Long",
            "setup": "Breakout",
            "entry_price": 192.50,
            "exit_price": 197.31,
            "shares": 10,
            "pnl": 48.10,
            "return_pct": 2.50,
            "notes": "Clean opening range breakout with strong volume.",
        },
        {
            "id": 2,
            "date": datetime.date(2026, 6, 2),
            "symbol": "TSLA",
            "side": "Short",
            "setup": "VWAP Rejection",
            "entry_price": 180.00,
            "exit_price": 182.16,
            "shares": 5,
            "pnl": -10.80,
            "return_pct": -1.20,
            "notes": "Stopped out on midday reversal; entered too early.",
        },
        {
            "id": 3,
            "date": datetime.date(2026, 6, 3),
            "symbol": "NVDA",
            "side": "Long",
            "setup": "Pullback",
            "entry_price": 115.00,
            "exit_price": 119.60,
            "shares": 15,
            "pnl": 69.00,
            "return_pct": 4.00,
            "notes": "Held support at 20 EMA and trailed stop cleanly.",
        },
        {
            "id": 4,
            "date": datetime.date(2026, 6, 5),
            "symbol": "MSFT",
            "side": "Long",
            "setup": "Breakout",
            "entry_price": 420.00,
            "exit_price": 428.40,
            "shares": 8,
            "pnl": 67.20,
            "return_pct": 2.00,
            "notes": "Followed plan; exited near daily resistance.",
        },
        {
            "id": 5,
            "date": datetime.date(2026, 6, 8),
            "symbol": "AMD",
            "side": "Short",
            "setup": "Gap Fill",
            "entry_price": 164.00,
            "exit_price": 160.72,
            "shares": 12,
            "pnl": 39.36,
            "return_pct": 2.00,
            "notes": "Smooth fade after morning exhaustion candle.",
        },
    ]
    return pd.DataFrame(data)


def init_state() -&gt; None:
    if "trades" not in st.session_state:
        st.session_state.trades = get_default_trades()
    if "settings" not in st.session_state:
        st.session_state.settings = {
            "starting_capital": 10000.0,
            "risk_per_trade_pct": 1.0,
            "currency": "$",
            "default_setup": "Breakout",
        }


def compute_metrics(df: pd.DataFrame, starting_capital: float) -&gt; dict:
    if df.empty:
        return {
            "total_pnl": 0.0,
            "win_rate": 0.0,
            "total_trades": 0,
            "avg_return_pct": 0.0,
            "profit_factor": 0.0,
            "current_equity": starting_capital,
        }
    total_pnl = float(df["pnl"].sum())
    total_trades = len(df)
    wins = df[df["pnl"] &gt; 0]
    losses = df[df["pnl"] &lt; 0]
    win_rate = (len(wins) / total_trades) * 100.0 if total_trades &gt; 0 else 0.0
    avg_return_pct = float(df["return_pct"].mean())
    gross_profit = float(wins["pnl"].sum()) if not wins.empty else 0.0
    gross_loss = abs(float(losses["pnl"].sum())) if not losses.empty else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss &gt; 0 else gross_profit
    return {
        "total_pnl": total_pnl,
        "win_rate": win_rate,
        "total_trades": total_trades,
        "avg_return_pct": avg_return_pct,
        "profit_factor": profit_factor,
        "current_equity": starting_capital + total_pnl,
    }


def render_dashboard_view(df: pd.DataFrame, settings: dict) -&gt; None:
    st.header("📊 Trading Dashboard")
    currency = settings["currency"]
    metrics = compute_metrics(df, settings["starting_capital"])

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(
        "Account Equity",
        f"{currency}{metrics['current_equity']:,.2f}",
        f"{metrics['total_pnl']:+,.2f}",
    )
    col2.metric("Net P&amp;L", f"{currency}{metrics['total_pnl']:+,.2f}")
    col3.metric("Win Rate", f"{metrics['win_rate']:.1f}%")
    col4.metric("Total Trades", str(metrics["total_trades"]))

    if df.empty:
        st.info("No trades logged yet. Add a trade in the Journal view.")
        return

    st.subheader("Equity Curve")
    sorted_df = df.sort_values("date").copy()
    sorted_df["cumulative_pnl"] = sorted_df["pnl"].cumsum()
    sorted_df["equity"] = settings["starting_capital"] + sorted_df["cumulative_pnl"]
    st.line_chart(sorted_df.set_index("date")["equity"])

    st.subheader("Recent Trades")
    display_cols = ["date", "symbol", "side", "setup", "shares", "return_pct", "pnl"]
    st.dataframe(
        sorted_df[display_cols].sort_values("date", ascending=False),
        use_container_width=True,
        hide_index=True,
    )


def render_analysis_view(df: pd.DataFrame, settings: dict) -&gt; None:
    st.header("🔍 Trading Analysis")
    if df.empty:
        st.info("No trades available for analysis.")
        return

    currency = settings["currency"]
    metrics = compute_metrics(df, settings["starting_capital"])

    c1, c2, c3 = st.columns(3)
    c1.metric("Average Return %", f"{metrics['avg_return_pct']:+.2f}%")
    c2.metric("Profit Factor", f"{metrics['profit_factor']:.2f}")
    best_trade = df.loc[df["pnl"].idxmax()]
    c3.metric(
        "Best Trade",
        f"{best_trade['symbol']} ({currency}{best_trade['pnl']:+.2f})",
    )

    st.subheader("P&amp;L by Setup")
    setup_summary = (
        df.groupby("setup", as_index=False)
        .agg(
            trades=("id", "count"),
            net_pnl=("pnl", "sum"),
            avg_return=("return_pct", "mean"),
        )
    )
    st.bar_chart(setup_summary.set_index("setup")["net_pnl"])
    st.dataframe(setup_summary, use_container_width=True, hide_index=True)

    st.subheader("Per-Trade Breakdown")
    for _, row in df.sort_values("date", ascending=False).iterrows():
        s = float(row["return_pct"])
        ret_sign = "+" if s &gt; 0 else ""
        st.write(
            f"**{row['date']}** | **{row['symbol']}** ({row['side']} - {row['setup']}) "
            f"| Return: `{ret_sign}{s:.2f}%` | P&amp;L: `{currency}{row['pnl']:+.2f}`"
        )


def render_journal_view(df: pd.DataFrame, settings: dict) -&gt; None:
    st.header("📓 Trade Journal")
    currency = settings["currency"]

    with st.expander("➕ Log New Trade", expanded=True):
        with st.form("new_trade_form", clear_on_submit=True):
            col1, col2, col3 = st.columns(3)
            trade_date = col1.date_input("Date", value=datetime.date.today())
            symbol = col2.text_input("Symbol", placeholder="e.g., AAPL").upper().strip()
            side = col3.selectbox("Side", ["Long", "Short"])

            col4, col5, col6 = st.columns(3)
            default_idx = SETUPS.index(settings["default_setup"]) if settings["default_setup"] in SETUPS else 0
            setup = col4.selectbox("Setup", SETUPS, index=default_idx)
            entry_price = col5.number_input("Entry Price", min_value=0.01, value=100.00, step=0.10)
            exit_price = col6.number_input("Exit Price", min_value=0.01, value=102.00, step=0.10)

            shares = st.number_input("Shares / Contracts", min_value=1, value=10, step=1)
            notes = st.text_area("Trade Notes &amp; Execution Review", placeholder="What went well? What could improve?")

            submitted = st.form_submit_button("Save Trade")
            if submitted:
                if not symbol:
                    st.error("Please enter a ticker symbol.")
                else:
                    direction = 1 if side == "Long" else -1
                    pnl = (exit_price - entry_price) * shares * direction
                    return_pct = ((exit_price - entry_price) / entry_price) * 100.0 * direction
                    next_id = int(df["id"].max()) + 1 if not df.empty else 1
                    new_row = pd.DataFrame(
                        [
                            {
                                "id": next_id,
                                "date": trade_date,
                                "symbol": symbol,
                                "side": side,
                                "setup": setup,
                                "entry_price": round(entry_price, 2),
                                "exit_price": round(exit_price, 2),
                                "shares": int(shares),
                                "pnl": round(pnl, 2),
                                "return_pct": round(return_pct, 2),
                                "notes": notes.strip(),
                            }
                        ]
                    )
                    st.session_state.trades = pd.concat([df, new_row], ignore_index=True)
                    st.success(f"Added {side} trade on {symbol} ({currency}{pnl:+.2f}).")
                    st.rerun()

    st.subheader("Journal Entries")
    if df.empty:
        st.info("No journal entries recorded yet.")
        return

    filter_symbol = st.text_input("Filter by Symbol", "").upper().strip()
    filtered_df = df[df["symbol"].str.contains(filter_symbol, na=False)] if filter_symbol else df

    for _, row in filtered_df.sort_values("date", ascending=False).iterrows():
        st.markdown(
            f"### {row['symbol']} — {row['side']} ({row['date']})\n"
            f"- **Setup:** {row['setup']} | **Shares:** {row['shares']}\n"
            f"- **Entry:** {currency}{row['entry_price']:.2f} → **Exit:** {currency}{row['exit_price']:.2f}\n"
            f"- **P&amp;L:** {currency}{row['pnl']:+.2f} ({row['return_pct']:+.2f}%)\n"
            f"- **Notes:** {row['notes'] or '_No notes provided._'}"
        )
        st.divider()


def render_settings_view(df: pd.DataFrame, settings: dict) -&gt; None:
    st.header("⚙️ Settings")

    with st.form("settings_form"):
        starting_capital = st.number_input(
            "Starting Capital",
            min_value=100.0,
            value=float(settings["starting_capital"]),
            step=500.0,
        )
        risk_per_trade_pct = st.slider(
            "Default Risk per Trade (%)",
            min_value=0.1,
            max_value=10.0,
            value=float(settings["risk_per_trade_pct"]),
            step=0.1,
        )
        currencies = ["$", "₹", "€", "£"]
        currency = st.selectbox(
            "Display Currency",
            currencies,
            index=currencies.index(settings["currency"]) if settings["currency"] in currencies else 0,
        )
        default_idx = SETUPS.index(settings["default_setup"]) if settings["default_setup"] in SETUPS else 0
        default_setup = st.selectbox("Default Trade Setup", SETUPS, index=default_idx)

        if st.form_submit_button("Save Settings"):
            st.session_state.settings = {
                "starting_capital": starting_capital,
                "risk_per_trade_pct": risk_per_trade_pct,
                "currency": currency,
                "default_setup": default_setup,
            }
            st.success("Settings updated.")

    st.subheader("Data Management")
    col1, col2 = st.columns(2)
    csv_data = df.to_csv(index=False).encode("utf-8")
    col1.download_button(
        label="Export Journal CSV",
        data=csv_data,
        file_name="trading_journal.csv",
        mime="text/csv",
    )
    if col2.button("Reset to Sample Data"):
        st.session_state.trades = get_default_trades()
        st.success("Sample trades restored.")
        st.rerun()


def main() -&gt; None:
    init_state()
    df = st.session_state.trades
    settings = st.session_state.settings

    st.sidebar.title("📈 Trading Journal")
    st.sidebar.caption("Track, analyze, and refine your edge.")
    page = st.sidebar.radio(
        "Navigation",
        ["Dashboard", "Analysis", "Journal", "Settings"],
        index=0,
    )

    st.sidebar.divider()
    metrics = compute_metrics(df, settings["starting_capital"])
    st.sidebar.metric("Current Equity", f"{settings['currency']}{metrics['current_equity']:,.2f}")
    st.sidebar.metric("Win Rate", f"{metrics['win_rate']:.1f}%")

    if page == "Dashboard":
        render_dashboard_view(df, settings)
    elif page == "Analysis":
        render_analysis_view(df, settings)
    elif page == "Journal":
        render_journal_view(df, settings)
    elif page == "Settings":
        render_settings_view(df, settings)


if __name__ == "__main__":
    main()
