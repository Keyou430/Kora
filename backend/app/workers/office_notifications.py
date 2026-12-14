"""单次处理催办和投递，供定时任务调用。"""

import asyncio

from app.database import SessionLocal, engine
from app.services.office_delivery import deliver_due, remind_due


async def main():
    try:
        async with SessionLocal() as db:
            reminders = await remind_due(db)
            sent = await deliver_due(db)
            print(f"催办 {reminders} 条，外部投递成功 {sent} 条")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
