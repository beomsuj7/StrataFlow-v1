"""DB 데이터 부족 원인 근본 분석"""
import os
import psycopg2

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

print("=" * 70)
print(" 데이터 부족 근본 원인 분석")
print("=" * 70)

# 1. news_articles symbol 현황
print("\n[1] news_articles.symbol 현황")
cur.execute("SELECT COUNT(*) FROM news_articles")
total_news = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM news_articles WHERE symbol IS NOT NULL AND symbol != ''")
with_symbol = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM news_articles WHERE symbol IS NULL OR symbol = ''")
no_symbol = cur.fetchone()[0]
print(f"  전체 뉴스: {total_news}")
print(f"  symbol 있는 뉴스: {with_symbol} ({with_symbol/total_news*100:.1f}%)")
print(f"  symbol 없는 뉴스: {no_symbol} ({no_symbol/total_news*100:.1f}%)")

# 2. symbol 분포
print("\n[2] 뉴스 symbol 분포 (상위 15개)")
cur.execute("""
    SELECT symbol, COUNT(*) as cnt 
    FROM news_articles 
    WHERE symbol IS NOT NULL AND symbol != ''
    GROUP BY symbol 
    ORDER BY cnt DESC 
    LIMIT 15
""")
for row in cur.fetchall():
    print(f"  {row[0]}: {row[1]}건")

# 3. stocks 중 뉴스 있는 종목
print("\n[3] stocks vs news_articles 교집합")
cur.execute("""
    SELECT s.symbol, s.name, COUNT(n.id) as news_cnt
    FROM stocks s
    LEFT JOIN news_articles n ON s.symbol = n.symbol
    WHERE s.is_tradable = true
    GROUP BY s.symbol, s.name
    ORDER BY news_cnt DESC
    LIMIT 15
""")
news_per_stock = cur.fetchall()
has_news = sum(1 for r in news_per_stock if r[2] > 0)
print(f"  뉴스 있는 종목: {has_news} / {len(news_per_stock)}개")
for row in news_per_stock:
    mark = "✅" if row[2] > 0 else "❌"
    print(f"  {mark} {row[0]} {row[1]:12s} | 뉴스: {row[2]}건")

# 4. positive_prob 현황
print("\n[4] news_articles.positive_prob (FinBERT 감성) 현황")
cur.execute("SELECT COUNT(*) FROM news_articles WHERE positive_prob IS NOT NULL")
with_prob = cur.fetchone()[0]
cur.execute("SELECT COUNT(*) FROM news_articles WHERE positive_prob IS NULL")
no_prob = cur.fetchone()[0]
print(f"  positive_prob 있음: {with_prob} ({with_prob/total_news*100:.1f}%)")
print(f"  positive_prob 없음: {no_prob} ({no_prob/total_news*100:.1f}%)")

# 5. market_data 현황
print("\n[5] market_data 현황")
cur.execute("SELECT COUNT(*) FROM market_data")
total_md = cur.fetchone()[0]
cur.execute("SELECT COUNT(DISTINCT symbol) FROM market_data")
distinct_symbols = cur.fetchone()[0]
print(f"  전체 레코드: {total_md}")
print(f"  종목 수: {distinct_symbols}")
cur.execute("""
    SELECT symbol, COUNT(*) as cnt, MIN(timestamp)::date as from_d, MAX(timestamp)::date as to_d
    FROM market_data
    GROUP BY symbol
    ORDER BY cnt DESC
    LIMIT 10
""")
for row in cur.fetchall():
    print(f"  {row[0]}: {row[1]}건 ({row[2]} ~ {row[3]})")

# 6. news_articles.source 분포
print("\n[6] 뉴스 출처(source) 분포")
cur.execute("SELECT source, COUNT(*) FROM news_articles GROUP BY source ORDER BY COUNT(*) DESC")
for row in cur.fetchall():
    print(f"  {row[0]}: {row[1]}건")

# 7. 뉴스 symbol이 stocks 테이블과 불일치하는 경우
print("\n[7] 뉴스 symbol이 stocks에 없는 경우")
cur.execute("""
    SELECT n.symbol, COUNT(*) as cnt
    FROM news_articles n
    LEFT JOIN stocks s ON n.symbol = s.symbol
    WHERE n.symbol IS NOT NULL AND n.symbol != '' AND s.symbol IS NULL
    GROUP BY n.symbol
    ORDER BY cnt DESC
    LIMIT 10
""")
unmatched = cur.fetchall()
if unmatched:
    for row in unmatched:
        print(f"  {row[0]}: {row[1]}건 (stocks에 없음)")
else:
    print("  일치하지 않는 symbol 없음")

# 8. 초기 파이프라인 로그 확인
print("\n[8] 파이프라인 실행 로그 상세")
cur.execute("""
    SELECT run_date, status, total_news_collected, total_dart_collected,
           passed_sentiment_filter, passed_risk_filter, final_recommendations,
           llm_calls, error_message
    FROM pipeline_run_logs
    ORDER BY run_date DESC
    LIMIT 10
""")
for row in cur.fetchall():
    print(f"  {row[0]} | {row[1]} | 뉴스={row[2]} | DART={row[3]} | "
          f"감성통과={row[4]} | 리스크통과={row[5]} | 최종={row[6]} | LLM={row[7]}")
    if row[8]:
        print(f"    에러: {row[8][:100]}")

conn.close()
print("\n분석 완료")
