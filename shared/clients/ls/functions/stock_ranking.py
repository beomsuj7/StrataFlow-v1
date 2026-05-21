"""
LS증권 OpenAPI - 주식 상위종목 / 종목검색 (Stock Ranking & Search)
================================================================

/stock/high-item, /stock/item-search 엔드포인트의 조회 TR 코드 함수 모음.

Note:
    모든 함수는 ``Dict[str, Any]`` 를 반환합니다.
    Any 사용 사유: LS OpenAPI 응답은 TR 코드마다 구조가 다른 동적 JSON이므로
    정적 타입으로 표현할 수 없습니다.
"""
from typing import Any, Dict

from shared.clients.ls.client import LSAPIClient


# ===================================================================
#  /stock/high-item  —  주식 상위종목
# ===================================================================
HIGH_PATH = "/stock/high-item"


async def t1441_price_change_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    sdiff: float = 0.0,
    ediff: float = 0.0,
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """등락률 상위 (t1441).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분 (0:당일, 1:전일)
        sdiff: 시작등락률
        ediff: 종료등락률
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1441", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "sdiff": sdiff,
        "ediff": ediff,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1452_volume_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """거래량 상위 (t1452).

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
    return await client.tr_request("t1452", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1463_amount_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 10000,
    eprice: int = 1000000,
    volume: int = 1000000,
    idx: int = 0,
    jc_num2: int = 0,
) -> Dict[str, Any]:
    """거래대금 상위 (t1463).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분 (0:당일, 1:전일)
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량 이상
        idx: 연속조회 인덱스
        jc_num2: 대상제외 2
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1463", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
        "jc_num2": jc_num2,
    })


async def t1466_change_ratio_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """전일대비등락률 상위 (t1466).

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
    return await client.tr_request("t1466", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1481_price_surge(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """시가대비급등 (t1481).

    Args:
        gubun: 구분 (0:전체, 1:코스피, 2:코스닥)
        jnilgubun: 전일구분
        jc_num: 대상제외
        sprice: 시작가격
        eprice: 종료가격
        volume: 거래량
        idx: 연속조회 인덱스
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1481", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1482_price_drop(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """시가대비급락 (t1482).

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
    return await client.tr_request("t1482", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1489_expected_volume_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """예상체결량 상위 (t1489).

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
    return await client.tr_request("t1489", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1491_tick_cnt_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """체결건수(틱)상위 (t1491).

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
    return await client.tr_request("t1491", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


async def t1492_jiga_rank(
    client: LSAPIClient,
    gubun: str = "0",
    jnilgubun: str = "0",
    jc_num: int = 0,
    sprice: int = 0,
    eprice: int = 0,
    volume: int = 0,
    idx: int = 0,
) -> Dict[str, Any]:
    """시가총액 상위 (t1492).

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
    return await client.tr_request("t1492", HIGH_PATH, {
        "gubun": gubun,
        "jnilgubun": jnilgubun,
        "jc_num": jc_num,
        "sprice": sprice,
        "eprice": eprice,
        "volume": volume,
        "idx": idx,
    })


# ===================================================================
#  /stock/item-search  —  주식 종목검색
# ===================================================================
SEARCH_PATH = "/stock/item-search"


async def t1809_theme_group(
    client: LSAPIClient,
    gubun: str = "0",
) -> Dict[str, Any]:
    """테마그룹별/종목별 출력 (t1809).

    Args:
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1809", SEARCH_PATH, {"gubun": gubun})


async def t1825_theme_search(
    client: LSAPIClient,
    themecode: str,
) -> Dict[str, Any]:
    """테마종목별 시세 조회 (t1825).

    Args:
        themecode: 테마코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1825", SEARCH_PATH, {"themecode": themecode})


async def t1826_group_list(
    client: LSAPIClient,
    grpcode: str = "",
) -> Dict[str, Any]:
    """그룹목록 조회 (t1826).

    Args:
        grpcode: 그룹코드
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1826", SEARCH_PATH, {"grpcode": grpcode})


async def t1833_stock_search(
    client: LSAPIClient,
    sRchTxt: str,
) -> Dict[str, Any]:
    """종목명 검색 (t1833).

    Args:
        sRchTxt: 종목명 (검색어)
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1833", SEARCH_PATH, {"sRchTxt": sRchTxt})


async def t1857_cond_search(
    client: LSAPIClient,
    sRchTxt: str,
    gubun: str = "0",
) -> Dict[str, Any]:
    """종합 종목검색 (t1857).

    Args:
        sRchTxt: 검색조건
        gubun: 구분
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1857", SEARCH_PATH, {
        "sRchTxt": sRchTxt,
        "gubun": gubun,
    })


async def t1860_cond_search_v2(
    client: LSAPIClient,
    ession_id: str = "",
    gb: str = "0",
    group_name: str = "",
    cont: str = "N",
    cont_key: str = "",
) -> Dict[str, Any]:
    """조건검색 (t1860).

    Args:
        ession_id: 세션ID
        gb: 구분 (0:조건검색, 1:실시간)
        group_name: 그룹명
        cont: 연속조회 (N/Y)
        cont_key: 연속키
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1860", SEARCH_PATH, {
        "ession_id": ession_id,
        "gb": gb,
        "group_name": group_name,
        "cont": cont,
        "cont_key": cont_key,
    })


async def t1866_cond_search_list(
    client: LSAPIClient,
    user_id: str = "",
    gb: str = "0",
    group_name: str = "",
    cont: str = "N",
    cont_key: str = "",
) -> Dict[str, Any]:
    """조건검색 결과리스트 (t1866).

    Args:
        user_id: 사용자ID
        gb: 구분
        group_name: 그룹명
        cont: 연속조회 (N/Y)
        cont_key: 연속키
    Returns:
        Dict[str, Any]: LS OpenAPI 응답 데이터.
    """
    return await client.tr_request("t1866", SEARCH_PATH, {
        "user_id": user_id,
        "gb": gb,
        "group_name": group_name,
        "cont": cont,
        "cont_key": cont_key,
    })
