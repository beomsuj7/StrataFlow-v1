"""
Institutional Flow Service
Provides institutional/foreign investor trading flow data via KIS OpenAPI
"""
import asyncio
from typing import List, Dict, Optional
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.exceptions import MarketDataError
from shared.core.timezone import KST

# Import KIS API functions
try:
    from shared.clients.kis.functions.domestic_stock_functions import (
        foreign_institution_total,
        inquire_investor,
        inquire_investor_daily_by_market,
        inquire_investor_time_by_market,
        inquire_member,
        inquire_member_daily,
        investor_trend_estimate,
        frgnmem_pchs_trend,
        frgnmem_trade_estimate
    )
    KIS_AVAILABLE = True
except ImportError:
    KIS_AVAILABLE = False

logger = get_logger(__name__)


class InstitutionalFlowService:
    """Service for retrieving institutional and foreign investor trading flow"""
    
    def __init__(self):
        pass
    
    async def get_institutional_flow(
        self,
        symbol: Optional[str] = None,
        days: int = 30
    ) -> Dict:
        """
        Get institutional trading flow data
        
        Args:
            symbol: Optional stock symbol (e.g., "005930" for Samsung)
            days: Number of days to retrieve (default 30)
        
        Returns:
            Dictionary containing:
            - flows: List of daily flow data
            - net_flow: Total net buying/selling
            - period_days: Requested period
            - timestamp: Data retrieval timestamp
        """
        if not KIS_AVAILABLE:
            logger.error("KIS API functions not available - cannot fetch institutional flow data")
            raise MarketDataError("KIS API is not available. Institutional flow data requires live KIS API connection.")
        
        try:
            # If symbol is provided, get stock-specific data
            if symbol:
                return await self._get_stock_institutional_flow(symbol, days)
            else:
                # Get market-wide institutional flow
                return await self._get_market_institutional_flow(days)
                
        except Exception as e:
            logger.error(f"Failed to fetch institutional flow: {e}", exc_info=True)
            raise MarketDataError(f"Failed to fetch institutional flow: {str(e)}")
    
    async def _get_stock_institutional_flow(
        self,
        symbol: str,
        days: int
    ) -> Dict:
        """
        Get institutional flow for specific stock using KIS API
        
        Uses:
        - inquire_investor: Get investor type breakdown
        - inquire_member: Get member firm trading data
        - frgnmem_pchs_trend: Get foreign purchase trend (time series)
        """
        try:
            logger.info(f"Fetching institutional flow for {symbol} ({days} days)")
            
            flows = []
            
            # Get foreign member purchase trend (외국계 순매수 추이)
            try:
                trend_df = await asyncio.to_thread(
                    frgnmem_pchs_trend,
                    fid_cond_mrkt_div_code="J",
                    fid_input_iscd=symbol,
                    fid_input_iscd_2="99999"  # Standard value
                )
                
                if not trend_df.empty:
                    logger.info(f"Retrieved foreign purchase trend: {len(trend_df)} records, cols={trend_df.columns.tolist()}")
                    today = datetime.now(ZoneInfo('Asia/Seoul')).strftime("%Y%m%d")
                    
                    # frgnmem_pchs_trend returns intraday data with columns:
                    # bsop_hour, stck_prpr, glob_ntby_qty, frgn_seln_vol, frgn_shnu_vol, etc.
                    for _, row in trend_df.iterrows():
                        glob_ntby = float(row.get("glob_ntby_qty", 0) or 0)
                        frgn_buy = float(row.get("frgn_shnu_vol", 0) or 0)
                        frgn_sell = float(row.get("frgn_seln_vol", 0) or 0)
                        flows.append({
                            "date": today,
                            "time": str(row.get("bsop_hour", "")),
                            "foreigners": glob_ntby,
                            "institutions": 0.0,
                            "individuals": 0.0,
                            "net_buy": glob_ntby,
                            "foreign_buy_vol": frgn_buy,
                            "foreign_sell_vol": frgn_sell,
                        })
            except Exception as e:
                logger.warning(f"Failed to fetch foreign purchase trend: {e}")
            
            # Fallback / Supplement: Get investor data (외국인/기관/개인 투자자 매매 동향)
            try:
                investor_df = await asyncio.to_thread(
                    inquire_investor,
                    env_dv=settings.kis_env_dv,
                    fid_cond_mrkt_div_code="J",  # Market code
                    fid_input_iscd=symbol
                )
                
                if not investor_df.empty:
                    logger.info(f"Retrieved investor data: {len(investor_df)} records, cols={investor_df.columns.tolist()}")
                    for _, row in investor_df.iterrows():
                        date_str = str(row.get("stck_bsop_date", datetime.now(ZoneInfo('Asia/Seoul')).strftime("%Y%m%d")))
                        frgn = float(row.get("frgn_ntby_qty", 0) or 0)
                        orgn = float(row.get("orgn_ntby_qty", 0) or 0)
                        prsn = float(row.get("prsn_ntby_qty", 0) or 0)
                        if frgn != 0 or orgn != 0 or prsn != 0:
                            flows.append({
                                "date": date_str,
                                "foreigners": frgn,
                                "institutions": orgn,
                                "individuals": prsn,
                                "net_buy": frgn + orgn,
                            })
            except Exception as e:
                logger.warning(f"Failed to fetch investor data: {e}")
            
            # Get member firm data (회원사별 매매 동향)
            try:
                member_df = await asyncio.to_thread(
                    inquire_member,
                    env_dv=settings.kis_env_dv,
                    fid_cond_mrkt_div_code="J",
                    fid_input_iscd=symbol
                )
                
                if not member_df.empty:
                    logger.info(f"Retrieved member firm data: {len(member_df)} records")
                    
                    # Additionally get daily member data for historical analysis
                    end_date = datetime.now(ZoneInfo('Asia/Seoul'))
                    start_date = end_date - timedelta(days=days)
                    member_daily_df = await asyncio.to_thread(
                        inquire_member_daily,
                        fid_cond_mrkt_div_code="J",
                        fid_input_iscd=symbol,
                        fid_input_iscd_2="00000",
                        fid_input_date_1=start_date.strftime("%Y%m%d"),
                        fid_input_date_2=end_date.strftime("%Y%m%d"),
                    )
                    
                    if not member_daily_df.empty:
                        logger.info(f"Retrieved member daily data: {len(member_daily_df)} days")
                        
            except Exception as e:
                logger.warning(f"Failed to fetch member firm data: {e}")
            
            # Calculate aggregate metrics
            net_flow = sum(f["net_buy"] for f in flows) if flows else 0
            
            return {
                "symbol": symbol,
                "flows": flows[:days],  # Limit to requested days
                "net_flow": net_flow,
                "period_days": days,
                "timestamp": datetime.now(KST).isoformat(),
                "data_source": "KIS_API"
            }
            
        except Exception as e:
            logger.error(f"Error in _get_stock_institutional_flow: {e}", exc_info=True)
            raise MarketDataError(f"Failed to retrieve institutional flow for {symbol}")
    
    async def _get_market_institutional_flow(self, days: int) -> Dict:
        """
        Get market-wide institutional flow using KIS API
        
        Uses:
        - foreign_institution_total: Get aggregate foreign/institution trading
        - frgnmem_trade_estimate: Get foreign member trading estimates
        - inquire_investor_daily_by_market: Get daily market investor data
        """
        try:
            logger.info(f"Fetching market-wide institutional flow ({days} days)")
            
            flows = []
            
            # Get foreign member trading estimate (외국계 매매종목 가집계)
            try:
                estimate_df = await asyncio.to_thread(
                    frgnmem_trade_estimate,
                    fid_cond_mrkt_div_code="J",
                    fid_cond_scr_div_code="16441",
                    fid_input_iscd="0000",  # All stocks
                    fid_rank_sort_cls_code="0",  # Sort by amount
                    fid_rank_sort_cls_code_2="0"  # Net buying order
                )
                
                if not estimate_df.empty:
                    logger.info(f"Retrieved foreign member trade estimate: {len(estimate_df)} records")
                    
                    # Aggregate estimate data
                    total_foreign_buy = estimate_df.get("frgn_stck_prpr", 0)
                    if hasattr(total_foreign_buy, 'sum'):
                        total_foreign_buy = total_foreign_buy.sum()
                    logger.info(f"Total foreign buying: {total_foreign_buy}")
            except Exception as e:
                logger.warning(f"Failed to fetch foreign member trade estimate: {e}")
            
            # Get aggregate foreign/institution data (외국인/기관 매매종목 가집계)
            try:
                flow_df = await asyncio.to_thread(
                    foreign_institution_total,
                    fid_cond_mrkt_div_code="V",  # Market division code
                    fid_cond_scr_div_code="16449",  # Screen code
                    fid_input_iscd="0000",  # 0000 = All stocks
                    fid_div_cls_code="1",  # Sort by amount
                    fid_rank_sort_cls_code="0",  # Net buying ranking
                    fid_etc_cls_code="0"  # All types
                )
                
                if not flow_df.empty:
                    logger.info(f"Retrieved institutional total data: {len(flow_df)} records")
                    
                    # Parse and aggregate data
                    for _, row in flow_df.iterrows():
                        flows.append({
                            "date": datetime.now(ZoneInfo('Asia/Seoul')).strftime("%Y-%m-%d"),
                            "foreigners": float(row.get("frgn_ntby_qty", 0)),
                            "institutions": float(row.get("orgn_ntby_qty", 0)),
                            "individuals": -(float(row.get("frgn_ntby_qty", 0)) + float(row.get("orgn_ntby_qty", 0))),
                            "net_buy": float(row.get("frgn_ntby_qty", 0)) + float(row.get("orgn_ntby_qty", 0))
                        })
            except Exception as e:
                logger.warning(f"Failed to fetch foreign_institution_total: {e}")
            
            # Get daily market investor data
            try:
                # Calculate date range
                end_date = datetime.now()
                start_date = end_date - timedelta(days=days)
                
                daily_df = await asyncio.to_thread(
                    inquire_investor_daily_by_market,
                    fid_cond_mrkt_div_code="U",
                    fid_input_iscd="0001",  # KOSPI
                    fid_input_date_1=start_date.strftime("%Y%m%d"),
                    fid_input_iscd_1="KSP",
                    fid_input_date_2=end_date.strftime("%Y%m%d"),
                    fid_input_iscd_2="0001"
                )
                
                if not daily_df.empty:
                    logger.info(f"Retrieved daily market data: {len(daily_df)} days")
            except Exception as e:
                logger.warning(f"Failed to fetch daily market data: {e}")
                
            # Get intraday time-series investor data for real-time analysis
            try:
                time_df = await asyncio.to_thread(
                    inquire_investor_time_by_market,
                    fid_input_iscd="999",  # Market code
                    fid_input_iscd_2="S001"  # Sub code
                )
                
                if not time_df.empty:
                    logger.info(f"Retrieved intraday time-series data: {len(time_df)} intervals")
                    
                # Also get investor trend estimate for prediction
                trend_estimate_df = await asyncio.to_thread(
                    investor_trend_estimate,
                    mksc_shrn_iscd="0001"  # Market index code (KOSPI)
                )
                
                if not trend_estimate_df.empty:
                    logger.info(f"Retrieved investor trend estimate: {len(trend_estimate_df)} records")
                    
            except Exception as e:
                logger.warning(f"Failed to fetch intraday time data: {e}")
            
            # Calculate aggregate metrics
            net_flow = sum(f["net_buy"] for f in flows) if flows else 0
            
            return {
                "symbol": None,
                "flows": flows[:days],
                "net_flow": net_flow,
                "period_days": days,
                "timestamp": datetime.now(KST).isoformat(),
                "data_source": "KIS_API"
            }
            
        except Exception as e:
            logger.error(f"Error in _get_market_institutional_flow: {e}", exc_info=True)
            raise MarketDataError("Failed to retrieve market institutional flow")

