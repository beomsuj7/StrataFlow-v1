"""
Market Data API Router
Endpoints for market data retrieval
"""
from typing import List
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.dialects.postgresql import insert as pg_insert

from shared.core.logger import get_logger
from app.api.dependencies import get_fetch_market_data_use_case, get_db_session, get_ls_client
from app.api.schemas import (
    QuoteResponse,
    CandleResponse,
    HistoricalDataRequest
)
from shared.core.timezone import KST
from app.application.use_cases import FetchMarketDataUseCase
from app.infrastructure.security import RequireRead
from shared.database.models.market import MarketDataModel

logger = get_logger(__name__)

router = APIRouter(prefix="/market-data", tags=["Market Data"], dependencies=[Depends(RequireRead())])


# =====================================
# Market Data Endpoints
# =====================================

@router.get(
    "/quote/{symbol}",
    response_model=QuoteResponse,
    summary="Get current quote",
    description="Get current market quote for a symbol"
)
async def get_quote(
    symbol: str,
    use_cache: bool = Query(True, description="Use cached data if available"),
    use_case: FetchMarketDataUseCase = Depends(get_fetch_market_data_use_case)
):
    """Get current market quote."""
    # Validate symbol
    if len(symbol) != 6 or not symbol.isalnum():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="잘못된 종목 코드: 6자리 영숫자여야 합니다"
        )
    
    # Fetch quote
    quote = await use_case.get_current_quote(symbol, use_cache)
    
    # Convert to response
    response = QuoteResponse(
        symbol=quote.symbol,
        timestamp=quote.timestamp,
        bid_price=quote.bid_price,
        bid_size=quote.bid_size,
        ask_price=quote.ask_price,
        ask_size=quote.ask_size,
        last_price=quote.last_price,
        last_size=quote.last_size
    )
    
    logger.debug("Quote fetched via API", symbol=symbol)
    
    return response


@router.post(
    "/historical",
    response_model=List[CandleResponse],
    summary="Get historical data",
    description="Get historical OHLCV data"
)
async def get_historical_data(
    request: HistoricalDataRequest,
    use_case: FetchMarketDataUseCase = Depends(get_fetch_market_data_use_case),
    session: AsyncSession = Depends(get_db_session),
):
    """Get historical price data. Tries DB cache first (fast), falls back to KIS API."""
    response: List[CandleResponse] = []
    tf_map = {"D": "1d", "W": "1w", "M": "1mo"}
    is_minute = request.timeframe in ("1m", "5m", "15m", "30m", "1h")
    db_tf = tf_map.get(request.timeframe, request.timeframe)

    # 1) Try DB first (instant response)
    try:
        limit = request.limit or 100

        stmt = (
            select(MarketDataModel)
            .where(MarketDataModel.symbol == request.symbol)
            .where(MarketDataModel.timeframe == db_tf)
            .order_by(desc(MarketDataModel.timestamp))
            .limit(limit)
        )
        result = await session.execute(stmt)
        rows = result.scalars().all()

        if rows:
            response = [
                CandleResponse(
                    symbol=row.symbol,
                    timestamp=row.timestamp,
                    timeframe=row.timeframe,
                    open=row.open,
                    high=row.high,
                    low=row.low,
                    close=row.close,
                    volume=row.volume,
                )
                for row in reversed(rows)  # oldest first
            ]
            logger.info("Historical data served from DB", symbol=request.symbol, count=len(response))
    except Exception as db_err:
        logger.warning("DB query failed for historical data", symbol=request.symbol, error=str(db_err))

    # 2) Fall back to API if DB had no data
    if not response and is_minute:
        # Use LS t8412 minute chart for intraday data
        try:
            from shared.clients.ls.functions.stock_chart import t8412_stock_minute_chart

            ls_client = get_ls_client()
            if ls_client._client is None or ls_client._client.is_closed:
                await ls_client.connect()
            ncnt = 60 if request.timeframe == "1h" else int(request.timeframe.rstrip("m"))
            result = await t8412_stock_minute_chart(
                ls_client, request.symbol, ncnt=ncnt, qrycnt=2000,
                sdate="", edate="99999999",
            )

            records = result.get("t8412OutBlock1", [])
            if isinstance(records, dict):
                records = [records]
            for rec in records:
                try:
                    date_str = str(rec.get("date", ""))
                    time_str = str(rec.get("time", "")).zfill(6)
                    ts = datetime.strptime(f"{date_str}{time_str}", "%Y%m%d%H%M%S").replace(
                        tzinfo=ZoneInfo("Asia/Seoul")
                    )
                    response.append(CandleResponse(
                        symbol=request.symbol,
                        timestamp=ts,
                        timeframe=request.timeframe,
                        open=float(rec.get("open", 0)),
                        high=float(rec.get("high", 0)),
                        low=float(rec.get("low", 0)),
                        close=float(rec.get("close", 0)),
                        volume=int(rec.get("jdiff_vol", 0)),
                    ))
                except (ValueError, KeyError):
                    continue
            if response:
                response.sort(key=lambda c: c.timestamp)
                logger.info("Minute chart data from LS API", symbol=request.symbol, count=len(response))
        except Exception as ls_err:
            logger.warning("LS minute chart failed", symbol=request.symbol, error=str(ls_err))

    if not response and not is_minute:
        # Paginated KIS daily chart API for full history (D/W/M)
        try:
            import asyncio
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            from shared.core.config import settings

            today = datetime.now().strftime("%Y%m%d")
            p_start = request.start_date or "19500101"
            p_end = request.end_date or today
            current_end = p_end
            all_candles: list[CandleResponse] = []

            for _ in range(100):
                _, df = await asyncio.wait_for(asyncio.to_thread(
                    dsf.inquire_daily_itemchartprice,
                    env_dv=settings.kis_env_dv,
                    fid_cond_mrkt_div_code="J",
                    fid_input_iscd=request.symbol,
                    fid_input_date_1=p_start,
                    fid_input_date_2=current_end,
                    fid_period_div_code=request.timeframe,
                    fid_org_adj_prc="0",
                ), timeout=5.0)
                ka.smart_sleep()

                if df is None or df.empty:
                    break

                for _, row in df.iterrows():
                    try:
                        date_str = str(row.get("stck_bsop_date", ""))
                        if not date_str:
                            continue
                        ts = datetime.strptime(date_str, "%Y%m%d").replace(
                            tzinfo=ZoneInfo("Asia/Seoul")
                        )
                        all_candles.append(CandleResponse(
                            symbol=request.symbol,
                            timestamp=ts,
                            timeframe=request.timeframe,
                            open=float(row.get("stck_oprc", 0)),
                            high=float(row.get("stck_hgpr", 0)),
                            low=float(row.get("stck_lwpr", 0)),
                            close=float(row.get("stck_clpr", 0)),
                            volume=int(row.get("acml_vol", 0)),
                        ))
                    except (ValueError, KeyError):
                        continue

                date_col = next(
                    (c for c in df.columns if "date" in c.lower() or c == "stck_bsop_date"),
                    None,
                )
                if date_col is None:
                    break
                earliest = df[date_col].min()
                if not earliest or str(earliest) <= p_start:
                    break
                try:
                    dt = datetime.strptime(str(earliest), "%Y%m%d")
                    current_end = (dt - timedelta(days=1)).strftime("%Y%m%d")
                except ValueError:
                    break
                if current_end < p_start:
                    break

            if all_candles:
                # Sort oldest first
                all_candles.sort(key=lambda c: c.timestamp)
                response = all_candles
                logger.info("Paginated KIS chart data", symbol=request.symbol, count=len(response))

                # Cache to DB
                try:
                    rows_to_upsert = [
                        {
                            "symbol": c.symbol,
                            "timestamp": c.timestamp if c.timestamp.tzinfo else c.timestamp.replace(tzinfo=KST),
                            "timeframe": db_tf,
                            "open": float(c.open),
                            "high": float(c.high),
                            "low": float(c.low),
                            "close": float(c.close),
                            "volume": int(c.volume),
                            "created_at": datetime.now(KST),
                        }
                        for c in all_candles
                    ]
                    stmt = pg_insert(MarketDataModel).values(rows_to_upsert)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "timeframe", "timestamp"],
                        set_={
                            "open": stmt.excluded.open,
                            "high": stmt.excluded.high,
                            "low": stmt.excluded.low,
                            "close": stmt.excluded.close,
                            "volume": stmt.excluded.volume,
                        },
                    )
                    await session.execute(stmt)
                    await session.commit()
                    logger.debug("Cached %d paginated candles", len(rows_to_upsert))
                except Exception as cache_err:
                    logger.warning("Failed to cache paginated candles", error=str(cache_err))
        except Exception as e:
            logger.warning("Paginated KIS chart failed", symbol=request.symbol, error=str(e))

    # 2b) LS t8410 daily/weekly/monthly chart fallback (before Naver)
    if not response and not is_minute:
        try:
            from shared.clients.ls.functions.stock_chart import t8410_stock_chart

            ls_client = get_ls_client()
            if ls_client._client is None or ls_client._client.is_closed:
                await ls_client.connect()

            gubun_map = {"D": "2", "W": "3", "M": "4"}
            ls_gubun = gubun_map.get(request.timeframe, "2")

            all_ls_candles: list[CandleResponse] = []
            cts_date = ""

            for _ in range(10):  # max 10 pages of 2000 = 20000 candles
                result = await t8410_stock_chart(
                    ls_client,
                    shcode=request.symbol,
                    gubun=ls_gubun,
                    qrycnt=2000,
                    sdate=request.start_date or "",
                    edate=request.end_date or "99999999",
                    cts_date=cts_date,
                    sujung="Y",
                )

                records = result.get("t8410OutBlock1", [])
                if isinstance(records, dict):
                    records = [records]
                if not records:
                    break

                for rec in records:
                    try:
                        date_str = str(rec.get("date", ""))
                        if not date_str or len(date_str) != 8:
                            continue
                        ts = datetime.strptime(date_str, "%Y%m%d").replace(
                            tzinfo=ZoneInfo("Asia/Seoul")
                        )
                        all_ls_candles.append(CandleResponse(
                            symbol=request.symbol,
                            timestamp=ts,
                            timeframe=request.timeframe,
                            open=float(rec.get("open", 0)),
                            high=float(rec.get("high", 0)),
                            low=float(rec.get("low", 0)),
                            close=float(rec.get("close", 0)),
                            volume=int(rec.get("jdiff_vol", 0)),
                        ))
                    except (ValueError, KeyError):
                        continue

                # Check for continuation
                out_block = result.get("t8410OutBlock", {})
                next_cts = str(out_block.get("cts_date", "")).strip()
                if not next_cts or next_cts == cts_date:
                    break
                cts_date = next_cts

            if all_ls_candles:
                all_ls_candles.sort(key=lambda c: c.timestamp)
                response = all_ls_candles
                logger.info("LS t8410 chart data", symbol=request.symbol, count=len(response))

                # Cache to DB
                try:
                    rows_to_upsert = [
                        {
                            "symbol": c.symbol,
                            "timestamp": c.timestamp if c.timestamp.tzinfo else c.timestamp.replace(tzinfo=KST),
                            "timeframe": db_tf,
                            "open": float(c.open),
                            "high": float(c.high),
                            "low": float(c.low),
                            "close": float(c.close),
                            "volume": int(c.volume),
                            "created_at": datetime.now(KST),
                        }
                        for c in all_ls_candles
                    ]
                    stmt = pg_insert(MarketDataModel).values(rows_to_upsert)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "timeframe", "timestamp"],
                        set_={
                            "open": stmt.excluded.open,
                            "high": stmt.excluded.high,
                            "low": stmt.excluded.low,
                            "close": stmt.excluded.close,
                            "volume": stmt.excluded.volume,
                        },
                    )
                    await session.execute(stmt)
                    await session.commit()
                    logger.debug("Cached %d LS chart candles", len(rows_to_upsert))
                except Exception as cache_err:
                    logger.warning("Failed to cache LS chart candles", error=str(cache_err))
        except Exception as ls_err:
            logger.warning("LS t8410 chart failed", symbol=request.symbol, error=str(ls_err))

    # 3) Naver Finance fallback for D/W/M when KIS API also failed
    if not response and not is_minute:
        try:
            from shared.clients.naver.ohlcv_fetcher import fetch_naver_ohlcv_async

            naver_days = {"D": 365, "W": 730, "M": 1825}
            candles = await fetch_naver_ohlcv_async(
                symbol=request.symbol,
                timeframe=request.timeframe,
                days=naver_days.get(request.timeframe, 365),
            )
            for c in candles:
                try:
                    ts = datetime.strptime(str(c["date"]), "%Y%m%d").replace(
                        tzinfo=ZoneInfo("Asia/Seoul")
                    )
                    response.append(CandleResponse(
                        symbol=request.symbol,
                        timestamp=ts,
                        timeframe=request.timeframe,
                        open=float(c["open"]),
                        high=float(c["high"]),
                        low=float(c["low"]),
                        close=float(c["close"]),
                        volume=int(c["volume"]),
                    ))
                except (ValueError, KeyError):
                    continue
            if response:
                response.sort(key=lambda r: r.timestamp)
                logger.info("Naver fallback chart data", symbol=request.symbol, count=len(response))

                # Cache to DB
                try:
                    rows_to_upsert = [
                        {
                            "symbol": r.symbol,
                            "timestamp": r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=KST),
                            "timeframe": db_tf,
                            "open": float(r.open),
                            "high": float(r.high),
                            "low": float(r.low),
                            "close": float(r.close),
                            "volume": int(r.volume),
                            "created_at": datetime.now(KST),
                        }
                        for r in response
                    ]
                    stmt = pg_insert(MarketDataModel).values(rows_to_upsert)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["symbol", "timeframe", "timestamp"],
                        set_={
                            "open": stmt.excluded.open,
                            "high": stmt.excluded.high,
                            "low": stmt.excluded.low,
                            "close": stmt.excluded.close,
                            "volume": stmt.excluded.volume,
                        },
                    )
                    await session.execute(stmt)
                    await session.commit()
                    logger.debug("Cached %d Naver candles", len(rows_to_upsert))
                except Exception as cache_err:
                    logger.warning("Failed to cache Naver candles", error=str(cache_err))
        except Exception as naver_err:
            logger.warning("Naver OHLCV fallback failed", symbol=request.symbol, error=str(naver_err))

    # Apply limit if specified
    if request.limit is not None and len(response) > request.limit:
        response = response[-request.limit:]

    logger.info(
        "Historical data fetched via API",
        symbol=request.symbol,
        count=len(response)
    )

    return response


@router.get(
    "/quotes",
    response_model=dict[str, QuoteResponse],
    summary="Get multiple quotes",
    description="Get current quotes for multiple symbols"
)
async def get_multiple_quotes(
    symbols: List[str] = Query(..., description="List of 6-digit stock codes"),
    use_cache: bool = Query(True, description="Use cached data if available"),
    use_case: FetchMarketDataUseCase = Depends(get_fetch_market_data_use_case)
):
    """
    Get quotes for multiple symbols
    
    Args:
        symbols: List of stock codes
        use_cache: Whether to use cached data
        use_case: Market data use case
    
    Returns:
        Dictionary mapping symbol to quote
    
    Raises:
        400: Invalid symbols
        503: Market data service unavailable
    """
    # Validate symbols
    for symbol in symbols:
        if len(symbol) != 6 or not symbol.isdigit():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"\uc798\ubabb\ub41c \uc885\ubaa9 \ucf54\ub4dc: {symbol}\uc740(\ub294) 6\uc790\ub9ac \uc22b\uc790\uc5ec\uc57c \ud569\ub2c8\ub2e4"
            )

    # Limit number of symbols
    if len(symbols) > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="\ucd5c\ub300 50\uac1c \uc885\ubaa9\ub9cc \ud5c8\uc6a9\ub429\ub2c8\ub2e4"
        )

    # Fetch quotes
    quotes = await use_case.get_multiple_quotes(symbols, use_cache)

    # Convert to response
    response = {
        symbol: QuoteResponse(
            symbol=quote.symbol,
            timestamp=quote.timestamp,
            bid_price=quote.bid_price,
            bid_size=quote.bid_size,
            ask_price=quote.ask_price,
            ask_size=quote.ask_size,
            last_price=quote.last_price,
            last_size=quote.last_size
        )
        for symbol, quote in quotes.items()
    }

    logger.info("Multiple quotes fetched via API", count=len(response))

    return response
