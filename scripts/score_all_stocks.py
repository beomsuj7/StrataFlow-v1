"""모든 거래 가능 종목에 대해 앙상블 스코어 계산 후 stock_recommendations에 추가"""
import json
import os
from datetime import date
import psycopg2
import sys
sys.path.insert(0, ".")

from shared.analysis.ensemble_scoring import EnsembleScoringEngine

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

# 거래 가능한 전 종목 조회
cur.execute("SELECT symbol, name FROM stocks WHERE is_tradable = true ORDER BY symbol")
stocks = cur.fetchall()
print(f"총 {len(stocks)}개 종목 앙상블 스코어 계산 시작\n")

engine = EnsembleScoringEngine()
today = date.today()

# 이미 오늘 날짜로 등록된 종목 확인
cur.execute(
    "SELECT symbol FROM stock_recommendations WHERE run_date = %s",
    (today,),
)
existing = {row[0] for row in cur.fetchall()}

# 현재 max rank
cur.execute(
    "SELECT COALESCE(MAX(rank), 0) FROM stock_recommendations WHERE run_date = %s",
    (today,),
)
max_rank = cur.fetchone()[0]

results = []

for symbol, name in stocks:
    # OHLCV (market_data 테이블)
    cur.execute("""
        SELECT timestamp, open, high, low, close, volume 
        FROM market_data 
        WHERE symbol = %s 
        ORDER BY timestamp DESC LIMIT 60
    """, (symbol,))
    ohlcv = cur.fetchall()
    
    # RSI 계산
    rsi = 50.0
    if len(ohlcv) >= 14:
        closes = [float(r[4]) for r in reversed(ohlcv[:14])]
        gains, losses = [], []
        for i in range(1, len(closes)):
            diff = closes[i] - closes[i - 1]
            gains.append(max(0, diff))
            losses.append(max(0, -diff))
        avg_g = sum(gains) / len(gains) if gains else 0
        avg_l = sum(losses) / len(losses) if losses else 1
        rs = avg_g / max(avg_l, 0.0001)
        rsi = 100 - (100 / (1 + rs))
    
    # 최근 뉴스 감성
    cur.execute("""
        SELECT AVG(positive_prob), COUNT(*) 
        FROM news_articles 
        WHERE symbol = %s
        AND published_at >= NOW() - INTERVAL '7 days'
        AND positive_prob IS NOT NULL
    """, (symbol,))
    sent_row = cur.fetchone()
    pos_prob = float(sent_row[0]) if sent_row and sent_row[0] else None
    news_count = int(sent_row[1]) if sent_row else 0

    # 거래량 파워 (최근 vs 평균)
    vol_power = 100.0
    if len(ohlcv) >= 20:
        recent_vol = float(ohlcv[0][5]) if ohlcv[0][5] else 0
        avg_vol = sum(float(r[5] or 0) for r in ohlcv[:20]) / 20
        if avg_vol > 0:
            vol_power = (recent_vol / avg_vol) * 100

    score = engine.score(
        symbol=symbol,
        technical_indicators={"rsi": rsi},
        supply_demand_data={"vol_power": vol_power},
        sentiment_data={"positive_prob": pos_prob} if pos_prob else {},
    )
    
    results.append({
        "symbol": symbol,
        "name": name,
        "score": score,
        "news_count": news_count,
    })

# 정렬 (스코어 내림차순)
results.sort(key=lambda r: r["score"].total_score, reverse=True)

# DB에 저장 (기존에 없는 종목만)
inserted = 0
for i, r in enumerate(results):
    if r["symbol"] in existing:
        # 이미 존재하면 앙상블만 업데이트
        cur.execute("""
            UPDATE stock_recommendations 
            SET ensemble_total = %s, ensemble_action = %s, 
                ensemble_confidence = %s, ensemble_risk_flags = %s
            WHERE symbol = %s AND run_date = %s
        """, (
            r["score"].total_score,
            r["score"].action.value,
            r["score"].confidence,
            json.dumps(r["score"].risk_flags),
            r["symbol"], today,
        ))
    else:
        # 새로 INSERT
        max_rank += 1
        cur.execute("""
            INSERT INTO stock_recommendations (
                run_date, rank, symbol, name,
                total_score, dart_score, llm_strength, volume_ratio,
                summary, keywords, catalyst_strength,
                dart_disclosure_ids, news_article_ids,
                market_cap, current_price, price_change_pct,
                positive_prob, passed_risk_filter,
                ensemble_total, ensemble_action,
                ensemble_confidence, ensemble_risk_flags
            ) VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s,
                %s, %s
            )
        """, (
            today, max_rank, r["symbol"], r["name"],
            r["score"].total_score / 100.0, 0, 0, 0,
            "AI 앙상블 스코어링", json.dumps([]), 0,
            json.dumps([]), json.dumps([]),
            None, None, None,
            None, True,
            r["score"].total_score,
            r["score"].action.value,
            r["score"].confidence,
            json.dumps(r["score"].risk_flags),
        ))
        inserted += 1

conn.commit()

print("=" * 60)
print(f" AI 앙상블 스코어 결과 ({len(results)}종목)")
print("=" * 60)
for i, r in enumerate(results, 1):
    s = r["score"]
    flags = " ⚠️" + ",".join(s.risk_flags) if s.risk_flags else ""
    print(f"  {i:2d}. [{r['symbol']}] {r['name']:12s} | "
          f"Score: {s.total_score:5.1f} | {s.action.value:12s} | "
          f"Conf: {s.confidence:.2f} | News: {r['news_count']}{flags}")

print(f"\n신규 INSERT: {inserted}건 | 기존 UPDATE: {len(existing)}건")

# 최종 확인
cur.execute("SELECT COUNT(*) FROM stock_recommendations WHERE ensemble_total IS NOT NULL")
print(f"앙상블 있는 총 건수: {cur.fetchone()[0]}")
conn.close()
