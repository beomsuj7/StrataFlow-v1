"""
Trading Journal Module
======================

Automatic trading journal with strategy trigger tracking

Features:
- Automatic logging of all trades
- Strategy trigger reasons (indicator values)
- Entry/exit conditions captured
- P&L tracking per trade
- Performance analytics
- Historical review

Usage:
    from tradingbot.app.journal import TradingJournal
    
    journal = TradingJournal(db_session)
    
    # Log trade
    journal.log_trade(
        symbol="005930",
        side="BUY",
        quantity=10,
        price=70000,
        strategy="RSI_Oversold",
        trigger_reason={
            "rsi": 25.3,
            "adx": 35.2,
            "condition": "RSI < 30 and ADX > 25"
        }
    )
    
    # Get journal entries
    entries = journal.get_entries(symbol="005930", limit=100)
"""
from dataclasses import dataclass, field
from collections import deque
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum
from pathlib import Path
import json
import os
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class TradeSide(Enum):
    """Trade side"""
    BUY = "BUY"
    SELL = "SELL"


class TradeStatus(Enum):
    """Trade status"""
    PENDING = "PENDING"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class TradeTrigger:
    """Trade trigger information"""
    strategy_name: str
    condition: str  # e.g., "RSI < 30 and ADX > 25"
    indicator_values: Dict[str, float]  # e.g., {"rsi": 25.3, "adx": 35.2}
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))
    
    def to_dict(self) -> Dict:
        return {
            "strategy_name": self.strategy_name,
            "condition": self.condition,
            "indicator_values": self.indicator_values,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class JournalEntry:
    """Trading journal entry"""
    entry_id: str
    timestamp: datetime
    symbol: str
    side: TradeSide
    quantity: int
    price: Decimal
    
    # Strategy information
    strategy: str
    trigger: TradeTrigger
    
    # Trade result
    status: TradeStatus
    executed_price: Optional[Decimal] = None
    commission: Optional[Decimal] = None
    tax: Optional[Decimal] = None
    
    # P&L (for SELL trades)
    realized_pnl: Optional[Decimal] = None
    pnl_percentage: Optional[float] = None
    
    # Additional context
    notes: Optional[str] = None
    market_conditions: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict:
        return {
            "entry_id": self.entry_id,
            "timestamp": self.timestamp.isoformat(),
            "symbol": self.symbol,
            "side": self.side.value,
            "quantity": self.quantity,
            "price": float(self.price),
            "strategy": self.strategy,
            "trigger": self.trigger.to_dict(),
            "status": self.status.value,
            "executed_price": float(self.executed_price) if self.executed_price is not None else None,
            "commission": float(self.commission) if self.commission is not None else None,
            "tax": float(self.tax) if self.tax is not None else None,
            "realized_pnl": float(self.realized_pnl) if self.realized_pnl is not None else None,
            "pnl_percentage": self.pnl_percentage,
            "notes": self.notes,
            "market_conditions": self.market_conditions
        }


class TradingJournal:
    """
    Trading journal with automatic logging
    
    Logs all trades with strategy trigger reasons
    """
    
    def __init__(self, storage_backend: Optional[Any] = None):
        """
        Initialize trading journal
        
        Args:
            storage_backend: Storage backend (DB session, file, etc.)
        """
        self.storage = storage_backend
        self.entries: deque[JournalEntry] = deque(maxlen=10000)
        self.entry_counter = self._load_counter_from_db()

    def _load_counter_from_db(self) -> int:
        """Load today's max entry counter from DB to avoid duplicates on restart."""
        if self.storage is None:
            return 0
        try:
            from shared.database.models.journal import TradingJournalModel
            today_prefix = f"TRADE_{datetime.now(KST).strftime('%Y%m%d')}_"
            session = self.storage()
            try:
                last = (
                    session.query(TradingJournalModel.entry_id)
                    .filter(TradingJournalModel.entry_id.like(f"{today_prefix}%"))
                    .order_by(TradingJournalModel.entry_id.desc())
                    .first()
                )
                if last and last[0]:
                    counter = int(last[0].split("_")[-1])
                    logger.info(f"Resumed journal counter from DB: {counter}")
                    return counter
            finally:
                session.close()
        except Exception as exc:
            logger.warning(f"Could not load journal counter from DB: {exc}")
        return 0
    
    def log_trade(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: Decimal,
        strategy: str,
        trigger_reason: Dict[str, Any],
        status: str = "PENDING",
        executed_price: Optional[Decimal] = None,
        commission: Optional[Decimal] = None,
        tax: Optional[Decimal] = None,
        notes: Optional[str] = None,
        market_conditions: Optional[Dict[str, Any]] = None
    ) -> JournalEntry:
        """
        Log a trade to journal
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            quantity: Quantity
            price: Target price
            strategy: Strategy name
            trigger_reason: Dict with condition and indicator values
            status: Trade status
            executed_price: Actual execution price
            commission: Commission paid
            tax: Tax paid
            notes: Additional notes
            market_conditions: Market conditions snapshot
        
        Returns:
            JournalEntry
        """
        # Generate entry ID
        self.entry_counter += 1
        entry_id = f"TRADE_{datetime.now(KST).strftime('%Y%m%d')}_{self.entry_counter:06d}"
        
        # Create trigger
        trigger = TradeTrigger(
            strategy_name=strategy,
            condition=trigger_reason.get("condition", "N/A"),
            indicator_values=trigger_reason.get("indicator_values", {}),
            timestamp=datetime.now(KST)
        )
        
        # Create journal entry
        entry = JournalEntry(
            entry_id=entry_id,
            timestamp=datetime.now(KST),
            symbol=symbol,
            side=TradeSide(side.upper()),
            quantity=quantity,
            price=price,
            strategy=strategy,
            trigger=trigger,
            status=TradeStatus(status.upper()),
            executed_price=executed_price,
            commission=commission,
            tax=tax,
            notes=notes,
            market_conditions=market_conditions
        )
        
        # Store entry
        self.entries.append(entry)
        
        # Persist to storage if available
        if self.storage is not None:
            self._persist_entry(entry)
        
        logger.info(f"Journal entry created: {entry_id} - {side} {quantity} {symbol} @ {price}")
        
        return entry
    
    def update_trade_execution(
        self,
        entry_id: str,
        executed_price: Decimal,
        commission: Decimal,
        tax: Decimal,
        status: str = "EXECUTED"
    ) -> Optional[JournalEntry]:
        """
        Update trade with execution details
        
        Args:
            entry_id: Entry ID
            executed_price: Actual execution price
            commission: Commission paid
            tax: Tax paid
            status: New status
        
        Returns:
            Updated JournalEntry or None
        """
        entry = self.get_entry(entry_id)
        
        if entry is None:
            logger.warning(f"Entry not found: {entry_id}")
            return None
        
        entry.executed_price = executed_price
        entry.commission = commission
        entry.tax = tax
        entry.status = TradeStatus(status.upper())
        
        logger.info(f"Updated execution: {entry_id} - executed @ {executed_price}")
        
        return entry
    
    def calculate_pnl(
        self,
        entry_id: str,
        avg_entry_price: Decimal
    ) -> Optional[JournalEntry]:
        """
        Calculate P&L for SELL trade
        
        Args:
            entry_id: Entry ID (SELL trade)
            avg_entry_price: Average entry price from position
        
        Returns:
            Updated JournalEntry with P&L
        """
        entry = self.get_entry(entry_id)
        
        if entry is None or entry.side != TradeSide.SELL:
            return None
        
        if entry.executed_price is None:
            return None
        
        # Calculate P&L
        gross_pnl = (entry.executed_price - avg_entry_price) * entry.quantity
        net_pnl = gross_pnl - (entry.commission or 0) - (entry.tax or 0)
        pnl_pct = float((net_pnl / (avg_entry_price * entry.quantity)) * 100)
        
        entry.realized_pnl = net_pnl
        entry.pnl_percentage = pnl_pct
        
        logger.info(f"P&L calculated: {entry_id} - {net_pnl:.0f} KRW ({pnl_pct:.2f}%)")
        
        return entry
    
    def get_entry(self, entry_id: str) -> Optional[JournalEntry]:
        """Get entry by ID"""
        for entry in self.entries:
            if entry.entry_id == entry_id:
                return entry
        return None
    
    def get_entries(
        self,
        symbol: Optional[str] = None,
        strategy: Optional[str] = None,
        side: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 100
    ) -> List[JournalEntry]:
        """
        Get journal entries with filters
        
        Args:
            symbol: Filter by symbol
            strategy: Filter by strategy
            side: Filter by side (BUY/SELL)
            date_from: Filter by start date
            date_to: Filter by end date
            limit: Maximum entries to return
        
        Returns:
            List of JournalEntry
        """
        filtered = list(self.entries)
        
        # Apply filters
        if symbol:
            filtered = [e for e in filtered if e.symbol == symbol]
        
        if strategy:
            filtered = [e for e in filtered if e.strategy == strategy]
        
        if side:
            filtered = [e for e in filtered if e.side.value == side.upper()]
        
        if date_from:
            filtered = [e for e in filtered if e.timestamp >= date_from]
        
        if date_to:
            filtered = [e for e in filtered if e.timestamp <= date_to]
        
        # Sort by timestamp descending (most recent first)
        filtered.sort(key=lambda e: e.timestamp, reverse=True)
        
        return filtered[:limit]
    
    def get_statistics(
        self,
        symbol: Optional[str] = None,
        strategy: Optional[str] = None,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get journal statistics
        
        Args:
            symbol: Filter by symbol
            strategy: Filter by strategy
            days: Days to look back
        
        Returns:
            Statistics dict
        """
        date_from = datetime.now(KST) - timedelta(days=days)
        
        entries = self.get_entries(
            symbol=symbol,
            strategy=strategy,
            date_from=date_from,
            limit=10000
        )
        
        # Count by side
        buy_count = sum(1 for e in entries if e.side == TradeSide.BUY)
        sell_count = sum(1 for e in entries if e.side == TradeSide.SELL)
        
        # P&L analysis (SELL trades only)
        sell_entries = [e for e in entries if e.side == TradeSide.SELL and e.realized_pnl is not None]
        
        total_pnl = sum(e.realized_pnl for e in sell_entries)
        winning_trades = [e for e in sell_entries if e.realized_pnl > 0]
        losing_trades = [e for e in sell_entries if e.realized_pnl < 0]
        
        win_rate = len(winning_trades) / len(sell_entries) if sell_entries else 0
        
        avg_win = sum(e.realized_pnl for e in winning_trades) / len(winning_trades) if winning_trades else 0
        avg_loss = sum(e.realized_pnl for e in losing_trades) / len(losing_trades) if losing_trades else 0
        
        return {
            "total_entries": len(entries),
            "buy_count": buy_count,
            "sell_count": sell_count,
            "total_pnl": float(total_pnl),
            "win_rate": win_rate,
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "avg_win": float(avg_win),
            "avg_loss": float(avg_loss),
            "profit_factor": float(abs(sum(e.realized_pnl for e in winning_trades) / loss_sum)) if (loss_sum := sum(e.realized_pnl for e in losing_trades)) != 0 else 0
        }
    
    def export_to_json(self, filepath: str) -> None:
        """Export journal to JSON file"""
        data = [entry.to_dict() for entry in self.entries]
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Journal exported to {filepath}: {len(data)} entries")
    
    def _persist_entry(self, entry: JournalEntry) -> None:
        """Persist entry to dual storage: DB + JSONL file."""
        # ?? 1) DB recording ??
        self._persist_to_db(entry)
        # ?? 2) File recording (audit trail) ??
        self._persist_to_file(entry)

    def _persist_to_db(self, entry: JournalEntry) -> None:
        """Write journal entry to database via TradingJournalModel.

        ``self.storage`` is expected to be a **sessionmaker** (callable).
        A fresh ``Session`` is created for each entry so that a failure in
        one write does not contaminate subsequent operations.

        Uses ``session.merge()`` to handle duplicate ``entry_id`` gracefully
        (upsert semantics) instead of raising ``UniqueViolation``.
        """
        try:
            from shared.database.models.journal import TradingJournalModel

            row = TradingJournalModel(
                entry_id=entry.entry_id,
                timestamp=entry.timestamp,
                symbol=entry.symbol,
                side=entry.side.value,
                quantity=entry.quantity,
                price=entry.price,
                strategy=entry.strategy,
                trigger_strategy_name=entry.trigger.strategy_name,
                trigger_condition=entry.trigger.condition,
                trigger_indicator_values=entry.trigger.indicator_values,
                trigger_timestamp=entry.trigger.timestamp,
                status=entry.status.value,
                executed_price=entry.executed_price,
                commission=entry.commission,
                tax=entry.tax,
                realized_pnl=entry.realized_pnl,
                pnl_percentage=entry.pnl_percentage,
                notes=entry.notes,
                market_conditions=entry.market_conditions,
            )

            # storage is a sessionmaker (callable) -- create a scoped session
            session = self.storage()
            try:
                # Check if entry already exists by entry_id (unique constraint)
                existing = session.query(TradingJournalModel).filter_by(entry_id=entry.entry_id).first()
                if existing:
                    logger.debug(f"Journal entry {entry.entry_id} already exists, skipping")
                else:
                    session.add(row)
                    session.commit()
                    logger.debug(f"Journal entry {entry.entry_id} persisted to DB")
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        except Exception as exc:
            logger.error(f"Failed to persist journal entry {entry.entry_id} to DB: {exc}")

    def _persist_to_file(self, entry: JournalEntry) -> None:
        """Append journal entry as JSONL to date-based audit log file."""
        try:
            base_dir = Path(os.environ.get("JOURNAL_LOG_DIR", "logs"))
            today = datetime.now(KST).strftime("%Y-%m-%d")
            log_dir = base_dir / today

            try:
                log_dir.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                # Fallback: if the date dir was created by another container
                # (e.g. log-collector as root), try /tmp as last resort
                fallback_dir = Path("/tmp/trading_journal") / today
                fallback_dir.mkdir(parents=True, exist_ok=True)
                logger.warning(
                    "Permission denied for %s, falling back to %s",
                    log_dir, fallback_dir,
                )
                log_dir = fallback_dir

            log_file = log_dir / "trading_journal.jsonl"
            record = entry.to_dict()
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

            logger.debug(f"Journal entry {entry.entry_id} appended to {log_file}")

        except PermissionError:
            # Even the write itself failed — try /tmp fallback
            try:
                fallback_file = Path("/tmp/trading_journal") / today / "trading_journal.jsonl"
                fallback_file.parent.mkdir(parents=True, exist_ok=True)
                record = entry.to_dict()
                with open(fallback_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
                logger.warning(
                    "Journal entry %s written to fallback %s (permission denied on primary)",
                    entry.entry_id, fallback_file,
                )
            except Exception as fallback_exc:
                logger.error(f"Failed to write journal entry {entry.entry_id} to file (including fallback): {fallback_exc}")
        except Exception as exc:
            logger.error(f"Failed to write journal entry {entry.entry_id} to file: {exc}")


def create_trading_journal(storage_backend: Optional[Any] = None) -> TradingJournal:
    """
    Factory function to create trading journal
    
    Args:
        storage_backend: Storage backend (optional)
    
    Returns:
        TradingJournal instance
    """
    return TradingJournal(storage_backend=storage_backend)
