"""
One-time backfill: populate positive_prob, negative_prob, neutral_prob
for existing news_articles that have NULL values.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2
from crawler.app.collectors.sentiment_analysis import TransformerSentimentAnalyzer

DB_HOST = os.environ.get("DB_HOST", "db")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_NAME = os.environ.get("DB_NAME", "trading_db")
DB_USER = os.environ.get("DB_USER", "trading_user")
DB_PASS = os.environ.get("DB_PASSWORD", "")

BATCH_SIZE = 50


def main():
    print("Loading KR-FinBert-SC model...")
    analyzer = TransformerSentimentAnalyzer()
    print("Model loaded.")

    conn = psycopg2.connect(
        host=DB_HOST, port=DB_PORT,
        dbname=DB_NAME, user=DB_USER, password=DB_PASS,
    )
    conn.autocommit = False

    cur = conn.cursor()
    cur.execute(
        "SELECT id, title FROM news_articles WHERE positive_prob IS NULL ORDER BY id"
    )
    rows = cur.fetchall()
    total = len(rows)
    print(f"Found {total} articles to backfill.")

    updated = 0
    for i in range(0, total, BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        for article_id, title in batch:
            try:
                details = analyzer.predict_with_details(title or "")
                cur.execute(
                    """UPDATE news_articles
                       SET positive_prob = %s,
                           negative_prob = %s,
                           neutral_prob  = %s
                     WHERE id = %s""",
                    (
                        details["positive_prob"],
                        details["negative_prob"],
                        details["neutral_prob"],
                        article_id,
                    ),
                )
                updated += 1
            except Exception as e:
                print(f"  Error on id={article_id}: {e}")
        conn.commit()
        print(f"  Backfilled {min(i + BATCH_SIZE, total)}/{total}")

    cur.close()
    conn.close()
    print(f"Done. Updated {updated}/{total} articles.")


if __name__ == "__main__":
    main()
