"""
LS증권 OpenAPI - 주식 시세 (Stock Market Data)
==============================================

/stock/market-data 엔드포인트의 조회 TR 코드 함수 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict, Optional

from shared.clients.ls.client import LSAPIClient

PATH = "/stock/market-data"


# ======================================================================
# t1101 : 주식현재가호가
# ======================================================================
async def t1101_orderbook(client: LSAPIClient, shcode: str) -> Dict[str, Any]:
    """주식 현재가 호가 조회 (t1101).

    매수/매도 10호가 및 잔량 정보를 반환합니다.

    Args:
        shcode: 종목코드 (6자리, 예: ``"005930"``)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1101", PATH, {"shcode": shcode})


# ======================================================================
# t1102 : 주식현재가(시세)
# ======================================================================
async def t1102_price(client: LSAPIClient, shcode: str) -> Dict[str, Any]:
    """주식 현재가 시세 조회 (t1102).

    현재가, 등락률, 거래량, 시가, 고가, 저가 등 160여개 항목을 반환합니다.

    Args:
        shcode: 종목코드 (6자리)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1102", PATH, {"shcode": shcode})


# ======================================================================
# t1104 : 주식시세메모
# ======================================================================
async def t1104_memo(
    client: LSAPIClient,
    code: str,
    nrec: int = 10,
) -> Dict[str, Any]:
    """주식 시세 메모 조회 (t1104).

    Args:
        code: 종목코드
        nrec: 건수
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1104", PATH, {"code": code, "nrec": nrec})


# ======================================================================
# t1105 : 피봇/디마크/전환점
# ======================================================================
async def t1105_pivot(client: LSAPIClient, shcode: str) -> Dict[str, Any]:
    """피봇/디마크/전환점 조회 (t1105).

    Args:
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1105", PATH, {"shcode": shcode})


# ======================================================================
# t1109 : 시간외체결량
# ======================================================================
async def t1109_after_hours_volume(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """시간외 체결량 조회 (t1109).

    Args:
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1109", PATH, {"shcode": shcode})


# ======================================================================
# t1301 : 시간대별체결
# ======================================================================
async def t1301_time_trade(
    client: LSAPIClient,
    shcode: str,
    starttime: str = "",
    endtime: str = "",
    cvolume: int = 0,
    startprice: int = 0,
    endprice: int = 0,
    cts_time: str = "",
) -> Dict[str, Any]:
    """시간대별 체결 조회 (t1301).

    Args:
        shcode: 종목코드
        starttime: 시작시간 (HHMMSS)
        endtime: 종료시간 (HHMMSS)
        cvolume: 체결량 이상
        startprice: 가격 이상
        endprice: 가격 이하
        cts_time: 연속조회 시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1301", PATH, {
        "shcode": shcode,
        "starttime": starttime,
        "endtime": endtime,
        "cvolume": cvolume,
        "startprice": startprice,
        "endprice": endprice,
        "cts_time": cts_time,
    })


# ======================================================================
# t1302 : 분별주가 (분봉)
# ======================================================================
async def t1302_minute_price(
    client: LSAPIClient,
    shcode: str,
    time: str = "",
    cnt: int = 100,
) -> Dict[str, Any]:
    """분별 주가(분봉) 조회 (t1302).

    Args:
        shcode: 종목코드
        time: 조회시간 (HHMMSS, 연속조회시 이전 응답의 time 사용)
        cnt: 건수 (최대 500)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1302", PATH, {
        "shcode": shcode,
        "time": time,
        "cnt": cnt,
    })


# ======================================================================
# t1305 : 기간별주가 (일/주/월봉)
# ======================================================================
async def t1305_period_price(
    client: LSAPIClient,
    shcode: str,
    dwmcode: int = 1,
    date: str = "",
    idx: int = 0,
    cnt: int = 100,
) -> Dict[str, Any]:
    """기간별주가 조회 (t1305).

    Args:
        shcode: 종목코드
        dwmcode: 기간구분 (1:일, 2:주, 3:월)
        date: 조회일자 (YYYYMMDD, 연속조회시 이전 응답의 date 사용)
        idx: 인덱스 (연속조회용)
        cnt: 건수 (최대 500)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1305", PATH, {
        "shcode": shcode,
        "dwmcode": dwmcode,
        "date": date,
        "idx": idx,
        "cnt": cnt,
    })


# ======================================================================
# t1308 : 체결조회챠트
# ======================================================================
async def t1308_trade_chart(
    client: LSAPIClient,
    shcode: str,
    ncheession: int = 100,
    chession_type: str = "0",
) -> Dict[str, Any]:
    """체결 조회 챠트 (t1308).

    Args:
        shcode: 종목코드
        ncheession: 체결건수
        chession_type: 체결구분 (0:전체, 1:매수, 2:매도)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1308", PATH, {
        "shcode": shcode,
        "ncheession": ncheession,
        "type": chession_type,
    })


# ======================================================================
# t1310 : 당일전일분틱
# ======================================================================
async def t1310_daily_tick(
    client: LSAPIClient,
    shcode: str,
    termgubun: int = 0,
    ncheession: int = 100,
) -> Dict[str, Any]:
    """당일/전일 분틱 조회 (t1310).

    Args:
        shcode: 종목코드
        termgubun: 당일/전일구분 (0:당일, 1:전일)
        ncheession: 체결건수
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1310", PATH, {
        "shcode": shcode,
        "termgubun": termgubun,
        "ncheession": ncheession,
    })


# ======================================================================
# t1404 : 관리/불성실/투자유의 종목
# ======================================================================
async def t1404_managed_stocks(
    client: LSAPIClient,
    gubun: str = "0",
    jongchk: str = "0",
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """관리/불성실/투자유의 종목 조회 (t1404).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jongchk: 종목체크 (0:관리종목, 1:불성실, 2:투자유의)
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1404", PATH, {
        "gubun": gubun,
        "jongchk": jongchk,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t1405 : 투자경고/매매정지/정리매매
# ======================================================================
async def t1405_warning_stocks(
    client: LSAPIClient,
    gubun: str = "0",
    jongchk: str = "0",
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """투자경고/매매정지/정리매매 종목 조회 (t1405).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jongchk: 종목체크 (0:투자경고, 1:매매정지, 2:정리매매)
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1405", PATH, {
        "gubun": gubun,
        "jongchk": jongchk,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t1410 : 초저유동성
# ======================================================================
async def t1410_low_liquidity(
    client: LSAPIClient,
    gubun: str = "0",
    jongchk: str = "0",
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """초저유동성 종목 조회 (t1410).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jongchk: 종목체크
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1410", PATH, {
        "gubun": gubun,
        "jongchk": jongchk,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t1422 : 상/하한
# ======================================================================
async def t1422_limit_prices(
    client: LSAPIClient,
    qrygubun: str = "0",
    gubun: str = "0",
    sign: str = "0",
    jc_num: int = 0,
    idx: int = 0,
    cnt: int = 20,
) -> Dict[str, Any]:
    """상/하한 종목 조회 (t1422).

    Args:
        qrygubun: 조회구분
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        sign: 등락구분
        jc_num: 대상제외
        idx: 연속조회 인덱스
        cnt: 건수
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1422", PATH, {
        "qrygubun": qrygubun,
        "gubun": gubun,
        "sign": sign,
        "jc_num": jc_num,
        "idx": idx,
        "cnt": cnt,
    })


# ======================================================================
# t1427 : 상/하한가직전
# ======================================================================
async def t1427_near_limit(
    client: LSAPIClient,
    gubun: str = "0",
    type_: str = "0",
    jc_num: int = 0,
    idx: int = 0,
    cnt: int = 20,
) -> Dict[str, Any]:
    """상/하한가 직전 종목 조회 (t1427).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        type_: 유형 (0:상한가직전, 1:하한가직전)
        jc_num: 대상제외
        idx: 연속조회 인덱스
        cnt: 건수
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1427", PATH, {
        "gubun": gubun,
        "type": type_,
        "jc_num": jc_num,
        "idx": idx,
        "cnt": cnt,
    })


# ======================================================================
# t1442 : 전일동시간대비거래급증
# ======================================================================
async def t1442_volume_surge(
    client: LSAPIClient,
    gubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """전일 동시간 대비 거래 급증 종목 조회 (t1442).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1442", PATH, {
        "gubun": gubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t1449 : 가격대별매도매수 비율
# ======================================================================
async def t1449_price_band_ratio(
    client: LSAPIClient,
    shcode: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """가격대별 매도/매수 비율 조회 (t1449).

    Args:
        shcode: 종목코드
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1449", PATH, {
        "shcode": shcode,
        "gubun": gubun,
    })


# ======================================================================
# t1471 : 시간외단일가
# ======================================================================
async def t1471_after_hours_single(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """시간외 단일가 조회 (t1471).

    Args:
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1471", PATH, {"shcode": shcode})


# ======================================================================
# t1475 : 시간외단일가예상체결
# ======================================================================
async def t1475_after_hours_expected(
    client: LSAPIClient,
    shcode: str,
) -> Dict[str, Any]:
    """시간외 단일가 예상체결 조회 (t1475).

    Args:
        shcode: 종목코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1475", PATH, {"shcode": shcode})


# ======================================================================
# t1486 : 외인기관별종목
# ======================================================================
async def t1486_foreign_inst_by_stock(
    client: LSAPIClient,
    gubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """외인기관별 종목 순위 조회 (t1486).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1486", PATH, {
        "gubun": gubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t1488 : 예상체결량상위
# ======================================================================
async def t1488_expected_volume(
    client: LSAPIClient,
    gubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """예상체결량 상위 종목 조회 (t1488).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1488", PATH, {
        "gubun": gubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


# ======================================================================
# t8407 : 시간대별주가 (복수종목)
# ======================================================================
async def t8407_multi_stock_time(
    client: LSAPIClient,
    nrec: int,
    shcode: str,
) -> Dict[str, Any]:
    """복수종목 시간대별 주가 조회 (t8407).

    Args:
        nrec: 건수
        shcode: 종목코드 (복수 가능, 공백구분)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8407", PATH, {
        "nrec": nrec,
        "shcode": shcode,
    })


# ======================================================================
# t8450 : 주식종목 현재가
# ======================================================================
async def t8450_stock_current(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """주식 전종목 현재가 조회 (t8450).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8450", PATH, {"gubun": gubun})


# ======================================================================
# t8454 : 시간대별체결조회
# ======================================================================
async def t8454_time_trade_detail(
    client: LSAPIClient,
    shcode: str,
    cts_time: str = "",
) -> Dict[str, Any]:
    """시간대별 체결 상세 조회 (t8454).

    Args:
        shcode: 종목코드
        cts_time: 연속조회 시간
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t8454", PATH, {
        "shcode": shcode,
        "cts_time": cts_time,
    })


# ======================================================================
# t9945 : 종목마스터 (코스피200/코스닥150 등)
# ======================================================================
async def t9945_index_stocks(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """코스피200/코스닥150 등 종목 마스터 조회 (t9945).

    Args:
        gubun: 구분 (0:코스피200, 1:코스닥150)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t9945", PATH, {"gubun": gubun})
