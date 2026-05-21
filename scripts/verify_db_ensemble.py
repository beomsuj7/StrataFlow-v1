"""DB 앙상블 컬럼 검증 스크립트 (일회용)"""
import os
import psycopg2

conn = psycopg2.connect(
    host=os.environ.get("DB_HOST", "localhost"), port=int(os.environ.get("DB_PORT", "5432")),
    dbname=os.environ.get("DB_NAME", "trading_db"), user=os.environ.get("DB_USER", "trading_user"),
    password=os.environ["DB_PASSWORD"],
)
cur = conn.cursor()

# 1. 테이블에 앙상블 컬럼 존재 여부
cur.execute("""
    SELECT column_name, data_type, is_nullable 
    FROM information_schema.columns 
    WHERE table_name = 'stock_recommendations' 
    AND column_name LIKE 'ensemble%%'
    ORDER BY ordinal_position
""")
ensemble_cols = cur.fetchall()
print("=== stock_recommendations 앙상블 컬럼 ===")
if ensemble_cols:
    for row in ensemble_cols:
        print(f"  {row[0]}: {row[1]} (nullable={row[2]})")
else:
    print("  [!] 앙상블 컬럼 없음 → 마이그레이션 필요")
    print("      alembic upgrade head 실행 필요")

# 2. 전체 데이터 현황
cur.execute("SELECT COUNT(*) FROM stock_recommendations")
total = cur.fetchone()[0]
print(f"\n전체 추천 건수: {total}")

if ensemble_cols:
    cur.execute("SELECT COUNT(*) FROM stock_recommendations WHERE ensemble_total IS NOT NULL")
    with_ensemble = cur.fetchone()[0]
    print(f"앙상블 스코어 있는 건수: {with_ensemble}")

# 3. 최근 데이터 샘플
if total > 0:
    cols = "symbol, name, total_score, run_date"
    if ensemble_cols:
        cols += ", ensemble_total, ensemble_action, ensemble_confidence, ensemble_risk_flags"
    cur.execute(f"""
        SELECT {cols}
        FROM stock_recommendations 
        ORDER BY run_date DESC, rank ASC 
        LIMIT 5
    """)
    print("\n=== 최근 추천 종목 (Top 5) ===")
    for row in cur.fetchall():
        print(f"  {row}")

conn.close()
print("\nDB 검증 완료 ✓")
