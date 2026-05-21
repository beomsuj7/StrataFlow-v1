"""
Corporate Actions Repository

Handles stock splits, dividends, and other corporate actions
to ensure accurate historical price adjustments for backtesting.
"""
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import List, Optional, Dict, Tuple
import uuid

from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import (
    StockModel,
    CorporateActionModel,
    CorporateActionTypeDB,
)
from shared.core.timezone import KST
from shared.core.logger import get_logger

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class CorporateActionsRepository:
    """Repository for corporate action operations (splits, dividends, etc.)"""
    
    def __init__(self, session):
        """
        Initialize corporate actions repository
        
        Args:
            session: SQLAlchemy session (sync or async)
        """
        self.session = session
    
    async def create_corporate_action(
        self,
        symbol: str,
        action_type: CorporateActionTypeDB,
        ex_date: datetime,
        split_ratio: Optional[Decimal] = None,
        dividend_amount: Optional[Decimal] = None,
        dividend_currency: str = "KRW",
        stock_dividend_ratio: Optional[Decimal] = None,
        rights_ratio: Optional[Decimal] = None,
        subscription_price: Optional[Decimal] = None,
        bonus_ratio: Optional[Decimal] = None,
        record_date: Optional[datetime] = None,
        payment_date: Optional[datetime] = None,
        source: str = "MANUAL",
        notes: Optional[str] = None,
    ) -> CorporateActionModel:
        """
        Create a new corporate action
        
        Args:
            symbol: Stock symbol
            action_type: Type of corporate action
            ex_date: Ex-dividend or split effective date
            split_ratio: For splits (e.g., 2.0 for 1->2, 0.5 for 2->1)
            dividend_amount: Cash dividend per share
            dividend_currency: Currency of dividend
            stock_dividend_ratio: Stock dividend ratio (e.g., 0.1 for 10%)
            rights_ratio: Rights issue ratio
            subscription_price: Subscription price for rights
            bonus_ratio: Bonus issue ratio
            record_date: Record date for eligibility
            payment_date: Payment date for dividends
            source: Data source
            notes: Additional notes
            
        Returns:
            Created CorporateActionModel
        """
        # Calculate adjustment factor
        adjustment_factor = self._calculate_adjustment_factor(
            action_type=action_type,
            split_ratio=split_ratio,
            dividend_amount=dividend_amount,
            stock_dividend_ratio=stock_dividend_ratio,
            bonus_ratio=bonus_ratio,
            rights_ratio=rights_ratio,
            subscription_price=subscription_price,
        )
        
        action = CorporateActionModel(
            uuid=str(uuid.uuid4()),
            symbol=symbol,
            action_type=action_type,
            ex_date=ex_date,
            record_date=record_date,
            payment_date=payment_date,
            split_ratio=split_ratio,
            dividend_amount=dividend_amount,
            dividend_currency=dividend_currency,
            stock_dividend_ratio=stock_dividend_ratio,
            rights_ratio=rights_ratio,
            subscription_price=subscription_price,
            bonus_ratio=bonus_ratio,
            adjustment_factor=adjustment_factor,
            is_processed=False,
            source=source,
            notes=notes,
        )
        
        self.session.add(action)
        
        if isinstance(self.session, AsyncSession):
            await self.session.commit()
            await self.session.refresh(action)
        else:
            self.session.commit()
            self.session.refresh(action)
        
        logger.info(
            f"Created corporate action: {symbol} {action_type.value} on {ex_date.date()}, "
            f"adjustment factor: {adjustment_factor}"
        )
        
        return action
    
    def _calculate_adjustment_factor(
        self,
        action_type: CorporateActionTypeDB,
        split_ratio: Optional[Decimal] = None,
        dividend_amount: Optional[Decimal] = None,
        stock_dividend_ratio: Optional[Decimal] = None,
        bonus_ratio: Optional[Decimal] = None,
        rights_ratio: Optional[Decimal] = None,
        subscription_price: Optional[Decimal] = None,
    ) -> Decimal:
        """
        Calculate price adjustment factor for corporate action
        
        For splits: factor = split_ratio (e.g., 2.0 for 1->2 split)
        For dividends: factor = 1.0 (price adjusted separately based on ex-date price)
        For stock dividends: factor = 1 + stock_dividend_ratio
        For bonus issues: factor = 1 + bonus_ratio
        For rights issues: factor = (price + rights_ratio * subscription_price) / price
                          simplified to 1 + rights_ratio when subscription_price << market price
        
        Args:
            action_type: Type of corporate action
            split_ratio: Split ratio if applicable
            dividend_amount: Dividend amount (not used in factor)
            stock_dividend_ratio: Stock dividend ratio if applicable
            bonus_ratio: Bonus issue ratio if applicable
            rights_ratio: Rights issue ratio (e.g., 0.2 for 20% additional shares)
            subscription_price: Subscription price per new share for rights issue
            
        Returns:
            Adjustment factor
        """
        if action_type in (CorporateActionTypeDB.SPLIT, CorporateActionTypeDB.REVERSE_SPLIT):
            return Decimal(str(split_ratio)) if split_ratio else Decimal("1.0")
        
        elif action_type == CorporateActionTypeDB.STOCK_DIVIDEND:
            return Decimal("1.0") + (Decimal(str(stock_dividend_ratio)) if stock_dividend_ratio else Decimal("0.0"))
        
        elif action_type == CorporateActionTypeDB.BONUS_ISSUE:
            return Decimal("1.0") + (Decimal(str(bonus_ratio)) if bonus_ratio else Decimal("0.0"))
        
        elif action_type == CorporateActionTypeDB.DIVIDEND:
            # Cash dividends don't affect the adjustment factor directly
            # Price adjustment is done separately based on dividend amount / ex-date price
            return Decimal("1.0")
        
        elif action_type == CorporateActionTypeDB.RIGHTS_ISSUE:
            # Rights issue adjustment factor:
            # Theoretically: factor = (price + rights_ratio * subscription_price) / price
            # Since we may not have the ex-date market price at creation time,
            # use the simplified formula: factor = 1 + rights_ratio
            # This assumes subscription_price << market price (conservative estimate).
            # If both rights_ratio and subscription_price are provided,
            # use a reference-price-independent approximation:
            # factor = 1 + rights_ratio * (subscription_price / subscription_price) = 1 + rights_ratio
            r = Decimal(str(rights_ratio)) if rights_ratio else Decimal("0.0")
            return Decimal("1.0") + r
        
        return Decimal("1.0")
    
    async def get_corporate_actions(
        self,
        symbol: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        action_types: Optional[List[CorporateActionTypeDB]] = None,
    ) -> List[CorporateActionModel]:
        """
        Get corporate actions for a symbol within date range
        
        Args:
            symbol: Stock symbol
            start_date: Start date (inclusive)
            end_date: End date (inclusive)
            action_types: Filter by action types
            
        Returns:
            List of corporate actions ordered by ex_date descending
        """
        filters = [CorporateActionModel.symbol == symbol]
        
        if start_date:
            filters.append(CorporateActionModel.ex_date >= start_date)
        
        if end_date:
            filters.append(CorporateActionModel.ex_date <= end_date)
        
        if action_types:
            filters.append(CorporateActionModel.action_type.in_(action_types))
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(CorporateActionModel)
                .where(and_(*filters))
                .order_by(CorporateActionModel.ex_date.desc())
            )
            return list(result.scalars().all())
        else:
            return (
                self.session.query(CorporateActionModel)
                .filter(and_(*filters))
                .order_by(CorporateActionModel.ex_date.desc())
                .all()
            )
    
    async def get_cumulative_adjustment_factor(
        self,
        symbol: str,
        from_date: datetime,
        to_date: Optional[datetime] = None,
    ) -> Decimal:
        """
        Get cumulative adjustment factor for all corporate actions
        between from_date and to_date
        
        This is used to adjust historical prices for backtesting.
        
        Example:
            - Split 1->2 on 2023-01-01: factor = 2.0
            - Split 1->2 on 2023-06-01: factor = 2.0
            - Cumulative factor = 2.0 * 2.0 = 4.0
            - Price on 2022-12-31 of 100 should be adjusted to 100 / 4.0 = 25
        
        Args:
            symbol: Stock symbol
            from_date: Start date (prices before this date will be adjusted)
            to_date: End date (defaults to now)
            
        Returns:
            Cumulative adjustment factor
        """
        if to_date is None:
            to_date = _now_kst()
        
        actions = await self.get_corporate_actions(
            symbol=symbol,
            start_date=from_date,
            end_date=to_date,
        )
        
        cumulative_factor = Decimal("1.0")
        
        for action in actions:
            if action.adjustment_factor:
                if action.action_type in (CorporateActionTypeDB.SPLIT, CorporateActionTypeDB.REVERSE_SPLIT):
                    # Splits multiply the factor
                    cumulative_factor *= action.adjustment_factor
                
                elif action.action_type in (CorporateActionTypeDB.STOCK_DIVIDEND, CorporateActionTypeDB.BONUS_ISSUE):
                    # Stock dividends and bonus issues multiply the factor
                    cumulative_factor *= action.adjustment_factor
        
        logger.debug(
            f"Cumulative adjustment factor for {symbol} from {from_date.date()} to {to_date.date()}: "
            f"{cumulative_factor}"
        )
        
        return cumulative_factor
    
    def adjust_price_for_splits(
        self,
        price: Decimal,
        cumulative_factor: Decimal,
    ) -> Decimal:
        """
        Adjust a historical price for splits
        
        Args:
            price: Original historical price
            cumulative_factor: Cumulative adjustment factor from get_cumulative_adjustment_factor
            
        Returns:
            Adjusted price
        """
        if cumulative_factor == Decimal("1.0"):
            return price
        
        # Divide price by cumulative factor for forward adjustments
        adjusted_price = price / cumulative_factor
        
        return adjusted_price.quantize(Decimal("0.01"))
    
    def adjust_price_for_dividend(
        self,
        price: Decimal,
        dividend_amount: Decimal,
    ) -> Decimal:
        """
        Adjust a historical price for dividend
        
        On ex-date, stock price typically drops by dividend amount.
        To get adjusted price: adjusted = price * (price - dividend) / price
        
        Args:
            price: Price on the day before ex-date
            dividend_amount: Dividend per share
            
        Returns:
            Adjusted price
        """
        if dividend_amount <= Decimal("0.0") or price <= Decimal("0.0"):
            return price
        
        # Adjustment factor for dividend
        dividend_factor = (price - dividend_amount) / price
        adjusted_price = price * dividend_factor
        
        return adjusted_price.quantize(Decimal("0.01"))
    
    async def apply_corporate_actions_to_prices(
        self,
        symbol: str,
        prices: List[Dict[str, any]],
        from_date: datetime,
        to_date: Optional[datetime] = None,
    ) -> List[Dict[str, any]]:
        """
        Apply all corporate actions to historical price data
        
        This adjusts prices for splits, dividends, and other corporate actions
        to ensure continuity for backtesting.
        
        Args:
            symbol: Stock symbol
            prices: List of price dicts with keys: date, open, high, low, close, volume
            from_date: Start date of price data
            to_date: End date of price data (defaults to now)
            
        Returns:
            List of adjusted price dicts
        """
        if to_date is None:
            to_date = _now_kst()
        
        # Get all corporate actions
        actions = await self.get_corporate_actions(
            symbol=symbol,
            start_date=from_date,
            end_date=to_date,
        )
        
        if not actions:
            logger.debug(f"No corporate actions found for {symbol}, returning original prices")
            return prices
        
        adjusted_prices = []
        
        # Sort prices by date ascending
        sorted_prices = sorted(prices, key=lambda x: x['date'])
        
        # Pre-filter split-type actions to avoid N+1 queries
        # (previously called get_cumulative_adjustment_factor per price record)
        split_types = (
            CorporateActionTypeDB.SPLIT,
            CorporateActionTypeDB.REVERSE_SPLIT,
            CorporateActionTypeDB.STOCK_DIVIDEND,
            CorporateActionTypeDB.BONUS_ISSUE,
        )
        split_actions = [
            a for a in actions
            if a.adjustment_factor and a.action_type in split_types
        ]
        
        for price_data in sorted_prices:
            price_date = price_data['date']
            
            # Compute cumulative factor inline from already-fetched actions
            # Only include actions between price_date and to_date
            cumulative_factor = Decimal("1.0")
            for action in split_actions:
                if hasattr(action, 'ex_date') and action.ex_date:
                    action_date = action.ex_date
                else:
                    action_date = action.effective_date
                if action_date and price_date <= action_date <= to_date:
                    cumulative_factor *= action.adjustment_factor
            
            # Adjust OHLC prices for splits
            adjusted_data = {
                'date': price_date,
                'open': self.adjust_price_for_splits(Decimal(str(price_data['open'])), cumulative_factor),
                'high': self.adjust_price_for_splits(Decimal(str(price_data['high'])), cumulative_factor),
                'low': self.adjust_price_for_splits(Decimal(str(price_data['low'])), cumulative_factor),
                'close': self.adjust_price_for_splits(Decimal(str(price_data['close'])), cumulative_factor),
                'volume': int(price_data['volume'] * float(cumulative_factor)) if cumulative_factor != Decimal("1.0") else price_data['volume'],
            }
            
            # Apply dividend adjustments
            for action in actions:
                if action.action_type == CorporateActionTypeDB.DIVIDEND and action.ex_date.date() > price_date.date():
                    # Price is before ex-date, adjust for dividend
                    if action.dividend_amount and adjusted_data['close'] > Decimal("0.0"):
                        dividend_factor = (adjusted_data['close'] - action.dividend_amount) / adjusted_data['close']
                        
                        adjusted_data['open'] = (adjusted_data['open'] * dividend_factor).quantize(Decimal("0.01"))
                        adjusted_data['high'] = (adjusted_data['high'] * dividend_factor).quantize(Decimal("0.01"))
                        adjusted_data['low'] = (adjusted_data['low'] * dividend_factor).quantize(Decimal("0.01"))
                        adjusted_data['close'] = (adjusted_data['close'] * dividend_factor).quantize(Decimal("0.01"))
            
            adjusted_prices.append(adjusted_data)
        
        logger.info(
            f"Applied {len(actions)} corporate actions to {len(adjusted_prices)} price records for {symbol}"
        )
        
        return adjusted_prices
    
    async def mark_action_as_processed(self, action_id: int) -> None:
        """
        Mark a corporate action as processed
        
        Args:
            action_id: Corporate action ID
        """
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(CorporateActionModel).where(CorporateActionModel.id == action_id)
            )
            action = result.scalar_one_or_none()
        else:
            action = self.session.query(CorporateActionModel).filter(
                CorporateActionModel.id == action_id
            ).first()
        
        if action:
            action.is_processed = True
            action.updated_at = _now_kst()
            
            if isinstance(self.session, AsyncSession):
                await self.session.commit()
            else:
                self.session.commit()
            
            logger.info(f"Marked corporate action {action_id} as processed")

    async def get_by_symbol(self, symbol: str) -> List[CorporateActionModel]:
        """종목별 기업 이벤트를 조회한다."""
        return await self.get_corporate_actions(symbol)

    async def get_recent(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> List[CorporateActionModel]:
        """최근 기업 이벤트를 조회한다 (전체 종목)."""
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(CorporateActionModel)
                .order_by(CorporateActionModel.ex_date.desc())
                .limit(limit)
                .offset(offset)
            )
            return list(result.scalars().all())
        else:
            return (
                self.session.query(CorporateActionModel)
                .order_by(CorporateActionModel.ex_date.desc())
                .limit(limit)
                .offset(offset)
                .all()
            )

    async def count(self) -> int:
        """기업 이벤트 수를 반환한다."""
        if isinstance(self.session, AsyncSession):
            from sqlalchemy import func as sa_func
            result = await self.session.execute(
                select(sa_func.count()).select_from(CorporateActionModel)
            )
            return result.scalar_one()
        else:
            return self.session.query(CorporateActionModel).count()
