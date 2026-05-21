/**
 * KIS OpenAPI Client - Direct API client for all KIS endpoints
 * 
 * Provides type-safe access to all KIS OpenAPI endpoints:
 * - Domestic Stock (quote, ranking, investor, financial, etc.)
 * - Domestic Bond
 * - Domestic Futures/Options
 * - Overseas Stock & Futures
 * - ELW
 * - ETF/ETN
 */

// Re-use the fetchJson helper from client.ts via a local copy
// (avoid circular dependency by using the same pattern)
import { tokenStorage } from './auth';
import { API_BASE_URL } from './config';

class KisApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    public code?: string
  ) {
    super(message);
    this.name = 'KisApiError';
  }
}

async function fetchKis<T = unknown>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  const token = tokenStorage.getAccessToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  const response = await fetch(url, { ...options, headers, credentials: 'include' });
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new KisApiError(
      errorData.detail || `KIS API error: HTTP ${response.status}`,
      response.status,
      errorData.code
    );
  }
  return response.json();
}

function qs(params: Record<string, string | number | undefined>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== '');
  if (entries.length === 0) return '';
  return '?' + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join('&');
}

// ====================================================================
// Domestic Stock — Quote / Price
// ====================================================================

export const kisDomesticApi = {
  // --- Already in kis.py (basic) ---
  getPrice: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/quote/${symbol}${qs({ market })}`),
  getAsking: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/asking-price/${symbol}${qs({ market })}`),
  getDaily: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/daily-price/${symbol}${qs({ market })}`),
  getTimeChart: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/time-chart/${symbol}${qs({ market })}`),
  getConclusion: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/conclusion/${symbol}${qs({ market })}`),
  getViStatus: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/vi-status/${symbol}${qs({ market })}`),

  // --- Domestic Extra Endpoints ---
  getQuoteV2: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/quote-v2/${symbol}${qs({ market })}`),
  getQuoteBalance: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/quote-balance/${symbol}${qs({ market })}`),
  getVolumePower: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/volume-power/${symbol}${qs({ market })}`),
  getDailyChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/daily-chart/${symbol}`),
  getTimeDailyChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/time-dailychart/${symbol}`),
  getConclusionTime: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/conclusion-time/${symbol}${qs({ market })}`),
  getDailyTradeVolume: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/daily-trade-volume/${symbol}${qs({ market })}`),
  getElwPrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw-price/${symbol}`),
  searchStock: (keyword: string) =>
    fetchKis(`/api/v1/kis/search-stock${qs({ keyword })}`),

  // --- Overtime ---
  getOvertimePrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/overtime-price/${symbol}`),
  getOvertimeAsking: (symbol: string) =>
    fetchKis(`/api/v1/kis/overtime-asking/${symbol}`),
  getOvertimeConclusion: (symbol: string) =>
    fetchKis(`/api/v1/kis/overtime-conclusion/${symbol}`),
  getOvertimeFluctuation: () =>
    fetchKis(`/api/v1/kis/overtime-fluctuation`),
  getOvertimeVolume: () =>
    fetchKis(`/api/v1/kis/overtime-volume`),
  getOvertimeExpTrans: () =>
    fetchKis(`/api/v1/kis/overtime-exp-fluct`),
  getDailyOvertimePrice: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/${symbol}/daily-overtime-price${qs({ market })}`),

  // --- Rankings ---
  getFluctuationDetail: () =>
    fetchKis(`/api/v1/kis/ranking/fluctuation-detail`),
  getVolumeSurge: () =>
    fetchKis(`/api/v1/kis/ranking/volume-surge`),
  getNewHighlow: () =>
    fetchKis(`/api/v1/kis/ranking/new-highlow`),
  getBulkTrans: () =>
    fetchKis(`/api/v1/kis/ranking/bulk-trans`),
  getCaptureUplow: () =>
    fetchKis(`/api/v1/kis/ranking/capture-uplow`),
  getTradeTurnover: () =>
    fetchKis(`/api/v1/kis/ranking/trade-turnover`),
  getTradeVolume: () =>
    fetchKis(`/api/v1/kis/ranking/trade-volume`),
  getTradeByAmount: () =>
    fetchKis(`/api/v1/kis/ranking/trade-by-amount`),
  getTradePbmn: () =>
    fetchKis(`/api/v1/kis/ranking/trade-pbmn`),
  getTopInterest: () =>
    fetchKis(`/api/v1/kis/ranking/top-interest`),
  getShortSale: (symbol: string) =>
    fetchKis(`/api/v1/kis/ranking/short-sale/${symbol}`),
  getPbarTratio: () =>
    fetchKis(`/api/v1/kis/ranking/pbar-tratio`),
  getPreferDisparity: () =>
    fetchKis(`/api/v1/kis/ranking/prefer-disparity`),
  getProfitAssetIndex: () =>
    fetchKis(`/api/v1/kis/ranking/profit-asset-index`),
  getTradedByCompany: () =>
    fetchKis(`/api/v1/kis/ranking/traded-by-company`),

  // --- Expected ---
  getExpClosingPrice: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/expected/closing/${symbol}${qs({ market })}`),
  getExpPriceTrend: () =>
    fetchKis(`/api/v1/kis/expected/price-trend`),
  getExpTransUpdown: () =>
    fetchKis(`/api/v1/kis/expected/trans-updown`),
  getExpIndexTrend: () =>
    fetchKis(`/api/v1/kis/expected/index-trend`),
  getExpTotalIndex: () =>
    fetchKis(`/api/v1/kis/expected/total-index`),

  // --- Investor / Program ---
  getInvestor: (symbol: string) =>
    fetchKis(`/api/v1/kis/investor/${symbol}`),
  getInvestorDaily: () =>
    fetchKis(`/api/v1/kis/investor/daily-by-market`),
  getInvestorTime: () =>
    fetchKis(`/api/v1/kis/investor/time-by-market`),
  getInvestorTradeByStock: (symbol: string) =>
    fetchKis(`/api/v1/kis/investor/by-stock-daily/${symbol}`),
  getInvestorTrendEstimate: (symbol: string) =>
    fetchKis(`/api/v1/kis/investor/trend-estimate/${symbol}`),
  getMember: (symbol: string) =>
    fetchKis(`/api/v1/kis/member/${symbol}`),
  getMemberDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/member/daily/${symbol}`),
  getFrgnmemPchsTrend: (symbol: string) =>
    fetchKis(`/api/v1/kis/foreign/pchs-trend${qs({ symbol })}`),
  getFrgnmemTradeEstimate: () =>
    fetchKis(`/api/v1/kis/foreign/trade-estimate`),
  getFrgnmemTradeTrend: (symbol: string) =>
    fetchKis(`/api/v1/kis/foreign/trade-trend${qs({ symbol })}`),
  getProgramTradeByStock: (symbol: string) =>
    fetchKis(`/api/v1/kis/program/by-stock/${symbol}`),
  getProgramTradeByStockDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/program/by-stock-daily/${symbol}`),
  getCompProgramTradeToday: () =>
    fetchKis(`/api/v1/kis/program/today`),
  getCompProgramTradeDaily: () =>
    fetchKis(`/api/v1/kis/program/daily`),
  getInvestorProgramTradeToday: () =>
    fetchKis(`/api/v1/kis/program/investor-today`),

  // --- Financial ---
  getFinanceRatio: (symbol: string) =>
    fetchKis(`/api/v1/kis/financial/${symbol}/ratio-all`),
  getFinanceFinancialRatio: (symbol: string) =>
    fetchKis(`/api/v1/kis/financial/${symbol}/financial-ratio`),
  getFinanceOtherRatios: (symbol: string) =>
    fetchKis(`/api/v1/kis/financial/${symbol}/other-ratios`),
  getInvestOpbysec: (symbol: string) =>
    fetchKis(`/api/v1/kis/invest-opbysec/${symbol}`),
  getDividendRate: (symbol: string) =>
    fetchKis(`/api/v1/kis/financial/${symbol}/dividend-rate`),

  // --- Credit / Short / Lending ---
  getDailyCreditBalance: (symbol: string) =>
    fetchKis(`/api/v1/kis/credit/daily/${symbol}`),
  getCreditByCompany: (symbol: string) =>
    fetchKis(`/api/v1/kis/credit/by-company/${symbol}`),
  getDailyLoanTrans: (symbol: string) =>
    fetchKis(`/api/v1/kis/credit/daily-loan/${symbol}`),
  getLendableByCompany: (symbol: string) =>
    fetchKis(`/api/v1/kis/lendable/${symbol}`),

  // --- KSD Corporate Actions ---
  getKsdDividend: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/dividend-detail`),
  getKsdBonusIssue: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/bonus-issue`),
  getKsdPaidinCapin: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/paidin-capital`),
  getKsdCapDcrs: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/cap-dcrs`),
  getKsdRevSplit: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/rev-split`),
  getKsdMergerSplit: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/merger-split`),
  getKsdForfeit: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/forfeit`),
  getKsdPubOffer: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/pub-offer`),
  getKsdPurreq: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/purreq`),
  getKsdMandDeposit: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/mand-deposit`),
  getKsdSharehldMeet: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/sharehld-meet`),
  getKsdListInfo: (symbol: string) =>
    fetchKis(`/api/v1/kis/corporate/${symbol}/list-info`),

  // --- Index ---
  getIndexCategory: (code = '0001') =>
    fetchKis(`/api/v1/kis/index/${code}/category`),
  getIndexTick: (symbol: string) =>
    fetchKis(`/api/v1/kis/index/tick/${symbol}`),
  getIndexTime: (symbol: string) =>
    fetchKis(`/api/v1/kis/index/time/${symbol}`),
  getDailyIndexChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/index-chart/${symbol}`),
  getTimeIndexChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/index-chart/${symbol}/time`),

  // --- Market Info ---
  getMarketTime: () =>
    fetchKis(`/api/v1/kis/market/time`),
  getMarketValue: (symbol = '0001') =>
    fetchKis(`/api/v1/kis/financial/${symbol}/market-value`),
  getMktfunds: () =>
    fetchKis(`/api/v1/kis/mktfunds`),
  getHoliday: () =>
    fetchKis(`/api/v1/kis/market/holiday`),

  // --- Condition Search ---
  getPsearchTitle: () =>
    fetchKis(`/api/v1/kis/psearch/titles`),
  getPsearchResult: (seqNo: string) =>
    fetchKis(`/api/v1/kis/psearch/result${qs({ seq_no: seqNo })}`),

  // --- Watchlist / Interest Group ---
  getInterestGroupList: () =>
    fetchKis(`/api/v1/kis/watchlist/groups`),
  getInterestStockList: (group: string) =>
    fetchKis(`/api/v1/kis/watchlist/groups/${group}/stocks`),
  getInterestMultiPrice: (symbols: string) =>
    fetchKis(`/api/v1/kis/watchlist/multi-price${qs({ symbols })}`),

  // --- Account ---
  getBalance: () =>
    fetchKis(`/api/v1/kis/account/balance`),
  getAccountBalance: () =>
    fetchKis(`/api/v1/kis/account/balance-full`),
  getAccountSummary: () =>
    fetchKis(`/api/v1/kis/account/summary`),
  getBalanceRlzPl: () =>
    fetchKis(`/api/v1/kis/account/realized-pl`),
  getCcnl: () =>
    fetchKis(`/api/v1/kis/account/ccnl`),
  getDailyCcld: () =>
    fetchKis(`/api/v1/kis/account/daily-ccld`),
  getPeriodTradeProfit: () =>
    fetchKis(`/api/v1/kis/account/period-trade-profit`),
  getCreditPsamount: () =>
    fetchKis(`/api/v1/kis/account/credit-amount`),
  getIntgrMargin: () =>
    fetchKis(`/api/v1/kis/account/margin`),
  getAfterHourBalance: () =>
    fetchKis(`/api/v1/kis/account/after-hour-balance`),

  // --- Orders ---
  orderCash: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/order/cash`, { method: 'POST', body: JSON.stringify(body) }),
  orderCredit: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/order/credit`, { method: 'POST', body: JSON.stringify(body) }),
  orderCancel: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/order/cancel`, { method: 'POST', body: JSON.stringify(body) }),
  getPsblCancel: () =>
    fetchKis(`/api/v1/kis/account/cancel-available`),
  orderReserve: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/order/reserve`, { method: 'POST', body: JSON.stringify(body) }),
  getReserveCcnl: () =>
    fetchKis(`/api/v1/kis/order/reserve-list`),

  // --- Misc ---
  getHtsTopView: () =>
    fetchKis(`/api/v1/kis/hts-top-view`),
};

// ====================================================================
// Bond API
// ====================================================================

export const kisBondApi = {
  getPrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/price-full`),
  getAsking: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/asking`),
  getDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/daily-full`),
  getDailyChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/daily-chart`),
  getIssueInfo: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/issue-info`),
  getAvgUnit: (symbol: string) =>
    fetchKis(`/api/v1/kis/bond/${symbol}/avg-unit`),
  searchBond: (keyword: string) =>
    fetchKis(`/api/v1/kis/bond/search-full${qs({ keyword })}`),
  getBalance: () =>
    fetchKis(`/api/v1/kis/bond/balance`),
  getCcnl: () =>
    fetchKis(`/api/v1/kis/bond/ccnl`),
  getDailyCcld: () =>
    fetchKis(`/api/v1/kis/bond/daily-ccld`),
  getOrderable: () =>
    fetchKis(`/api/v1/kis/bond/orderable`),
  getCancelAvailable: () =>
    fetchKis(`/api/v1/kis/bond/cancel-available`),
  buy: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/bond/buy`, { method: 'POST', body: JSON.stringify(body) }),
  sell: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/bond/sell`, { method: 'POST', body: JSON.stringify(body) }),
  cancel: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/bond/cancel`, { method: 'POST', body: JSON.stringify(body) }),
};

// ====================================================================
// Futures / Options API
// ====================================================================

export const kisFuturesApi = {
  getPrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/futures/${symbol}/price`),
  getAsking: (symbol: string) =>
    fetchKis(`/api/v1/kis/futures/${symbol}/asking`),
  getDailyChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/futures/${symbol}/daily-chart`),
  getTimeChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/futures/${symbol}/time-chart`),
  getExpPrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/futures/${symbol}/exp-price`),
  getDisplayBoardFutures: () =>
    fetchKis(`/api/v1/kis/futures/display/futures`),
  getDisplayBoardOptions: () =>
    fetchKis(`/api/v1/kis/futures/display/options`),
  getDisplayBoardFuturesPut: () =>
    fetchKis(`/api/v1/kis/futures/board/callput`),
  getDisplayBoardOptionsPut: () =>
    fetchKis(`/api/v1/kis/futures/board/top`),
  getBalance: () =>
    fetchKis(`/api/v1/kis/futures/balance`),
  getSettlementPl: () =>
    fetchKis(`/api/v1/kis/futures/balance/settlement-pl`),
  getValuationPl: () =>
    fetchKis(`/api/v1/kis/futures/balance/valuation-pl`),
  getCcnl: () =>
    fetchKis(`/api/v1/kis/futures/ccnl`),
  getCcnlBstime: () =>
    fetchKis(`/api/v1/kis/futures/ccnl-bstime`),
  getDailyFee: () =>
    fetchKis(`/api/v1/kis/futures/daily-fee`),
  getDeposit: () =>
    fetchKis(`/api/v1/kis/futures/deposit`),
  getOrderable: () =>
    fetchKis(`/api/v1/kis/futures/orderable`),
  order: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/futures/order`, { method: 'POST', body: JSON.stringify(body) }),
  cancelOrder: (body: Record<string, unknown>) =>
    fetchKis(`/api/v1/kis/futures/order/cancel`, { method: 'POST', body: JSON.stringify(body) }),
  getNgtBalance: () =>
    fetchKis(`/api/v1/kis/futures/ngt/balance`),
  getNgtCcnl: () =>
    fetchKis(`/api/v1/kis/futures/ngt/ccnl`),
  getNgtOrderable: () =>
    fetchKis(`/api/v1/kis/futures/ngt/orderable`),
  getNgtMargin: () =>
    fetchKis(`/api/v1/kis/futures/ngt/margin`),
};

// ====================================================================
// Overseas Stock & Futures API
// ====================================================================

export const kisOverseasApi = {
  // --- Stock Quote / Price ---
  getPrice: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/price`),
  getPriceDetail: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/price-detail`),
  getDaily: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/daily`),
  getAsking: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/asking`),
  getCcnl: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/ccnl`),
  getDailyChart: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/daily-chart`),
  getTimeChart: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/time-chart`),
  getIndexChart: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/index-chart`),
  getDailyIndex: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/daily-index`),
  getStockDetail: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/stock-detail`),
  getSearchInfo: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/search-info`),
  getIndustryTheme: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/industry-theme`),
  search: (keyword: string, exchange = '') =>
    fetchKis(`/api/v1/kis/overseas/stock/search${qs({ keyword, exchange })}`),
  getNews: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/news`),
  getMarketCap: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/market-cap`),
  getVolumePower: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/volume`),
  getUpdown: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/updown`),
  getDelayedAsking: (exchange: string, symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/${exchange}/${symbol}/delayed-asking`),
  getMarketTime: () =>
    fetchKis(`/api/v1/kis/overseas/market-time`),
  getHoliday: () =>
    fetchKis(`/api/v1/kis/overseas/holiday`),

  // --- Stock Account / Trading ---
  getBalance: () =>
    fetchKis(`/api/v1/kis/overseas/stock/balance-full`),
  getPresentBalance: () =>
    fetchKis(`/api/v1/kis/overseas/stock/present-balance`),
  getPaymentBalance: () =>
    fetchKis(`/api/v1/kis/overseas/stock/payment-balance`),
  getOpenOrders: () =>
    fetchKis(`/api/v1/kis/overseas/stock/open-orders`),
  getDailyCcld: () =>
    fetchKis(`/api/v1/kis/overseas/stock/daily-ccld`),
  getDailyOrder: () =>
    fetchKis(`/api/v1/kis/overseas/stock/daily-order`),
  getPeriodCcld: (start: string, end: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/period-ccld${qs({ start, end })}`),
  getPeriodProfit: (start: string, end: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/period-profit${qs({ start, end })}`),
  getUnsettled: () =>
    fetchKis(`/api/v1/kis/overseas/stock/unsettled`),
  getOrderable: () =>
    fetchKis(`/api/v1/kis/overseas/stock/orderable`),
  order: (exchange: string, symbol: string, side: string, qty: number, price = '0') =>
    fetchKis(`/api/v1/kis/overseas/stock/order${qs({ exchange, symbol, side, qty, price })}`, { method: 'POST' }),
  cancelOrder: (orderNo: string) =>
    fetchKis(`/api/v1/kis/overseas/stock/order/cancel${qs({ order_no: orderNo })}`, { method: 'POST' }),
  reserveOrder: (exchange: string, symbol: string, side: string, qty: number, price = '0') =>
    fetchKis(`/api/v1/kis/overseas/stock/order/reserve${qs({ exchange, symbol, side, qty, price })}`, { method: 'POST' }),
  getReserveList: () =>
    fetchKis(`/api/v1/kis/overseas/stock/reserve-list`),
  daytimeOrder: (exchange: string, symbol: string, side: string, qty: number, price = '0') =>
    fetchKis(`/api/v1/kis/overseas/stock/daytime-order${qs({ exchange, symbol, side, qty, price })}`, { method: 'POST' }),

  // --- Futures / Options ---
  getFuturesPrice: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/price`),
  getFuturesDailyChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/daily-chart`),
  getFuturesTimeChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/time-chart`),
  getFuturesOptChart: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/opt-chart`),
  getFuturesContract: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/contract`),
  getFuturesOptDetail: (symbol: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/${symbol}/opt-detail`),
  getFuturesBalance: () =>
    fetchKis(`/api/v1/kis/overseas/futureoption/balance`),
  getFuturesCcnl: () =>
    fetchKis(`/api/v1/kis/overseas/futureoption/ccnl`),
  getFuturesDeposit: () =>
    fetchKis(`/api/v1/kis/overseas/futureoption/deposit`),
  getFuturesMargin: () =>
    fetchKis(`/api/v1/kis/overseas/futureoption/margin`),
  futuresOrder: (symbol: string, side: string, qty: number, price = '0') =>
    fetchKis(`/api/v1/kis/overseas/futureoption/order${qs({ symbol, side, qty, price })}`, { method: 'POST' }),
  futuresCancelOrder: (orderNo: string) =>
    fetchKis(`/api/v1/kis/overseas/futureoption/order/cancel${qs({ order_no: orderNo })}`, { method: 'POST' }),
};

// ====================================================================
// ELW API
// ====================================================================

export const kisElwApi = {
  getCompareStocks: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/compare-stocks`),
  condSearch: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/cond-search${qs(params)}`),
  getExpirationStocks: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/expiration-stocks${qs(params)}`),
  getIndicatorRank: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/indicator-rank${qs(params)}`),
  getIndicatorTrendCcnl: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/indicator-trend/ccnl`),
  getIndicatorTrendDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/indicator-trend/daily`),
  getIndicatorTrendMinute: (symbol: string, interval = '60') =>
    fetchKis(`/api/v1/kis/elw/${symbol}/indicator-trend/minute${qs({ interval })}`),
  getLpTradeTrend: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/lp-trade-trend`),
  getNewlyListed: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/newly-listed${qs(params)}`),
  getQuickChange: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/quick-change${qs(params)}`),
  getSensitivityRank: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/sensitivity-rank${qs(params)}`),
  getSensitivityTrendCcnl: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/sensitivity-trend/ccnl`),
  getSensitivityTrendDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/sensitivity-trend/daily`),
  getUdrlAssetList: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/udrl-asset-list${qs(params)}`),
  getUdrlAssetPrice: (udrlSymbol: string, params: Record<string, string> = {}) =>
    fetchKis(`/api/v1/kis/elw/udrl-asset-price${qs({ udrl_symbol: udrlSymbol, ...params })}`),
  getUpdownRate: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/updown-rate${qs(params)}`),
  getVolatilityTrendCcnl: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/volatility-trend/ccnl`),
  getVolatilityTrendDaily: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/volatility-trend/daily`),
  getVolatilityTrendMinute: (symbol: string, interval = '60') =>
    fetchKis(`/api/v1/kis/elw/${symbol}/volatility-trend/minute${qs({ interval })}`),
  getVolatilityTrendTick: (symbol: string) =>
    fetchKis(`/api/v1/kis/elw/${symbol}/volatility-trend/tick`),
  getVolumeRank: (params: Record<string, string>) =>
    fetchKis(`/api/v1/kis/elw/volume-rank${qs(params)}`),
};

// ====================================================================
// ETF/ETN API
// ====================================================================

export const kisEtfApi = {
  getComponentStocks: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/etf/${symbol}/components${qs({ market })}`),
  getPrice: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/etf/${symbol}${qs({ market })}`),
  getNavDaily: (symbol: string, start: string, end: string, market = 'J') =>
    fetchKis(`/api/v1/kis/etf/${symbol}/nav-daily${qs({ start, end, market })}`),
  getNavTime: (symbol: string, interval = '60', market = 'E') =>
    fetchKis(`/api/v1/kis/etf/${symbol}/nav-time${qs({ interval, market })}`),
  getNavTrend: (symbol: string, market = 'J') =>
    fetchKis(`/api/v1/kis/etf/${symbol}/nav-trend${qs({ market })}`),
};

// ====================================================================
// WebSocket Types API
// ====================================================================

export interface KisWsType {
  category: string;
  name: string;
  description: string;
  tr_id: string;
}

export interface KisWsTypesResponse {
  total: number;
  categories: string[];
  types: KisWsType[];
}

export const kisWsApi = {
  /** 전체 WS 구독 유형 조회 */
  getWsTypes: (category?: string): Promise<KisWsTypesResponse> =>
    fetchKis<KisWsTypesResponse>(`/api/v1/kis/ws-types${category ? qs({ category }) : ''}`),
};

export { KisApiError };
