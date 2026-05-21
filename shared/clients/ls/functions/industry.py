"""
LS증권 OpenAPI - 업종 시세 / 업종 차트 (Industry)
=================================================

/indtp/market-data, /indtp/chart 엔드포인트의 조회 TR 코드 함수 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /indtp/market-data  —  업종 시세
# ===================================================================
MARKET_PATH = "/indtp/market-data"


async def t1514_industry_price(
    client: LSAPIClient,
    upcode: str,
    gubun: str = "1",
) -> Dict[str, Any]:
    """업종 현재가 조회 (t1514).

    Args:
        upcode: 업종코드 (예: ``"001"`` 종합)
        gubun: 시장구분 (1:코스피, 2:코스닥)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1514", MARKET_PATH, {
        "upcode": upcode,
        "gubun": gubun,
    })


async def t8424_industry_master(
    client: LSAPIClient,
    gubun1: str = "0",
) -> Dict[str, Any]:
    """전체 업종 마스터 조회 (t8424).

    업종코드, 업종명 목록을 반환합니다.

    Args:
        gubun1: 구분 (0:전체)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8424", MARKET_PATH, {"gubun1": gubun1})


async def t1485_industry_time(
    client: LSAPIClient,
    upcode: str,
    gubun: str = "1",
    cts_time: str = "",
) -> Dict[str, Any]:
    """업종 시간대별 추이 (t1485).

    Args:
        upcode: 업종코드
        gubun: 시장구분
        cts_time: 연속시간 (연속조회시)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1485", MARKET_PATH, {
        "upcode": upcode,
        "gubun": gubun,
        "cts_time": cts_time,
    })


async def t1511_industry_list(
    client: LSAPIClient,
    gubun: str = "1",
) -> Dict[str, Any]:
    """업종별 현재가 리스트 (t1511).

    Args:
        gubun: 시장구분 (1:코스피, 2:코스닥)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1511", MARKET_PATH, {"gubun": gubun})


async def t1516_industry_compare(
    client: LSAPIClient,
    upcode: str,
    gubun: str = "1",
) -> Dict[str, Any]:
    """업종 비교 분석 (t1516).

    Args:
        upcode: 업종코드
        gubun: 시장구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1516", MARKET_PATH, {
        "upcode": upcode,
        "gubun": gubun,
    })


# ===================================================================
#  /indtp/chart  —  업종 차트
# ===================================================================
CHART_PATH = "/indtp/chart"


async def t4203_industry_chart_invest(
    client: LSAPIClient,
    upcode: str,
    gubun: str = "1",
    gubun1: str = "1",
    gubun2: str = "0",
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """업종 투자자매매 차트 (t4203).

    Args:
        upcode: 업종코드
        gubun: 시장구분
        gubun1: 기간구분 (1:일, 2:주, 3:월)
        gubun2: 금액/수량 (0:금액, 1:수량)
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t4203", CHART_PATH, {
        "upcode": upcode,
        "gubun": gubun,
        "gubun1": gubun1,
        "gubun2": gubun2,
        "from_date": from_date,
        "to_date": to_date,
    })


async def t8417_industry_tick_chart(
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
    """업종 차트 (틱) (t8417).

    Args:
        shcode: 업종코드
        ncnt: 틱범위
        qrycnt: 요청건수
        nday: 조회영업일수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
        cts_time: 연속시간
        comp_yn: 압축여부
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8417", CHART_PATH, {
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


async def t8418_industry_minute_chart(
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
    """업종 차트 (N분) (t8418).

    Args:
        shcode: 업종코드
        ncnt: 분범위 (1:1분, 3:3분, 5:5분 등)
        qrycnt: 요청건수
        nday: 조회영업일수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
        cts_time: 연속시간
        comp_yn: 압축여부
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8418", CHART_PATH, {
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


async def t8419_industry_daily_chart(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """업종 차트 (일/주/월) (t8419).

    Args:
        shcode: 업종코드
        gubun: 주기구분 (2:일, 3:주, 4:월, 5:년)
        qrycnt: 요청건수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
        comp_yn: 압축여부
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8419", CHART_PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
    })
