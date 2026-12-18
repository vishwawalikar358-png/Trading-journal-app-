"""
database.py - SQLite persistence, atomic backup, and Google Drive sync
for the Streamlit Trading Journal application.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

import pandas as pd

try:
    import streamlit as st
except ImportError:
    st = None  # type: ignore

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

    GDRIVE_LIBS_AVAILABLE = True
except ImportError:
    GDRIVE_LIBS_AVAILABLE = False

DB_PATH = Path(os.getenv("TRADING_JOURNAL_DB", "trading_journal.db"))
BACKUP_PREFIX = "trading_journal_backup_"
MAX_DRIVE_BACKUPS = 10
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]


@contextmanager
def get_connection(db_path: Path = DB_PATH) -&gt; Generator[sqlite3.Connection, None, None]:
    """Yield a WAL-enabled SQLite connection with Row factory and foreign keys."""
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH, seed_demo: bool = True) -&gt; None:
    """Initialize SQLite schema and optionally seed realistic sample data on first run."""
    is_new_db = not db_path.exists() or db_path.stat().st_size == 0

    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trade_date TEXT NOT NULL,
                entry_time TEXT DEFAULT '09:30',
                exit_time TEXT DEFAULT '10:15',
                symbol TEXT NOT NULL,
                segment TEXT DEFAULT 'NSE F&amp;O',
                side TEXT NOT NULL CHECK(side IN ('LONG', 'SHORT')),
                quantity REAL NOT NULL DEFAULT 1,
                entry_price REAL NOT NULL,
                exit_price REAL NOT NULL,
                stop_loss REAL,
                target_price REAL,
                fees REAL NOT NULL DEFAULT 0.0,
                pnl REAL NOT NULL,
                r_multiple REAL DEFAULT 1.0,
                setup_tag TEXT DEFAULT 'Breakout',
                mistake_tag TEXT DEFAULT 'None',
                discipline_score INTEGER DEFAULT 5 CHECK(discipline_score BETWEEN 1 AND 5),
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                target_amount REAL NOT NULL,
                current_amount REAL NOT NULL DEFAULT 0.0,
                deadline TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                direction TEXT NOT NULL,
                status TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_trades_date ON trades(trade_date);
            CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol);
            """
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        default_settings: Dict[str, str] = {
            "currency_symbol": "₹",
            "starting_balance": "250000.0",
            "broker_name": "Upstox API",
            "broker_user_id": "UW-84920",
            "broker_status": "Connected",
            "broker_last_sync": "Today, 4:58 PM IST",
            "max_daily_loss_enabled": "1",
            "max_daily_loss_limit": "5000.0",
            "max_trades_per_day": "5",
            "default_segment": "NSE F&amp;O",
            "auto_tag_mistakes": "1",
            "auto_drive_sync": "1",
            "last_drive_sync": "Never",
        }
        for k, v in default_settings.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, v, now_iso),
            )

        active_goal = conn.execute("SELECT COUNT(*) FROM goals").fetchone()[0]
        if active_goal == 0:
            conn.execute(
                """
                INSERT INTO goals (title, target_amount, current_amount, deadline, is_active, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                ("Plan X25 - Q1 Capital Growth", 250000.0, 170000.0, "2027-03-31", now_iso),
            )

        trade_count = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        if is_new_db and seed_demo and trade_count == 0:
            _seed_sample_trades(conn)


def _seed_sample_trades(conn: sqlite3.Connection) -&gt; None:
    """Populate realistic multi-week trading journal entries for immediate visualization."""
    today = datetime.now().date()
    sample_rows = [
        (today - timedelta(days=27), "09:20", "10:05", "NIFTY 24500 CE", "NSE F&amp;O", "LONG", 150, 142.0, 198.0, 120.0, 200.0, 65.0, 8335.0, 2.55, "ORB Breakout", "None", 5, "Clean opening range breakout above VWAP with strong volume."),
        (today - timedelta(days=26), "10:15", "11:10", "BANKNIFTY 52200 PE", "NSE F&amp;O", "LONG", 90, 260.0, 345.0, 220.0, 350.0, 60.0, 7590.0, 2.12, "VWAP Reclaim", "None", 5, "Rejected resistance cleanly; trailed stop under 9 EMA."),
        (today - timedelta(days=24), "13:45", "14:20", "RELIANCE", "Equities", "LONG", 100, 1295.0, 1274.0, 1275.0, 1335.0, 45.0, -2145.0, -1.05, "Pullback", "Chased Entry", 3, "Entered late after initial impulse; stopped out on pullback."),
        (today - timedelta(days=22), "09:40", "10:55", "NVDA", "US Stocks", "LONG", 40, 134.5, 146.2, 130.0, 148.0, 12.0, 456.0, 2.60, "Trend Continuation", "None", 5, "Held through minor consolidation; exited near daily R2."),
        (today - timedelta(days=20), "11:00", "12:15", "HDFCBANK", "Equities", "LONG", 120, 1710.0, 1748.0, 1692.0, 1750.0, 50.0, 4510.0, 2.11, "Support Bounce", "None", 4, "Strong institutional bid at prior day low."),
        (today - timedelta(days=19), "14:30", "15:10", "NIFTY 24600 PE", "NSE F&amp;O", "LONG", 150, 118.0, 96.0, 95.0, 165.0, 65.0, -3365.0, -0.96, "Reversal", "Friday Overtrading", 2, "Forced late Friday afternoon reversal without confirmation."),
        (today - timedelta(days=17), "09:30", "10:40", "TSLA", "US Stocks", "SHORT", 30, 348.0, 329.5, 356.0, 328.0, 10.0, 545.0, 2.31, "Gap Fade", "None", 5, "Faded overextended pre-market gap cleanly."),
        (today - timedelta(days=15), "10:05", "11:30", "INFY", "Equities", "LONG", 80, 1860.0, 1915.0, 1835.0, 1920.0, 42.0, 4358.0, 2.20, "Breakout", "None", 5, "Multi-day resistance breakout on IT sector strength."),
        (today - timedelta(days=13), "09:25", "10:15", "BANKNIFTY 52500 CE", "NSE F&amp;O", "LONG", 120, 210.0, 285.0, 180.0, 290.0, 62.0, 8938.0, 2.50, "ORB Breakout", "None", 5, "Textbook morning momentum; scaled out at 2.5R."),
        (today - timedelta(days=12), "14:00", "14:50", "AAPL", "US Stocks", "LONG", 50, 228.0, 224.2, 224.0, 236.0, 10.0, -200.0, -0.95, "Breakout", "Early Exit", 3, "Cut slightly early ahead of macro headline."),
        (today - timedelta(days=10), "09:50", "11:20", "TCS", "Equities", "LONG", 50, 4120.0, 4215.0, 4080.0, 4220.0, 55.0, 4695.0, 2.38, "VWAP Reclaim", "None", 5, "Patient entry on higher low retest."),
        (today - timedelta(days=8), "10:20", "11:45", "NIFTY 24800 CE", "NSE F&amp;O", "LONG", 150, 130.0, 184.0, 108.0, 185.0, 65.0, 8035.0, 2.45, "Trend Continuation", "None", 5, "Followed plan strictly; zero hesitation."),
        (today - timedelta(days=6), "13:15", "14:10", "SPY", "US Stocks", "SHORT", 45, 594.0, 597.2, 597.5, 588.0, 9.0, -153.0, -0.91, "Reversal", "Friday Overtrading", 3, "Counter-trend short on Friday afternoon."),
        (today - timedelta(days=4), "09:35", "10:50", "SBIN", "Equities", "LONG", 200, 822.0, 846.0, 811.0, 848.0, 48.0, 4752.0, 2.18, "Breakout", "None", 5, "PSU bank leader breakout with clean risk."),
        (today - timedelta(days=2), "09:20", "10:30", "BANKNIFTY 52800 CE", "NSE F&amp;O", "LONG", 90, 240.0, 330.0, 205.0, 335.0, 58.0, 8042.0, 2.57, "ORB Breakout", "None", 5, "Strong trend day; locked in +2.5R before noon."),
        (today - timedelta(days=1), "10:10", "11:15", "NIFTY 24900 CE", "NSE F&amp;O", "LONG", 150, 155.0, 196.0, 136.0, 200.0, 64.0, 6086.0, 2.16, "Pullback", "None", 4, "Solid execution and disciplined stop management."),
    ]
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.executemany(
        """
        INSERT INTO trades (
            trade_date, entry_time, exit_time, symbol, segment, side, quantity,
            entry_price, exit_price, stop_loss, target_price, fees, pnl,
            r_multiple, setup_tag, mistake_tag, discipline_score, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                d.isoformat(), et, xt, sym, seg, side, qty, ep, xp, sl, tp,
                fees, pnl, rmult, setup, mistake, disc, notes, now_iso,
            )
            for (
                d, et, xt, sym, seg, side, qty, ep, xp, sl, tp,
                fees, pnl, rmult, setup, mistake, disc, notes,
            ) in sample_rows
        ],
    )


def get_all_settings(db_path: Path = DB_PATH) -&gt; Dict[str, str]:
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: row["value"] for row in rows}


def update_settings(updates: Dict[str, Any], sync_drive: bool = True, db_path: Path = DB_PATH) -&gt; None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        for k, v in updates.items():
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (k, str(v), now_iso),
            )
    if sync_drive:
        auto_backup_if_enabled(db_path)


def get_active_goal(db_path: Path = DB_PATH) -&gt; Dict[str, Any]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM goals WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row:
            return dict(row)
        return {
            "id": None,
            "title": "Plan X25",
            "target_amount": 250000.0,
            "current_amount": 0.0,
            "deadline": "2027-03-31",
            "is_active": 1,
        }


def save_goal(
    title: str,
    target_amount: float,
    deadline: str,
    current_amount: Optional[float] = None,
    sync_drive: bool = True,
    db_path: Path = DB_PATH,
) -&gt; None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, current_amount FROM goals WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if existing:
            cur_amt = existing["current_amount"] if current_amount is None else current_amount
            conn.execute(
                """
                UPDATE goals
                SET title = ?, target_amount = ?, current_amount = ?, deadline = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, float(target_amount), float(cur_amt), deadline, now_iso, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO goals (title, target_amount, current_amount, deadline, is_active, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (title, float(target_amount), float(current_amount or 0.0), deadline, now_iso),
            )
    if sync_drive:
        auto_backup_if_enabled(db_path)


def fetch_trades_df(db_path: Path = DB_PATH) -&gt; pd.DataFrame:
    with get_connection(db_path) as conn:
        df = pd.read_sql_query(
            "SELECT * FROM trades ORDER BY trade_date ASC, entry_time ASC, id ASC",
            conn,
        )
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


def add_trade(
    trade_data: Dict[str, Any],
    sync_drive: bool = True,
    db_path: Path = DB_PATH,
) -&gt; int:
    settings = get_all_settings(db_path)
    auto_tag = settings.get("auto_tag_mistakes", "1") == "1"

    qty = float(trade_data["quantity"])
    entry = float(trade_data["entry_price"])
    exit_p = float(trade_data["exit_price"])
    fees = float(trade_data.get("fees", 0.0))
    side = str(trade_data["side"]).upper()

    gross_pnl = (exit_p - entry) * qty if side == "LONG" else (entry - exit_p) * qty
    pnl = round(gross_pnl - fees, 2)

    stop_loss = trade_data.get("stop_loss")
    r_multiple = float(trade_data.get("r_multiple", 0.0))
    if stop_loss is not None and float(stop_loss) &gt; 0:
        risk_per_unit = abs(entry - float(stop_loss))
        if risk_per_unit &gt; 0:
            r_multiple = round(pnl / (risk_per_unit * qty), 2)

    mistake_tag = str(trade_data.get("mistake_tag") or "None")
    if auto_tag and mistake_tag == "None":
        mistake_tag = _auto_detect_mistake(trade_data, pnl, r_multiple, settings, db_path)

    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO trades (
                trade_date, entry_time, exit_time, symbol, segment, side,
                quantity, entry_price, exit_price, stop_loss, target_price,
                fees, pnl, r_multiple, setup_tag, mistake_tag,
                discipline_score, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(trade_data["trade_date"]),
                str(trade_data.get("entry_time", "09:30")),
                str(trade_data.get("exit_time", "10:15")),
                str(trade_data["symbol"]).strip().upper(),
                str(trade_data.get("segment", settings.get("default_segment", "NSE F&amp;O"))),
                side,
                qty,
                entry,
                exit_p,
                float(stop_loss) if stop_loss else None,
                float(trade_data["target_price"]) if trade_data.get("target_price") else None,
                fees,
                pnl,
                r_multiple,
                str(trade_data.get("setup_tag", "Breakout")),
                mistake_tag,
                int(trade_data.get("discipline_score", 5)),
                str(trade_data.get("notes", "")).strip(),
                now_iso,
            ),
        )
        trade_id = int(cursor.lastrowid)

    if sync_drive:
        auto_backup_if_enabled(db_path)
    return trade_id


def update_trade(
    trade_id: int,
    updates: Dict[str, Any],
    sync_drive: bool = True,
    db_path: Path = DB_PATH,
) -&gt; None:
    allowed = {
        "trade_date", "entry_time", "exit_time", "symbol", "segment", "side",
        "quantity", "entry_price", "exit_price", "stop_loss", "target_price",
        "fees", "pnl", "r_multiple", "setup_tag", "mistake_tag",
        "discipline_score", "notes",
    }
    clean = {k: v for k, v in updates.items() if k in allowed}
    if not clean:
        return
    set_clause = ", ".join(f"{k} = ?" for k in clean)
    values = list(clean.values()) + [int(trade_id)]
    with get_connection(db_path) as conn:
        conn.execute(f"UPDATE trades SET {set_clause} WHERE id = ?", values)
    if sync_drive:
        auto_backup_if_enabled(db_path)


def delete_trade(trade_id: int, sync_drive: bool = True, db_path: Path = DB_PATH) -&gt; None:
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM trades WHERE id = ?", (int(trade_id),))
    if sync_drive:
        auto_backup_if_enabled(db_path)


def _auto_detect_mistake(
    trade_data: Dict[str, Any],
    pnl: float,
    r_multiple: float,
    settings: Dict[str, str],
    db_path: Path,
) -&gt; str:
    """Rule-based mistake tagger when Auto-Tag Mistakes is enabled."""
    t_date = str(trade_data["trade_date"])
    max_trades = int(float(settings.get("max_trades_per_day", "5")))
    max_loss_on = settings.get("max_daily_loss_enabled", "1") == "1"
    max_loss = float(settings.get("max_daily_loss_limit", "5000"))

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(pnl), 0) AS day_pnl FROM trades WHERE trade_date = ?",
            (t_date,),
        ).fetchone()
    day_count = int(row["cnt"]) + 1
    day_pnl = float(row["day_pnl"]) + pnl

    if day_count &gt; max_trades:
        return "Overtrading (Max Trades)"
    if max_loss_on and day_pnl &lt; -abs(max_loss):
        return "Daily Loss Breach"
    if r_multiple &lt; -1.25:
        return "Stop Loss Violation"
    try:
        weekday = datetime.strptime(t_date, "%Y-%m-%d").weekday()
        if weekday == 4 and pnl &lt; 0 and str(trade_data.get("entry_time", "10:00")) &gt;= "13:30":
            return "Friday Overtrading"
    except ValueError:
        pass
    return "None"


def log_sync_event(direction: str, status: str, detail: str, db_path: Path = DB_PATH) -&gt; None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO sync_logs (direction, status, detail, created_at) VALUES (?, ?, ?, ?)",
            (direction, status, detail, now_iso),
        )


def get_recent_sync_logs(limit: int = 8, db_path: Path = DB_PATH) -&gt; List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM sync_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def create_atomic_snapshot(db_path: Path = DB_PATH) -&gt; Path:
    """Create a consistent, lock-free snapshot of the SQLite database using backup()."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tmp_dir = Path(tempfile.gettempdir())
    snapshot_path = tmp_dir / f"{BACKUP_PREFIX}{ts}.db"

    src = sqlite3.connect(str(db_path), timeout=30.0)
    dst = sqlite3.connect(str(snapshot_path))
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return snapshot_path


def _get_drive_service_and_folder() -&gt; Tuple[Optional[Any], Optional[str], str]:
    """Build Google Drive v3 client from st.secrets or environment variables."""
    if not GDRIVE_LIBS_AVAILABLE:
        return None, None, "google-api-python-client / google-auth not installed."

    sa_info: Optional[Dict[str, Any]] = None
    folder_id: Optional[str] = None

    if st is not None:
        try:
            if "gcp_service_account" in st.secrets:
                sa_info = dict(st.secrets["gcp_service_account"])
            folder_id = st.secrets.get("google_drive_folder_id")  # type: ignore
        except Exception:
            pass

    if sa_info is None and os.getenv("GCP_SERVICE_ACCOUNT_JSON"):
        sa_info = json.loads(os.environ["GCP_SERVICE_ACCOUNT_JSON"])
    if not folder_id:
        folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID")

    if not sa_info or not folder_id:
        return None, None, "Google Drive secrets not configured (missing gcp_service_account or google_drive_folder_id)."

    creds = service_account.Credentials.from_service_account_info(sa_info, scopes=DRIVE_SCOPES)
    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    return service, str(folder_id), "OK"


def upload_backup_to_drive(db_path: Path = DB_PATH) -&gt; Tuple[bool, str]:
    """Take an atomic SQLite backup, upload to Google Drive, and prune old backups."""
    if not db_path.exists():
        return False, "Local database file does not exist yet."

    service, folder_id, status_msg = _get_drive_service_and_folder()
    if service is None or folder_id is None:
        log_sync_event("UPLOAD", "SKIPPED", status_msg, db_path)
        return False, status_msg

    snapshot_path: Optional[Path] = None
    try:
        snapshot_path = create_atomic_snapshot(db_path)
        file_metadata = {
            "name": snapshot_path.name,
            "parents": [folder_id],
        }
        media = MediaFileUpload(
            str(snapshot_path),
            mimetype="application/x-sqlite3",
            resumable=False,
        )
        uploaded = (
            service.files()
            .create(body=file_metadata, media_body=media, fields="id, name, createdTime")
            .execute()
        )
        _prune_old_drive_backups(service, folder_id, keep=MAX_DRIVE_BACKUPS)

        sync_stamp = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        update_settings({"last_drive_sync": sync_stamp}, sync_drive=False, db_path=db_path)
        msg = f"Uploaded {uploaded.get('name')} to Google Drive."
        log_sync_event("UPLOAD", "SUCCESS", msg, db_path)
        return True, msg
    except Exception as exc:
        err = f"Drive upload failed: {exc}"
        log_sync_event("UPLOAD", "ERROR", err, db_path)
        return False, err
    finally:
        if snapshot_path and snapshot_path.exists():
            try:
                snapshot_path.unlink()
            except OSError:
                pass


def _prune_old_drive_backups(service: Any, folder_id: str, keep: int = MAX_DRIVE_BACKUPS) -&gt; None:
    """Keep only the newest backup files in the target Drive folder."""
    query = (
        f"'{folder_id}' in parents and name contains '{BACKUP_PREFIX}' "
        "and trashed = false"
    )
    res = (
        service.files()
        .list(q=query, orderBy="createdTime desc", fields="files(id, name, createdTime)", pageSize=50)
        .execute()
    )
    files = res.get("files", [])
    for old_file in files[keep:]:
        try:
            service.files().delete(fileId=old_file["id"]).execute()
        except Exception:
            pass


def restore_latest_from_drive(db_path: Path = DB_PATH) -&gt; Tuple[bool, str]:
    """Download the newest SQLite backup from Google Drive and replace local DB safely."""
    service, folder_id, status_msg = _get_drive_service_and_folder()
    if service is None or folder_id is None:
        return False, status_msg

    try:
        query = (
            f"'{folder_id}' in parents and name contains '{BACKUP_PREFIX}' "
            "and trashed = false"
        )
        res = (
            service.files()
            .list(q=query, orderBy="createdTime desc", fields="files(id, name, createdTime)", pageSize=1)
            .execute()
        )
        files = res.get("files", [])
        if not files:
            return False, "No backup files found in the Google Drive folder."

        latest = files[0]
        request = service.files().get_media(fileId=latest["id"])
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

        tmp_restore = Path(tempfile.gettempdir()) / f"restore_{latest['name']}"
        tmp_restore.write_bytes(buf.getvalue())

        check_conn = sqlite3.connect(str(tmp_restore))
        try:
            integrity = check_conn.execute("PRAGMA integrity_check;").fetchone()[0]
            if integrity != "ok":
                return False, f"Downloaded backup failed integrity check: {integrity}"
        finally:
            check_conn.close()

        shutil.move(str(tmp_restore), str(db_path))
        sync_stamp = datetime.now().strftime("%Y-%m-%d %I:%M %p")
        update_settings({"last_drive_sync": f"Restored ({sync_stamp})"}, sync_drive=False, db_path=db_path)
        msg = f"Restored {latest['name']} from Google Drive."
        log_sync_event("RESTORE", "SUCCESS", msg, db_path)
        return True, msg
    except Exception as exc:
        err = f"Drive restore failed: {exc}"
        log_sync_event("RESTORE", "ERROR", err, db_path)
        return False, err


def auto_backup_if_enabled(db_path: Path = DB_PATH) -&gt; None:
    """Trigger background-safe Drive backup after writes when auto-sync is enabled."""
    try:
        settings = get_all_settings(db_path)
        if settings.get("auto_drive_sync", "1") == "1":
            upload_backup_to_drive(db_path)
    except Exception:
        pass
