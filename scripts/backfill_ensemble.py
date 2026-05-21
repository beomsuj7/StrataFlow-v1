"""기존 stock_recommendations에 앙상블 스코어 백필 스크립트"""
import json
import os
import psycopg2
from shared.analysis.ensemble_scoring import EnsembleScoringEngine
from shared.analysis.news_anomaly_detector import NewsAnomalyDetector

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

# 앙상블 미입력 종목 조회
cur.execute("""
    SELECT id, symbol, total_score, dart_score, llm_strength, 
           volume_ratio, positive_prob, catalyst_strength
    FROM stock_recommendations 
    WHERE ensemble_total IS NULL
""")
rows = cur.fetchall()
print(f"{len(rows)}건 앙상블 스코어 백필 시작")

engine = EnsembleScoringEngine()
updated = 0

for row in rows:
    rec_id, symbol, total_score, dart_score, llm_strength, vol_ratio, pos_prob, catalyst = row
    
    # OHLCV 조회 (있으면)
    cur.execute("""
        SELECT timestamp, close, volume FROM market_data 
        WHERE symbol = %s ORDER BY timestamp DESC LIMIT 60
    """, (symbol,))
    ohlcv = cur.fetchall()
    
    # RSI 간단 계산
    rsi = 50.0
    if len(ohlcv) >= 14:
        closes = [float(r[1]) for r in reversed(ohlcv[:14])]
        gains, losses = [], []
        for i in range(1, len(closes)):
            diff = closes[i] - closes[i - 1]
            gains.append(max(0, diff))
            losses.append(max(0, -diff))
        avg_g = sum(gains) / len(gains) if gains else 0
        avg_l = sum(losses) / len(losses) if losses else 1
        rs = avg_g / max(avg_l, 0.0001)
        rsi = 100 - (100 / (1 + rs))
    
    vol_power = float(vol_ratio or 1.0) * 20.0
    pp = float(pos_prob) if pos_prob else 0.5
    
    score = engine.score(
        symbol=symbol,
        technical_indicators={"rsi": rsi},
        supply_demand_data={"vol_power": vol_power},
        sentiment_data={"positive_prob": pp},
    )
    
    cur.execute("""
        UPDATE stock_recommendations 
        SET ensemble_total = %s, 
            ensemble_action = %s, 
            ensemble_confidence = %s, 
            ensemble_risk_flags = %s
        WHERE id = %s
    """, (
        score.total_score,
        score.action.value,
        score.confidence,
        json.dumps(score.risk_flags),
        rec_id,
    ))
    updated += 1
    print(f"  [{symbol}] total={score.total_score:.1f} action={score.action.value} conf={score.confidence:.2f}")

conn.commit()
conn.close()
print(f"\n{updated}건 백필 완료 ✓")
