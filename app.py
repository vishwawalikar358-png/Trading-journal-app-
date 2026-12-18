"""
app.py - Main Streamlit application for the Trading Journal
featuring Dashboard, Analysis, Journal, and Settings views
backed by SQLite and Google Drive automatic sync.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Dict

import pandas as pd
import streamlit as st

from database import (
    DB_PATH,
    add_trade,
    delete_trade,
    fetch_trades_df,
    get_active_goal,
    get_all_settings,
    get_recent_sync_logs,
    init_db,
    log_sync_event,
    restore_latest_from_drive,
    save_goal,
    update_settings,
    upload_backup_to_drive,
)
from utils import (
    build_daily_pnl_bar_chart,
    build_equity_curve_chart,
    build_goal_ring_chart,
    build_net_pnl_sparkline,
    build_pnl_by_symbol_chart,
    build_trade_score_radar,
    compute_metrics,
    format_currency,
    generate_ai_journal_rating,
    render_monthly_calendar_html,
)

st.set_page_config(
    page_title="Trading Journal Pro",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Bootstrap SQLite (and restore from Google Drive if ephemeral storage reset)
if "db_bootstrapped" not in st.session_state:
    had_local = DB_PATH.exists() and DB_PATH.stat().st_size &gt; 0
    if not had_local:
        restore_latest_from_drive(DB_PATH)
    init_db(DB_PATH, seed_demo=True)
    st.session_state["db_bootstrapped"] = True


def inject_dark_theme_css() -&gt; None:
    st.markdown(
        """
        &lt;style&gt;
        .stApp {
            background-color: #0E1117;
            color: #F0F6FC;
        }
        .tj-card {
            background: #161B22;
            border: 1px solid #262D38;
            border-radius: 16px;
            padding: 18px 20px;
            margin-bottom: 14px;
        }
        .tj-card-title {
            font-size: 13px;
            font-weight: 600;
            color: #8B949E;
            letter-spacing: 0.02em;
            margin-bottom: 6px;
        }
        .tj-hero-num {
            font-size: 28px;
            font-weight: 800;
            line-height: 1.15;
            color: #F0F6FC;
        }
        .tj-balance-banner {
            background: linear-gradient(135deg, #0D3B3E 0%, #112A32 52%, #161B22 100%);
            border: 1px solid rgba(0, 230, 118, 0.32);
            border-radius: 16px;
            padding: 20px 22px;
            margin-bottom: 14px;
        }
        .tj-badge-green {
            display: inline-block;
            background: rgba(0, 230, 118, 0.16);
            color: #00E676;
            border: 1px solid rgba(0, 230, 118, 0.45);
            border-radius: 999px;
            padding: 2px 10px;
            font-size: 12px;
            font-weight: 700;
        }
        .tj-badge-red {
            display: inline-block;
            background: rgba(255, 82, 82, 0.16);
            color: #FF5252;
            border: 1px solid rgba(255, 82, 82, 0.45);
            border-radius: 999px;
            padding: 2px 10px;
            font-size: 12px;
            font-weight: 700;
        }
        div[data-testid="stRadio"] &gt; div {
            background: #161B22;
            border: 1px solid #262D38;
            border-radius: 14px;
            padding: 6px;
            justify-content: space-around;
        }
        &lt;/style&gt;
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# 1. DASHBOARD VIEW
# ---------------------------------------------------------------------------

def render_dashboard_view(df: pd.DataFrame, metrics: Dict[str, Any], settings: Dict[str, str], goal: Dict[str, Any]) -&gt; None:
    sym = settings.get("currency_symbol", "₹")
    target_amt = float(goal.get("target_amount", 250000.0))
    # Dynamic progress blends base goal progress with net realized P&amp;L
    base_cur = float(goal.get("current_amount", 0.0))
    live_progress_amt = max(0.0, base_cur + max(0.0, metrics["net_pnl"]))
    goal_pct = min(100.0, (live_progress_amt / target_amt * 100.0) if target_amt &gt; 0 else 0.0)

    top_c1, top_c2 = st.columns([1.05, 1.15])
    with top_c1:
        st.markdown(
            f"""
            &lt;div class="tj-card" style="margin-bottom:6px;"&gt;
                &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                    &lt;span class="tj-card-title"&gt;Goal Progress&lt;/span&gt;
                    &lt;span class="tj-badge-green"&gt;{goal.get("title", "Plan X25")}&lt;/span&gt;
                &lt;/div&gt;
                &lt;div style="font-size:13px;color:#C9D1D9;margin-top:4px;"&gt;
                    {format_currency(live_progress_amt, sym)} / {format_currency(target_amt, sym)}
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
        st.plotly_chart(build_goal_ring_chart(goal_pct), use_container_width=True, config={"displayModeBar": False})

    with top_c2:
        pnl_color = "#00E676" if metrics["net_pnl"] &gt;= 0 else "#FF5252"
        ret_sign = "+" if metrics["return_pct"] &gt;= 0 else ""
        st.markdown(
            f"""
            &lt;div class="tj-card" style="margin-bottom:6px;"&gt;
                &lt;div class="tj-card-title"&gt;Total Net P&amp;L&lt;/div&gt;
                &lt;div class="tj-hero-num" style="color:{pnl_color};"&gt;
                    {format_currency(metrics["net_pnl"], sym, signed=True)}
                    &lt;span style="font-size:15px;font-weight:700;margin-left:6px;"&gt;({ret_sign}{metrics["return_pct"]:.1f}%)&lt;/span&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
        st.plotly_chart(build_net_pnl_sparkline(metrics["equity_df"]), use_container_width=True, config={"displayModeBar": False})

    # Current Balance Banner
    st.markdown(
        f"""
        &lt;div class="tj-balance-banner"&gt;
            &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                &lt;div&gt;
                    &lt;div style="font-size:12px;color:#9BE7D8;font-weight:600;text-transform:uppercase;letter-spacing:0.05em;"&gt;Current Balance&lt;/div&gt;
                    &lt;div style="font-size:32px;font-weight:800;color:#FFFFFF;margin-top:4px;"&gt;{format_currency(metrics["current_balance"], sym)}&lt;/div&gt;
                &lt;/div&gt;
                &lt;div style="text-align:right;"&gt;
                    &lt;span class="tj-badge-green"&gt;{settings.get("broker_name", "Upstox API")} • {settings.get("broker_status", "Connected")}&lt;/span&gt;
                    &lt;div style="font-size:11px;color:#8B949E;margin-top:6px;"&gt;Starting Capital: {format_currency(float(settings.get("starting_balance", 250000)), sym)}&lt;/div&gt;
                &lt;/div&gt;
            &lt;/div&gt;
        &lt;/div&gt;
        """,
        unsafe_allow_html=True,
    )

    # Trade Score Radar + Trading Activity Summary
    mid_c1, mid_c2 = st.columns([1.1, 1.0])
    with mid_c1:
        st.markdown(
            f"""
            &lt;div class="tj-card" style="margin-bottom:4px;"&gt;
                &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                    &lt;span class="tj-card-title" style="margin:0;"&gt;Trade Score&lt;/span&gt;
                    &lt;span class="tj-badge-green"&gt;{metrics["trade_score"]}/100&lt;/span&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
        st.plotly_chart(build_trade_score_radar(metrics["radar_axes"]), use_container_width=True, config={"displayModeBar": False})

    with mid_c2:
        st.markdown(
            f"""
            &lt;div class="tj-card"&gt;
                &lt;div class="tj-card-title"&gt;Trading Activity&lt;/div&gt;
                &lt;div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px;"&gt;
                    &lt;div style="background:#0E1117;border-radius:12px;padding:12px;text-align:center;"&gt;
                        &lt;div style="font-size:22px;font-weight:800;color:#F0F6FC;"&gt;{metrics["total_trades"]}&lt;/div&gt;
                        &lt;div style="font-size:11px;color:#8B949E;margin-top:2px;"&gt;Total Trades&lt;/div&gt;
                    &lt;/div&gt;
                    &lt;div style="background:#0E1117;border-radius:12px;padding:12px;text-align:center;"&gt;
                        &lt;div style="font-size:22px;font-weight:800;color:#00E676;"&gt;{metrics["win_rate"]:.1f}%&lt;/div&gt;
                        &lt;div style="font-size:11px;color:#8B949E;margin-top:2px;"&gt;Win Rate&lt;/div&gt;
                    &lt;/div&gt;
                    &lt;div style="background:#0E1117;border-radius:12px;padding:12px;text-align:center;"&gt;
                        &lt;div style="font-size:22px;font-weight:800;color:#00E5FF;"&gt;{metrics["profit_factor"]:.2f}&lt;/div&gt;
                        &lt;div style="font-size:11px;color:#8B949E;margin-top:2px;"&gt;Profit Factor&lt;/div&gt;
                    &lt;/div&gt;
                &lt;/div&gt;
                &lt;div style="display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:10px;"&gt;
                    &lt;div style="background:#0E1117;border-radius:12px;padding:10px 12px;"&gt;
                        &lt;div style="font-size:11px;color:#8B949E;"&gt;Avg Win / Avg Loss&lt;/div&gt;
                        &lt;div style="font-size:14px;font-weight:700;color:#F0F6FC;margin-top:2px;"&gt;
                            {format_currency(metrics["avg_win"], sym)} / {format_currency(metrics["avg_loss"], sym)}
                        &lt;/div&gt;
                    &lt;/div&gt;
                    &lt;div style="background:#0E1117;border-radius:12px;padding:10px 12px;"&gt;
                        &lt;div style="font-size:11px;color:#8B949E;"&gt;Max Drawdown&lt;/div&gt;
                        &lt;div style="font-size:14px;font-weight:700;color:#FF5252;margin-top:2px;"&gt;
                            -{format_currency(metrics["max_drawdown"], sym)}
                        &lt;/div&gt;
                    &lt;/div&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )

    # Side-by-Side Equity Curve &amp; P&amp;L by Symbol
    bot_c1, bot_c2 = st.columns(2)
    with bot_c1:
        st.markdown('&lt;div class="tj-card" style="margin-bottom:4px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;Equity Curve&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
        st.plotly_chart(build_equity_curve_chart(metrics["equity_df"], sym), use_container_width=True, config={"displayModeBar": False})
    with bot_c2:
        st.markdown('&lt;div class="tj-card" style="margin-bottom:4px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;P&amp;L by Symbol&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
        st.plotly_chart(build_pnl_by_symbol_chart(df, sym), use_container_width=True, config={"displayModeBar": False})


# ---------------------------------------------------------------------------
# 2. ANALYSIS VIEW
# ---------------------------------------------------------------------------

def render_analysis_view(df: pd.DataFrame, settings: Dict[str, str]) -&gt; None:
    sym = settings.get("currency_symbol", "₹")
    starting_bal = float(settings.get("starting_balance", 250000.0))

    st.markdown("### Deep Performance &amp; Behavioral Analysis")
    if df.empty:
        st.info("No trades logged yet. Add trades in the Journal tab to see detailed analytics.")
        return

    f1, f2, f3 = st.columns([1.2, 1.2, 1.0])
    with f1:
        segments = ["All Segments"] + sorted(df["segment"].dropna().unique().tolist())
        sel_seg = st.selectbox("Instrument Segment", segments, key="ana_seg")
    with f2:
        setups = ["All Setups"] + sorted(df["setup_tag"].dropna().unique().tolist())
        sel_setup = st.selectbox("Setup Strategy", setups, key="ana_setup")
    with f3:
        sides = ["All Sides", "LONG", "SHORT"]
        sel_side = st.selectbox("Direction", sides, key="ana_side")

    filtered = df.copy()
    if sel_seg != "All Segments":
        filtered = filtered[filtered["segment"] == sel_seg]
    if sel_setup != "All Setups":
        filtered = filtered[filtered["setup_tag"] == sel_setup]
    if sel_side != "All Sides":
        filtered = filtered[filtered["side"] == sel_side]

    f_metrics = compute_metrics(filtered, starting_bal)
    grade, coaching_note = generate_ai_journal_rating(filtered, f_metrics)

    # AI Rating Banner + Trade Score Radar
    a1, a2 = st.columns([1.15, 1.0])
    with a1:
        st.markdown(
            f"""
            &lt;div class="tj-card"&gt;
                &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                    &lt;span class="tj-card-title" style="margin:0;"&gt;Trading Journal AI Rating&lt;/span&gt;
                    &lt;span class="tj-badge-green"&gt;{grade}&lt;/span&gt;
                &lt;/div&gt;
                &lt;div style="font-size:15px;color:#F0F6FC;font-weight:600;margin-top:12px;"&gt;{coaching_note}&lt;/div&gt;
                &lt;div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:14px;"&gt;
                    &lt;div style="background:#0E1117;border-radius:10px;padding:10px;"&gt;
                        &lt;div style="font-size:11px;color:#8B949E;"&gt;Avg R-Multiple&lt;/div&gt;
                        &lt;div style="font-size:16px;font-weight:700;color:#00E5FF;"&gt;{f_metrics["avg_r"]:.2f}R&lt;/div&gt;
                    &lt;/div&gt;
                    &lt;div style="background:#0E1117;border-radius:10px;padding:10px;"&gt;
                        &lt;div style="font-size:11px;color:#8B949E;"&gt;Win / Loss Count&lt;/div&gt;
                        &lt;div style="font-size:16px;font-weight:700;color:#F0F6FC;"&gt;{f_metrics["wins"]}W / {f_metrics["losses"]}L&lt;/div&gt;
                    &lt;/div&gt;
                    &lt;div style="background:#0E1117;border-radius:10px;padding:10px;"&gt;
                        &lt;div style="font-size:11px;color:#8B949E;"&gt;Filtered Net P&amp;L&lt;/div&gt;
                        &lt;div style="font-size:16px;font-weight:700;color:#00E676;"&gt;{format_currency(f_metrics["net_pnl"], sym, signed=True)}&lt;/div&gt;
                    &lt;/div&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
    with a2:
        st.markdown(f'&lt;div class="tj-card" style="margin-bottom:4px;"&gt;&lt;div style="display:flex;justify-content:space-between;"&gt;&lt;span class="tj-card-title" style="margin:0;"&gt;Trade Score Breakdown&lt;/span&gt;&lt;span class="tj-badge-green"&gt;{f_metrics["trade_score"]}/100&lt;/span&gt;&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
        st.plotly_chart(build_trade_score_radar(f_metrics["radar_axes"]), use_container_width=True, config={"displayModeBar": False})

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('&lt;div class="tj-card" style="margin-bottom:4px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;P&amp;L Day by Day&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
        st.plotly_chart(build_daily_pnl_bar_chart(filtered, sym), use_container_width=True, config={"displayModeBar": False})
    with c2:
        st.markdown('&lt;div class="tj-card" style="margin-bottom:4px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;Equity Curve Over Time&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
        st.plotly_chart(build_equity_curve_chart(f_metrics["equity_df"], sym), use_container_width=True, config={"displayModeBar": False})

    # Setup &amp; Mistake Attribution Tables
    t1, t2 = st.columns(2)
    with t1:
        st.markdown("#### Performance by Setup")
        setup_tbl = (
            filtered.groupby("setup_tag", as_index=False)
            .agg(
                Trades=("id", "count"),
                Win_Rate=("pnl", lambda s: round((s &gt; 0).mean() * 100, 1)),
                Avg_R=("r_multiple", lambda s: round(s.mean(), 2)),
                Net_PnL=("pnl", "sum"),
            )
            .sort_values("Net_PnL", ascending=False)
        )
        st.dataframe(setup_tbl, use_container_width=True, hide_index=True)

    with t2:
        st.markdown("#### Mistake Cost Attribution")
        mistake_tbl = (
            filtered.groupby("mistake_tag", as_index=False)
            .agg(
                Occurrences=("id", "count"),
                Avg_Discipline=("discipline_score", lambda s: round(s.mean(), 1)),
                Total_Impact=("pnl", "sum"),
            )
            .sort_values("Total_Impact", ascending=True)
        )
        st.dataframe(mistake_tbl, use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# 3. JOURNAL VIEW
# ---------------------------------------------------------------------------

def render_journal_view(df: pd.DataFrame, metrics: Dict[str, Any], settings: Dict[str, str]) -&gt; None:
    sym = settings.get("currency_symbol", "₹")
    grade, coaching_note = generate_ai_journal_rating(df, metrics)

    st.markdown(
        f"""
        &lt;div class="tj-card"&gt;
            &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                &lt;span class="tj-card-title" style="margin:0;"&gt;Trading Journal AI Rating&lt;/span&gt;
                &lt;span class="tj-badge-green"&gt;{grade}&lt;/span&gt;
            &lt;/div&gt;
            &lt;div style="font-size:14px;color:#F0F6FC;margin-top:6px;"&gt;{coaching_note}&lt;/div&gt;
        &lt;/div&gt;
        """,
        unsafe_allow_html=True,
    )

    # Log New Trade Expander
    with st.expander("➕ Log New Trade", expanded=False):
        with st.form("new_trade_form", clear_on_submit=True):
            r1c1, r1c2, r1c3, r1c4 = st.columns(4)
            t_date = r1c1.date_input("Trade Date", value=date.today())
            e_time = r1c2.time_input("Entry Time", value=time(9, 30))
            x_time = r1c3.time_input("Exit Time", value=time(10, 15))
            seg_options = ["NSE F&amp;O", "Equities", "US Stocks", "Options", "Crypto"]
            def_seg = settings.get("default_segment", "NSE F&amp;O")
            def_idx = seg_options.index(def_seg) if def_seg in seg_options else 0
            segment = r1c4.selectbox("Segment", seg_options, index=def_idx)

            r2c1, r2c2, r2c3, r2c4 = st.columns(4)
            symbol = r2c1.text_input("Symbol / Ticker", placeholder="e.g., NIFTY 24900 CE")
            side = r2c2.selectbox("Side", ["LONG", "SHORT"])
            quantity = r2c3.number_input("Quantity", min_value=0.01, value=50.0, step=1.0)
            fees = r2c4.number_input("Brokerage &amp; Taxes", min_value=0.0, value=40.0, step=5.0)

            r3c1, r3c2, r3c3, r3c4 = st.columns(4)
            entry_price = r3c1.number_input("Entry Price", min_value=0.01, value=100.0, step=0.5)
            exit_price = r3c2.number_input("Exit Price", min_value=0.01, value=120.0, step=0.5)
            stop_loss = r3c3.number_input("Stop Loss (optional)", min_value=0.0, value=90.0, step=0.5)
            target_price = r3c4.number_input("Target Price (optional)", min_value=0.0, value=140.0, step=0.5)

            r4c1, r4c2, r4c3 = st.columns(3)
            setup_tag = r4c1.selectbox(
                "Setup Tag",
                ["ORB Breakout", "VWAP Reclaim", "Trend Continuation", "Pullback", "Support Bounce", "Gap Fade", "Breakout", "Reversal"],
            )
            mistake_tag = r4c2.selectbox(
                "Mistake Tag (Auto-detected if None)",
                ["None", "Chased Entry", "Early Exit", "Stop Loss Violation", "Friday Overtrading", "Overtrading (Max Trades)", "FOMO"],
            )
            discipline_score = r4c3.slider("Discipline Score (1-5)", min_value=1, max_value=5, value=5)
            notes = st.text_area("Execution Notes &amp; Psychology", placeholder="What went well? Did you follow your entry &amp; stop plan?")

            submitted = st.form_submit_button("Save Trade &amp; Sync to Drive", type="primary", use_container_width=True)
            if submitted:
                if not symbol.strip():
                    st.error("Please enter a valid Symbol / Ticker.")
                else:
                    add_trade(
                        {
                            "trade_date": t_date.isoformat(),
                            "entry_time": e_time.strftime("%H:%M"),
                            "exit_time": x_time.strftime("%H:%M"),
                            "symbol": symbol,
                            "segment": segment,
                            "side": side,
                            "quantity": quantity,
                            "entry_price": entry_price,
                            "exit_price": exit_price,
                            "stop_loss": stop_loss if stop_loss &gt; 0 else None,
                            "target_price": target_price if target_price &gt; 0 else None,
                            "fees": fees,
                            "setup_tag": setup_tag,
                            "mistake_tag": mistake_tag,
                            "discipline_score": discipline_score,
                            "notes": notes,
                        }
                    )
                    st.success(f"Logged {symbol.upper()} trade and triggered Google Drive backup.")
                    st.rerun()

    # Monthly Trading Calendar Card
    cal_col1, cal_col2 = st.columns([2.2, 1.0])
    with cal_col1:
        st.markdown("#### Monthly Trading Calendar")
    with cal_col2:
        today_d = date.today()
        month_choices = [
            (today_d.year, today_d.month),
            (today_d.year if today_d.month &gt; 1 else today_d.year - 1, today_d.month - 1 if today_d.month &gt; 1 else 12),
        ]
        if not df.empty:
            for dt_val in df["trade_date"].dt.to_period("M").unique():
                pair = (int(dt_val.year), int(dt_val.month))
                if pair not in month_choices:
                    month_choices.append(pair)
        month_choices = sorted(set(month_choices), reverse=True)
        sel_ym = st.selectbox(
            "Calendar Month",
            month_choices,
            format_func=lambda ym: date(ym[0], ym[1], 1).strftime("%B %Y"),
            label_visibility="collapsed",
        )

    st.markdown(render_monthly_calendar_html(df, sel_ym[0], sel_ym[1], sym), unsafe_allow_html=True)
    st.markdown("&lt;br&gt;", unsafe_allow_html=True)

    # Trade Log History &amp; Delete Controls
    st.markdown("#### Recent Trade Logs")
    if df.empty:
        st.info("No trades recorded yet.")
        return

    disp = df.sort_values(["trade_date", "entry_time", "id"], ascending=False).copy()
    disp["Date"] = disp["trade_date"].dt.strftime("%Y-%m-%d")
    disp["P&amp;L"] = disp["pnl"].apply(lambda v: format_currency(v, sym, signed=True))
    show_cols = ["id", "Date", "entry_time", "symbol", "segment", "side", "quantity", "entry_price", "exit_price", "P&amp;L", "r_multiple", "setup_tag", "mistake_tag"]
    st.dataframe(disp[show_cols], use_container_width=True, hide_index=True)

    del_c1, del_c2 = st.columns([2, 1])
    with del_c1:
        trade_ids = disp["id"].tolist()
        del_id = st.selectbox(
            "Select Trade ID to Remove",
            trade_ids,
            format_func=lambda tid: f"#{tid} — {disp.loc[disp['id'] == tid, 'symbol'].values[0]} ({disp.loc[disp['id'] == tid, 'P&amp;L'].values[0]})",
        )
    with del_c2:
        st.markdown("&lt;div style='height:28px;'&gt;&lt;/div&gt;", unsafe_allow_html=True)
        if st.button("Delete Selected Trade", use_container_width=True):
            delete_trade(int(del_id))
            st.warning(f"Deleted trade #{del_id}.")
            st.rerun()


# ---------------------------------------------------------------------------
# 4. SETTINGS VIEW
# ---------------------------------------------------------------------------

def render_settings_view(metrics: Dict[str, Any], settings: Dict[str, str], goal: Dict[str, Any]) -&gt; None:
    sym = settings.get("currency_symbol", "₹")
    st.markdown("### Settings • Workspace, Broker &amp; Goals")

    # Card 1: Broker Integration &amp; Google Drive Sync
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            f"""
            &lt;div class="tj-card"&gt;
                &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                    &lt;span class="tj-card-title" style="margin:0;"&gt;1. Broker Integration&lt;/span&gt;
                    &lt;span class="tj-badge-green"&gt;{settings.get("broker_status", "Connected")}&lt;/span&gt;
                &lt;/div&gt;
                &lt;div style="font-size:18px;font-weight:700;color:#F0F6FC;margin-top:8px;"&gt;{settings.get("broker_name", "Upstox API")}&lt;/div&gt;
                &lt;div style="font-size:12px;color:#8B949E;margin-top:4px;"&gt;
                    User ID: &lt;b style="color:#C9D1D9;"&gt;{settings.get("broker_user_id", "UW-84920")}&lt;/b&gt;  | 
                    Last Sync: &lt;b style="color:#C9D1D9;"&gt;{settings.get("broker_last_sync", "Today, 4:58 PM IST")}&lt;/b&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
        if st.button("🔄 Reconnect / Sync Broker", use_container_width=True):
            stamp = datetime.now().strftime("Today, %I:%M %p IST")
            update_settings({"broker_status": "Connected", "broker_last_sync": stamp}, sync_drive=True)
            log_sync_event("BROKER_SYNC", "SUCCESS", f"Broker synced at {stamp}")
            st.success(f"Broker API reconnected and synced ({stamp}).")
            st.rerun()

    with c2:
        st.markdown(
            f"""
            &lt;div class="tj-card"&gt;
                &lt;div style="display:flex;justify-content:space-between;align-items:center;"&gt;
                    &lt;span class="tj-card-title" style="margin:0;"&gt;Google Drive SQLite Sync&lt;/span&gt;
                    &lt;span class="tj-badge-green"&gt;{"Auto-Sync ON" if settings.get("auto_drive_sync", "1") == "1" else "Manual"}&lt;/span&gt;
                &lt;/div&gt;
                &lt;div style="font-size:18px;font-weight:700;color:#F0F6FC;margin-top:8px;"&gt;Cloud Database Backup&lt;/div&gt;
                &lt;div style="font-size:12px;color:#8B949E;margin-top:4px;"&gt;
                    Last Cloud Backup: &lt;b style="color:#C9D1D9;"&gt;{settings.get("last_drive_sync", "Never")}&lt;/b&gt;
                &lt;/div&gt;
            &lt;/div&gt;
            """,
            unsafe_allow_html=True,
        )
        b_col1, b_col2 = st.columns(2)
        if b_col1.button("☁️ Back Up Now", use_container_width=True):
            ok, msg = upload_backup_to_drive(DB_PATH)
            if ok:
                st.success(msg)
            else:
                st.warning(msg)
        if b_col2.button("📥 Restore Latest", use_container_width=True):
            ok, msg = restore_latest_from_drive(DB_PATH)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    # Card 2: Personal Target Manager
    st.markdown('&lt;div class="tj-card" style="margin-bottom:6px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;2. Personal Target Manager&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
    with st.form("target_manager_form"):
        g1, g2, g3 = st.columns([1.4, 1.0, 1.0])
        goal_title = g1.text_input("Title", value=str(goal.get("title", "Q1 Capital Growth")))
        goal_target = g2.number_input("Target Amount", min_value=100.0, value=float(goal.get("target_amount", 250000.0)), step=5000.0)
        try:
            default_dl = datetime.strptime(str(goal.get("deadline", "2027-03-31")), "%Y-%m-%d").date()
        except ValueError:
            default_dl = date(2027, 3, 31)
        goal_deadline = g3.date_input("Deadline", value=default_dl)

        cur_prog = max(0.0, float(goal.get("current_amount", 170000.0)) + max(0.0, metrics["net_pnl"]))
        preview_pct = min(1.0, cur_prog / goal_target) if goal_target &gt; 0 else 0.0
        st.caption(f"Progress preview: {int(round(preview_pct * 100))}% ({format_currency(cur_prog, sym)} / {format_currency(goal_target, sym)})")
        st.progress(preview_pct)

        if st.form_submit_button("+ Add / Update Target", type="primary", use_container_width=True):
            save_goal(goal_title.strip() or "Plan X25", goal_target, goal_deadline.isoformat())
            st.success("Target goal updated and synced to SQLite + Google Drive.")
            st.rerun()

    # Card 3: Risk Guardrails &amp; Defaults
    st.markdown('&lt;div class="tj-card" style="margin-bottom:6px;"&gt;&lt;div class="tj-card-title" style="margin:0;"&gt;3. Risk Guardrails &amp; Defaults&lt;/div&gt;&lt;/div&gt;', unsafe_allow_html=True)
    with st.form("risk_guardrails_form"):
        r1, r2 = st.columns(2)
        start_bal = r1.number_input(
            "Starting Account Capital",
            min_value=100.0,
            value=float(settings.get("starting_balance", "250000.0")),
            step=10000.0,
        )
        cur_sym = r2.selectbox(
            "Display Currency",
            ["₹", "$", "€", "£"],
            index=["₹", "$", "€", "£"].index(sym) if sym in ["₹", "$", "€", "£"] else 0,
        )

        r3, r4 = st.columns(2)
        max_loss_on = r3.toggle("Enable Max Daily Loss Limit", value=settings.get("max_daily_loss_enabled", "1") == "1")
        max_loss_val = r4.number_input(
            "Max Daily Loss Limit",
            min_value=100.0,
            value=float(settings.get("max_daily_loss_limit", "5000.0")),
            step=500.0,
        )

        r5, r6, r7 = st.columns(3)
        max_trades_day = r5.number_input(
            "Max Trades Per Day",
            min_value=1,
            max_value=100,
            value=int(float(settings.get("max_trades_per_day", "5"))),
            step=1,
        )
        seg_opts = ["NSE F&amp;O", "Equities", "US Stocks", "Options", "Crypto"]
        cur_seg = settings.get("default_segment", "NSE F&amp;O")
        def_segment = r6.selectbox(
            "Default Instrument Segment",
            seg_opts,
            index=seg_opts.index(cur_seg) if cur_seg in seg_opts else 0,
        )
        auto_tag_on = r7.toggle("Auto-Tag Mistakes", value=settings.get("auto_tag_mistakes", "1") == "1")
        auto_sync_on = st.toggle("Automatic Google Drive Backup on Save", value=settings.get("auto_drive_sync", "1") == "1")

        if st.form_submit_button("Save Guardrails &amp; Workspace Settings", use_container_width=True):
            update_settings(
                {
                    "starting_balance": start_bal,
                    "currency_symbol": cur_sym,
                    "max_daily_loss_enabled": "1" if max_loss_on else "0",
                    "max_daily_loss_limit": max_loss_val,
                    "max_trades_per_day": max_trades_day,
                    "default_segment": def_segment,
                    "auto_tag_mistakes": "1" if auto_tag_on else "0",
                    "auto_drive_sync": "1" if auto_sync_on else "0",
                }
            )
            st.success("Guardrails and workspace settings saved.")
            st.rerun()

    with st.expander("Recent Sync &amp; Backup Audit Log"):
        logs = get_recent_sync_logs(8)
        if logs:
            st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
        else:
            st.caption("No sync events recorded yet.")


# ---------------------------------------------------------------------------
# MAIN ENTRYPOINT
# ---------------------------------------------------------------------------

def main() -&gt; None:
    inject_dark_theme_css()

    settings = get_all_settings(DB_PATH)
    goal = get_active_goal(DB_PATH)
    df = fetch_trades_df(DB_PATH)
    starting_balance = float(settings.get("starting_balance", "250000.0"))
    metrics = compute_metrics(df, starting_balance)

    hdr_l, hdr_r = st.columns([2.5, 1.0])
    with hdr_l:
        st.markdown("## 📈 Trading Journal")
    with hdr_r:
        st.markdown(
            f"&lt;div style='text-align:right;padding-top:14px;'&gt;&lt;span class='tj-badge-green'&gt;Drive Sync: {settings.get('last_drive_sync', 'Ready')}&lt;/span&gt;&lt;/div&gt;",
            unsafe_allow_html=True,
        )

    active_tab = st.radio(
        "Navigation",
        ["Dashboard", "Journal", "Analysis", "Settings"],
        horizontal=True,
        label_visibility="collapsed",
    )

    if active_tab == "Dashboard":
        render_dashboard_view(df, metrics, settings, goal)
    elif active_tab == "Journal":
        render_journal_view(df, metrics, settings)
    elif active_tab == "Analysis":
        render_analysis_view(df, settings)
    elif active_tab == "Settings":
        render_settings_view(metrics, settings, goal)


if __name__ == "__main__":
    main()
