"""
LS Securities (LS증권) API Router
====================================

Exposes LS증권 OpenAPI TR functions through the backend REST API.
All endpoints require READ authentication scope (except trading which requires TRADE).

Modules:
- /ls/market     — 주식 시세 (t1101~t9945)
- /ls/chart      — 주식 차트 (t1665, t8410~t8453)
- /ls/ranking    — 상위종목/검색 (t1441~t1866)
- /ls/invest     — 기업정보/재무 (t3102~t8428)
- /ls/industry   — 업종 시세/차트 (t1514~t8419)
- /ls/etc        — 공매도, 뉴스, ELW, ETF, 테마 (t1403~t8425)
- /ls/overseas   — 해외주식 (g3101A~g3204)
- /ls/futures    — 선물/옵션 (t2101~t9944)
- /ls/overseas-futures — 해외선물 (o3101~o3139)
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade
from app.api.dependencies import get_ls_client
from shared.clients.ls.client import LSAPIClient

logger = get_logger(__name__)

_LS_PLATFORM_ERROR_KEYWORDS = ("유효하지 않은 TR", "GW라우팅", "IGW")


class SafeLSRoute(APIRoute):
    """Custom route class that catches LS platform errors and returns [] instead of 500."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def wrapped_handler(request: Request):
            try:
                return await original(request)
            except Exception as exc:
                msg = str(exc)
                if any(k in msg for k in _LS_PLATFORM_ERROR_KEYWORDS):
                    logger.warning("LS API unavailable: %s — returning empty", msg[:120])
                    return JSONResponse(content=[])
                raise

        return wrapped_handler


router = APIRouter(prefix="/ls", tags=["LS Securities API"], route_class=SafeLSRoute)


# ======================================================================
# Helper: ensure client is connected before each request
# ======================================================================

async def _ensure_connected(client: LSAPIClient) -> LSAPIClient:
    """Lazy-connect: connects the client if not already connected."""
    if client._client is None or client._client.is_closed:
        await client.connect()
    return client


async def _safe_ls_call(coro) -> Any:
    """Call an LS API function and return empty data on LS platform errors (e.g. invalid TR CD)."""
    try:
        return await coro
    except Exception as exc:
        err_msg = str(exc)
        # LS API platform errors (invalid TR, GW routing errors, etc.)
        if any(k in err_msg for k in ("유효하지 않은 TR", "GW라우팅", "IGW")):
            logger.warning("LS API unavailable: %s — returning empty", err_msg[:120])
            return []
        raise


# ======================================================================
#  /ls/market — 주식 시세  (stock_market.py)
# ======================================================================

@router.get(
    "/market/orderbook/{symbol}",
    summary="LS t1101 주식현재가호가",
    dependencies=[Depends(RequireRead())],
)
async def ls_orderbook(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1101_orderbook
    c = await _ensure_connected(client)
    return await t1101_orderbook(c, symbol)


@router.get(
    "/market/price/{symbol}",
    summary="LS t1102 주식현재가(시세)",
    dependencies=[Depends(RequireRead())],
)
async def ls_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1102_price
    c = await _ensure_connected(client)
    return await t1102_price(c, symbol)


@router.get(
    "/market/memo/{symbol}",
    summary="LS t1104 주식시세메모",
    dependencies=[Depends(RequireRead())],
)
async def ls_memo(symbol: str, nrec: int = 10, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1104_memo
    c = await _ensure_connected(client)
    return await t1104_memo(c, symbol, nrec)


@router.get(
    "/market/pivot/{symbol}",
    summary="LS t1105 피봇/디마크/전환점",
    dependencies=[Depends(RequireRead())],
)
async def ls_pivot(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1105_pivot
    c = await _ensure_connected(client)
    return await t1105_pivot(c, symbol)


@router.get(
    "/market/after-hours-volume/{symbol}",
    summary="LS t1109 시간외체결량",
    dependencies=[Depends(RequireRead())],
)
async def ls_after_hours_volume(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1109_after_hours_volume
    c = await _ensure_connected(client)
    return await t1109_after_hours_volume(c, symbol)


@router.get(
    "/market/time-trade/{symbol}",
    summary="LS t1301 시간대별체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_time_trade(
    symbol: str, cts_time: str = "", cnt: int = 20,
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1301_time_trade
    c = await _ensure_connected(client)
    return await t1301_time_trade(c, symbol, cts_time=cts_time)


@router.get(
    "/market/minute/{symbol}",
    summary="LS t1302 분별체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_minute_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1302_minute_price
    c = await _ensure_connected(client)
    return await t1302_minute_price(c, symbol)


@router.get(
    "/market/period/{symbol}",
    summary="LS t1305 기간별시세",
    dependencies=[Depends(RequireRead())],
)
async def ls_period_price(
    symbol: str,
    from_date: str = Query("", description="YYYYMMDD"),
    to_date: str = Query("", description="YYYYMMDD"),
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1305_period_price
    c = await _ensure_connected(client)
    return await t1305_period_price(c, symbol, from_date=from_date, to_date=to_date)


@router.get(
    "/market/trade-chart/{symbol}",
    summary="LS t1308 체결강도추이",
    dependencies=[Depends(RequireRead())],
)
async def ls_trade_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1308_trade_chart
    c = await _ensure_connected(client)
    return await t1308_trade_chart(c, symbol)


@router.get(
    "/market/daily-tick/{symbol}",
    summary="LS t1310 일별거래량",
    dependencies=[Depends(RequireRead())],
)
async def ls_daily_tick(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1310_daily_tick
    c = await _ensure_connected(client)
    return await t1310_daily_tick(c, symbol)


@router.get(
    "/market/managed-stocks",
    summary="LS t1404 관리종목",
    dependencies=[Depends(RequireRead())],
)
async def ls_managed_stocks(
    gubun: str = "0", jongchk: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1404_managed_stocks
    c = await _ensure_connected(client)
    return await t1404_managed_stocks(c, gubun=gubun, jongchk=jongchk)


@router.get(
    "/market/warning-stocks",
    summary="LS t1405 투자경고/위험",
    dependencies=[Depends(RequireRead())],
)
async def ls_warning_stocks(
    gubun: str = "0", jongchk: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1405_warning_stocks
    c = await _ensure_connected(client)
    return await t1405_warning_stocks(c, gubun=gubun, jongchk=jongchk)


@router.get(
    "/market/low-liquidity",
    summary="LS t1410 저유동성",
    dependencies=[Depends(RequireRead())],
)
async def ls_low_liquidity(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1410_low_liquidity
    c = await _ensure_connected(client)
    return await t1410_low_liquidity(c, gubun=gubun)


@router.get(
    "/market/limit-prices",
    summary="LS t1422 상/하한가",
    dependencies=[Depends(RequireRead())],
)
async def ls_limit_prices(
    gubun: str = "0", jc_num: int = 0, client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1422_limit_prices
    c = await _ensure_connected(client)
    return await t1422_limit_prices(c, gubun=gubun, jc_num=jc_num)


@router.get(
    "/market/near-limit",
    summary="LS t1427 상/하한가근접",
    dependencies=[Depends(RequireRead())],
)
async def ls_near_limit(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1427_near_limit
    c = await _ensure_connected(client)
    return await t1427_near_limit(c, gubun=gubun)


@router.get(
    "/market/volume-surge",
    summary="LS t1442 거래량급증",
    dependencies=[Depends(RequireRead())],
)
async def ls_volume_surge(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1442_volume_surge
    c = await _ensure_connected(client)
    return await t1442_volume_surge(c, gubun=gubun)


@router.get(
    "/market/price-band/{symbol}",
    summary="LS t1449 가격대별매매비중",
    dependencies=[Depends(RequireRead())],
)
async def ls_price_band(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1449_price_band_ratio
    c = await _ensure_connected(client)
    return await t1449_price_band_ratio(c, symbol)


@router.get(
    "/market/after-hours-single/{symbol}",
    summary="LS t1471 시간외단일가",
    dependencies=[Depends(RequireRead())],
)
async def ls_after_hours_single(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1471_after_hours_single
    c = await _ensure_connected(client)
    return await t1471_after_hours_single(c, symbol)


@router.get(
    "/market/after-hours-expected/{symbol}",
    summary="LS t1475 시간외예상체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_after_hours_expected(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1475_after_hours_expected
    c = await _ensure_connected(client)
    return await t1475_after_hours_expected(c, symbol)


@router.get(
    "/market/foreign-inst/{symbol}",
    summary="LS t1486 외인/기관별 종목매매동향",
    dependencies=[Depends(RequireRead())],
)
async def ls_foreign_inst(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t1486_foreign_inst_by_stock
    c = await _ensure_connected(client)
    return await t1486_foreign_inst_by_stock(c, symbol)


@router.get(
    "/market/expected-volume",
    summary="LS t1488 예상체결잔량",
    dependencies=[Depends(RequireRead())],
)
async def ls_expected_volume(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t1488_expected_volume
    c = await _ensure_connected(client)
    return await t1488_expected_volume(c, gubun=gubun)


@router.get(
    "/market/multi-time",
    summary="LS t8407 복수종목시간대별체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_multi_stock_time(
    symbol: str = Query("", description="쉼표 구분 종목코드"),
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_market import t8407_multi_stock_time
    c = await _ensure_connected(client)
    return await t8407_multi_stock_time(c, symbol)


@router.get(
    "/market/current/{symbol}",
    summary="LS t8450 주식현재가조회",
    dependencies=[Depends(RequireRead())],
)
async def ls_stock_current(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t8450_stock_current
    c = await _ensure_connected(client)
    return await t8450_stock_current(c, symbol)


@router.get(
    "/market/trade-detail/{symbol}",
    summary="LS t8454 시간대체결상세",
    dependencies=[Depends(RequireRead())],
)
async def ls_trade_detail(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t8454_time_trade_detail
    c = await _ensure_connected(client)
    return await t8454_time_trade_detail(c, symbol)


@router.get(
    "/market/index-stocks/{index_code}",
    summary="LS t9945 지수구성종목",
    dependencies=[Depends(RequireRead())],
)
async def ls_index_stocks(index_code: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_market import t9945_index_stocks
    c = await _ensure_connected(client)
    return await t9945_index_stocks(c, index_code)


# ======================================================================
#  /ls/chart — 주식 차트  (stock_chart.py)
# ======================================================================

@router.get(
    "/chart/investor-trade",
    summary="LS t1665 투자자매매종합",
    dependencies=[Depends(RequireRead())],
)
async def ls_investor_trade_chart(
    market: str = "1", upcode: str = "001",
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t1665_investor_trade_chart
    c = await _ensure_connected(client)
    return await t1665_investor_trade_chart(c, market=market, upcode=upcode, from_date=from_date, to_date=to_date)


@router.get(
    "/chart/stock/{symbol}",
    summary="LS t8410 주식차트(일주월)",
    dependencies=[Depends(RequireRead())],
)
async def ls_stock_chart(
    symbol: str,
    gubun: str = Query("2", description="2:일, 3:주, 4:월"),
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8410_stock_chart
    c = await _ensure_connected(client)
    all_records = []
    cts_date = ""
    for _ in range(50):
        result = await t8410_stock_chart(
            c, symbol, gubun=gubun, qrycnt=2000,
            sdate=from_date, edate=to_date or "99999999",
            cts_date=cts_date,
        )
        records = result.get("t8410OutBlock1", [])
        if isinstance(records, dict):
            records = [records]
        if records:
            all_records.extend(records)
        header = result.get("t8410OutBlock", {})
        next_cts = header.get("cts_date", "") if isinstance(header, dict) else ""
        if not next_cts:
            break
        cts_date = next_cts
    return all_records


@router.get(
    "/chart/tick/{symbol}",
    summary="LS t8411 주식틱차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_tick_chart(
    symbol: str, ncnt: int = 1,
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8411_stock_tick_chart
    c = await _ensure_connected(client)
    return await t8411_stock_tick_chart(c, symbol, ncnt=ncnt, sdate=from_date, edate=to_date or "99999999")


@router.get(
    "/chart/minute/{symbol}",
    summary="LS t8412 주식분봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_minute_chart(
    symbol: str, ncnt: int = 1,
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8412_stock_minute_chart
    c = await _ensure_connected(client)
    return await t8412_stock_minute_chart(c, symbol, ncnt=ncnt, sdate=from_date, edate=to_date or "99999999")


@router.get(
    "/chart/wm/{symbol}",
    summary="LS t8413 주식차트(주/월)",
    dependencies=[Depends(RequireRead())],
)
async def ls_chart_wm(
    symbol: str,
    gubun: str = Query("3", description="3:주, 4:월"),
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8413_stock_chart_wm
    c = await _ensure_connected(client)
    return await t8413_stock_chart_wm(c, symbol, gubun=gubun, qrycnt=2000, sdate=from_date, edate=to_date or "99999999")


@router.get(
    "/chart/timeseries/{symbol}",
    summary="LS t8415 주식시계열",
    dependencies=[Depends(RequireRead())],
)
async def ls_timeseries(
    symbol: str,
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8415_price_timeseries
    c = await _ensure_connected(client)
    return await t8415_price_timeseries(c, symbol, qrycnt=2000, sdate=from_date, edate=to_date or "99999999")


@router.get(
    "/chart/intraday/{symbol}",
    summary="LS t8416 장중차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_intraday_chart(
    symbol: str, ncnt: int = 1,
    from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8416_intraday_chart
    c = await _ensure_connected(client)
    return await t8416_intraday_chart(c, symbol, ncnt=ncnt, from_date=from_date, to_date=to_date)


@router.get(
    "/chart/all-stock",
    summary="LS t8453 전종목차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_all_stock_chart(
    gubun: str = "0", from_date: str = "", to_date: str = "",
    client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_chart import t8453_all_stock_chart
    c = await _ensure_connected(client)
    return await t8453_all_stock_chart(c, gubun=gubun, from_date=from_date, to_date=to_date)


# ======================================================================
#  /ls/ranking — 상위종목/검색  (stock_ranking.py)
# ======================================================================

@router.get(
    "/ranking/price-change",
    summary="LS t1441 등락률순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_price_change_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1441_price_change_rank
    c = await _ensure_connected(client)
    return await t1441_price_change_rank(c, gubun=gubun)


@router.get(
    "/ranking/volume",
    summary="LS t1452 거래량순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_volume_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1452_volume_rank
    c = await _ensure_connected(client)
    return await t1452_volume_rank(c, gubun=gubun)


@router.get(
    "/ranking/amount",
    summary="LS t1463 거래대금순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_amount_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1463_amount_rank
    c = await _ensure_connected(client)
    return await t1463_amount_rank(c, gubun=gubun)


@router.get(
    "/ranking/change-ratio",
    summary="LS t1466 등락비율순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_change_ratio_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1466_change_ratio_rank
    c = await _ensure_connected(client)
    return await t1466_change_ratio_rank(c, gubun=gubun)


@router.get(
    "/ranking/price-surge",
    summary="LS t1481 급등주",
    dependencies=[Depends(RequireRead())],
)
async def ls_price_surge(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1481_price_surge
    c = await _ensure_connected(client)
    return await t1481_price_surge(c, gubun=gubun)


@router.get(
    "/ranking/price-drop",
    summary="LS t1482 급락주",
    dependencies=[Depends(RequireRead())],
)
async def ls_price_drop(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1482_price_drop
    c = await _ensure_connected(client)
    return await t1482_price_drop(c, gubun=gubun)


@router.get(
    "/ranking/expected-volume",
    summary="LS t1489 예상체결량순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_expected_volume_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1489_expected_volume_rank
    c = await _ensure_connected(client)
    return await t1489_expected_volume_rank(c, gubun=gubun)


@router.get(
    "/ranking/tick-count",
    summary="LS t1491 틱카운트순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_tick_cnt_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1491_tick_cnt_rank
    c = await _ensure_connected(client)
    return await t1491_tick_cnt_rank(c, gubun=gubun)


@router.get(
    "/ranking/jiga",
    summary="LS t1492 시가총액순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_jiga_rank(
    gubun: str = "0", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1492_jiga_rank
    c = await _ensure_connected(client)
    return await t1492_jiga_rank(c, gubun=gubun)


@router.get(
    "/ranking/theme-group",
    summary="LS t1809 테마그룹",
    dependencies=[Depends(RequireRead())],
)
async def ls_theme_group(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_ranking import t1809_theme_group
    c = await _ensure_connected(client)
    return await t1809_theme_group(c)


@router.get(
    "/ranking/theme-search/{keyword}",
    summary="LS t1825 테마검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_theme_search(keyword: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_ranking import t1825_theme_search
    c = await _ensure_connected(client)
    return await t1825_theme_search(c, keyword)


@router.get(
    "/ranking/group-list",
    summary="LS t1826 그룹목록",
    dependencies=[Depends(RequireRead())],
)
async def ls_group_list(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_ranking import t1826_group_list
    c = await _ensure_connected(client)
    return await t1826_group_list(c)


@router.get(
    "/ranking/stock-search/{keyword}",
    summary="LS t1833 종목검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_stock_search(keyword: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_ranking import t1833_stock_search
    c = await _ensure_connected(client)
    return await t1833_stock_search(c, keyword)


@router.get(
    "/ranking/condition-search",
    summary="LS t1857 조건검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_cond_search(
    condsn: str = "", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1857_cond_search
    c = await _ensure_connected(client)
    return await t1857_cond_search(c, condsn=condsn)


@router.get(
    "/ranking/condition-search-v2",
    summary="LS t1860 조건검색v2",
    dependencies=[Depends(RequireRead())],
)
async def ls_cond_search_v2(
    condsn: str = "", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.stock_ranking import t1860_cond_search_v2
    c = await _ensure_connected(client)
    return await t1860_cond_search_v2(c, condsn=condsn)


@router.get(
    "/ranking/condition-list",
    summary="LS t1866 조건검색목록",
    dependencies=[Depends(RequireRead())],
)
async def ls_cond_list(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_ranking import t1866_cond_search_list
    c = await _ensure_connected(client)
    return await t1866_cond_search_list(c)


# ======================================================================
#  /ls/invest — 기업정보/재무  (stock_invest.py)
# ======================================================================

@router.get(
    "/invest/financial/{symbol}",
    summary="LS t3102 재무",
    dependencies=[Depends(RequireRead())],
)
async def ls_financial(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3102_financial
    c = await _ensure_connected(client)
    return await t3102_financial(c, giession="0", shcode=symbol)


@router.get(
    "/invest/financial-ratio/{symbol}",
    summary="LS t3202 재무비율",
    dependencies=[Depends(RequireRead())],
)
async def ls_financial_ratio(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3202_financial_ratio
    c = await _ensure_connected(client)
    return await t3202_financial_ratio(c, symbol)


@router.get(
    "/invest/company/{symbol}",
    summary="LS t3320 기업정보",
    dependencies=[Depends(RequireRead())],
)
async def ls_company_info(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3320_company_info
    c = await _ensure_connected(client)
    return await t3320_company_info(c, symbol)


@router.get(
    "/invest/theme/{symbol}",
    summary="LS t3341 테마",
    dependencies=[Depends(RequireRead())],
)
async def ls_theme(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3341_theme
    c = await _ensure_connected(client)
    return await t3341_theme(c, symbol)


@router.get(
    "/invest/news/{symbol}",
    summary="LS t3401 뉴스",
    dependencies=[Depends(RequireRead())],
)
async def ls_news(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3401_news
    c = await _ensure_connected(client)
    return await t3401_news(c, symbol)


@router.get(
    "/invest/consensus/{symbol}",
    summary="LS t3518 컨센서스",
    dependencies=[Depends(RequireRead())],
)
async def ls_consensus(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t3518_consensus
    c = await _ensure_connected(client)
    return await t3518_consensus(c, symbol)


@router.get(
    "/invest/credit/{symbol}",
    summary="LS t8428 신용잔고",
    dependencies=[Depends(RequireRead())],
)
async def ls_credit_balance(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_invest import t8428_credit_balance
    c = await _ensure_connected(client)
    return await t8428_credit_balance(c, symbol)


# ======================================================================
#  /ls/industry — 업종 시세/차트  (industry.py)
# ======================================================================

@router.get(
    "/industry/price/{upcode}",
    summary="LS t1514 업종현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_price(upcode: str, gubun: str = "1", client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t1514_industry_price
    c = await _ensure_connected(client)
    return await t1514_industry_price(c, upcode, gubun=gubun)


@router.get(
    "/industry/master",
    summary="LS t8424 전체업종마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_master(gubun1: str = "0", client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t8424_industry_master
    c = await _ensure_connected(client)
    return await t8424_industry_master(c, gubun1=gubun1)


@router.get(
    "/industry/time/{upcode}",
    summary="LS t1485 업종시간별",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_time(upcode: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t1485_industry_time
    c = await _ensure_connected(client)
    return await t1485_industry_time(c, upcode)


@router.get(
    "/industry/list",
    summary="LS t1511 업종목록",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_list(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t1511_industry_list
    c = await _ensure_connected(client)
    return await t1511_industry_list(c)


@router.get(
    "/industry/compare",
    summary="LS t1516 업종비교",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_compare(
    upcode: str = "001", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.industry import t1516_industry_compare
    c = await _ensure_connected(client)
    return await t1516_industry_compare(c, upcode=upcode)


@router.get(
    "/industry/chart-invest/{upcode}",
    summary="LS t4203 업종차트투자자",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_chart_invest(upcode: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t4203_industry_chart_invest
    c = await _ensure_connected(client)
    return await t4203_industry_chart_invest(c, upcode)


@router.get(
    "/industry/tick-chart/{upcode}",
    summary="LS t8417 업종틱차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_tick_chart(upcode: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t8417_industry_tick_chart
    c = await _ensure_connected(client)
    return await t8417_industry_tick_chart(c, upcode)


@router.get(
    "/industry/minute-chart/{upcode}",
    summary="LS t8418 업종분봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_minute_chart(upcode: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t8418_industry_minute_chart
    c = await _ensure_connected(client)
    return await t8418_industry_minute_chart(c, upcode)


@router.get(
    "/industry/daily-chart/{upcode}",
    summary="LS t8419 업종일봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_industry_daily_chart(upcode: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.industry import t8419_industry_daily_chart
    c = await _ensure_connected(client)
    return await t8419_industry_daily_chart(c, upcode)


# ======================================================================
#  /ls/etc — 공매도, 뉴스, ELW, ETF, 테마/섹터  (stock_etc.py)
# ======================================================================

@router.get(
    "/etc/short-sell/{symbol}",
    summary="LS t1403 공매도",
    dependencies=[Depends(RequireRead())],
)
async def ls_short_sell(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1403_short_sell
    c = await _ensure_connected(client)
    return await t1403_short_sell(c, symbol)


@router.get(
    "/etc/broker-trade/{symbol}",
    summary="LS t1764 증권사별매매동향",
    dependencies=[Depends(RequireRead())],
)
async def ls_broker_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1764_broker_trade
    c = await _ensure_connected(client)
    return await _safe_ls_call(t1764_broker_trade(c, symbol))


@router.get(
    "/etc/news",
    summary="LS CLNAQ00100 뉴스목록",
    dependencies=[Depends(RequireRead())],
)
async def ls_news_list(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import CLNAQ00100_news_list
    c = await _ensure_connected(client)
    return await CLNAQ00100_news_list(c)


@router.get(
    "/etc/stock-master",
    summary="LS t8436 종목마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_stock_master(gubun: str = "0", client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t8436_stock_master
    c = await _ensure_connected(client)
    return await t8436_stock_master(c, gubun=gubun)


# -- ELW --

@router.get(
    "/etc/elw/current/{symbol}",
    summary="LS t1950 ELW현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_current(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1950_elw_current
    c = await _ensure_connected(client)
    return await t1950_elw_current(c, symbol)


@router.get(
    "/etc/elw/orderbook/{symbol}",
    summary="LS t1951 ELW호가",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_orderbook(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1951_elw_orderbook
    c = await _ensure_connected(client)
    return await t1951_elw_orderbook(c, symbol)


@router.get(
    "/etc/elw/time-trade/{symbol}",
    summary="LS t1954 ELW시간대체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_time_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1954_elw_time_trade
    c = await _ensure_connected(client)
    return await t1954_elw_time_trade(c, symbol)


@router.get(
    "/etc/elw/invest-info/{symbol}",
    summary="LS t1958 ELW투자정보",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_invest_info(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1958_elw_invest_info
    c = await _ensure_connected(client)
    return await t1958_elw_invest_info(c, symbol)


@router.get(
    "/etc/elw/lp-orderbook/{symbol}",
    summary="LS t1959 ELW LP호가",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_lp_orderbook(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1959_elw_lp_orderbook
    c = await _ensure_connected(client)
    return await t1959_elw_lp_orderbook(c, symbol)


@router.get(
    "/etc/elw/sensitivity/{symbol}",
    summary="LS t1960 ELW민감도",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_sensitivity(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1960_elw_sensitivity
    c = await _ensure_connected(client)
    return await t1960_elw_sensitivity(c, symbol)


@router.get(
    "/etc/elw/compare/{symbol}",
    summary="LS t1961 ELW비교",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_compare(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1961_elw_compare
    c = await _ensure_connected(client)
    return await t1961_elw_compare(c, symbol)


@router.get(
    "/etc/elw/search",
    summary="LS t1964 ELW검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_search(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1964_elw_search
    c = await _ensure_connected(client)
    return await t1964_elw_search(c)


@router.get(
    "/etc/elw/volume-rank",
    summary="LS t1966 ELW거래량순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_volume_rank(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1966_elw_volume_rank
    c = await _ensure_connected(client)
    return await t1966_elw_volume_rank(c)


@router.get(
    "/etc/elw/portfolio-lp/{symbol}",
    summary="LS t1971 ELW포트폴리오LP",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_portfolio_lp(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1971_elw_portfolio_lp
    c = await _ensure_connected(client)
    return await t1971_elw_portfolio_lp(c, symbol)


@router.get(
    "/etc/elw/master",
    summary="LS t9941 ELW마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t9941_elw_master
    c = await _ensure_connected(client)
    return await t9941_elw_master(c)


@router.get(
    "/etc/elw/underlying",
    summary="LS t9942 ELW기초자산",
    dependencies=[Depends(RequireRead())],
)
async def ls_elw_underlying(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t9942_elw_underlying
    c = await _ensure_connected(client)
    return await t9942_elw_underlying(c)


# -- ETF --

@router.get(
    "/etc/etf/current/{symbol}",
    summary="LS t1901 ETF현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_etf_current(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1901_etf_current
    c = await _ensure_connected(client)
    return await t1901_etf_current(c, symbol)


@router.get(
    "/etc/etf/time-trade/{symbol}",
    summary="LS t1902 ETF시간대체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_etf_time_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1902_etf_time_trade
    c = await _ensure_connected(client)
    return await t1902_etf_time_trade(c, symbol)


@router.get(
    "/etc/etf/nav/{symbol}",
    summary="LS t1903 ETF NAV",
    dependencies=[Depends(RequireRead())],
)
async def ls_etf_nav(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1903_etf_nav
    c = await _ensure_connected(client)
    return await t1903_etf_nav(c, symbol)


@router.get(
    "/etc/etf/components/{symbol}",
    summary="LS t1904 ETF구성종목",
    dependencies=[Depends(RequireRead())],
)
async def ls_etf_components(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1904_etf_components
    c = await _ensure_connected(client)
    return await t1904_etf_components(c, symbol)


@router.get(
    "/etc/etf/tracking-error/{symbol}",
    summary="LS t1906 ETF추적오차",
    dependencies=[Depends(RequireRead())],
)
async def ls_etf_tracking_error(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1906_etf_tracking_error
    c = await _ensure_connected(client)
    return await t1906_etf_tracking_error(c, symbol)


# -- Sector --

@router.get(
    "/etc/sector/list",
    summary="LS t1531 테마/섹터목록",
    dependencies=[Depends(RequireRead())],
)
async def ls_sector_list(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1531_sector_list
    c = await _ensure_connected(client)
    return await t1531_sector_list(c)


@router.get(
    "/etc/sector/stocks/{sector_code}",
    summary="LS t1532 섹터종목",
    dependencies=[Depends(RequireRead())],
)
async def ls_sector_stocks(sector_code: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1532_sector_stocks
    c = await _ensure_connected(client)
    return await t1532_sector_stocks(c, sector_code)


@router.get(
    "/etc/sector/price/{sector_code}",
    summary="LS t1533 섹터시세",
    dependencies=[Depends(RequireRead())],
)
async def ls_sector_price(sector_code: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t1533_sector_price
    c = await _ensure_connected(client)
    return await t1533_sector_price(c, sector_code)


@router.get(
    "/etc/sector/master",
    summary="LS t8425 섹터마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_sector_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.stock_etc import t8425_sector_master
    c = await _ensure_connected(client)
    return await t8425_sector_master(c)


# ======================================================================
#  /ls/overseas — 해외주식  (overseas_stock.py)
# ======================================================================

@router.get(
    "/overseas/price/{symbol}",
    summary="LS g3101A 해외주식현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_price(
    symbol: str, excd: str = "", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.overseas_stock import g3101A_overseas_stock_price
    c = await _ensure_connected(client)
    return await g3101A_overseas_stock_price(c, symbol, excd=excd)


@router.get(
    "/overseas/search",
    summary="LS g3105 해외주식조건검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_search(
    gubun: str = "0", natcode: str = "", client: LSAPIClient = Depends(get_ls_client),
):
    from shared.clients.ls.functions.overseas_stock import g3105_overseas_stock_search
    c = await _ensure_connected(client)
    return await g3105_overseas_stock_search(c, gubun=gubun, natcode=natcode)


@router.get(
    "/overseas/master/{symbol}",
    summary="LS g3190 해외주식마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_master(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_stock import g3190_overseas_stock_master
    c = await _ensure_connected(client)
    return await g3190_overseas_stock_master(c, symbol)


@router.get(
    "/overseas/tick-chart/{symbol}",
    summary="LS g3103 해외주식틱차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_tick_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_stock import g3103_overseas_stock_tick_chart
    c = await _ensure_connected(client)
    return await g3103_overseas_stock_tick_chart(c, symbol)


@router.get(
    "/overseas/minute-chart/{symbol}",
    summary="LS g3202 해외주식분봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_minute_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_stock import g3202_overseas_stock_minute_chart
    c = await _ensure_connected(client)
    return await g3202_overseas_stock_minute_chart(c, symbol)


@router.get(
    "/overseas/daily-chart/{symbol}",
    summary="LS g3203 해외주식일봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_daily_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_stock import g3203_overseas_stock_daily_chart
    c = await _ensure_connected(client)
    return await g3203_overseas_stock_daily_chart(c, symbol)


@router.get(
    "/overseas/adjusted-chart/{symbol}",
    summary="LS g3204 해외주식수정차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_adjusted_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_stock import g3204_overseas_stock_adjusted_chart
    c = await _ensure_connected(client)
    return await g3204_overseas_stock_adjusted_chart(c, symbol)


# ======================================================================
#  /ls/futures — 국내 선물/옵션  (futureoption.py)
# ======================================================================

@router.get(
    "/futures/price/{symbol}",
    summary="LS t2101 선물현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2101_future_price
    c = await _ensure_connected(client)
    return await t2101_future_price(c, symbol)


@router.get(
    "/futures/orderbook/{symbol}",
    summary="LS t2105 선물호가",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_orderbook(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2105_future_orderbook
    c = await _ensure_connected(client)
    return await t2105_future_orderbook(c, symbol)


@router.get(
    "/futures/option-price/{symbol}",
    summary="LS t2106 옵션현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2106_option_price
    c = await _ensure_connected(client)
    return await t2106_option_price(c, symbol)


@router.get(
    "/futures/time-trade/{symbol}",
    summary="LS t2301 선물시간대체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_time_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2301_future_time_trade
    c = await _ensure_connected(client)
    return await t2301_future_time_trade(c, symbol)


@router.get(
    "/futures/spread/{symbol}",
    summary="LS t2302 선물스프레드",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_spread(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2302_future_spread
    c = await _ensure_connected(client)
    return await t2302_future_spread(c, symbol)


@router.get(
    "/futures/option-volume-rank",
    summary="LS t2405 옵션거래량순위",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_volume_rank(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2405_option_volume_rank
    c = await _ensure_connected(client)
    return await t2405_option_volume_rank(c)


@router.get(
    "/futures/option-theory/{symbol}",
    summary="LS t2801 옵션이론가",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_theory(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2801_option_theory
    c = await _ensure_connected(client)
    return await t2801_option_theory(c, symbol)


@router.get(
    "/futures/option-spread/{symbol}",
    summary="LS t2802 옵션스프레드",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_spread(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2802_option_spread
    c = await _ensure_connected(client)
    return await t2802_option_spread(c, symbol)


@router.get(
    "/futures/option-oi",
    summary="LS t2810 옵션미결제약정",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_oi(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2810_option_oi
    c = await _ensure_connected(client)
    return await t2810_option_oi(c)


@router.get(
    "/futures/option-greeks/{symbol}",
    summary="LS t2813 옵션그리스",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_greeks(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2813_option_greeks
    c = await _ensure_connected(client)
    return await t2813_option_greeks(c, symbol)


@router.get(
    "/futures/option-matrix",
    summary="LS t2830 옵션행사가별현황",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_matrix(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2830_option_matrix
    c = await _ensure_connected(client)
    return await _safe_ls_call(t2830_option_matrix(c))


@router.get(
    "/futures/option-callput",
    summary="LS t2835 콜풋비율",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_callput(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2835_option_callput
    c = await _ensure_connected(client)
    return await t2835_option_callput(c)


@router.get(
    "/futures/minute/{symbol}",
    summary="LS t8401 선물분단위",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_minute(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8401_future_minute
    c = await _ensure_connected(client)
    return await t8401_future_minute(c, symbol)


@router.get(
    "/futures/master",
    summary="LS t8432 선물마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8432_future_master
    c = await _ensure_connected(client)
    return await t8432_future_master(c)


@router.get(
    "/futures/option-master",
    summary="LS t8433 옵션마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8433_option_master
    c = await _ensure_connected(client)
    return await t8433_option_master(c)


@router.get(
    "/futures/mini-future-master",
    summary="LS t8434 미니선물마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_mini_future_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8434_mini_future_master
    c = await _ensure_connected(client)
    return await t8434_mini_future_master(c)


@router.get(
    "/futures/stock-future-master",
    summary="LS t8435 주식선물마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_stock_future_master(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8435_stock_future_master
    c = await _ensure_connected(client)
    return await t8435_stock_future_master(c)


@router.get(
    "/futures/codes",
    summary="LS t9943 선물옵션종목코드",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_option_codes(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t9943_future_option_codes
    c = await _ensure_connected(client)
    return await t9943_future_option_codes(c)


@router.get(
    "/futures/commodity-codes",
    summary="LS t9944 상품선물코드",
    dependencies=[Depends(RequireRead())],
)
async def ls_commodity_future_codes(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t9944_commodity_future_codes
    c = await _ensure_connected(client)
    return await t9944_commodity_future_codes(c)


@router.get(
    "/futures/investor",
    summary="LS t2541 선물투자자별",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_investor(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2541_future_investor
    c = await _ensure_connected(client)
    return await t2541_future_investor(c)


@router.get(
    "/futures/investor-time",
    summary="LS t2545 선물투자자시간대별",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_investor_time(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2545_future_investor_time
    c = await _ensure_connected(client)
    return await t2545_future_investor_time(c)


@router.get(
    "/futures/daily-chart/{symbol}",
    summary="LS t2209 선물일봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_daily_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t2209_future_daily_chart
    c = await _ensure_connected(client)
    return await t2209_future_daily_chart(c, symbol)


@router.get(
    "/futures/tick-chart/{symbol}",
    summary="LS t8414 선물틱차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_tick_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8414_future_tick_chart
    c = await _ensure_connected(client)
    return await t8414_future_tick_chart(c, symbol)


@router.get(
    "/futures/minute-chart/{symbol}",
    summary="LS t8415 선물분봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_minute_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8415_future_minute_chart
    c = await _ensure_connected(client)
    return await t8415_future_minute_chart(c, symbol)


@router.get(
    "/futures/daily-chart-v2/{symbol}",
    summary="LS t8416 선물일봉차트v2",
    dependencies=[Depends(RequireRead())],
)
async def ls_future_daily_chart_v2(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8416_future_daily_chart_v2
    c = await _ensure_connected(client)
    return await t8416_future_daily_chart_v2(c, symbol)


@router.get(
    "/futures/option-sensitivity-chart",
    summary="LS t8429 옵션민감도체결차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_option_sensitivity_chart(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import t8429_option_sensitivity_chart
    c = await _ensure_connected(client)
    return await t8429_option_sensitivity_chart(c)


@router.get(
    "/futures/market-time",
    summary="LS MMDAQ91200 시장시간",
    dependencies=[Depends(RequireRead())],
)
async def ls_market_time(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.futureoption import MMDAQ91200_market_time
    c = await _ensure_connected(client)
    return await MMDAQ91200_market_time(c)


# ======================================================================
#  /ls/overseas-futures — 해외선물  (overseas_future.py)
# ======================================================================

@router.get(
    "/overseas-futures/master/{symbol}",
    summary="LS o3101 해외선물마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_master(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3101_overseas_future_master
    c = await _ensure_connected(client)
    return await o3101_overseas_future_master(c, symbol)


@router.get(
    "/overseas-futures/price/{symbol}",
    summary="LS o3105 해외선물현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3105_overseas_future_price
    c = await _ensure_connected(client)
    return await o3105_overseas_future_price(c, symbol)


@router.get(
    "/overseas-futures/orderbook/{symbol}",
    summary="LS o3106 해외선물호가",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_orderbook(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3106_overseas_future_orderbook
    c = await _ensure_connected(client)
    return await o3106_overseas_future_orderbook(c, symbol)


@router.get(
    "/overseas-futures/trade/{symbol}",
    summary="LS o3107 해외선물체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3107_overseas_future_trade
    c = await _ensure_connected(client)
    return await o3107_overseas_future_trade(c, symbol)


@router.get(
    "/overseas-futures/daily/{symbol}",
    summary="LS o3109 해외선물일별",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_daily(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3109_overseas_future_daily
    c = await _ensure_connected(client)
    return await o3109_overseas_future_daily(c, symbol)


@router.get(
    "/overseas-futures/time-trade/{symbol}",
    summary="LS o3111 해외선물시간대체결",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_time_trade(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3111_overseas_future_time_trade
    c = await _ensure_connected(client)
    return await o3111_overseas_future_time_trade(c, symbol)


@router.get(
    "/overseas-futures/option-price/{symbol}",
    summary="LS o3114 해외옵션현재가",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_option_price(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3114_overseas_option_price
    c = await _ensure_connected(client)
    return await o3114_overseas_option_price(c, symbol)


@router.get(
    "/overseas-futures/option-daily/{symbol}",
    summary="LS o3116 해외옵션일별",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_option_daily(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3116_overseas_option_daily
    c = await _ensure_connected(client)
    return await o3116_overseas_option_daily(c, symbol)


@router.get(
    "/overseas-futures/summary",
    summary="LS o3121 해외선물종합",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_summary(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3121_overseas_future_summary
    c = await _ensure_connected(client)
    return await o3121_overseas_future_summary(c)


@router.get(
    "/overseas-futures/search",
    summary="LS o3123 해외선물검색",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_search(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3123_overseas_future_search
    c = await _ensure_connected(client)
    return await o3123_overseas_future_search(c)


@router.get(
    "/overseas-futures/option-master/{symbol}",
    summary="LS o3125 해외옵션마스터",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_option_master(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3125_overseas_option_master
    c = await _ensure_connected(client)
    return await o3125_overseas_option_master(c, symbol)


@router.get(
    "/overseas-futures/investor",
    summary="LS o3128 해외선물투자자별",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_investor(client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3128_overseas_future_investor
    c = await _ensure_connected(client)
    return await o3128_overseas_future_investor(c)


@router.get(
    "/overseas-futures/oi/{symbol}",
    summary="LS o3135 해외선물미결제약정",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_oi(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3135_overseas_future_oi
    c = await _ensure_connected(client)
    return await o3135_overseas_future_oi(c, symbol)


@router.get(
    "/overseas-futures/price-v2/{symbol}",
    summary="LS o3137 해외선물현재가v2",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_price_v2(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3137_overseas_future_price_v2
    c = await _ensure_connected(client)
    return await o3137_overseas_future_price_v2(c, symbol)


@router.get(
    "/overseas-futures/tick-chart/{symbol}",
    summary="LS o3103 해외선물틱차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_tick_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3103_overseas_future_tick_chart
    c = await _ensure_connected(client)
    return await o3103_overseas_future_tick_chart(c, symbol)


@router.get(
    "/overseas-futures/minute-chart/{symbol}",
    summary="LS o3108 해외선물분봉차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_minute_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3108_overseas_future_minute_chart
    c = await _ensure_connected(client)
    return await o3108_overseas_future_minute_chart(c, symbol)


@router.get(
    "/overseas-futures/dayweek-chart/{symbol}",
    summary="LS o3117 해외선물일주차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_dayweek_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3117_overseas_future_dayweek_chart
    c = await _ensure_connected(client)
    return await o3117_overseas_future_dayweek_chart(c, symbol)


@router.get(
    "/overseas-futures/spread-chart/{symbol}",
    summary="LS o3139 해외선물스프레드차트",
    dependencies=[Depends(RequireRead())],
)
async def ls_overseas_future_spread_chart(symbol: str, client: LSAPIClient = Depends(get_ls_client)):
    from shared.clients.ls.functions.overseas_future import o3139_overseas_future_spread_chart
    c = await _ensure_connected(client)
    return await o3139_overseas_future_spread_chart(c, symbol)
