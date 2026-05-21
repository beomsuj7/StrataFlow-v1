"""
VWAP (Volume-Weighted Average Price) Executor
===============================================

Distributes order based on historical volume profile to blend
with natural market volume patterns.
"""
from typing import List, Optional
from datetime import datetime, timedelta
from decimal import Decimal

from shared.core.logger import get_logger
from .base import SliceOrder, ExecutionAlgorithm

logger = get_logger(__name__)


class VWAPExecutor(ExecutionAlgorithm):
    """
    Volume-Weighted Average Price Executor
    
    Distributes order based on historical volume profile.
    
    Example:
        10,000 shares with volume profile [10%, 20%, 30%, 25%, 15%]
        -> [1000, 2000, 3000, 2500, 1500] shares per interval
    """
    
    def __init__(
        self,
        total_quantity: int,
        duration_minutes: int,
        volume_profile: Optional[List[float]] = None,
        interval_minutes: int = 5
    ):
        """
        Initialize VWAP executor
        
        Args:
            total_quantity: Total shares to execute
            duration_minutes: Total execution duration
            volume_profile: Volume distribution (list of percentages, must sum to 1.0)
            interval_minutes: Time between slices
        """
        super().__init__(total_quantity)
        self.duration_minutes = duration_minutes
        self.interval_minutes = interval_minutes
        
        # Default intraday volume profile (U-shaped: high at open/close, low midday)
        if volume_profile is None:
            num_intervals = duration_minutes // interval_minutes
            self.volume_profile = self._default_volume_profile(num_intervals)
        else:
            self.volume_profile = volume_profile
        
        # Validate profile
        if abs(sum(self.volume_profile) - 1.0) > 0.01:
            raise ValueError("Volume profile must sum to 1.0")
    
    def _default_volume_profile(self, num_intervals: int) -> List[float]:
        """
        Generate default U-shaped intraday volume profile
        
        Higher volume at beginning and end, lower in middle.
        """
        profile = []
        for i in range(num_intervals):
            # U-shape: high at 0 and num_intervals-1, low in middle
            position = i / (num_intervals - 1) if num_intervals > 1 else 0.5
            # Parabola: y = (x - 0.5)^2 + base_level
            weight = (position - 0.5) ** 2 + 0.5
            profile.append(weight)
        
        # Normalize to sum to 1.0
        total = sum(profile)
        profile = [w / total for w in profile]
        
        return profile
    
    def generate_orders(
        self,
        symbol: str,
        side: str,
        current_price: Decimal,
        start_time: datetime
    ) -> List[SliceOrder]:
        """
        Generate VWAP order slices
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            current_price: Current price
            start_time: Start time
            
        Returns:
            List of SliceOrder
        """
        orders = []
        num_slices = len(self.volume_profile)
        remaining = self.total_quantity
        
        for i, vol_pct in enumerate(self.volume_profile):
            # Calculate slice quantity based on volume profile
            if i == num_slices - 1:
                # Last slice gets remainder
                quantity = remaining
            else:
                quantity = min(int(self.total_quantity * vol_pct), remaining)
            
            if quantity <= 0:
                continue
            
            # Execution time
            exec_time = start_time + timedelta(minutes=i * self.interval_minutes)
            
            # Limit price
            if side == "BUY":
                limit_price = current_price * Decimal('1.001')
            else:
                limit_price = current_price * Decimal('0.999')
            
            order = SliceOrder(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=limit_price,
                execution_time=exec_time,
                slice_number=i + 1,
                total_slices=num_slices,
                order_type="LIMIT"
            )
            
            orders.append(order)
            remaining -= quantity
        
        self.slices = orders
        logger.info(f"Generated {len(orders)} VWAP slices for {self.total_quantity} shares "
                   f"over {self.duration_minutes} minutes")
        
        return orders

    # ------------------------------------------------------------------
    # KIS-based volume profile
    # ------------------------------------------------------------------

    @classmethod
    async def from_kis_volume_profile(
        cls,
        symbol: str,
        total_quantity: int,
        duration_minutes: int = 360,
        interval_minutes: int = 5,
    ) -> "VWAPExecutor":
        """Create a VWAPExecutor with an intraday volume profile
        derived from KIS ``inquire_time_itemchartprice``.

        Falls back to the default U-shaped profile if KIS data is unavailable.
        """
        import asyncio as _aio

        profile: Optional[List[float]] = None
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await _aio.to_thread(
                dsf.inquire_time_itemchartprice,
                pdno=symbol,
            )
            ka.smart_sleep()

            if df is not None and not df.empty:
                vol_col = next(
                    (c for c in df.columns if "cntg_vol" in c.lower() or "acml_vol" in c.lower()),
                    None,
                )
                if vol_col is not None:
                    import pandas as pd
                    volumes = pd.to_numeric(df[vol_col], errors="coerce").dropna().values
                    if len(volumes) > 1:
                        total_vol = float(sum(volumes))
                        if total_vol > 0:
                            raw = [float(v) / total_vol for v in volumes]
                            # Resample to num_intervals
                            num_intervals = duration_minutes // interval_minutes
                            if len(raw) != num_intervals:
                                import numpy as np
                                raw_arr = np.interp(
                                    np.linspace(0, len(raw) - 1, num_intervals),
                                    range(len(raw)),
                                    raw,
                                )
                                raw = raw_arr.tolist()
                            # Normalize
                            s = sum(raw)
                            profile = [v / s for v in raw]
                            logger.info("Using KIS-derived volume profile for %s (%d bins)", symbol, len(profile))
        except Exception as exc:
            logger.warning("KIS volume profile fetch failed for %s: %s — using default", symbol, exc)

        return cls(
            total_quantity=total_quantity,
            duration_minutes=duration_minutes,
            volume_profile=profile,
            interval_minutes=interval_minutes,
        )
