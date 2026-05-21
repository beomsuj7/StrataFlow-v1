"""Quick DB state check script."""
import asyncio
from shared.database.session import get_session
from sqlalchemy import text


async def main():
    async with get_session() as s:
        # Check admin user
        r = await s.execute(text("SELECT id, username, email FROM users WHERE username = 'admin'"))
        row = r.fetchone()
        if row:
            print(f"Admin: id={row.id}, username={row.username}, email={row.email}")
        else:
            print("NO ADMIN USER FOUND")
        
        # Check all users
        r2 = await s.execute(text("SELECT username FROM users ORDER BY id"))
        users = [row[0] for row in r2.fetchall()]
        print(f"All users: {users}")
        
        # Check table counts
        tables = ["accounts", "positions", "strategies", "orders", "news_articles", "stocks", "market_data"]
        for t in tables:
            r3 = await s.execute(text(f"SELECT count(*) FROM {t}"))
            print(f"  {t}: {r3.scalar()}")
        
        # Check accounts
        r4 = await s.execute(text("SELECT account_number, broker, account_type FROM accounts LIMIT 5"))
        for row in r4.fetchall():
            print(f"  Account: {row.account_number} ({row.broker}, {row.account_type})")


asyncio.run(main())
