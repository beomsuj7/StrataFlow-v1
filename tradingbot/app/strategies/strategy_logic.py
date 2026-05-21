import logging
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, Dict
import warnings
import time
import os
import random

logger = logging.getLogger(__name__)
import sys
from io import StringIO

try:
    from numba import jit
except ImportError:
    # numba is optional -- provide a no-op decorator fallback
    def jit(*args, **kwargs):  # type: ignore[misc]
        def decorator(func):
            return func
        if args and callable(args[0]):
            return args[0]
        return decorator

warnings.filterwarnings('ignore')

# -- Load overrides from shared config if available ---------------------------
def _load_config_overrides() -> dict:
    """Load strategy config overrides from shared.core.config or environment."""
    overrides: dict = {}
    try:
        # Try loading from centralized config
        from shared.core.config import settings
        if hasattr(settings, 'strategy_initial_capital'):
            overrides['INITIAL_CAPITAL'] = settings.strategy_initial_capital
        if hasattr(settings, 'strategy_commission_rate'):
            overrides['COMMISSION_RATE'] = settings.strategy_commission_rate
        if hasattr(settings, 'strategy_max_positions'):
            overrides['MAX_POSITIONS'] = settings.strategy_max_positions
    except ImportError:
        pass

    # Environment variable overrides (highest priority)
    env_mappings = {
        'STRATEGY_INITIAL_CAPITAL': ('INITIAL_CAPITAL', int),
        'STRATEGY_MAX_POSITIONS': ('MAX_POSITIONS', int),
        'STRATEGY_COMMISSION_RATE': ('COMMISSION_RATE', float),
        'STRATEGY_RISK_PCT': ('RISK_PCT_PER_TRADE', float),
        'STRATEGY_MAX_ALLOC': ('MAX_ALLOCATION_PER_STOCK', float),
        'STRATEGY_MIN_ADX': ('STRATEGY.MIN_ADX', int),
    }
    for env_key, (config_key, cast_fn) in env_mappings.items():
        val = os.environ.get(env_key)
        if val is not None:
            overrides[config_key] = cast_fn(val)

    return overrides


# [0] 글로벌 설정 (IMPROVED VERSION)
# NOTE: COMMISSION_RATE uses conservative backtest rate.
# Canonical rates: shared.core.constants.KRXFeeRates
# Values can be overridden via environment variables (STRATEGY_*) or shared config.
CONFIG = {
    # 1.자금 및 비용 설정
    'INITIAL_CAPITAL': 10_000_000,
    'MAX_POSITIONS': 10,              
    'COMMISSION_RATE': 0.003,       # KRXFeeRates.BACKTEST_COMMISSION_RATE (0.3%)
    
    # 2.리스크 관리
    'RISK_PCT_PER_TRADE': 0.04,      
    'MAX_ALLOCATION_PER_STOCK': 0.20, # [변경] 20% -> 15% (분산 효과 증대)
    'BASE_SLIPPAGE': 0.0030,         
    
    # 3.유니버스 필터링
    'MIN_TRADING_VALUE': 500_000_000, 
    'MIN_PRICE': 1000,
    
    # 4.테스트 기간
    'START_DATE': "2014-01-01",
    'END_DATE': "2025-12-31",
    'CACHE_DIR': "stock_data1",
    'MAX_DAILY_CANDIDATES': 10,

    # 5.전략 파라미터
    'STRATEGY': {
        'MIN_ADX': 20,               # [변경] 20 (확실한 추세장만 진입)
        'ATR_MULTIPLIER_SL': 1.5,    # [변경] 2.0 -> 2.5 (노이즈로 인한 잦은 손절 방지)
        'ATR_MULTIPLIER_TP': 8.0,    # [변경] 목표 수익 더 길게
    },
    
    # 6.결과 출력 설정
    'RESULT_FILE': 'VWAPTestResult.txt',
    
    # 7.3분봉 생성 설정
    'INTRADAY': {
        'MARKET_OPEN_MINUTES': 9 * 60,     
        'MARKET_CLOSE_MINUTES': 15 * 60 + 30,
        'BAR_MINUTES': 3,
        'SEED': 42,
    },
    
    # 8.진입/청산 조건
    'ENTRY': {
        'MIN_BAR_IDX': 5,            # [변경] 10 -> 5 (오전장 빠른 진입 허용)
        'VOL_RATIO_MIN': 2,        # [변경] 1.3 -> 1.5 (거래량 폭발 조건 강화)
        'RSI_MIN': 45,               # [변경] 범위 소폭 조정
        'RSI_MAX': 70,               
        'DISPARITY_MAX': 0.15,       # (이격도 과열 방지 강화)
        'UPPER_SHADOW_RATIO': 0.5,   
    },
    
    # 9. 물타기/불타기 설정
    'ADD_ON': {
        'ENABLE': False,
        'MAX_PYRAMID_COUNT': 2,      # 불타기 최대 2회
        'MAX_WATER_COUNT': 1,        # [변경] 물타기 제거 (Trend Follow 원칙)
        
        'PYRAMID_ROI_TRIGGER': 0.03, # [변경] +5% -> +3% (불타기 더 자주 시도)
        'WATER_ROI_TRIGGER': -0.05,  
        
        'ADD_SIZE_FACTOR': 1,      
    },

    'EXIT': {
        'TRAILING_BIG_ROI': 0.25,    # [변경] 0.25 (이익 실현 기준 완화)
        'TRAILING_BIG_DRAWDOWN': 0.05, # [변경] 10% 반납 시 청산 -> 5% 반납 시 칼청산
        'TRAILING_MID_ROI': 0.10,    
        'TRAILING_MID_DRAWDOWN': 0.05,
        'PROFIT_GUARD_ROI': 0.05,    
        'PROFIT_GUARD_BUFFER': 0.01,
        'HARD_STOP_PCT': -0.10,      # [변경] -15%
        'TIME_CUT_STALL_DAYS': 5,    # [변경] 5일
        'TIME_CUT_MAX_DAYS': 20,     # [변경] 20일
    },
}

# Apply config overrides from environment / shared config
_overrides = _load_config_overrides()
for _key, _val in _overrides.items():
    if '.' in _key:
        _section, _subkey = _key.split('.', 1)
        if _section in CONFIG and isinstance(CONFIG[_section], dict):
            CONFIG[_section][_subkey] = _val
    else:
        CONFIG[_key] = _val

# ============================================================
# 0-1.전략 로직 (IMPROVED LOGIC)
# ============================================================
class StrategyLogic:
    @staticmethod
    def check_entry(data, idx, equity, symbol, last_entry_dates=None):
        entry_cfg = CONFIG['ENTRY']
        strat_cfg = CONFIG['STRATEGY']
        
        # 1. 기본 인덱스 및 중복 진입 필터 (이건 필수 유지)
        if idx < entry_cfg['MIN_BAR_IDX']: return None 
        current_date = pd.to_datetime(data['date_val']).date()
        if last_entry_dates and last_entry_dates.get(symbol) == current_date: return None

        # 2. 데이터 추출
        close = data['close'][idx]
        open_p = data['open'][idx]
        high = data['high'][idx]
        low = data['low'][idx]
        vol_ratio = data['vol_ratio'][idx]
        
        ma20 = data['ma20']
        ma60 = data['ma60']
        rsi = data['rsi']
        adx = data['adx']
        vwap = data['vwap'][idx]
        
        # =========================================================
        # [수정] 조건 완화 로직 (Scoring System)
        # 총 6가지 체크리스트 중 5개 이상 만족 시 진입
        # =========================================================
        score = 0
        
        # [Check 1] 완전 정배열 확인 (주가 > 20 > 60)
        if (close > ma20 > ma60):
            score += 1
            
        # [Check 2] ADX 추세 강도
        if adx >= strat_cfg['MIN_ADX']:
            score += 1
            
        # [Check 3] 과열 방지 (이격도 & RSI)
        disparity = (close - ma20) / ma20
        is_safe_oscillator = (disparity <= entry_cfg['DISPARITY_MAX']) and \
                             (entry_cfg['RSI_MIN'] <= rsi <= entry_cfg['RSI_MAX'])
        if is_safe_oscillator:
            score += 1

        # [Check 4] 캔들 파워 (양봉 + 몸통크기 + 윗꼬리 관리)
        body = close - open_p
        upper_shadow = high - close
        
        # 양봉이고, 시가대비 0.8% 이상 상승, 윗꼬리가 몸통의 절반(설정값) 이하
        if (close > open_p) and \
           (close >= open_p * 1.008) and \
           (body > 0 and upper_shadow <= body * entry_cfg['UPPER_SHADOW_RATIO']):
            score += 1
        
        # [Check 5] 거래량 폭발 (설정값 배수 이상)
        if vol_ratio >= entry_cfg['VOL_RATIO_MIN']:
            score += 1
        
        # [Check 6] VWAP 돌파 (VWAP보다 0.1% 이상 위)
        if close >= vwap * 1.001:
            score += 1

        # ---------------------------------------------------------
        # 최종 판단: 5점 이상이면 진입 (6조건 중 5개 만족)
        # ---------------------------------------------------------
        if score >= 5:
            return "Trend_Power_Breakout"

        return None

    @staticmethod
    def check_add_on(pos, data, idx):
        cfg = CONFIG['ADD_ON']
        if not cfg['ENABLE']: return None

        # 데이터 추출
        current_price = data['close'][idx]
        current_open = data['open'][idx]
        vwap = data['vwap'][idx]
        
        # 마지막 매수가 대비 변동률
        _last_add = float(pos.last_add_price)
        roi_since_last = (current_price - _last_add) / _last_add
        
        # =========================================================
        # [1] 불타기 (Pyramiding): 추세 강화 시 추가 매수
        # =========================================================
        if pos.pyramid_count < cfg['MAX_PYRAMID_COUNT']:
            if roi_since_last >= cfg['PYRAMID_ROI_TRIGGER']:  # 예: +3% 상승 시
                # 필터: 당일 시세가 VWAP 위에 있고, 음봉이 아닐 때 (추세 지속 확인)
                if current_price > vwap and current_price >= current_open:
                    return "Pyramid_Trend_Follow"

        # =========================================================
        # [2] 물타기 (Watering): 건전한 조정(눌림목) 시 추가 매수
        # =========================================================
        # 주의: 설정의 'WATER_ROI_TRIGGER'가 적절히 설정되어 있어야 함 (예: -0.05)
        if pos.water_count < cfg['MAX_WATER_COUNT']:
            water_trigger = cfg.get('WATER_ROI_TRIGGER', -0.05) # 설정 없으면 -5% 기본값
            
            if roi_since_last <= water_trigger: # 예: -5% 하락 시
                
                ma60 = data['ma60']
                rsi = data['rsi']
                
                # [안전 장치 A] '생명선' 확인
                # 주가가 떨어졌어도 60일 이평선(중기 추세선)보다는 위에 있어야 함.
                # 60일선이 깨졌다면 추세 이탈 가능성이 높으므로 물타기 금지.
                if current_price > ma60:
                    
                    # [안전 장치 B] 과매도 및 지지 확인
                    # RSI가 50 이하로 내려와서 과열이 식었는지 확인
                    # + 현재 캔들이 양봉(시가 대비 상승)이거나 도지형태여야 함 (하락 멈춤 신호)
                    if rsi < 50 and current_price >= current_open:
                        return "Water_Dip_Buying"

        return None
    
    @staticmethod
    def check_exit(pos, data, idx, current_date):
        exit_cfg = CONFIG['EXIT']
        current_price = data['close'][idx]
        
        # 날짜 차이 계산
        current_date_obj = current_date.date() if hasattr(current_date, 'date') else current_date
        hold_days = (current_date_obj - pos.entry_date).days
        
        # 평단가 기준 ROI (float 캐스트 -- ratio 계산)
        _entry = float(pos.entry_price)
        roi_pct = (current_price - _entry) / _entry if _entry > 0 else 0
        
        # 고점 갱신 트래킹
        if current_price > pos.highest_price:
            pos.highest_price = current_price
        _highest = float(pos.highest_price)

        # ---------------------------------------------------------
        # [수정 4] Trailing Stop 로직 완화 (흔들기 견디기)
        # ---------------------------------------------------------
        # [1] Trailing Stop (이익 보전)
        if roi_pct >= exit_cfg['TRAILING_BIG_ROI']: # 25% 이상 수익
            if current_price <= _highest * (1 - exit_cfg['TRAILING_BIG_DRAWDOWN']):
                return "Trailing_Win_Big"
        
        elif roi_pct >= exit_cfg['TRAILING_MID_ROI']: # 15% 이상 수익
            if current_price <= _highest * (1 - exit_cfg['TRAILING_MID_DRAWDOWN']):
                return "Trailing_Win_Mid"
                
        elif roi_pct >= exit_cfg['PROFIT_GUARD_ROI']: # 8% 이상 수익
            # 본전 위협 시 청산 (진입가 + 2% 버퍼)
            if current_price <= _entry * (1 + exit_cfg['PROFIT_GUARD_BUFFER']):
                return "Profit_Guard"

        # [2] Stop Loss (손실 제한)
        # ATR 기반 동적 손절
        if current_price <= float(pos.initial_stop_price):
             return "Stop_Loss_ATR"
            
        # 절대 수익률 하한선 (Hard Stop -10%)
        if roi_pct <= exit_cfg['HARD_STOP_PCT']:
            return "Hard_Stop_Limit"

        # [3] Time Cut (시간 제한)
        # 설정 기간(5일) 동안 수익이 거의 없으면(-1% ~ +1%) 교체
        if hold_days >= exit_cfg['TIME_CUT_STALL_DAYS']:
            if -0.01 <= roi_pct <= 0.01: 
                return "Time_Cut_Stalled"
            
        # 최대 보유 기간 초과 (20일)
        if hold_days >= exit_cfg['TIME_CUT_MAX_DAYS']:
            return "Time_Cut_Max"

        return None
    
# ============================================================
# [Fast Calculation Helper] Numba 가속 함수
# ============================================================
@jit(nopython=True)
def _fast_generate_ohlcv(open_, high, low, close, volume, bars, seed):
    """
    [개선된 버전] 현실적인 노이즈와 장중 변동성 패턴(U-Shape)이 적용된 3분봉 생성
    """
    np.random.seed(seed)
    
    # 1. 예외 처리: 고가=저가인 경우
    if high == low:
        return (np.full(bars, open_), np.full(bars, open_), 
                np.full(bars, open_), np.full(bars, open_), 
                np.full(bars, volume/bars))

    # 2. 시간축 생성 (0 ~ 1)
    time_steps = np.linspace(0, 1, bars)
    
    # 3. 주요 4점(시가, 종가, 고가시점, 저가시점) 설정 - 지그재그 패턴
    # 현실성을 위해 고가/저가 찍는 시간을 랜덤하게 배분하되, 너무 장 끝에 몰리지 않게 함
    t_high = np.random.uniform(0.1, 0.9)
    t_low = np.random.uniform(0.1, 0.9)
    
    # 기본 경로는 시가 -> 종가 직선
    path = open_ + (close - open_) * time_steps
    
    # 4. 브라운 브릿지 노이즈 (기본 뼈대)
    # t(1-t)를 사용하여 양 끝(시가,종가)은 고정하고 중간을 부풀림
    bridge_variance = time_steps * (1 - time_steps)
    base_noise = np.random.normal(0, 1, bars) * np.sqrt(bridge_variance)
    
    # ---------------------------------------------------------
    # [핵심 수정] 현실적인 변동성 추가 로직
    # ---------------------------------------------------------
    
    # A. Volatility Smile (U자형 변동성)
    # 장초반(0.0)과 장막판(1.0)에 변동성 가중치 2~3배 부여, 점심시간(0.5)은 1배
    # 식: 1 + 2 * (2x - 1)^2  형태의 포물선
    vol_profile = 1.0 + 3.0 * ((time_steps - 0.5) * 2) ** 2
    
    # B. Fat Tail (충격) 추가
    # 가끔씩 튀는 캔들을 위해 드문 확률로 큰 노이즈 추가
    shock_prob = 0.05 # 5% 확률
    shocks = np.random.normal(0, 3.0, bars) * (np.random.uniform(0, 1, bars) < shock_prob)
    
    # C. 노이즈 스케일링 (전체 일중 변동폭의 20~40% 정도를 노이즈로 활용)
    daily_range = high - low
    noise_scale = daily_range * 0.35  # 기존보다 노이즈 강도 상향
    
    # 최종 경로 생성: 추세선 + (기본노이즈 + 충격) * 시간별변동성 * 크기
    raw_path = path + (base_noise + shocks) * vol_profile * noise_scale
    
    # ---------------------------------------------------------
    
    # 5. 고가/저가 범위 제한 (Clipping) 및 강제 보정
    # 생성된 경로가 당일 고가/저가를 벗어나지 않게 클리핑하되,
    # 반드시 고가와 저가를 한 번은 찍도록 유도
    
    sim_high = np.max(raw_path)
    sim_low = np.min(raw_path)
    
    # 전체 경로를 [low, high] 범위에 맞게 스케일링 (Normalization)
    # 이 과정이 없으면 고가/저가를 못 찍거나 뚫어버리는 경우가 생김
    if sim_high != sim_low:
        raw_path = (raw_path - sim_low) / (sim_high - sim_low) # 0~1로 변환
        raw_path = raw_path * (high - low) + low # 실제 범위로 복원
    
    # 시가와 종가는 데이터 정합성을 위해 강제 고정
    # 스케일링 때문에 틀어진 시가/종가를 부드럽게 보정 (Decay)
    correction = np.zeros(bars)
    start_diff = open_ - raw_path[0]
    end_diff = close - raw_path[-1]
    
    # 선형 보정 적용
    correction = start_diff * (1 - time_steps) + end_diff * time_steps
    final_path = raw_path + correction
    
    # 최종적으로 다시 한 번 Min/Max 클리핑 (보정으로 인해 살짝 튀어나간 것 정리)
    final_path = np.minimum(np.maximum(final_path, low), high)
    
    # 6. OHLC 캔들 만들기
    b_open = final_path.copy()
    b_close = np.roll(final_path, -1)
    b_close[-1] = close
    b_open[0] = open_ # 첫 캔들 시가는 당일 시가
    
    # 캔들 내부의 꼬리(Shadow) 생성 (변동성 활용)
    # 3분봉 하나 안에서도 위아래로 흔드는 정도
    intra_bar_noise = (high - low) * 0.05 * vol_profile # 시간대별 변동성 반영
    
    rand_hi = np.random.uniform(0, 1, bars) * intra_bar_noise
    rand_lo = np.random.uniform(0, 1, bars) * intra_bar_noise
    
    b_high = np.maximum(b_open, b_close) + rand_hi
    b_low = np.minimum(b_open, b_close) - rand_lo
    
    # 전체 고가/저가 넘지 않게 다시 클리핑
    b_high = np.minimum(b_high, high)
    b_low = np.maximum(b_low, low)
    
    # 7. 거래량 프로파일 (U자형 + 랜덤)
    # 장초반/장막판에 거래량 터지게
    vol_curve = 1.0 + 4.0 * ((time_steps - 0.5) * 2) ** 4
    vol_noise = np.random.uniform(0.5, 2.0, bars) # 거래량 노이즈도 크게
    b_vol = volume * vol_curve * vol_noise
    b_vol = b_vol / np.sum(b_vol) * volume # 총합 맞추기
    
    return b_open, b_high, b_low, b_close, b_vol

# ============================================================
# 1.데이터 로더 & 지표 (사전 계산 방식)
# ============================================================
class DataLoader:
    CACHE_DIR = CONFIG['CACHE_DIR']
    
    @classmethod
    def load_all_daily_data(cls, start_date, end_date):
        if not os.path.exists(cls.CACHE_DIR):
            print(f"[ERROR] Error: '{cls.CACHE_DIR}' directory not found.")
            return {}

        # 1. 하위 디렉토리 포함 모든 .pkl 파일 경로 수집
        file_paths = []
        for root, dirs, files in os.walk(cls.CACHE_DIR):
            for file in files:
                if file.endswith(".pkl"):
                    file_paths.append(os.path.join(root, file))

        all_data = {}
        ts_start = pd.to_datetime(start_date)
        ts_end = pd.to_datetime(end_date)
        
        print(f"[INFO] Loading data for {len(file_paths)} files...")
        count = 0
        
        for path in file_paths:
            try:
                # path는 이미 전체 경로(full path)입니다.
                df = pd.read_pickle(path)
                df.columns = [c.lower() for c in df.columns]
                
                if not {'open', 'high', 'low', 'close', 'volume', 'date'}.issubset(df.columns): continue
                
                df['date'] = pd.to_datetime(df['date'])
                df = df.sort_values('date').reset_index(drop=True)
                df = cls.add_daily_indicators(df)
                
                mask = (df['date']>= ts_start - timedelta(days=200)) & (df['date']<= ts_end)
                df = df.loc[mask].reset_index(drop=True)
                
                if len(df) > 0:
                    # 파일명에서 확장자를 제거하여 키값으로 사용 (경로 제외하고 파일명만 추출)
                    file_name = os.path.basename(path)
                    key_name = os.path.splitext(file_name)[0]
                    
                    all_data[key_name] = df
                    count += 1
            except Exception as exc:
                logger.warning("Failed to load stock data from %s: %s", path, exc)
                continue
            
        print(f"[OK] Loaded {count} stocks.")
        return all_data

    @staticmethod
    def add_daily_indicators(df):
        df['trading_value'] = df['close'] * df['volume']
        df['adtv_20'] = df['trading_value'].rolling(20).mean()

        for w in [5, 10, 20, 60, 120]:
            df[f'ma{w}'] = df['close'].rolling(w).mean()
        
        df['tr'] = np.maximum(df['high'] - df['low'], 
                   np.maximum(abs(df['high'] - df['close'].shift(1)), abs(df['low'] - df['close'].shift(1))))
        df['atr'] = df['tr'].rolling(14).mean()

        delta = df['close'].diff()
        gain = (delta.where(delta>0, 0)).rolling(14).mean()
        loss = (-delta.where(delta<0, 0)).rolling(14).mean()
        rs = gain / (loss+1e-10)
        df['rsi'] = 100 - (100 / (1+rs))
        
        up_move = df['high'] - df['high'].shift(1)
        down_move = df['low'].shift(1) - df['low']
        plus_dm = np.where((up_move>down_move) & (up_move>0), up_move, 0)
        minus_dm = np.where((down_move>up_move) & (down_move>0), down_move, 0)
        
        tr_smooth = df['tr'].rolling(14).mean()
        plus_di = 100 * (pd.Series(plus_dm, index=df.index).rolling(14).mean() / (tr_smooth+1e-10))
        minus_di = 100 * (pd.Series(minus_dm, index=df.index).rolling(14).mean() / (tr_smooth+1e-10))
        dx = 100 * abs(plus_di - minus_di) / (plus_di+minus_di+1e-10)
        df['adx'] = dx.rolling(14).mean()
        df['plus_di'] = plus_di
        df['minus_di'] = minus_di
        
        df['vol_ma5'] = df['volume'].rolling(5).mean()
        df['vol_ma20'] = df['volume'].rolling(20).mean()
        
        df['momentum_5'] = df['close'].pct_change(5) * 100
        df['momentum_20'] = df['close'].pct_change(20) * 100
        
        df['bb_mid'] = df['close'].rolling(20).mean()
        df['bb_std'] = df['close'].rolling(20).std()
        df['bb_upper'] = df['bb_mid']+df['bb_std'] * 2
        df['bb_lower'] = df['bb_mid'] - df['bb_std'] * 2
        
        df['bandwidth'] = (df['bb_upper'] - df['bb_lower']) / (df['bb_mid']+1e-9) * 100
        
        df['min_bw_20'] = df['bandwidth'].rolling(20).min()
        df['is_squeeze'] = df['bandwidth']<= df['min_bw_20'] * 1.1 

        df['momentum_20'] = df['close'].pct_change(20) * 100
        df['prev_close'] = df['close'].shift(1)
        
        df = df.bfill().ffill()
        
        return df

# ============================================================
# 2.3분봉 시뮬레이터
# ============================================================
class IntradayGenerator:
    def __init__(self, seed=None):
        intraday_cfg = CONFIG['INTRADAY']
        self.market_open = intraday_cfg['MARKET_OPEN_MINUTES']
        self.market_close = intraday_cfg['MARKET_CLOSE_MINUTES']
        self.bar_minutes = intraday_cfg['BAR_MINUTES']
        self.bars_per_day = (self.market_close - self.market_open) // self.bar_minutes
        self.seed = seed if seed else intraday_cfg['SEED']
        self.time_deltas = np.array([timedelta(minutes=self.market_open+j * self.bar_minutes) 
                           for j in range(self.bars_per_day)])

    def generate(self, daily_row) ->Dict:
        d_o, d_h, d_l, d_c, d_v = daily_row['open'], daily_row['high'], daily_row['low'], daily_row['close'], daily_row['volume']
        
        if d_h<d_l or d_v<= 0:
            return {}
            
        iter_seed = (self.seed+int(d_v)) % 100000 
        b_open, b_high, b_low, b_close, b_vol = _fast_generate_ohlcv(
            float(d_o), float(d_h), float(d_l), float(d_c), float(d_v), 
            self.bars_per_day, iter_seed
        )

        typical_price = (b_high+b_low+b_close) / 3
        tp_vol = typical_price * b_vol
        cumul_tp_vol = np.cumsum(tp_vol)
        cumul_vol = np.cumsum(b_vol)
        vwap = cumul_tp_vol / (cumul_vol+1e-10)
        
        close_diff = np.diff(b_close, prepend=b_open[0])
        sign = np.where(close_diff>0, 1, np.where(close_diff<0, -1, 0))
        intraday_obv = np.cumsum(sign * b_vol)
        
        avg_3min_vol = daily_row.get('vol_ma20', d_v) / self.bars_per_day
        vol_ratio = b_vol / (avg_3min_vol+1)
        
        data_dict = {
            'date_val': daily_row['date'],
            'open': b_open, 'high': b_high, 'low': b_low, 'close': b_close, 'volume': b_vol,
            'vwap': vwap, 'vol_ratio': vol_ratio, 'intraday_obv': intraday_obv,
            
            'adtv_20': daily_row.get('adtv_20', 0),
            'ma5': daily_row.get('ma5', np.nan),
            'ma10': daily_row.get('ma10', np.nan),
            'ma20': daily_row.get('ma20', np.nan),
            'ma60': daily_row.get('ma60', np.nan),
            'ma120': daily_row.get('ma120', np.nan),
            'atr': daily_row.get('atr', np.nan),
            'rsi': daily_row.get('rsi', 50),
            'adx': daily_row.get('adx', 0),
            'plus_di': daily_row.get('plus_di', 0),
            'minus_di': daily_row.get('minus_di', 0),
            'ma20_slope': daily_row.get('ma20_slope', 0),
            'momentum_5': daily_row.get('momentum_5', 0),
            'momentum_20': daily_row.get('momentum_20', 0),
            'bb_upper': daily_row.get('bb_upper', 0),
            'bb_lower': daily_row.get('bb_lower', 0),
            'is_squeeze': daily_row.get('is_squeeze', False) 
        }
        
        return data_dict

# ============================================================
# 3.포트폴리오 관리 클래스 (Modified for Scale In/Out)
# ============================================================
@dataclass
class ActivePosition:
    symbol: str
    entry_price: Decimal    # 현재 평단가
    qty: float            # 총 보유수량
    entry_time: datetime  # 최초 진입 시간
    entry_date: datetime  # 최초 진입 일자
    strategy: str
    
    initial_stop_price: Decimal
    trailing_stop_price: Decimal
    target_price: Decimal
    atr_at_entry: float
    highest_price: Decimal
    
    # [NEW] 추가 매수 관리 필드
    pyramid_count: int = 0
    water_count: int = 0
    last_add_price: Decimal = Decimal("0") # 마지막으로 매수한 가격
    buy_commission: Decimal = Decimal("0")  # 매수 시 누적 수수료 (Bug #142 fix)
    
    def __post_init__(self):
        for field_name in ("entry_price", "initial_stop_price", "trailing_stop_price", "target_price", "highest_price", "last_add_price", "buy_commission"):
            val = getattr(self, field_name)
            if not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))

class Portfolio:
    def __init__(self, initial_capital):
        self.initial_capital = Decimal(str(initial_capital)) if not isinstance(initial_capital, Decimal) else initial_capital
        self.cash = self.initial_capital
        self.positions: Dict[str, ActivePosition] = {}
        self.equity_curve = []
        self.trade_log = []
        self.total_commission = Decimal("0")
        self.total_slippage = Decimal("0")
        
    def get_equity(self, current_prices: dict):
        pos_value = Decimal("0")
        for sym, pos in self.positions.items():
            price = current_prices.get(sym, pos.entry_price)
            _price = Decimal(str(price)) if not isinstance(price, Decimal) else price
            pos_value += Decimal(str(pos.qty)) * _price
        return self.cash + pos_value

    def can_buy_new(self):
        return len(self.positions) < CONFIG['MAX_POSITIONS']
    
    def calculate_position_size(self, price, equity, atr, is_add_on=False):
        if pd.isna(atr) or atr <= 0: atr = price * 0.025
        if price <= 0: return 0
        
        # Cast to float for rate-based sizing computation
        _equity = float(equity)
        _cash = float(self.cash)

        # 기본 리스크 비중
        risk_pct = CONFIG['RISK_PCT_PER_TRADE']
        
        # 추가 매수(불타기/물타기)인 경우 사이즈 조절 (예: 0.5배)
        if is_add_on:
            risk_pct *= CONFIG['ADD_ON']['ADD_SIZE_FACTOR']

        risk_multiplier = CONFIG['STRATEGY'].get('ATR_MULTIPLIER_SL', 2.0)
        risk_per_share = atr * risk_multiplier
        if risk_per_share <= 0: risk_per_share = price * 0.05

        total_risk_allowance = _equity * risk_pct
        qty_risk = total_risk_allowance / risk_per_share
        
        # 종목당 최대 비중 체크 (20%)
        max_capital = _equity * CONFIG['MAX_ALLOCATION_PER_STOCK']
        qty_cap = max_capital / price
        
        # 현금 가용량 체크
        qty_cash = (_cash * 0.99) / (price * 1.0015)
        
        raw_qty = min(qty_risk, qty_cap, qty_cash)
        
        # 이미 보유중이라면, 추가 매수 후 총 비중이 MAX_ALLOCATION을 넘지 않는지 체크 필요
        # (여기서는 간소화를 위해 qty_cap으로 이미 제어됨을 가정)
        
        if pd.isna(raw_qty) or raw_qty < 1:
            return 0
            
        return int(raw_qty)

    def buy(self, symbol, price, qty, time, atr, strategy, is_add_on=False, add_type=None):
        if qty <= 0: return False
        
        _exec = Decimal(str(price * (1 + CONFIG['BASE_SLIPPAGE'])))
        cost = Decimal(str(qty)) * _exec
        comm = cost * Decimal(str(CONFIG['COMMISSION_RATE']))
        
        if self.cash < cost + comm: return False
        
        self.cash -= (cost + comm)
        self.total_commission += comm
        self.total_slippage += (_exec - Decimal(str(price))) * Decimal(str(qty))
        
        sl_mult = CONFIG['STRATEGY'].get('ATR_MULTIPLIER_SL', 2.0)
        
        # [CASE 1] 추가 매수 (물타기/불타기)
        if is_add_on and symbol in self.positions:
            pos = self.positions[symbol]
            pos.buy_commission += comm  # Track buy commission on position
            
            # 평단가 재계산 (Weighted Average)
            total_cost_old = pos.entry_price * Decimal(str(pos.qty))
            new_total_qty = pos.qty + qty
            new_avg_price = (total_cost_old + cost) / Decimal(str(new_total_qty))
            
            pos.entry_price = new_avg_price
            pos.qty = new_total_qty
            pos.last_add_price = _exec
            
            if add_type == "Pyramid":
                pos.pyramid_count += 1
                # 불타기 시: 손절라인을 평단가 근처로 올림 (이익 보존)
                pos.initial_stop_price = max(pos.initial_stop_price, new_avg_price * Decimal("0.99"))
            elif add_type == "Water":
                pos.water_count += 1
                pass
                
        # [CASE 2] 신규 진입
        else:
            _atr_dec = Decimal(str(atr))
            sl_price = _exec - (_atr_dec * Decimal(str(sl_mult)))
            tp_price = _exec + (_atr_dec * Decimal(str(CONFIG['STRATEGY']['ATR_MULTIPLIER_TP'])))
            
            pos = ActivePosition(
                symbol=symbol, entry_price=_exec, qty=qty,
                entry_time=time, entry_date=time.date(),
                strategy=strategy,
                initial_stop_price=sl_price,
                trailing_stop_price=sl_price,
                target_price=tp_price,
                atr_at_entry=atr,
                highest_price=_exec,
                last_add_price=_exec,
                pyramid_count=0,
                water_count=0,
                buy_commission=comm
            )
            self.positions[symbol] = pos
            
        return True

    def sell(self, symbol, price, time, reason):
        if symbol not in self.positions: return
        pos = self.positions[symbol]
        
        _exec = Decimal(str(price * (1 - CONFIG['BASE_SLIPPAGE'])))
        _qty = Decimal(str(pos.qty))
        revenue = _qty * _exec
        comm = revenue * Decimal(str(CONFIG['COMMISSION_RATE']))
        
        self.cash += (revenue - comm)
        self.total_commission += comm
        self.total_slippage += (Decimal(str(price)) - _exec) * _qty
        
        # 수익률 계산 (평단가 기준) -- buy commission included for accurate per-trade PnL
        pnl = (revenue - comm) - (_qty * pos.entry_price) - pos.buy_commission
        ret_pct = float((_exec / pos.entry_price - 1) * 100) if pos.entry_price > 0 else 0
        
        hold_days = (time.date() - pos.entry_date).days
        
        # 로그에 불타기/물타기 횟수 기록
        note = f"{reason} (P:{pos.pyramid_count}/W:{pos.water_count})"
        
        self.trade_log.append({
            'symbol': symbol, 'entry_time': pos.entry_time, 'exit_time': time,
            'entry_price': float(pos.entry_price), 'exit_price': float(_exec),
            'qty': pos.qty, 'pnl': float(pnl), 'return_pct': ret_pct, 
            'reason': note, 'hold_days': hold_days,
            'strategy': pos.strategy
        })
        del self.positions[symbol]

# ============================================================
# 5.메인 시뮬레이션 엔진 (Updated)
# ============================================================
def run_portfolio_simulation():
    print("=" * 60)
    print("[START] Portfolio Simulation (Pyramiding & Averaging)")
    print("=" * 60)
    print(f"   기간: {CONFIG['START_DATE']} ~ {CONFIG['END_DATE']}")
    print(f"   초기자본: {CONFIG['INITIAL_CAPITAL']: ,}원")
    print("=" * 60)
    
    all_daily_data = DataLoader.load_all_daily_data(CONFIG['START_DATE'], CONFIG['END_DATE'])
    if not all_daily_data: return None

    all_dates = set()
    daily_lookup = {}
    
    print("[INFO] Indexing data...")
    for sym, df in all_daily_data.items():
        all_dates.update(df['date'].dt.date.unique())
        for row in df.to_dict('records'):
            d = row['date'].date()
            if d not in daily_lookup: daily_lookup[d] = {}
            daily_lookup[d][sym] = row
            
    sorted_dates = sorted(list(all_dates))
    start_ts = pd.to_datetime(CONFIG['START_DATE']).date()
    end_ts = pd.to_datetime(CONFIG['END_DATE']).date()
    simulation_dates = [d for d in sorted_dates if start_ts <= d <= end_ts]
    
    portfolio = Portfolio(CONFIG['INITIAL_CAPITAL'])
    generator = IntradayGenerator(seed=CONFIG['INTRADAY']['SEED'])
    last_entry_dates = {}
    
    print(f"\n[INFO] Simulation period: {simulation_dates[0]} ~ {simulation_dates[-1]}")
    print(f"[INFO] Trading days: {len(simulation_dates)}")
    print("[START] Running simulation...")
    
    start_time = time.time()
    
    for day_idx, current_date in enumerate(simulation_dates):
        current_date_ts = pd.Timestamp(current_date)
        daily_snapshot = daily_lookup.get(current_date, {})
        
        active_symbols = list(portfolio.positions.keys())
        candidates = []
        
        if portfolio.can_buy_new():
            potentials = []
            for sym, row in daily_snapshot.items():
                if sym in active_symbols: continue
                if row.get('adtv_20', 0) < CONFIG['MIN_TRADING_VALUE']: continue
                if row['close'] < CONFIG['MIN_PRICE']: continue
                potentials.append((sym, row.get('momentum_20', 0)))
            
            potentials.sort(key=lambda x: x[1], reverse=True)
            candidates = [x[0] for x in potentials[:CONFIG['MAX_DAILY_CANDIDATES']]]

        target_symbols = list(set(active_symbols + candidates))
        if not target_symbols:
            portfolio.equity_curve.append({'date': current_date, 'equity': portfolio.get_equity({})})
            continue

        intraday_data_map = {}
        for sym in target_symbols:
            if sym in daily_snapshot:
                data = generator.generate(daily_snapshot[sym])
                if data: intraday_data_map[sym] = data

        current_prices = {}
        bars_count = generator.bars_per_day
        
        for bar_idx in range(bars_count):
            trade_time = current_date_ts + generator.time_deltas[bar_idx]
            shuffled_symbols = list(target_symbols)
            random.shuffle(shuffled_symbols)
            
            for sym in shuffled_symbols:
                if sym not in intraday_data_map: continue
                data = intraday_data_map[sym]
                curr_price = data['close'][bar_idx]
                current_prices[sym] = curr_price
                
                # [A] 보유 종목 관리 (청산 or 추가매수)
                if sym in portfolio.positions:
                    pos = portfolio.positions[sym]
                    
                    # 1. 청산 체크
                    exit_reason = StrategyLogic.check_exit(pos, data, bar_idx, current_date_ts)
                    if exit_reason:
                        portfolio.sell(sym, curr_price, trade_time, exit_reason)
                    
                    # 2. 추가 매수 체크 (물타기/불타기) - 청산되지 않은 경우에만
                    else:
                        add_signal = StrategyLogic.check_add_on(pos, data, bar_idx)
                        if add_signal:
                            equity = portfolio.get_equity(current_prices)
                            current_atr = data['atr']
                            # 추가 매수 수량 계산 (is_add_on=True)
                            qty = portfolio.calculate_position_size(curr_price, equity, current_atr, is_add_on=True)
                            
                            add_type = "Pyramid" if "Pyramid" in add_signal else "Water"
                            if qty > 0:
                                portfolio.buy(sym, curr_price, qty, trade_time, current_atr, 
                                              strategy=pos.strategy, is_add_on=True, add_type=add_type)
                        
                # [B] 신규 진입
                elif portfolio.can_buy_new() and sym in candidates:
                    equity = portfolio.get_equity(current_prices)
                    signal_name = StrategyLogic.check_entry(data, bar_idx, equity, sym, last_entry_dates)
                    
                    if signal_name:
                        current_atr = data['atr']
                        qty = portfolio.calculate_position_size(curr_price, equity, current_atr, is_add_on=False)
                        
                        if qty > 0:
                            if portfolio.buy(sym, curr_price, qty, trade_time, current_atr, 
                                             strategy=signal_name, is_add_on=False):
                                last_entry_dates[sym] = current_date
        
        day_equity = portfolio.get_equity(current_prices)
        portfolio.equity_curve.append({'date': current_date, 'equity': day_equity})
        
        if day_idx % 50 == 0:
            print(f"[{current_date}] Eq: {day_equity:>12,.0f} | Pos: {len(portfolio.positions)}")

    print(f"\n[OK] Simulation Complete ({time.time() - start_time:.1f}s)")
    return portfolio
