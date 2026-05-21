"""
LS증권 OpenAPI - 주식 차트 (Stock Chart)
========================================

/stock/chart 엔드포인트의 조회 TR 코드 함수 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient

PATH = "/stock/chart"


# ======================================================================
# t1665 : 투자자매매종합 (차트)
# ======================================================================
async def t1665_investor_trade_chart(
    client: LSAPIClient,
    market: str = "1",
    upcode: str = "001",
    gubun2: str = "1",
    gubun3: str = "0",
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """투자자 매매종합 차트 조회 (t1665).

    Args:
        market: 시장구분 (1:코스피, 2:코스닥)
        upcode: 업종코드
        gubun2: 기간구분 (1:일, 2:주, 3:월)
        gubun3: 금액/수량구분 (0:금액, 1:수량)
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1665", PATH, {
        "market": market,
        "upcode": upcode,
        "gubun2": gubun2,
        "gubun3": gubun3,
        "from_date": from_date,
        "to_date": to_date,
    })


# ======================================================================
# t8410 : 주식챠트 (일/주/월)
# ======================================================================
async def t8410_stock_chart(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
    sujung: str = "Y",
) -> Dict[str, Any]:
    """주식 차트 (일/주/월) 조회 (t8410).

    Args:
        shcode: 종목코드
        gubun: 주기구분 (2:일, 3:주, 4:월, 5:년)
        qrycnt: 요청건수 (최대 2000)
        sdate: 시작일 (YYYYMMDD, 공백=처음부터)
        edate: 종료일 (YYYYMMDD, 99999999=최근까지)
        cts_date: 연속일자 (연속조회시 이전 응답값)
        comp_yn: 압축여부 (Y/N)
        sujung: 수정주가여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8410", PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
        "sujung": sujung,
    })


# ======================================================================
# t8411 : 주식챠트 (틱)
# ======================================================================
async def t8411_stock_tick_chart(
    client: LSAPIClient,
    shcode: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    nday: str = "0",
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    cts_time: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """주식 차트 (틱) 조회 (t8411).

    Args:
        shcode: 종목코드
        ncnt: 틱범위 (1:1틱, 3:3틱, 5:5틱, 10:10틱 등)
        qrycnt: 요청건수 (최대 2000)
        nday: 조회영업일수 (0:미사용)
        sdate: 시작일 (YYYYMMDD)
        edate: 종료일 (YYYYMMDD)
        cts_date: 연속일자
        cts_time: 연속시간
        comp_yn: 압축여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8411", PATH, {
        "shcode": shcode,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "nday": nday,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "cts_time": cts_time,
        "comp_yn": comp_yn,
    })


# ======================================================================
# t8412 : 주식챠트 (N분)
# ======================================================================
async def t8412_stock_minute_chart(
    client: LSAPIClient,
    shcode: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    nday: str = "0",
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    cts_time: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """주식 차트 (N분봉) 조회 (t8412).

    Args:
        shcode: 종목코드
        ncnt: 분범위 (1:1분, 3:3분, 5:5분, 10:10분 등)
        qrycnt: 요청건수 (최대 2000)
        nday: 조회영업일수 (0:미사용)
        sdate: 시작일 (YYYYMMDD)
        edate: 종료일 (YYYYMMDD)
        cts_date: 연속일자
        cts_time: 연속시간
        comp_yn: 압축여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8412", PATH, {
        "shcode": shcode,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "nday": nday,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "cts_time": cts_time,
        "comp_yn": comp_yn,
    })


# ======================================================================
# t8413 : 주식챠트 (주/월 - 연속)
# ======================================================================
async def t8413_stock_chart_wm(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "3",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
    sujung: str = "Y",
) -> Dict[str, Any]:
    """주식 차트 (주/월 연속) 조회 (t8413).

    Args:
        shcode: 종목코드
        gubun: 주기구분 (3:주, 4:월)
        qrycnt: 요청건수
        sdate: 시작일 (YYYYMMDD)
        edate: 종료일 (YYYYMMDD)
        cts_date: 연속일자
        comp_yn: 압축여부 (Y/N)
        sujung: 수정주가여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8413", PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
        "sujung": sujung,
    })


# ======================================================================
# t8415 : 주가시계열 (예상가 포함)
# ======================================================================
async def t8415_price_timeseries(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
    sujung: str = "Y",
) -> Dict[str, Any]:
    """주가 시계열 (예상가 포함) 조회 (t8415).

    Args:
        shcode: 종목코드
        gubun: 주기구분 (2:일)
        qrycnt: 요청건수
        sdate: 시작일 (YYYYMMDD)
        edate: 종료일 (YYYYMMDD)
        cts_date: 연속일자
        comp_yn: 압축여부 (Y/N)
        sujung: 수정주가여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8415", PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
        "sujung": sujung,
    })


# ======================================================================
# t8416 : OHLCV 차트 (당일)
# ======================================================================
async def t8416_intraday_chart(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
    ncnt: int = 1,
    qrycnt: int = 100,
    cts_date: str = "",
    cts_time: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """당일 OHLCV 차트 조회 (t8416).

    Args:
        shcode: 종목코드
        gubun: 구분 (0:틱, 1:분)
        ncnt: 틱/분범위
        qrycnt: 요청건수
        cts_date: 연속일자
        cts_time: 연속시간
        comp_yn: 압축여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8416", PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "cts_date": cts_date,
        "cts_time": cts_time,
        "comp_yn": comp_yn,
    })


# ======================================================================
# t8453 : 주식종목차트 (일/주/월년 - 전종목)
# ======================================================================
async def t8453_all_stock_chart(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
    sujung: str = "Y",
) -> Dict[str, Any]:
    """전종목 주식 차트 조회 (t8453).

    Args:
        shcode: 종목코드
        gubun: 주기구분 (2:일, 3:주, 4:월, 5:년)
        qrycnt: 요청건수
        sdate: 시작일 (YYYYMMDD)
        edate: 종료일 (YYYYMMDD)
        cts_date: 연속일자
        comp_yn: 압축여부 (Y/N)
        sujung: 수정주가여부 (Y/N)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8453", PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
        "sujung": sujung,
    })
