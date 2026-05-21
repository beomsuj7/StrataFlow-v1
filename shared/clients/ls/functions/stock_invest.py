"""
LS증권 OpenAPI - 주식 투자정보/투자자/프로그램/거래원/외인기관
==========================================================

투자 분석 관련 엔드포인트의 조회 TR 코드 함수 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /stock/investinfo  —  주식 투자정보
# ===================================================================
INVEST_PATH = "/stock/investinfo"


async def t3102_financial(
    client: LSAPIClient,
    giession: str,
    shcode: str,
) -> Dict[str, Any]:
    """재무분석 종합 조회 (t3102).

    Args:
        giession: 기간구분
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3102", INVEST_PATH, {
        "giession": giession,
        "shcode": shcode,
    })


async def t3202_financial_ratio(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """재무비율 조회 (t3202).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3202", INVEST_PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


async def t3320_company_info(
    client: LSAPIClient,
    giession: str = "0",
    shcode: str = "",
) -> Dict[str, Any]:
    """기업정보 조회 (t3320).

    Args:
        giession: 기간구분
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3320", INVEST_PATH, {
        "giession": giession,
        "shcode": shcode,
    })


async def t3341_theme(
    client: LSAPIClient,
    gubun: str = "1",
    idx: int = 0,
) -> Dict[str, Any]:
    """재무순위 종합 조회 (t3341).

    Args:
        gubun: 정렬구분
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3341", INVEST_PATH, {
        "gubun": gubun,
        "idx": idx,
    })


async def t3401_news(
    client: LSAPIClient,
    shcode: str = "",
    gubun: str = "0",
    cts_date: str = "",
    cts_time: str = "",
) -> Dict[str, Any]:
    """차트종합 뉴스/공시 조회 (t3401).

    Args:
        shcode: 종목코드
        gubun: 구분
        cts_date: 연속일자
        cts_time: 연속시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3401", INVEST_PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "cts_date": cts_date,
        "cts_time": cts_time,
    })


async def t3518_consensus(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """투자의견 컨센서스 조회 (t3518).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t3518", INVEST_PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


async def t8428_credit_balance(
    client: LSAPIClient,
    shcode: str,
    date: str = "",
) -> Dict[str, Any]:
    """증거금률별 종목 조회 / 신용잔고 추이 (t8428).

    Args:
        shcode: 종목코드
        date: 조회일자 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8428", INVEST_PATH, {
        "shcode": shcode,
        "date": date,
    })


# ===================================================================
#  /stock/investor  —  주식 투자자
# ===================================================================
INVESTOR_PATH = "/stock/investor"


async def t1601_market_investor(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
) -> Dict[str, Any]:
    """투자자별 매매동향 (종합) (t1601).

    Args:
        gubun: 시장구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분 (0:당일, 1:전일)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1601", INVESTOR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
    })


async def t1602_investor_trend(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
) -> Dict[str, Any]:
    """시간대별 투자자 매매추이 (t1602).

    Args:
        gubun: 시장구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분 (0:당일, 1:전일)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1602", INVESTOR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
    })


async def t1603_investor_by_stock(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """시간대별 투자자 매매추이 (종목별) (t1603).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1603", INVESTOR_PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


async def t1617_daily_investor(
    client: LSAPIClient,
    gubun: str = "1",
    shcode: str = "",
    fromdt: str = "",
    todt: str = "",
) -> Dict[str, Any]:
    """일자별 투자자매매종합 (t1617).

    Args:
        gubun: 시장구분
        shcode: 종목코드 (공백시 시장종합)
        fromdt: 시작일 (YYYYMMDD)
        todt: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1617", INVESTOR_PATH, {
        "gubun": gubun,
        "shcode": shcode,
        "fromdt": fromdt,
        "todt": todt,
    })


async def t1621_investor_daily(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
) -> Dict[str, Any]:
    """투자자매매종합일별추이 (t1621).

    Args:
        gubun: 시장구분
        jnilgubun: 전일구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1621", INVESTOR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
    })


async def t1664_investor_buy_sell(
    client: LSAPIClient,
    gubun: str = "0",
    gubun1: str = "0",
    gubun2: str = "0",
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """투자자 매매종합 (기간) (t1664).

    Args:
        gubun: 시장구분
        gubun1: 투자자구분
        gubun2: 금액/수량
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1664", INVESTOR_PATH, {
        "gubun": gubun,
        "gubun1": gubun1,
        "gubun2": gubun2,
        "from_date": from_date,
        "to_date": to_date,
    })


# ===================================================================
#  /stock/program  —  주식 프로그램
# ===================================================================
PROGRAM_PATH = "/stock/program"


async def t1631_program_market(
    client: LSAPIClient,
    gubun: str = "1",
) -> Dict[str, Any]:
    """프로그램 매매 종합 (t1631).

    Args:
        gubun: 시장구분 (1:코스피, 2:코스닥)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1631", PROGRAM_PATH, {"gubun": gubun})


async def t1632_program_time(
    client: LSAPIClient,
    gubun: str = "1",
) -> Dict[str, Any]:
    """시간대별 프로그램매매추이 (t1632).

    Args:
        gubun: 시장구분 (1:코스피, 2:코스닥)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1632", PROGRAM_PATH, {"gubun": gubun})


async def t1633_program_daily(
    client: LSAPIClient,
    gubun: str = "1",
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """일자별 프로그램매매추이 (t1633).

    Args:
        gubun: 시장구분
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1633", PROGRAM_PATH, {
        "gubun": gubun,
        "from_date": from_date,
        "to_date": to_date,
    })


async def t1636_program_by_stock(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """종목별 프로그램매매 동향 (t1636).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1636", PROGRAM_PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


async def t1637_program_ranking(
    client: LSAPIClient,
    gubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """프로그램매매 종목별 순위 (t1637).

    Args:
        gubun: 구분
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1637", PROGRAM_PATH, {
        "gubun": gubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1661_program_stock_time(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """종목별 시간대별 프로그램매매 (t1661).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1661", PROGRAM_PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


async def t1662_program_stock_daily(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
    from_date: str = "",
    to_date: str = "",
) -> Dict[str, Any]:
    """종목별 일자별 프로그램매매 (t1662).

    Args:
        shcode: 종목코드
        gubun: 구분
        from_date: 시작일 (YYYYMMDD)
        to_date: 종료일 (YYYYMMDD)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1662", PROGRAM_PATH, {
        "shcode": shcode,
        "gubun": gubun,
        "from_date": from_date,
        "to_date": to_date,
    })


# ===================================================================
#  /stock/exchange  —  주식 거래원
# ===================================================================
EXCHANGE_PATH = "/stock/exchange"


async def t1752_broker_by_stock(
    client: LSAPIClient,
    shcode: str,
    traddate: str = "",
    traddate1: str = "",
    gubun: str = "0",
) -> Dict[str, Any]:
    """거래원별 종목매매 동향 (t1752).

    Args:
        shcode: 종목코드
        traddate: 조회일자 (YYYYMMDD)
        traddate1: 조회종료일
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1752", EXCHANGE_PATH, {
        "shcode": shcode,
        "traddate": traddate,
        "traddate1": traddate1,
        "gubun": gubun,
    })


async def t1764_broker_daily(
    client: LSAPIClient,
    shcode: str,
    tression: str = "",
    gubun: str = "0",
    cts_date: str = "",
) -> Dict[str, Any]:
    """일자별 거래원매매추이 (t1764).

    Args:
        shcode: 종목코드
        tression: 거래원코드
        gubun: 구분
        cts_date: 연속일자
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1764", EXCHANGE_PATH, {
        "shcode": shcode,
        "tression": tression,
        "gubun": gubun,
        "cts_date": cts_date,
    })


async def t1771_broker_summary(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """거래원 종합 매매동향 (t1771).

    Args:
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1771", EXCHANGE_PATH, {"shcode": shcode})


# ===================================================================
#  /stock/frgr-itt  —  주식 외인/기관
# ===================================================================
FRGR_PATH = "/stock/frgr-itt"


async def t1702_foreign_net_buy(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """외인 순매수 종목 (t1702).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분 (0:당일, 1:전일)
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1702", FRGR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1716_foreign_holding(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """외인 보유 / 한도 종목 (t1716).

    Args:
        gubun: 구분
        jnilgubun: 전일구분
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1716", FRGR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1717_foreign_inst(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """외인/기관 동시 순매수 종목 (t1717).

    Args:
        gubun: 구분
        jnilgubun: 전일구분
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1717", FRGR_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })
