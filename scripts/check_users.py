from shared.database.session import SessionFactory
from shared.database.models.user import UserModel
import asyncio

async def check():
    async with SessionFactory() as s:
        from sqlalchemy import select
        r = await s.execute(select(UserModel.email, UserModel.username).limit(3))
        for row in r.all():
            print(row)
asyncio.run(check())
