"""
LS증권 OpenAPI - 해외주식 (Overseas Stock)
==========================================

/overseas-stock/market-data, /overseas-stock/chart 엔드포인트 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /overseas-stock/market-data  —  해외주식 시세
# ===================================================================
MARKET_PATH = "/overseas-stock/market-data"


async def g3101A_overseas_stock_price(
    client: LSAPIClient,
    symbol: str,
    excd: str = "",
) -> Dict[str, Any]:
    """해외주식 현재가 조회 (g3101A).

    Args:
        symbol: 종목코드 (ex: AAPL)
        excd: 거래소코드 (NAS:나스닥, NYS:뉴욕, AMS:아멕스 등)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3101A", MARKET_PATH, {
        "symbol": symbol,
        "excd": excd,
    })


async def g3105_overseas_stock_search(
    client: LSAPIClient,
    gubun: str = "0",
    natcode: str = "",
    exgubun: str = "",
    readcnt: int = 100,
    cts_value: str = "",
) -> Dict[str, Any]:
    """해외주식 조건검색 (g3105).

    Args:
        gubun: 구분
        natcode: 국가코드
        exgubun: 거래소구분
        readcnt: 조회건수
        cts_value: 연속키
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3105", MARKET_PATH, {
        "gubun": gubun,
        "natcode": natcode,
        "exgubun": exgubun,
        "readcnt": readcnt,
        "cts_value": cts_value,
    })


async def g3190_overseas_stock_master(
    client: LSAPIClient,
    natcode: str = "",
    exgubun: str = "",
    delaygb: str = "0",
    readcnt: int = 500,
    cts_value: str = "",
) -> Dict[str, Any]:
    """해외주식 마스터 조회 (g3190).

    해외주식 종목코드, 종목명, 거래소, 통화 등 마스터 정보 반환.
    연속 조회(cts_value) 활용하여 전종목 조회 가능.

    Args:
        natcode: 국가코드 (US, JP, HK, CN, VN 등)
        exgubun: 거래소구분
        delaygb: 지연구분 (0:실시간, 1:지연)
        readcnt: 조회건수 (최대 500)
        cts_value: 연속키 (다음 페이지)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3190", MARKET_PATH, {
        "delaygb": delaygb,
        "natcode": natcode,
        "exgubun": exgubun,
        "readcnt": readcnt,
        "cts_value": cts_value,
    })


# ===================================================================
#  /overseas-stock/chart  —  해외주식 차트
# ===================================================================
CHART_PATH = "/overseas-stock/chart"


async def g3103_overseas_stock_tick_chart(
    client: LSAPIClient,
    symbol: str,
    excd: str = "",
    ncnt: int = 1,
    qrycnt: int = 100,
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """해외주식 틱 차트 (g3103).

    Args:
        symbol: 종목코드
        excd: 거래소코드
        ncnt: 틱범위
        qrycnt: 요청건수
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3103", CHART_PATH, {
        "symbol": symbol,
        "excd": excd,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def g3202_overseas_stock_minute_chart(
    client: LSAPIClient,
    symbol: str,
    excd: str = "",
    ncnt: int = 1,
    qrycnt: int = 100,
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """해외주식 N분 차트 (g3202).

    Args:
        symbol: 종목코드
        excd: 거래소코드
        ncnt: 분범위
        qrycnt: 요청건수
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3202", CHART_PATH, {
        "symbol": symbol,
        "excd": excd,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def g3203_overseas_stock_daily_chart(
    client: LSAPIClient,
    symbol: str,
    excd: str = "",
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
) -> Dict[str, Any]:
    """해외주식 일/주/월 차트 (g3203).

    Args:
        symbol: 종목코드
        excd: 거래소코드
        gubun: 주기구분 (2:일, 3:주, 4:월)
        qrycnt: 요청건수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3203", CHART_PATH, {
        "symbol": symbol,
        "excd": excd,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
    })


async def g3204_overseas_stock_adjusted_chart(
    client: LSAPIClient,
    symbol: str,
    excd: str = "",
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    sujung: str = "Y",
) -> Dict[str, Any]:
    """해외주식 수정주가 차트 (g3204).

    Args:
        symbol: 종목코드
        excd: 거래소코드
        gubun: 주기구분 (2:일, 3:주, 4:월)
        qrycnt: 요청건수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
        sujung: 수정주가여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("g3204", CHART_PATH, {
        "symbol": symbol,
        "excd": excd,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "sujung": sujung,
    })
