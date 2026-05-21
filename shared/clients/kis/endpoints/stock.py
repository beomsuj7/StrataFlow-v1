"""
KIS OpenAPI Stock Trading Endpoints
Domestic stock trading + quotation + analysis operations
"""
from typing import Dict, Any, Optional, List
from decimal import Decimal
from datetime import datetime, timedelta

from shared.core.logger import get_logger
from shared.core.constants import OrderSide, OrderType
from shared.clients.kis.client import KISAPIClient

logger = get_logger(__name__)


class StockEndpoints:
    """
    Stock trading endpoints for KIS OpenAPI
    
    Provides methods for:
    - Order placement (buy/sell)
    - Order cancellation
    - Order inquiry
    - Balance inquiry
    - Current price inquiry
    """
    
    def __init__(self, client: KISAPIClient):
        self.client = client
    
    async def place_order(
        self,
        stock_code: str,
        order_side: str,
        quantity: int,
        price: Optional[Decimal] = None,
        order_type: str = "01"  # 01=?�장가, 00=지?��?
    ) -> Dict[str, Any]:
        """
        Place stock order
        
        Args:
            stock_code: 6-digit stock code
            order_side: "BUY" or "SELL"
            quantity: Number of shares
            price: Price per share (None for market order)
            order_type: "00" (limit) or "01" (market)
        
        Returns:
            Order response with order number
        """
        from shared.core.config import settings
        
        # Determine transaction ID based on trading mode
        if settings.kis_mode == "real":
            tr_id = "TTTC0802U" if order_side == "BUY" else "TTTC0801U"
        else:
            tr_id = "VTTC0802U" if order_side == "BUY" else "VTTC0801U"
        
        headers = {
            "tr_id": tr_id,
            "custtype": "P",  # Personal
        }
        
        data = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(quantity),
            # Market orders (01) must send ORD_UNPR=0 per KIS API spec
            "ORD_UNPR": "0" if order_type == "01" else (str(int(price)) if price else "0"),
        }
        
        logger.info(
            "Placing stock order",
            stock_code=stock_code,
            side=order_side,
            quantity=quantity,
            price=price,
            order_type=order_type
        )
        
        response = await self.client.post(
            "/uapi/domestic-stock/v1/trading/order-cash",
            json_data=data,
            headers=headers
        )
        
        return response
    
    async def cancel_order(
        self,
        stock_code: str,
        order_number: str,
        order_branch: str,
        quantity: int,
        order_type: str = "00"
    ) -> Dict[str, Any]:
        """
        Cancel stock order
        
        Args:
            stock_code: 6-digit stock code
            order_number: Original order number
            order_branch: Order branch code
            quantity: Quantity to cancel
            order_type: Original order type
        
        Returns:
            Cancellation response
        """
        from shared.core.config import settings
        
        tr_id = "TTTC0803U" if settings.kis_mode == "real" else "VTTC0803U"
        
        headers = {
            "tr_id": tr_id,
            "custtype": "P",
        }
        
        data = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "KRX_FWDG_ORD_ORGNO": order_branch,
            "ORGN_ODNO": order_number,
            "ORD_DVSN": order_type,
            "RVSE_CNCL_DVSN_CD": "02",  # 02=취소
            "ORD_QTY": str(quantity),
            "ORD_UNPR": "0",
            "QTY_ALL_ORD_YN": "Y" if quantity == 0 else "N",
        }
        
        logger.info(
            "Cancelling order",
            stock_code=stock_code,
            order_number=order_number,
            quantity=quantity
        )
        
        response = await self.client.post(
            "/uapi/domestic-stock/v1/trading/order-rvsecncl",
            json_data=data,
            headers=headers
        )
        
        return response
    
    async def get_balance(self) -> Dict[str, Any]:
        """
        Get account balance and positions
        
        Returns:
            Account balance information
        """
        from shared.core.config import settings
        
        tr_id = "TTTC8434R" if settings.kis_mode == "real" else "VTTC8434R"
        
        headers = {
            "tr_id": tr_id,
            "custtype": "P",
        }
        
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "01",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        
        logger.debug("Fetching account balance")
        
        response = await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            params=params,
            headers=headers
        )
        
        return response
    
    async def get_current_price(self, stock_code: str) -> Dict[str, Any]:
        """
        Get current stock price (real-time quote)
        
        Args:
            stock_code: 6-digit stock code
        
        Returns:
            Current price information
        """
        headers = {
            "tr_id": "FHKST01010100",
            "custtype": "P",
        }
        
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        
        logger.debug("Fetching current price", stock_code=stock_code)
        
        response = await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            params=params,
            headers=headers
        )
        
        return response
    
    async def get_daily_price(
        self,
        stock_code: str,
        period_div_code: str = "D",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get daily price history (OHLCV)
        
        Args:
            stock_code: 6-digit stock code
            period_div_code: D (daily), W (weekly), M (monthly)
            start_date: Start date (YYYYMMDD)
            end_date: End date (YYYYMMDD)
        
        Returns:
            Historical price data
        """
        headers = {
            "tr_id": "FHKST03010100",
            "custtype": "P",
        }
        
        today = datetime.now().strftime("%Y%m%d")
        # Default to 1 year back; "19800101" causes 500 from KIS for
        # large date ranges that exceed the API's row limit.
        one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")

        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_DATE_1": start_date or one_year_ago,
            "FID_INPUT_DATE_2": end_date or today,
            "FID_PERIOD_DIV_CODE": period_div_code,
            "FID_ORG_ADJ_PRC": "0",
        }
        
        logger.debug(
            "Fetching daily price",
            stock_code=stock_code,
            start_date=start_date,
            end_date=end_date
        )
        
        response = await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-daily-price",
            params=params,
            headers=headers
        )
        
        return response
    
    async def get_order_list(self) -> Dict[str, Any]:
        """
        Get list of today's orders
        
        Returns:
            Order list
        """
        from shared.core.config import settings
        
        tr_id = "TTTC8001R" if settings.kis_mode == "real" else "VTTC8001R"
        
        headers = {
            "tr_id": tr_id,
            "custtype": "P",
        }
        
        today = datetime.now().strftime("%Y%m%d")
        
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "INQR_STRT_DT": today,
            "INQR_END_DT": today,
            "SLL_BUY_DVSN_CD": "00",  # 00=?�체
            "INQR_DVSN": "00",
            "PDNO": "",
            "CCLD_DVSN": "00",
            "ORD_GNO_BRNO": "",
            "ODNO": "",
            "INQR_DVSN_3": "00",
            "INQR_DVSN_1": "",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        
        logger.debug("Fetching order list")
        
        response = await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            params=params,
            headers=headers
        )
        
        return response

    # ==================================================================
    # Quotation / Analysis Endpoints
    # ==================================================================

    async def get_asking_price(self, stock_code: str) -> Dict[str, Any]:
        """
        Get asking price (호가) data for a stock.
        tr_id: FHKST01010200
        """
        headers = {"tr_id": "FHKST01010200", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn",
            params=params, headers=headers,
        )

    async def get_conclusion(self, stock_code: str) -> Dict[str, Any]:
        """
        Get conclusion (체결) data for a stock.
        tr_id: FHKST01010300
        """
        headers = {"tr_id": "FHKST01010300", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-ccnl",
            params=params, headers=headers,
        )

    async def get_investor(self, stock_code: str) -> Dict[str, Any]:
        """
        Get investor data (투자자별 매매동향) for a stock.
        tr_id: FHKST01010900
        """
        headers = {"tr_id": "FHKST01010900", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-investor",
            params=params, headers=headers,
        )

    async def get_member(self, stock_code: str) -> Dict[str, Any]:
        """
        Get member firm trading data (회원사별 매매동향).
        tr_id: FHKST01010600
        """
        headers = {"tr_id": "FHKST01010600", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-member",
            params=params, headers=headers,
        )

    async def get_time_itemchartprice(
        self,
        stock_code: str,
        hour_cls_code: str = "0",
    ) -> Dict[str, Any]:
        """
        Get intraday chart price (분봉 시세).
        tr_id: FHKST03010200

        Args:
            stock_code: 6-digit stock code
            hour_cls_code: "0"=30분, "1"=60분
        """
        headers = {"tr_id": "FHKST03010200", "custtype": "P"}
        params = {
            "FID_ETC_CLS_CODE": "",
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_HOUR_1": hour_cls_code,
            "FID_PW_DATA_INCU_YN": "N",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice",
            params=params, headers=headers,
        )

    async def get_overtime_price(self, stock_code: str) -> Dict[str, Any]:
        """
        Get overtime (시간외) current price.
        tr_id: FHPST02300000
        """
        headers = {"tr_id": "FHPST02300000", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-overtime-price",
            params=params, headers=headers,
        )

    async def get_overtime_asking_price(self, stock_code: str) -> Dict[str, Any]:
        """
        Get overtime asking price (시간외 호가).
        tr_id: FHPST02300400
        """
        headers = {"tr_id": "FHPST02300400", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-overtime-asking-price",
            params=params, headers=headers,
        )

    async def get_daily_overtime_price(
        self, stock_code: str
    ) -> Dict[str, Any]:
        """
        Get daily overtime price history (시간외 일자별 시세).
        tr_id: FHPST02320000
        """
        headers = {"tr_id": "FHPST02320000", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-daily-overtimeprice",
            params=params, headers=headers,
        )

    async def get_vi_status(self, stock_code: str) -> Dict[str, Any]:
        """
        Get VI (Volatility Interruption) status.
        tr_id: FHPST01390000
        """
        headers = {"tr_id": "FHPST01390000", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-vi-status",
            params=params, headers=headers,
        )

    async def get_news(self, stock_code: str) -> Dict[str, Any]:
        """
        Get news titles for a stock.
        tr_id: FHKST01011800
        """
        headers = {"tr_id": "FHKST01011800", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": stock_code,
            "FID_INPUT_DATE_1": (datetime.now() - timedelta(days=7)).strftime("%Y%m%d"),
            "FID_INPUT_DATE_2": datetime.now().strftime("%Y%m%d"),
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/news-title",
            params=params, headers=headers,
        )

    # ==================================================================
    # Index Endpoints
    # ==================================================================

    async def get_index_price(self, index_code: str = "0001") -> Dict[str, Any]:
        """
        Get index price (지수 시세). Default: KOSPI.
        tr_id: FHPUP02100000
        """
        headers = {"tr_id": "FHPUP02100000", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "U",
            "FID_INPUT_ISCD": index_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-index-price",
            params=params, headers=headers,
        )

    async def get_index_daily_price(
        self,
        index_code: str = "0001",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Get index daily price history.
        tr_id: FHPUP02120000
        """
        headers = {"tr_id": "FHPUP02120000", "custtype": "P"}
        today = datetime.now().strftime("%Y%m%d")
        one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
        params = {
            "FID_COND_MRKT_DIV_CODE": "U",
            "FID_INPUT_ISCD": index_code,
            "FID_INPUT_DATE_1": start_date or one_year_ago,
            "FID_INPUT_DATE_2": end_date or today,
            "FID_PERIOD_DIV_CODE": "D",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-index-daily-price",
            params=params, headers=headers,
        )

    async def get_index_category_price(self) -> Dict[str, Any]:
        """
        Get index category (업종별 지수) price.
        tr_id: FHPUP02140000
        """
        headers = {"tr_id": "FHPUP02140000", "custtype": "P"}
        params = {
            "FID_COND_MRKT_DIV_CODE": "U",
            "FID_INPUT_ISCD": "0000",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-index-category-price",
            params=params, headers=headers,
        )

    # ==================================================================
    # Ranking / Screening Endpoints
    # ==================================================================

    async def get_fluctuation_rank(
        self,
        sort_code: str = "0",
        market_code: str = "0000",
    ) -> Dict[str, Any]:
        """
        Get price fluctuation ranking (등락률 순위).
        tr_id: FHPST01700000

        Args:
            sort_code: "0"=상승률, "1"=하락률
            market_code: "0000"=전체, "0001"=거래소, "1001"=코스닥
        """
        headers = {"tr_id": "FHPST01700000", "custtype": "P"}
        params = {
            "fid_cond_mrkt_div_code": "J",
            "fid_cond_scr_div_code": "20170",
            "fid_input_iscd": market_code,
            "fid_rank_sort_cls_code": sort_code,
            "fid_input_cnt_1": "0",
            "fid_prc_cls_code": "1",
            "fid_input_price_1": "",
            "fid_input_price_2": "",
            "fid_vol_cnt": "",
            "fid_trgt_cls_code": "0",
            "fid_trgt_exls_cls_code": "0",
            "fid_div_cls_code": "0",
            "fid_rsfl_rate1": "",
            "fid_rsfl_rate2": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/ranking/fluctuation",
            params=params, headers=headers,
        )

    async def get_volume_rank(
        self,
        market_code: str = "0000",
    ) -> Dict[str, Any]:
        """
        Get volume ranking (거래량 순위).
        tr_id: FHPST01750000
        """
        headers = {"tr_id": "FHPST01750000", "custtype": "P"}
        params = {
            "fid_cond_mrkt_div_code": "J",
            "fid_cond_scr_div_code": "20171",
            "fid_input_iscd": market_code,
            "fid_div_cls_code": "0",
            "fid_blng_cls_code": "0",
            "fid_trgt_cls_code": "111111111",
            "fid_trgt_exls_cls_code": "0000000000",
            "fid_input_price_1": "",
            "fid_input_price_2": "",
            "fid_vol_cnt": "",
            "fid_input_date_1": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/ranking/volume-rank",
            params=params, headers=headers,
        )

    async def get_market_cap_rank(
        self,
        market_code: str = "0000",
    ) -> Dict[str, Any]:
        """
        Get market cap ranking (시가총액 순위).
        tr_id: FHPST01740000
        """
        headers = {"tr_id": "FHPST01740000", "custtype": "P"}
        params = {
            "fid_cond_mrkt_div_code": "J",
            "fid_cond_scr_div_code": "20174",
            "fid_input_iscd": market_code,
            "fid_div_cls_code": "0",
            "fid_trgt_cls_code": "0",
            "fid_trgt_exls_cls_code": "0",
            "fid_input_price_1": "",
            "fid_input_price_2": "",
            "fid_vol_cnt": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/ranking/market-cap",
            params=params, headers=headers,
        )

    async def get_disparity_rank(
        self,
        market_code: str = "0000",
    ) -> Dict[str, Any]:
        """
        Get disparity ratio ranking (이격도 순위).
        tr_id: FHPST01780000
        """
        headers = {"tr_id": "FHPST01780000", "custtype": "P"}
        params = {
            "fid_cond_mrkt_div_code": "J",
            "fid_cond_scr_div_code": "20178",
            "fid_input_iscd": market_code,
            "fid_div_cls_code": "0",
            "fid_trgt_cls_code": "0",
            "fid_trgt_exls_cls_code": "0",
            "fid_input_price_1": "",
            "fid_input_price_2": "",
            "fid_vol_cnt": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/ranking/disparity",
            params=params, headers=headers,
        )

    async def get_near_new_highlow(
        self,
        market_code: str = "0000",
    ) -> Dict[str, Any]:
        """
        Get near new high/low stocks (신고가/신저가 근접 종목).
        tr_id: FHPST01870000
        """
        headers = {"tr_id": "FHPST01870000", "custtype": "P"}
        params = {
            "fid_cond_mrkt_div_code": "J",
            "fid_cond_scr_div_code": "20187",
            "fid_input_iscd": market_code,
            "fid_div_cls_code": "0",
            "fid_trgt_cls_code": "0",
            "fid_trgt_exls_cls_code": "0",
            "fid_input_price_1": "",
            "fid_input_price_2": "",
            "fid_vol_cnt": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/ranking/near-new-highlow",
            params=params, headers=headers,
        )

    # ==================================================================
    # Account / Balance Endpoints
    # ==================================================================

    async def get_balance_with_pnl(self) -> Dict[str, Any]:
        """
        Get account balance with realized P&L.
        tr_id: TTTC8494R
        """
        from shared.core.config import settings

        tr_id = "TTTC8494R"
        headers = {"tr_id": tr_id, "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "00",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-balance-rlz-pl",
            params=params, headers=headers,
        )

    async def get_psbl_order(self, stock_code: str) -> Dict[str, Any]:
        """
        Get orderable quantity/amount (매수가능조회).
        tr_id: TTTC8908R / VTTC8908R
        """
        from shared.core.config import settings

        tr_id = "TTTC8908R" if settings.kis_mode == "real" else "VTTC8908R"
        headers = {"tr_id": tr_id, "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "PDNO": stock_code,
            "ORD_UNPR": "0",
            "ORD_DVSN": "01",
            "CMA_EVLU_AMT_ICLD_YN": "Y",
            "OVRS_ICLD_YN": "N",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-psbl-order",
            params=params, headers=headers,
        )

    async def get_psbl_sell(self, stock_code: str) -> Dict[str, Any]:
        """
        Get sellable quantity (매도가능조회).
        tr_id: TTTC8408R
        """
        from shared.core.config import settings

        headers = {"tr_id": "TTTC8408R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "PDNO": stock_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-psbl-sell",
            params=params, headers=headers,
        )

    async def get_psbl_rvsecncl(self) -> Dict[str, Any]:
        """
        Get orders that can be cancelled/modified (정정취소가능주문조회).
        tr_id: TTTC0084R
        """
        from shared.core.config import settings

        headers = {"tr_id": "TTTC0084R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
            "INQR_DVSN_1": "0",
            "INQR_DVSN_2": "0",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-psbl-rvsecncl",
            params=params, headers=headers,
        )

    async def get_period_profit(
        self,
        start_date: str,
        end_date: str,
    ) -> Dict[str, Any]:
        """
        Get period profit/loss (기간별 손익).
        tr_id: TTTC8708R
        """
        from shared.core.config import settings

        headers = {"tr_id": "TTTC8708R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "INQR_STRT_DT": start_date,
            "INQR_END_DT": end_date,
            "SORT_DVSN": "00",
            "PDNO": "",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-period-profit",
            params=params, headers=headers,
        )

    async def get_account_balance(self) -> Dict[str, Any]:
        """
        Get investment account asset overview (투자계좌 자산현황).
        tr_id: CTRP6548R
        """
        from shared.core.config import settings

        headers = {"tr_id": "CTRP6548R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "INQR_DVSN_1": "0",
            "BSPR_BF_DT_APLY_YN": "N",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/inquire-account-balance",
            params=params, headers=headers,
        )

    # ==================================================================
    # Credit / Reserve Order Endpoints
    # ==================================================================

    async def place_credit_order(
        self,
        stock_code: str,
        order_side: str,
        quantity: int,
        price: Optional[Decimal] = None,
        order_type: str = "00",
    ) -> Dict[str, Any]:
        """
        Place credit order (신용매매).
        tr_id: TTTC0052U (buy) / TTTC0051U (sell)
        """
        from shared.core.config import settings

        tr_id = "TTTC0052U" if order_side == "BUY" else "TTTC0051U"
        headers = {"tr_id": tr_id, "custtype": "P"}
        data = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "PDNO": stock_code,
            "ORD_DVSN": order_type,
            "ORD_QTY": str(quantity),
            "ORD_UNPR": "0" if order_type == "01" else (str(int(price)) if price else "0"),
            "CRCF_DVSN_CD": "01",
        }
        return await self.client.post(
            "/uapi/domestic-stock/v1/trading/order-credit",
            json_data=data, headers=headers,
        )

    async def place_reserve_order(
        self,
        stock_code: str,
        order_side: str,
        quantity: int,
        price: Decimal,
        reserve_date: str,
    ) -> Dict[str, Any]:
        """
        Place reserve (예약) order.
        tr_id: CTSC0008U
        """
        from shared.core.config import settings

        headers = {"tr_id": "CTSC0008U", "custtype": "P"}
        data = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "PDNO": stock_code,
            "SLL_BUY_DVSN_CD": "02" if order_side == "BUY" else "01",
            "ORD_DVSN": "00",
            "ORD_QTY": str(quantity),
            "ORD_UNPR": str(int(price)),
            "RVSE_RSVN_ORD_DT": reserve_date,
        }
        return await self.client.post(
            "/uapi/domestic-stock/v1/trading/order-resv",
            json_data=data, headers=headers,
        )

    async def cancel_reserve_order(
        self,
        order_number: str,
        reserve_date: str,
    ) -> Dict[str, Any]:
        """
        Cancel reserve order (예약주문 취소).
        tr_id: CTSC0009U
        """
        from shared.core.config import settings

        headers = {"tr_id": "CTSC0009U", "custtype": "P"}
        data = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "RVSE_RSVN_ORD_DT": reserve_date,
            "RVSE_ORD_SEQ": order_number,
        }
        return await self.client.post(
            "/uapi/domestic-stock/v1/trading/order-resv-rvsecncl",
            json_data=data, headers=headers,
        )

    async def get_reserve_order_list(self) -> Dict[str, Any]:
        """
        Get reserve order conclusion list (예약주문 체결조회).
        tr_id: CTSC0004R
        """
        from shared.core.config import settings

        headers = {"tr_id": "CTSC0004R", "custtype": "P"}
        today = datetime.now().strftime("%Y%m%d")
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "INQR_STRT_DT": today,
            "INQR_END_DT": today,
            "SLL_BUY_DVSN_CD": "00",
            "CTX_AREA_FK200": "",
            "CTX_AREA_NK200": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/order-resv-ccnl",
            params=params, headers=headers,
        )

    # ==================================================================
    # Pension Endpoints
    # ==================================================================

    async def get_pension_balance(self) -> Dict[str, Any]:
        """
        Get pension account balance (퇴직연금 잔고조회).
        tr_id: TTTC2208R
        """
        from shared.core.config import settings

        headers = {"tr_id": "TTTC2208R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/pension-inquire-balance",
            params=params, headers=headers,
        )

    async def get_pension_deposit(self) -> Dict[str, Any]:
        """
        Get pension deposit (퇴직연금 예수금조회).
        tr_id: TTTC0506R
        """
        from shared.core.config import settings

        headers = {"tr_id": "TTTC0506R", "custtype": "P"}
        params = {
            "CANO": settings.kis_cano,
            "ACNT_PRDT_CD": settings.kis_account_product_code,
        }
        return await self.client.get(
            "/uapi/domestic-stock/v1/trading/pension-inquire-deposit",
            params=params, headers=headers,
        )

