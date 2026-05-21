/**
 * Technical Indicators Library
 * Pure functions for computing technical analysis indicators from OHLCV data.
 */
import type { CandlestickData, LineData, HistogramData } from 'lightweight-charts';

// Types
export interface BollingerBands {
  upper: LineData[];
  middle: LineData[];
  lower: LineData[];
}

export interface MACDData {
  macd: LineData[];
  signal: LineData[];
  histogram: HistogramData[];
}

export interface StochasticData {
  k: LineData[];
  d: LineData[];
}

export interface AllIndicators {
  sma20?: LineData[];
  sma50?: LineData[];
  sma200?: LineData[];
  ema12?: LineData[];
  ema26?: LineData[];
  bollingerBands?: BollingerBands;
  rsi?: LineData[];
  macd?: MACDData;
  atr?: LineData[];
  stochastic?: StochasticData;
  vwap?: LineData[];
  sar?: LineData[];
}

/**
 * Simple Moving Average
 */
export function calculateSMA(data: CandlestickData[], period: number): LineData[] {
  const result: LineData[] = [];
  for (let i = period - 1; i < data.length; i++) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j++) {
      sum += data[j].close;
    }
    result.push({ time: data[i].time, value: sum / period });
  }
  return result;
}

/**
 * Exponential Moving Average
 */
export function calculateEMA(data: CandlestickData[], period: number): LineData[] {
  if (data.length < period) return [];
  const multiplier = 2 / (period + 1);
  let ema = 0;

  // Initial SMA for seed
  for (let i = 0; i < period; i++) {
    ema += data[i].close;
  }
  ema /= period;

  const result: LineData[] = [{ time: data[period - 1].time, value: ema }];

  for (let i = period; i < data.length; i++) {
    ema = (data[i].close - ema) * multiplier + ema;
    result.push({ time: data[i].time, value: ema });
  }

  return result;
}

/**
 * Bollinger Bands
 */
export function calculateBollingerBands(
  data: CandlestickData[],
  period: number = 20,
  stdDev: number = 2,
): BollingerBands {
  const upper: LineData[] = [];
  const middle: LineData[] = [];
  const lower: LineData[] = [];

  for (let i = period - 1; i < data.length; i++) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j++) {
      sum += data[j].close;
    }
    const sma = sum / period;

    let variance = 0;
    for (let j = i - period + 1; j <= i; j++) {
      variance += Math.pow(data[j].close - sma, 2);
    }
    const std = Math.sqrt(variance / period);

    middle.push({ time: data[i].time, value: sma });
    upper.push({ time: data[i].time, value: sma + stdDev * std });
    lower.push({ time: data[i].time, value: sma - stdDev * std });
  }

  return { upper, middle, lower };
}

/**
 * Relative Strength Index
 */
export function calculateRSI(data: CandlestickData[], period: number = 14): LineData[] {
  if (data.length < period + 1) return [];
  const result: LineData[] = [];
  let avgGain = 0;
  let avgLoss = 0;

  // Initial average
  for (let i = 1; i <= period; i++) {
    const change = data[i].close - data[i - 1].close;
    if (change >= 0) avgGain += change;
    else avgLoss += Math.abs(change);
  }
  avgGain /= period;
  avgLoss /= period;

  const rs = avgLoss === 0 ? 100 : avgGain / avgLoss;
  result.push({ time: data[period].time, value: 100 - 100 / (1 + rs) });

  for (let i = period + 1; i < data.length; i++) {
    const change = data[i].close - data[i - 1].close;
    const gain = change >= 0 ? change : 0;
    const loss = change < 0 ? Math.abs(change) : 0;

    avgGain = (avgGain * (period - 1) + gain) / period;
    avgLoss = (avgLoss * (period - 1) + loss) / period;

    const rsi = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
    result.push({ time: data[i].time, value: rsi });
  }

  return result;
}

/**
 * MACD (Moving Average Convergence/Divergence)
 */
export function calculateMACD(
  data: CandlestickData[],
  fastPeriod: number = 12,
  slowPeriod: number = 26,
  signalPeriod: number = 9,
): MACDData {
  const fastEMA = calculateEMA(data, fastPeriod);
  const slowEMA = calculateEMA(data, slowPeriod);

  const macdLine: LineData[] = [];
  const slowStartIdx = fastPeriod > slowPeriod ? 0 : slowPeriod - fastPeriod;

  for (let i = slowStartIdx; i < fastEMA.length; i++) {
    const slowIdx = i - (fastEMA.length - slowEMA.length);
    if (slowIdx >= 0 && slowIdx < slowEMA.length) {
      macdLine.push({
        time: fastEMA[i].time,
        value: fastEMA[i].value - slowEMA[slowIdx].value,
      });
    }
  }

  // Signal line (EMA of MACD)
  const signal: LineData[] = [];
  if (macdLine.length >= signalPeriod) {
    const multiplier = 2 / (signalPeriod + 1);
    let ema = 0;
    for (let i = 0; i < signalPeriod; i++) {
      ema += macdLine[i].value;
    }
    ema /= signalPeriod;
    signal.push({ time: macdLine[signalPeriod - 1].time, value: ema });

    for (let i = signalPeriod; i < macdLine.length; i++) {
      ema = (macdLine[i].value - ema) * multiplier + ema;
      signal.push({ time: macdLine[i].time, value: ema });
    }
  }

  // Histogram
  const histogram: HistogramData[] = [];
  const signalOffset = macdLine.length - signal.length;
  for (let i = 0; i < signal.length; i++) {
    const diff = macdLine[i + signalOffset].value - signal[i].value;
    histogram.push({
      time: signal[i].time,
      value: diff,
      color: diff >= 0 ? '#22c55e' : '#ef4444',
    });
  }

  return { macd: macdLine, signal, histogram };
}

/**
 * Average True Range
 */
export function calculateATR(data: CandlestickData[], period: number = 14): LineData[] {
  if (data.length < period + 1) return [];
  const result: LineData[] = [];

  const trueRanges: number[] = [];
  for (let i = 1; i < data.length; i++) {
    const tr = Math.max(
      data[i].high - data[i].low,
      Math.abs(data[i].high - data[i - 1].close),
      Math.abs(data[i].low - data[i - 1].close),
    );
    trueRanges.push(tr);
  }

  // Initial ATR (simple average of first period)
  let atr = 0;
  for (let i = 0; i < period; i++) {
    atr += trueRanges[i];
  }
  atr /= period;
  result.push({ time: data[period].time, value: atr });

  for (let i = period; i < trueRanges.length; i++) {
    atr = (atr * (period - 1) + trueRanges[i]) / period;
    result.push({ time: data[i + 1].time, value: atr });
  }

  return result;
}

/**
 * Stochastic Oscillator
 */
export function calculateStochastic(
  data: CandlestickData[],
  kPeriod: number = 14,
  dPeriod: number = 3,
): StochasticData {
  const kValues: LineData[] = [];

  for (let i = kPeriod - 1; i < data.length; i++) {
    let high = -Infinity;
    let low = Infinity;
    for (let j = i - kPeriod + 1; j <= i; j++) {
      if (data[j].high > high) high = data[j].high;
      if (data[j].low < low) low = data[j].low;
    }
    const k = high === low ? 50 : ((data[i].close - low) / (high - low)) * 100;
    kValues.push({ time: data[i].time, value: k });
  }

  // %D = SMA of %K
  const dValues: LineData[] = [];
  for (let i = dPeriod - 1; i < kValues.length; i++) {
    let sum = 0;
    for (let j = i - dPeriod + 1; j <= i; j++) {
      sum += kValues[j].value;
    }
    dValues.push({ time: kValues[i].time, value: sum / dPeriod });
  }

  return { k: kValues, d: dValues };
}

/**
 * Volume Weighted Average Price
 */
export function calculateVWAP(
  data: CandlestickData[],
  volumeData: HistogramData[],
): LineData[] {
  if (data.length === 0 || volumeData.length === 0) return [];
  if (data.length !== volumeData.length) return [];

  const result: LineData[] = [];
  let cumulativeTPV = 0;
  let cumulativeVolume = 0;

  for (let i = 0; i < data.length; i++) {
    const typicalPrice = (data[i].high + data[i].low + data[i].close) / 3;
    const volume = volumeData[i]?.value || 0;
    cumulativeTPV += typicalPrice * volume;
    cumulativeVolume += volume;

    const vwap = cumulativeVolume > 0 ? cumulativeTPV / cumulativeVolume : typicalPrice;
    result.push({ time: data[i].time, value: vwap });
  }

  return result;
}

/**
 * Parabolic SAR
 */
export function calculateParabolicSAR(
  data: CandlestickData[],
  acceleration: number = 0.02,
  maximum: number = 0.2,
): LineData[] {
  if (data.length < 2) return [];
  const result: LineData[] = [];

  let isLong = data[1].close > data[0].close;
  let af = acceleration;
  let ep = isLong ? data[0].high : data[0].low;
  let sar = isLong ? data[0].low : data[0].high;

  result.push({ time: data[0].time, value: sar });

  for (let i = 1; i < data.length; i++) {
    const prevSar = sar;
    sar = prevSar + af * (ep - prevSar);

    // Constrain SAR against prior bars to prevent penetration
    if (isLong) {
      sar = Math.min(sar, data[i - 1].low);
      if (i >= 2) sar = Math.min(sar, data[i - 2].low);
    } else {
      sar = Math.max(sar, data[i - 1].high);
      if (i >= 2) sar = Math.max(sar, data[i - 2].high);
    }

    if (isLong) {
      if (data[i].low < sar) {
        isLong = false;
        sar = ep;
        ep = data[i].low;
        af = acceleration;
      } else {
        if (data[i].high > ep) {
          ep = data[i].high;
          af = Math.min(af + acceleration, maximum);
        }
      }
    } else {
      if (data[i].high > sar) {
        isLong = true;
        sar = ep;
        ep = data[i].high;
        af = acceleration;
      } else {
        if (data[i].low < ep) {
          ep = data[i].low;
          af = Math.min(af + acceleration, maximum);
        }
      }
    }

    result.push({ time: data[i].time, value: sar });
  }

  return result;
}

/**
 * Calculate all available indicators for the given data.
 * Automatically skips indicators that require more data than available.
 */
export function calculateAllIndicators(
  data: CandlestickData[],
  volumeData?: HistogramData[],
): AllIndicators {
  if (data.length === 0) return {};

  const result: AllIndicators = {};

  // Short-period indicators (always available with sufficient data)
  if (data.length >= 20) {
    result.sma20 = calculateSMA(data, 20);
    result.bollingerBands = calculateBollingerBands(data, 20, 2);
    result.ema12 = calculateEMA(data, 12);
    result.ema26 = calculateEMA(data, 26);
    result.rsi = calculateRSI(data, 14);
    result.atr = calculateATR(data, 14);
    result.stochastic = calculateStochastic(data, 14, 3);
    result.sar = calculateParabolicSAR(data);
  }

  // Medium-period indicators
  if (data.length >= 50) {
    result.sma50 = calculateSMA(data, 50);
    result.macd = calculateMACD(data, 12, 26, 9);
  }

  // Long-period indicators
  if (data.length >= 200) {
    result.sma200 = calculateSMA(data, 200);
  }

  // Volume-dependent indicators
  if (volumeData && volumeData.length > 0) {
    result.vwap = calculateVWAP(data, volumeData);
  }

  return result;
}
