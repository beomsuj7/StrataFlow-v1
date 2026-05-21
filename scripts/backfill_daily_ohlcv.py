"""보유+추천 종목의 과거 1년 일봉 데이터를 Naver Finance에서 백필한다."""
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
import psycopg2

KST = timezone(timedelta(hours=9))

NAVER_SISE_URL = "https://fchart.stock.naver.com/siseJson.nhn"
NAVER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
NAVER_ROW_RE = re.compile(
    r'\["(\d{8})",\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)'
)

DB_DSN = f"host={os.environ.get('DB_HOST', 'localhost')} port={os.environ.get('DB_PORT', '5432')} dbname={os.environ.get('DB_NAME', 'trading_db')} user={os.environ.get('DB_USER', 'trading_user')} password={os.environ['DB_PASSWORD']}"


def fetch_naver_daily(symbol: str, days: int = 500):
    """Naver Finance에서 일봉 데이터를 가져온다."""
    end_dt = datetime.now(KST)
    start_dt = end_dt - timedelta(days=days)
    params = {
        "symbol": symbol,
        "requestType": "1",
        "startTime": start_dt.strftime("%Y%m%d"),
        "endTime": end_dt.strftime("%Y%m%d"),
        "timeframe": "day",
    }
    try:
        r = httpx.get(NAVER_SISE_URL, params=params, timeout=15.0,
                      headers={"User-Agent": NAVER_UA})
        r.raise_for_status()
        candles = []
        for m in NAVER_ROW_RE.finditer(r.text):
            candles.append({
                "date": m.group(1),
                "open": int(m.group(2)),
                "high": int(m.group(3)),
                "low": int(m.group(4)),
                "close": int(m.group(5)),
                "volume": int(m.group(6)),
            })
        return candles
    except Exception as e:
        print(f"  [ERROR] {symbol}: {e}")
        return []


def main():
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    # 보유 + 추천 종목
    cur.execute("""
        SELECT DISTINCT symbol FROM positions
        UNION
        SELECT DISTINCT symbol FROM stock_recommendations
        WHERE run_date = (SELECT MAX(run_date) FROM stock_recommendations)
        ORDER BY symbol
    """)
    symbols = [row[0] for row in cur.fetchall()]
    # 유효하지 않은 코드 제외 (V, 우선주 등)
    symbols = [s for s in symbols if s.isdigit() and len(s) == 6]
    print(f"백필 대상: {len(symbols)} 종목")

    total_inserted = 0
    for i, symbol in enumerate(symbols):
        candles = fetch_naver_daily(symbol, days=500)
        if not candles:
            print(f"  [{i+1}/{len(symbols)}] {symbol}: 데이터 없음")
            continue

        params = []
        for c in candles:
            ts = datetime.strptime(c["date"], "%Y%m%d")
            params.append((symbol, ts, "1d", c["open"], c["high"],
                          c["low"], c["close"], c["volume"]))

        cur.executemany("""
            INSERT INTO market_data (symbol, timestamp, timeframe, open, high, low, close, volume, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (symbol, timeframe, timestamp)
            DO UPDATE SET open=EXCLUDED.open, high=EXCLUDED.high,
                          low=EXCLUDED.low, close=EXCLUDED.close, volume=EXCLUDED.volume
        """, params)
        conn.commit()
        total_inserted += len(params)
        print(f"  [{i+1}/{len(symbols)}] {symbol}: {len(candles)}일 백필 완료")

        # Rate limiting
        time.sleep(0.3)

    cur.close()
    conn.close()
    print(f"\n=== 완료: {total_inserted} 레코드 백필 ===")


if __name__ == "__main__":
    main()
