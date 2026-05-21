"""DB 전체 현황 확인"""
import os
import psycopg2

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

print("=== DB 테이블 현황 ===")
tables = [
    "stock_recommendations",
    "stocks",
    "market_data",
    "news_articles",
    "stock_prices",
    "institutional_trading",
    "pipeline_run_logs",
]

for t in tables:
    try:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        cnt = cur.fetchone()[0]
        print(f"  {t}: {cnt}건")
    except Exception as e:
        conn.rollback()
        print(f"  {t}: 테이블 없음 또는 오류")

print("\n=== stock_recommendations 날짜별 분포 ===")
cur.execute("""
    SELECT run_date, COUNT(*) as cnt 
    FROM stock_recommendations 
    GROUP BY run_date 
    ORDER BY run_date DESC
""")
for row in cur.fetchall():
    print(f"  {row[0]}: {row[1]}건")

print("\n=== stocks (등록 종목 수) ===")
try:
    cur.execute("SELECT COUNT(*) FROM stocks WHERE is_tradable = true")
    print(f"  거래 가능 종목: {cur.fetchone()[0]}개")
except:
    conn.rollback()
    print("  stocks 테이블 없음")

print("\n=== pipeline_run_logs (파이프라인 실행 기록) ===")
try:
    cur.execute("""
        SELECT run_date, status, final_recommendations 
        FROM pipeline_run_logs 
        ORDER BY run_date DESC 
        LIMIT 5
    """)
    for row in cur.fetchall():
        print(f"  {row[0]} | status={row[1]} | 추천={row[2]}건")
except:
    conn.rollback()
    print("  기록 없음")

conn.close()
