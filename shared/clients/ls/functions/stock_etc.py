"""
LS증권 OpenAPI - 주식 기타 / ELW / ETF / 섹터
=============================================

/stock/etc, /stock/elw, /stock/etf, /stock/sector 엔드포인트 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /stock/etc  —  주식 기타
# ===================================================================
ETC_PATH = "/stock/etc"


async def t1403_short_sell(
    client: LSAPIClient,
    shcode: str,
    date: str = "",
) -> Dict[str, Any]:
    """공매도 현황 (t1403).

    Args:
        shcode: 종목코드
        date: 조회일자 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1403", ETC_PATH, {
        "shcode": shcode,
        "date": date,
    })


async def t1764_broker_trade(
    client: LSAPIClient,
    shcode: str,
    tression: str = "",
    gubun: str = "0",
    cts_date: str = "",
) -> Dict[str, Any]:
    """거래원매매추이 (기타) (t1764).

    Args:
        shcode: 종목코드
        tression: 거래원코드
        gubun: 구분
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1764", ETC_PATH, {
        "shcode": shcode,
        "tression": tression,
        "gubun": gubun,
        "cts_date": cts_date,
    })


async def CLNAQ00100_news_list(
    client: LSAPIClient,
    gubun: str = "0",
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """종합 뉴스 리스트 (CLNAQ00100).

    Args:
        gubun: 구분
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("CLNAQ00100", ETC_PATH, {
        "gubun": gubun,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def t8436_stock_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """주식 전종목 마스터 조회 (t8436).

    전체/코스피/코스닥 종목의 종목코드, 종목명, 확장코드, 시장구분 등 반환.

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥, 3:K-OTC, 4:코넥스 등)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8436", ETC_PATH, {"gubun": gubun})


# ===================================================================
#  /stock/elw  —  ELW
# ===================================================================
ELW_PATH = "/stock/elw"


async def t1950_elw_current(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW 현재가 (t1950).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1950", ELW_PATH, {"shcode": shcode})


async def t1951_elw_orderbook(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW 호가 (t1951).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1951", ELW_PATH, {"shcode": shcode})


async def t1954_elw_time_trade(
    client: LSAPIClient,
    shcode: str,
    cts_time: str = "",
) -> Dict[str, Any]:
    """ELW 시간대별 체결 (t1954).

    Args:
        shcode: ELW 종목코드
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1954", ELW_PATH, {
        "shcode": shcode,
        "cts_time": cts_time,
    })


async def t1958_elw_invest_info(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW 투자지표 (t1958).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1958", ELW_PATH, {"shcode": shcode})


async def t1959_elw_lp_orderbook(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW LP호가 (t1959).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1959", ELW_PATH, {"shcode": shcode})


async def t1960_elw_sensitivity(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW 민감도 지표 (t1960).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1960", ELW_PATH, {"shcode": shcode})


async def t1961_elw_compare(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW 비교분석 (t1961).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1961", ELW_PATH, {"shcode": shcode})


async def t1964_elw_search(
    client: LSAPIClient,
    gubun: str = "0",
    undercode: str = "",
    cpgubun: str = "0",
    rtgubun: str = "0",
    exegubun: str = "0",
    lpcnt: str = "0",
    issuer: str = "",
    idx: int = 0,
) -> Dict[str, Any]:
    """ELW 종목검색 (t1964).

    Args:
        gubun: 정렬구분
        undercode: 기초자산코드
        cpgubun: 콜/풋 (0:전체, 1:콜, 2:풋)
        rtgubun: 잔존기간
        exegubun: 행사구분
        lpcnt: LP건수
        issuer: 발행사
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1964", ELW_PATH, {
        "gubun": gubun,
        "undercode": undercode,
        "cpgubun": cpgubun,
        "rtgubun": rtgubun,
        "exegubun": exegubun,
        "lpcnt": lpcnt,
        "issuer": issuer,
        "idx": idx,
    })


async def t1966_elw_volume_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    idx: int = 0,
) -> Dict[str, Any]:
    """ELW 거래량 상위 (t1966).

    Args:
        gubun: 구분
        jnilgubun: 전일구분
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1966", ELW_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "idx": idx,
    })


async def t1971_elw_portfolio_lp(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ELW LP보유 (t1971).

    Args:
        shcode: ELW 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1971", ELW_PATH, {"shcode": shcode})


async def t9941_elw_master(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """ELW 전종목 마스터 (t9941).

    Args:
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t9941", ELW_PATH, {"gubun": gubun})


async def t9942_elw_underlying(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """ELW 기초자산 조회 (t9942).

    Args:
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t9942", ELW_PATH, {"gubun": gubun})


# ===================================================================
#  /stock/etf  —  ETF
# ===================================================================
ETF_PATH = "/stock/etf"


async def t1901_etf_current(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ETF 현재가 (t1901).

    Args:
        shcode: ETF 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1901", ETF_PATH, {"shcode": shcode})


async def t1902_etf_time_trade(
    client: LSAPIClient,
    shcode: str,
    cts_time: str = "",
) -> Dict[str, Any]:
    """ETF 시간대별 체결 (t1902).

    Args:
        shcode: ETF 종목코드
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1902", ETF_PATH, {
        "shcode": shcode,
        "cts_time": cts_time,
    })


async def t1903_etf_nav(
    client: LSAPIClient,
    shcode: str,
    cts_time: str = "",
) -> Dict[str, Any]:
    """ETF NAV 추이 (t1903).

    Args:
        shcode: ETF 종목코드
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1903", ETF_PATH, {
        "shcode": shcode,
        "cts_time": cts_time,
    })


async def t1904_etf_components(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """ETF 구성 종목(PDF) 조회 (t1904).

    Args:
        shcode: ETF 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1904", ETF_PATH, {"shcode": shcode})


async def t1906_etf_tracking_error(
    client: LSAPIClient,
    shcode: str,
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """ETF 추적오차율/괴리율 추이 (t1906).

    Args:
        shcode: ETF 종목코드
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1906", ETF_PATH, {
        "shcode": shcode,
        "from_date": from_date,
        "to_date": to_date,
    })


# ===================================================================
#  /stock/sector  —  주식 섹터
# ===================================================================
SECTOR_PATH = "/stock/sector"


async def t1531_sector_list(
    client: LSAPIClient,
    gubun: str = "1",
) -> Dict[str, Any]:
    """업종/테마 리스트 (t1531).

    Args:
        gubun: 구분 (1:업종, 2:테마)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1531", SECTOR_PATH, {"gubun": gubun})


async def t1532_sector_stocks(
    client: LSAPIClient,
    tmcode: str,
) -> Dict[str, Any]:
    """업종/테마별 종목 조회 (t1532).

    Args:
        tmcode: 업종/테마코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1532", SECTOR_PATH, {"tmcode": tmcode})


async def t1533_sector_price(
    client: LSAPIClient,
    tmcode: str,
    cts_date: str = "",
) -> Dict[str, Any]:
    """업종/테마별 종목시세 (t1533).

    Args:
        tmcode: 업종/테마코드
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1533", SECTOR_PATH, {
        "tmcode": tmcode,
        "cts_date": cts_date,
    })


async def t8425_sector_master(
    client: LSAPIClient,
    dummy: str = "",
) -> Dict[str, Any]:
    """전체 테마 마스터 조회 (t8425).

    Args:
        dummy: 더미값 (빈 문자열)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8425", SECTOR_PATH, {"dummy": dummy})
