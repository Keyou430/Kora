"""单次处理催办和投递，供定时任务调用。"""

import argparse
import asyncio
import json

from app.database import SessionLocal, engine
from app.services.office_delivery import deliver_due, preview_due, remind_due


async def main(argv=None):
    parser = argparse.ArgumentParser(description="处理办公通知")
    parser.add_argument("--dry-run", action="store_true", help="只读预览待投递数量")
    args = parser.parse_args(argv)
    try:
        async with SessionLocal() as db:
            if args.dry_run:
                print(json.dumps(await preview_due(db), ensure_ascii=False, sort_keys=True))
                return
            reminders = await remind_due(db)
            sent = await deliver_due(db)
            print(f"催办 {reminders} 条，外部投递成功 {sent} 条")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
