"""
뉴스 종목 자동 매칭 + 앙상블 스코어 재계산

7,631건의 symbol 미매칭 뉴스를 종목명으로 매칭한 후,
전 종목 앙상블을 재계산한다.
"""
import json
import os
import re
from datetime import date
import psycopg2
import sys
sys.path.insert(0, ".")

from shared.analysis.ensemble_scoring import EnsembleScoringEngine
from shared.analysis.news_anomaly_detector import NewsAnomalyDetector, NewsRecord

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

# ============================================================
# Phase 1: 종목명 사전 구축
# ============================================================
print("=" * 60)
print(" Phase 1: 종목명 사전 구축")
print("=" * 60)

cur.execute("SELECT symbol, name FROM stocks WHERE is_tradable = true")
stock_dict = {}
name_to_symbol = {}
for row in cur.fetchall():
    symbol, name = row[0], row[1]
    stock_dict[symbol] = name
    # 종목명 → symbol 매핑 (2글자 이상)
    if len(name) >= 2:
        name_to_symbol[name] = symbol
    # 약칭 변형 추가
    if "지주" in name:
        short = name.replace("지주", "")
        if len(short) >= 2:
            name_to_symbol[short] = symbol

# 추가 별칭
aliases = {
    "삼전": "005930", "하닉": "000660", "네이버": "035420",
    "카카오": "035720", "셀트리온": "068270", "현차": "005380",
    "LG엔솔": "373220", "엔솔": "373220", "에코프로": "086520",
    "에코비엠": "247540", "삼바": "207940", "카겜": "293490",
    "위메이드": "112040", "두산에너": "034020",
    "SK하이닉스": "000660", "SK텔레콤": "017670",
    "삼성전자": "005930", "삼성SDI": "006400",
    "현대모비스": "012330", "삼성생명": "032830",
    "삼성화재": "000810", "SK이노베이션": "096770",
    "LG화학": "051910", "LG전자": "066570",
    "KB금융": "105560", "신한지주": "055550",
    "하나금융": "086790", "포스코퓨처엠": "003670",
    "알테오젠": "196170", "휴젤": "145020",
    "루닛": "328130", "펄어비스": "263750",
    "고려아연": "010130", "리노공업": "058470",
    "삼성물산": "028260", "삼성SDS": "018260",
    "HMM": "011200", "엔씨소프트": "036570",
}
name_to_symbol.update(aliases)

print(f"  종목명 사전: {len(name_to_symbol)}개 항목")

# ============================================================
# Phase 2: symbol 없는 뉴스 매칭
# ============================================================
print("\n" + "=" * 60)
print(" Phase 2: 뉴스-종목 매칭 (symbol NULL인 뉴스)")
print("=" * 60)

cur.execute("""
    SELECT id, title, COALESCE(summary, '') 
    FROM news_articles 
    WHERE (symbol IS NULL OR symbol = '') 
    ORDER BY id
""")
unmatched_news = cur.fetchall()
print(f"  매칭 대상: {len(unmatched_news)}건")

matched_count = 0
match_stats = {}

for news_id, title, summary in unmatched_news:
    text = f"{title} {summary}"
    best_match = None
    
    # 종목명 매칭 (긴 이름 먼저: '삼성전자' > '삼성')
    for name in sorted(name_to_symbol.keys(), key=len, reverse=True):
        if name in text:
            best_match = name_to_symbol[name]
            break
    
    if best_match:
        cur.execute(
            "UPDATE news_articles SET symbol = %s WHERE id = %s",
            (best_match, news_id),
        )
        matched_count += 1
        match_stats[best_match] = match_stats.get(best_match, 0) + 1

conn.commit()

print(f"  매칭 성공: {matched_count}건 / {len(unmatched_news)}건 ({matched_count/len(unmatched_news)*100:.1f}%)")
print(f"\n  종목별 매칭 현황:")
for sym, cnt in sorted(match_stats.items(), key=lambda x: -x[1])[:20]:
    print(f"    {sym} ({stock_dict.get(sym, '?')}): +{cnt}건")

# ============================================================
# Phase 3: 앙상블 스코어 재계산
# ============================================================
print("\n" + "=" * 60)
print(" Phase 3: 앙상블 스코어 재계산 (매칭된 뉴스 반영)")
print("=" * 60)

engine = EnsembleScoringEngine()
anomaly_detector = NewsAnomalyDetector()
today = date.today()

# 전 종목 조회
cur.execute("SELECT symbol, name FROM stocks WHERE is_tradable = true ORDER BY symbol")
all_stocks = cur.fetchall()

results = []

for symbol, name in all_stocks:
    # OHLCV
    cur.execute("""
        SELECT timestamp, open, high, low, close, volume 
        FROM market_data 
        WHERE symbol = %s ORDER BY timestamp DESC LIMIT 60
    """, (symbol,))
    ohlcv = cur.fetchall()
    
    # 기술지표: RSI
    rsi = 50.0
    ma_cross = None
    if len(ohlcv) >= 14:
        closes = [float(r[4]) for r in reversed(ohlcv[:30])]
        gains, losses = [], []
        for i in range(1, min(15, len(closes))):
            diff = closes[i] - closes[i - 1]
            gains.append(max(0, diff))
            losses.append(max(0, -diff))
        avg_g = sum(gains) / len(gains) if gains else 0
        avg_l = sum(losses) / len(losses) if losses else 1
        rs = avg_g / max(avg_l, 0.0001)
        rsi = 100 - (100 / (1 + rs))
        
        if len(closes) >= 20:
            ma5 = sum(closes[-5:]) / 5
            ma20 = sum(closes[-20:]) / 20
            ma_cross = 1 if ma5 > ma20 else 0

    # 뉴스 감성 (매칭된 뉴스 반영)
    cur.execute("""
        SELECT positive_prob, title, published_at
        FROM news_articles 
        WHERE symbol = %s AND positive_prob IS NOT NULL
        ORDER BY published_at DESC
        LIMIT 50
    """, (symbol,))
    news_rows = cur.fetchall()
    
    pos_prob = None
    hype_score = 0.0
    news_vol_change = 0.0
    news_records = []
    
    if news_rows:
        probs = [float(r[0]) for r in news_rows]
        pos_prob = sum(probs) / len(probs)
        hype_score = min(100.0, len(news_rows) * 5.0)  # 뉴스 수 기반 hype
        
        # 최근 7일 vs 이전 7일 뉴스 볼륨 변화
        cur.execute("""
            SELECT 
                COUNT(*) FILTER (WHERE published_at >= NOW() - INTERVAL '7 days') as recent,
                COUNT(*) FILTER (WHERE published_at < NOW() - INTERVAL '7 days' 
                                 AND published_at >= NOW() - INTERVAL '14 days') as prev
            FROM news_articles 
            WHERE symbol = %s
        """, (symbol,))
        vol_row = cur.fetchone()
        recent, prev = vol_row[0], vol_row[1]
        if prev > 0:
            news_vol_change = ((recent - prev) / prev) * 100
        elif recent > 0:
            news_vol_change = 100.0  # 이전 없이 최근만 있으면 100%
        
        # NewsRecord 리스트
        for r in news_rows[:20]:
            news_records.append(
                NewsRecord(
                    symbol=symbol,
                    title=r[1],
                    positive_prob=float(r[0]),
                    published_at=r[2],
                )
            )
    
    # 이상탐지
    anomaly_alerts = anomaly_detector.detect_all(news_records) if news_records else []
    
    # 거래량 파워
    vol_power = 100.0
    if len(ohlcv) >= 20:
        recent_vol = float(ohlcv[0][5]) if ohlcv[0][5] else 0
        avg_vol = sum(float(r[5] or 0) for r in ohlcv[:20]) / 20
        if avg_vol > 0:
            vol_power = (recent_vol / avg_vol) * 100
    
    # 수급 (기관/외인)
    supply_demand = {"vol_power": vol_power}
    
    # 기술지표
    tech = {"rsi": rsi}
    if ma_cross is not None:
        tech["ma_cross_5_20"] = ma_cross
    
    # 감성
    sentiment = {}
    if pos_prob is not None:
        sentiment["positive_prob"] = pos_prob
        sentiment["hype_score"] = hype_score
        sentiment["news_volume_change_pct"] = news_vol_change
    
    # 앙상블 스코어링
    score = engine.score(
        symbol=symbol,
        anomaly_alerts=anomaly_alerts,
        technical_indicators=tech,
        supply_demand_data=supply_demand,
        sentiment_data=sentiment,
    )
    
    results.append({
        "symbol": symbol,
        "name": name,
        "score": score,
        "news_count": len(news_rows),
        "anomalies": len(anomaly_alerts),
    })

# 정렬
results.sort(key=lambda r: r["score"].total_score, reverse=True)

# DB 업데이트/INSERT
cur.execute(
    "SELECT symbol FROM stock_recommendations WHERE run_date = %s",
    (today,),
)
existing_today = {r[0] for r in cur.fetchall()}

for r in results:
    s = r["score"]
    if r["symbol"] in existing_today:
        cur.execute("""
            UPDATE stock_recommendations 
            SET ensemble_total = %s, ensemble_action = %s,
                ensemble_confidence = %s, ensemble_risk_flags = %s
            WHERE symbol = %s AND run_date = %s
        """, (
            s.total_score, s.action.value,
            s.confidence, json.dumps(s.risk_flags),
            r["symbol"], today,
        ))
    else:
        cur.execute("SELECT COALESCE(MAX(rank), 0) FROM stock_recommendations WHERE run_date = %s", (today,))
        next_rank = cur.fetchone()[0] + 1
        cur.execute("""
            INSERT INTO stock_recommendations (
                run_date, rank, symbol, name,
                total_score, dart_score, llm_strength, volume_ratio,
                summary, keywords, catalyst_strength,
                dart_disclosure_ids, news_article_ids,
                positive_prob, passed_risk_filter,
                ensemble_total, ensemble_action,
                ensemble_confidence, ensemble_risk_flags
            ) VALUES (
                %s, %s, %s, %s,
                %s, 0, 0, 0,
                %s, %s, 0,
                %s, %s,
                %s, true,
                %s, %s, %s, %s
            )
        """, (
            today, next_rank, r["symbol"], r["name"],
            s.total_score / 100.0,
            "AI 앙상블 스코어링 (뉴스 매칭 반영)",
            json.dumps([]),
            json.dumps([]),
            json.dumps([]),
            s.sentiment_score / 100.0 if s.sentiment_score else None,
            s.total_score, s.action.value,
            s.confidence, json.dumps(s.risk_flags),
        ))

conn.commit()

# ============================================================
# 결과 출력
# ============================================================
print(f"\n{'='*70}")
print(f" 최종 앙상블 스코어 ({len(results)}종목)")
print(f"{'='*70}")
print(f"{'순위':>4} {'종목코드':>8} {'종목명':<14} {'스코어':>6} {'추천':>12} "
      f"{'신뢰도':>6} {'뉴스':>5} {'이상':>4} {'리스크 플래그'}")
print("-" * 100)

for i, r in enumerate(results, 1):
    s = r["score"]
    flags = ",".join(f.split(":")[0] for f in s.risk_flags) if s.risk_flags else "-"
    print(f"  {i:2d}. [{r['symbol']}] {r['name']:<12s} | "
          f"{s.total_score:5.1f} | {s.action.value:12s} | "
          f"{s.confidence:.2f} | {r['news_count']:4d} | {r['anomalies']:3d} | {flags}")

# 최종 DB 현황
cur.execute("SELECT COUNT(*) FROM stock_recommendations WHERE ensemble_total IS NOT NULL AND run_date = %s", (today,))
print(f"\n오늘자 앙상블 건수: {cur.fetchone()[0]}")
cur.execute("SELECT COUNT(*) FROM news_articles WHERE symbol IS NOT NULL AND symbol != ''")
print(f"뉴스 종목 매칭 총 건수: {cur.fetchone()[0]}")

conn.close()
