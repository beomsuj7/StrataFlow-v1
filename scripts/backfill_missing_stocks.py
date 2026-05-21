"""Backfill market_data for stocks missing OHLCV data."""
import os, sys, time
sys.path.insert(0, '/app')

from shared.clients.kis.functions import domestic_stock_functions as dsf
from shared.clients.kis.functions import kis_auth as ka

kis_mode = os.getenv('KIS_MODE', os.getenv('KIS_IS_REAL', 'local'))
print(f'KIS_MODE={kis_mode}')
svr = 'prod' if kis_mode.lower() in ('true', '1', 'yes', 'real') else 'vps'
print(f'svr={svr}')

ka.auth(svr=svr)
env_obj = ka.getTREnv()
url_preview = env_obj.my_url[:30] if env_obj.my_url else 'empty'
print(f'Auth done. my_url={url_preview}')

env_dv = 'real' if svr == 'prod' else 'demo'

symbols = ['068270', '095340']
results = {}

for sym in symbols:
    print(f'Fetching {sym}...')
    try:
        df = dsf.inquire_daily_price(
            env_dv=env_dv,
            fid_cond_mrkt_div_code='J',
            fid_input_iscd=sym,
            fid_period_div_code='D',
            fid_org_adj_prc='1',
        )
        if df is not None and not df.empty:
            print(f'  Got {len(df)} rows')
            print(f'  Cols: {list(df.columns)}')
            results[sym] = df
        else:
            print(f'  No data returned')
    except Exception as e:
        print(f'  Error: {type(e).__name__}: {e}')
    time.sleep(1)

# Insert into market_data via psycopg2
import psycopg2
from datetime import datetime

db_url = os.getenv('DATABASE_URL', '')
if db_url.startswith('postgresql+asyncpg://'):
    db_url = db_url.replace('postgresql+asyncpg://', 'postgresql://')

conn = psycopg2.connect(db_url)
cursor = conn.cursor()

total = 0
for sym, df in results.items():
    for _, row in df.iterrows():
        date_str = str(row.get('stck_bsop_date', '')).strip()
        if not date_str or len(date_str) != 8:
            continue
        ts = datetime.strptime(date_str, '%Y%m%d')

        def safe(val, default='0'):
            s = str(val).strip() if val is not None else default
            return s if s and s != 'nan' else default

        cursor.execute("""
            INSERT INTO market_data (symbol, timestamp, timeframe, open, high, low, close, volume, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (symbol, timeframe, timestamp)
            DO UPDATE SET open=EXCLUDED.open, high=EXCLUDED.high, low=EXCLUDED.low, close=EXCLUDED.close, volume=EXCLUDED.volume
        """, (sym, ts, '1d', safe(row.get('stck_oprc')), safe(row.get('stck_hgpr')),
              safe(row.get('stck_lwpr')), safe(row.get('stck_clpr')),
              safe(row.get('acml_vol', '0'))))
        total += 1

conn.commit()
cursor.close()
conn.close()
print(f'Total inserted/updated: {total}')
