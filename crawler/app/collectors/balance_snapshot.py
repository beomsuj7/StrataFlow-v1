"""
KIS Account Balance Snapshot Collector
=======================================

Periodically fetches KIS account balance via ``inquire_balance``
and records a snapshot into the ``balance_history`` table.

This provides the data source for the dashboard equity curve chart
(자산 추이 30일).

Runs as a scheduled task inside the Crawler service (every 6 hours).
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from shared.core.logger import get_logger
from shared.core.timezone import KST
from shared.database.sync_session import get_sync_connection

logger = get_logger(__name__)

_kis_auth_ok: bool = False


def _get_kis_mode() -> str:
    """Resolve KIS_MODE env to normalized mode string."""
    kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
    if kis_mode.lower() in ("true", "1", "yes"):
        kis_mode = "real"
    elif kis_mode.lower() in ("false", "0", "no"):
        kis_mode = "paper"
    return kis_mode


def _init_kis_auth() -> bool:
    """Initialise sync KIS auth session."""
    global _kis_auth_ok
    if _kis_auth_ok:
        return True
    try:
        from shared.clients.kis.functions import kis_auth as ka

        kis_mode = _get_kis_mode()
        if kis_mode == "local":
            logger.info("KIS mode is 'local' — skipping balance snapshot auth")
            return False
        svr = "prod" if kis_mode == "real" else "vps"
        ka.auth(svr=svr)
        _kis_auth_ok = True
        return True
    except Exception as exc:
        logger.warning("KIS auth failed for balance snapshot: %s", exc)
        return False


async def record_balance_snapshot() -> bool:
    """Fetch KIS account balance and store as balance_history record.

    Returns True on success, False on failure.
    """
    if not _init_kis_auth():
        return False

    try:
        import asyncio
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        env = ka.getTREnv()
        env_dv = "demo" if ka.isPaperTrading() else "real"

        # inquire_balance returns (positions_df, summary_df)
        result = await asyncio.to_thread(
            dsf.inquire_balance,
            env_dv=env_dv,
            cano=env.my_acct,
            acnt_prdt_cd=env.my_prod,
            afhr_flpr_yn="N",
            inqr_dvsn="02",
            unpr_dvsn="01",
            fund_sttl_icld_yn="N",
            fncg_amt_auto_rdpt_yn="N",
            prcs_dvsn="00",
        )
        if result is None:
            logger.warning("KIS inquire_balance returned None")
            return False

        positions_df, summary_df = result

        if summary_df is None or summary_df.empty:
            logger.warning("KIS balance summary is empty")
            return False

        summary = summary_df.iloc[0]

        cash_balance = float(summary.get("dnca_tot_amt", 0))
        available_cash = float(summary.get("nxdy_excc_amt", 0)) or cash_balance
        securities_value = float(summary.get("scts_evlu_amt", 0))
        total_evaluation = float(summary.get("tot_evlu_amt", 0))
        total_pnl = float(summary.get("evlu_pfls_smtl_amt", 0))

        equity = total_evaluation if total_evaluation > 0 else (cash_balance + securities_value)

        # Find account_id: use the first active account with a user
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM accounts WHERE user_id IS NOT NULL AND is_active = true ORDER BY id LIMIT 1"
            )
            row = cursor.fetchone()
            if not row:
                logger.warning("No active user account found for balance snapshot")
                return False
            account_id = row[0]

            # Get current balance for delta calculation
            cursor.execute(
                "SELECT new_balance FROM balance_history WHERE account_id = %s ORDER BY timestamp DESC LIMIT 1",
                (account_id,),
            )
            prev_row = cursor.fetchone()
            old_balance = float(prev_row[0]) if prev_row else equity

            delta = equity - old_balance

            cursor.execute(
                """
                INSERT INTO balance_history
                    (account_id, old_balance, new_balance, delta, cash_balance, available_cash, equity, reason, timestamp)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    account_id,
                    old_balance,
                    equity,
                    delta,
                    cash_balance,
                    available_cash,
                    equity,
                    "kis_balance_snapshot",
                    datetime.now(KST),
                ),
            )
            conn.commit()

        logger.info(
            "Balance snapshot recorded: equity=%.0f, cash=%.0f, pnl=%.0f",
            equity, cash_balance, total_pnl,
        )
        return True

    except Exception as exc:
        logger.error("Balance snapshot failed: %s", exc, exc_info=True)
        return False
