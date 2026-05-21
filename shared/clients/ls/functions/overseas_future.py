"""
LS증권 OpenAPI - 해외 선물/옵션 (Overseas Futures & Options)
============================================================

/overseas-futureoption/market-data, /overseas-futureoption/chart 엔드포인트 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /overseas-futureoption/market-data  —  해외선물 시세
# ===================================================================
MARKET_PATH = "/overseas-futureoption/market-data"


async def o3101_overseas_future_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """해외선물 마스터 조회 (o3101).

    해외 거래소별 선물 종목코드, 종목명, 최소호가, 소수점 등 마스터 반환.

    Args:
        gubun: 거래소코드 (0:전체, 1:CME 등)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3101", MARKET_PATH, {"gubun": gubun})


async def o3105_overseas_future_price(
    client: LSAPIClient,
    symbol: str,
) -> Dict[str, Any]:
    """해외선물 현재가 조회 (o3105).

    Args:
        symbol: 심볼(종목코드)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3105", MARKET_PATH, {"symbol": symbol})


async def o3106_overseas_future_orderbook(
    client: LSAPIClient,
    symbol: str,
) -> Dict[str, Any]:
    """해외선물 호가 조회 (o3106).

    Args:
        symbol: 심볼(종목코드)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3106", MARKET_PATH, {"symbol": symbol})


async def o3107_overseas_future_trade(
    client: LSAPIClient,
    symbol: str,
    cts_seq: str = "",
) -> Dict[str, Any]:
    """해외선물 체결 조회 (o3107).

    Args:
        symbol: 심볼(종목코드)
        cts_seq: 연속키
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3107", MARKET_PATH, {
        "symbol": symbol,
        "cts_seq": cts_seq,
    })


async def o3109_overseas_future_daily(
    client: LSAPIClient,
    symbol: str,
    cnt: int = 100,
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외선물 일별 시세 (o3109).

    Args:
        symbol: 심볼(종목코드)
        cnt: 건수
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3109", MARKET_PATH, {
        "symbol": symbol,
        "cnt": cnt,
        "cts_date": cts_date,
    })


async def o3111_overseas_future_time_trade(
    client: LSAPIClient,
    symbol: str,
    ncnt: int = 1,
    cts_time: str = "",
) -> Dict[str, Any]:
    """해외선물 시간대별 체결 (o3111).

    Args:
        symbol: 심볼(종목코드)
        ncnt: 분범위
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3111", MARKET_PATH, {
        "symbol": symbol,
        "ncnt": ncnt,
        "cts_time": cts_time,
    })


async def o3114_overseas_option_price(
    client: LSAPIClient,
    symbol: str,
) -> Dict[str, Any]:
    """해외옵션 현재가 조회 (o3114).

    Args:
        symbol: 심볼(종목코드)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3114", MARKET_PATH, {"symbol": symbol})


async def o3116_overseas_option_daily(
    client: LSAPIClient,
    symbol: str,
    cnt: int = 100,
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외옵션 일별 시세 (o3116).

    Args:
        symbol: 심볼(종목코드)
        cnt: 건수
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3116", MARKET_PATH, {
        "symbol": symbol,
        "cnt": cnt,
        "cts_date": cts_date,
    })


async def o3121_overseas_future_summary(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """해외선물 종합 시세 (o3121).

    Args:
        gubun: 거래소 코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3121", MARKET_PATH, {"gubun": gubun})


async def o3123_overseas_future_search(
    client: LSAPIClient,
    gubun: str = "0",
    symbol: str = "",
) -> Dict[str, Any]:
    """해외선물 종목조회 (o3123).

    Args:
        gubun: 구분코드
        symbol: 종목코드 (검색 조건)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3123", MARKET_PATH, {
        "gubun": gubun,
        "symbol": symbol,
    })


async def o3125_overseas_option_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """해외옵션 마스터 조회 (o3125).

    Args:
        gubun: 거래소 코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3125", MARKET_PATH, {"gubun": gubun})


async def o3128_overseas_future_investor(
    client: LSAPIClient,
    symbol: str,
) -> Dict[str, Any]:
    """해외선물 투자자매매동향 (o3128).

    Args:
        symbol: 심볼(종목코드)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3128", MARKET_PATH, {"symbol": symbol})


async def o3135_overseas_future_oi(
    client: LSAPIClient,
    symbol: str,
    cnt: int = 100,
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외선물 미결제약정 추이 (o3135).

    Args:
        symbol: 심볼(종목코드)
        cnt: 건수
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3135", MARKET_PATH, {
        "symbol": symbol,
        "cnt": cnt,
        "cts_date": cts_date,
    })


async def o3137_overseas_future_price_v2(
    client: LSAPIClient,
    symbol: str,
) -> Dict[str, Any]:
    """해외선물 시세 조회 v2 (o3137).

    Args:
        symbol: 심볼(종목코드)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3137", MARKET_PATH, {"symbol": symbol})


# ===================================================================
#  /overseas-futureoption/chart  —  해외선물 차트
# ===================================================================
CHART_PATH = "/overseas-futureoption/chart"


async def o3103_overseas_future_tick_chart(
    client: LSAPIClient,
    symbol: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """해외선물 틱 차트 (o3103).

    Args:
        symbol: 심볼(종목코드)
        ncnt: 틱범위
        qrycnt: 요청건수
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3103", CHART_PATH, {
        "symbol": symbol,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def o3108_overseas_future_minute_chart(
    client: LSAPIClient,
    symbol: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """해외선물 N분 차트 (o3108).

    Args:
        symbol: 심볼(종목코드)
        ncnt: 분범위
        qrycnt: 요청건수
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3108", CHART_PATH, {
        "symbol": symbol,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def o3117_overseas_future_dayweek_chart(
    client: LSAPIClient,
    symbol: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외선물 일/주/월 차트 (o3117).

    Args:
        symbol: 심볼(종목코드)
        gubun: 주기구분 (2:일, 3:주, 4:월)
        qrycnt: 요청건수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3117", CHART_PATH, {
        "symbol": symbol,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
    })


async def o3139_overseas_future_spread_chart(
    client: LSAPIClient,
    symbol: str,
    gubun: str = "2",
    qrycnt: int = 100,
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외선물 스프레드 차트 (o3139).

    Args:
        symbol: 심볼(종목코드)
        gubun: 주기구분
        qrycnt: 요청건수
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("o3139", CHART_PATH, {
        "symbol": symbol,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
    })
