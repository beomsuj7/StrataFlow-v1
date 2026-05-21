"""
LS증권 OpenAPI - 선물/옵션 (Futures & Options)
=============================================

/futureoption/market-data, /futureoption/investor,
/futureoption/chart, /futureoption/etc 엔드포인트 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /futureoption/market-data  —  선물옵션 시세
# ===================================================================
MARKET_PATH = "/futureoption/market-data"


async def t2101_future_price(
    client: LSAPIClient,
    focode: str,
) -> Dict[str, Any]:
    """선물 현재가 조회 (t2101).

    Args:
        focode: 선물/옵션 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2101", MARKET_PATH, {"focode": focode})


async def t2105_future_orderbook(
    client: LSAPIClient,
    focode: str,
) -> Dict[str, Any]:
    """선물 호가 조회 (t2105).

    Args:
        focode: 선물/옵션 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2105", MARKET_PATH, {"focode": focode})


async def t2106_option_price(
    client: LSAPIClient,
    focode: str,
) -> Dict[str, Any]:
    """옵션 현재가 조회 (t2106).

    Args:
        focode: 옵션 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2106", MARKET_PATH, {"focode": focode})


async def t2301_future_time_trade(
    client: LSAPIClient,
    focode: str,
    cts_time: str = "",
) -> Dict[str, Any]:
    """선물 시간대별 체결 (t2301).

    Args:
        focode: 선물 종목코드
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2301", MARKET_PATH, {
        "focode": focode,
        "cts_time": cts_time,
    })


async def t2302_future_spread(
    client: LSAPIClient,
    focode: str,
) -> Dict[str, Any]:
    """선물 스프레드 조회 (t2302).

    Args:
        focode: 선물 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2302", MARKET_PATH, {"focode": focode})


async def t2405_option_volume_rank(
    client: LSAPIClient,
    gubun: str = "0",
    cp_gubun: str = "0",
    ession: str = "0",
    jnilgubun: str = "0",
    idx: int = 0,
) -> Dict[str, Any]:
    """옵션 거래량 상위 (t2405).

    Args:
        gubun: 구분
        cp_gubun: 콜/풋 (0:전체, 1:콜, 2:풋)
        ession: 세션구분
        jnilgubun: 전일구분
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2405", MARKET_PATH, {
        "gubun": gubun,
        "cp_gubun": cp_gubun,
        "ession": ession,
        "jnilgubun": jnilgubun,
        "idx": idx,
    })


async def t2801_option_theory(
    client: LSAPIClient,
    focode: str,
    bession_gb: str = "0",
) -> Dict[str, Any]:
    """옵션 이론가 조회 (t2801).

    Args:
        focode: 옵션 종목코드
        bession_gb: 행사가구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2801", MARKET_PATH, {
        "focode": focode,
        "bession_gb": bession_gb,
    })


async def t2802_option_spread(
    client: LSAPIClient,
    focode: str,
) -> Dict[str, Any]:
    """옵션 스프레드 조회 (t2802).

    Args:
        focode: 옵션 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2802", MARKET_PATH, {"focode": focode})


async def t2810_option_oi(
    client: LSAPIClient,
    gubun: str = "0",
    ession: str = "",
) -> Dict[str, Any]:
    """옵션 미결제약정 추이 (t2810).

    Args:
        gubun: 구분
        ession: 세션코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2810", MARKET_PATH, {
        "gubun": gubun,
        "ession": ession,
    })


async def t2813_option_greeks(
    client: LSAPIClient,
    gubun: str = "0",
    ession: str = "",
) -> Dict[str, Any]:
    """옵션 민감도 지표 (Greeks) (t2813).

    Args:
        gubun: 구분
        ession: 세션코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2813", MARKET_PATH, {
        "gubun": gubun,
        "ession": ession,
    })


async def t2830_option_matrix(
    client: LSAPIClient,
    gubun: str = "0",
    ession: str = "",
) -> Dict[str, Any]:
    """옵션 행사가별 정보 (가격판) (t2830).

    Args:
        gubun: 구분
        ession: 세션코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2830", MARKET_PATH, {
        "gubun": gubun,
        "ession": ession,
    })


async def t2835_option_callput(
    client: LSAPIClient,
    gubun: str = "0",
    ession: str = "",
) -> Dict[str, Any]:
    """옵션 콜/풋 합계 (t2835).

    Args:
        gubun: 구분
        ession: 세션코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2835", MARKET_PATH, {
        "gubun": gubun,
        "ession": ession,
    })


async def t8401_future_minute(
    client: LSAPIClient,
    focode: str,
    ncnt: int = 1,
    cts_time: str = "",
) -> Dict[str, Any]:
    """선물 분별 데이터 (t8401).

    Args:
        focode: 선물 종목코드
        ncnt: 분범위
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8401", MARKET_PATH, {
        "focode": focode,
        "ncnt": ncnt,
        "cts_time": cts_time,
    })


async def t8432_future_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """지수선물 마스터 조회 (t8432).

    선물 종목코드, 종목명, 상한가, 하한가, 기초자산 코드 등 반환.

    Args:
        gubun: 구분 (0:전체)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8432", MARKET_PATH, {"gubun": gubun})


async def t8433_option_master(
    client: LSAPIClient,
    gubun: str = "0",
    dummy: str = "",
) -> Dict[str, Any]:
    """지수옵선 마스터 조회 (t8433).

    Args:
        gubun: 구분 (0:전체)
        dummy: 더미
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8433", MARKET_PATH, {
        "gubun": gubun,
        "dummy": dummy,
    })


async def t8434_mini_future_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """미니선물 마스터 조회 (t8434).

    Args:
        gubun: 구분 (0:전체)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8434", MARKET_PATH, {"gubun": gubun})


async def t8435_stock_future_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """주식선물 마스터 조회 (t8435).

    Args:
        gubun: 구분 (0:전체)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8435", MARKET_PATH, {"gubun": gubun})


async def t9943_future_option_codes(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """선물/옵션 코드 조회 (t9943).

    Args:
        gubun: 구분 (0:선물, 1:콜옵션, 2:풋옵션)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t9943", MARKET_PATH, {"gubun": gubun})


async def t9944_commodity_future_codes(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """상품선물 코드 조회 (t9944).

    Args:
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t9944", MARKET_PATH, {"gubun": gubun})


# ===================================================================
#  /futureoption/investor  —  선물옵션 투자자
# ===================================================================
INVESTOR_PATH = "/futureoption/investor"


async def t2541_future_investor(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
) -> Dict[str, Any]:
    """선물옵션 투자자매매동향 (t2541).

    Args:
        gubun: 구분
        jnilgubun: 전일구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2541", INVESTOR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
    })


async def t2545_future_investor_time(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
) -> Dict[str, Any]:
    """선물옵션 시간대별 투자자매매추이 (t2545).

    Args:
        gubun: 구분
        jnilgubun: 전일구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2545", INVESTOR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
    })


# ===================================================================
#  /futureoption/chart  —  선물옵션 차트
# ===================================================================
FO_CHART_PATH = "/futureoption/chart"


async def t2209_future_daily_chart(
    client: LSAPIClient,
    focode: str,
    from_date: str = "",
    to_date: str = "",
    cnt: int = 100,
    cts_date: str = "",
) -> Dict[str, Any]:
    """선물 일별 차트 (t2209).

    Args:
        focode: 선물 종목코드
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
        cnt: 건수
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t2209", FO_CHART_PATH, {
        "focode": focode,
        "from_date": from_date,
        "to_date": to_date,
        "cnt": cnt,
        "cts_date": cts_date,
    })


async def t8414_future_tick_chart(
    client: LSAPIClient,
    focode: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    nday: str = "0",
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    cts_time: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """선물옵션 차트 (틱) (t8414).

    Args:
        focode: 선물/옵션 종목코드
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
    return await client.tr_request("t8414", FO_CHART_PATH, {
        "focode": focode,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "nday": nday,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "cts_time": cts_time,
        "comp_yn": comp_yn,
    })


async def t8415_future_minute_chart(
    client: LSAPIClient,
    focode: str,
    ncnt: int = 1,
    qrycnt: int = 100,
    nday: str = "0",
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    cts_time: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """선물옵션 차트 (N분) (t8415).

    Args:
        focode: 선물/옵션 종목코드
        ncnt: 분범위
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
    return await client.tr_request("t8415", FO_CHART_PATH, {
        "focode": focode,
        "ncnt": ncnt,
        "qrycnt": qrycnt,
        "nday": nday,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "cts_time": cts_time,
        "comp_yn": comp_yn,
    })


async def t8416_future_daily_chart_v2(
    client: LSAPIClient,
    focode: str,
    gubun: str = "2",
    qrycnt: int = 100,
    sdate: str = "",
    edate: str = "99999999",
    cts_date: str = "",
    comp_yn: str = "N",
) -> Dict[str, Any]:
    """선물옵션 차트 (일/주/월) (t8416).

    Args:
        focode: 선물/옵션 종목코드
        gubun: 주기구분 (2:일, 3:주, 4:월)
        qrycnt: 요청건수
        sdate: 시작일
        edate: 종료일
        cts_date: 연속일자
        comp_yn: 압축여부
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8416", FO_CHART_PATH, {
        "focode": focode,
        "gubun": gubun,
        "qrycnt": qrycnt,
        "sdate": sdate,
        "edate": edate,
        "cts_date": cts_date,
        "comp_yn": comp_yn,
    })


async def t8429_option_sensitivity_chart(
    client: LSAPIClient,
    focode: str,
    from_date: str = "",
    to_date: str = "",
    cts_date: str = "",
) -> Dict[str, Any]:
    """옵션 민감도 차트 (t8429).

    Args:
        focode: 옵션 종목코드
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8429", FO_CHART_PATH, {
        "focode": focode,
        "from_date": from_date,
        "to_date": to_date,
        "cts_date": cts_date,
    })


# ===================================================================
#  /futureoption/etc  —  선물옵션 기타
# ===================================================================
FO_ETC_PATH = "/futureoption/etc"


async def MMDAQ91200_market_time(
    client: LSAPIClient,
    dummy: str = "",
) -> Dict[str, Any]:
    """장운영 시각 / 선물옵션 기타 (MMDAQ91200).

    Args:
        dummy: 더미값 (빈 문자열)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("MMDAQ91200", FO_ETC_PATH, {"dummy": dummy})
