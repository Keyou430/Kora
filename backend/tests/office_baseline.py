"""隔离测试库的跨模板汇总，不导出姓名、申请事由或凭据。"""

from sqlalchemy import func, select, text
from app.models import OfficeRequest
from app.models.office_business import OfficeBudget


async def snapshot(factory):
    async with factory() as db:
        counts = dict(
            (
                await db.execute(
                    select(OfficeRequest.status, func.count()).group_by(OfficeRequest.status)
                )
            ).all()
        )
        kinds = list(
            await db.scalars(select(OfficeRequest.kind).distinct().order_by(OfficeRequest.kind))
        )
        budget = (
            await db.execute(
                select(
                    OfficeBudget.budget_cents, OfficeBudget.reserved_cents, OfficeBudget.spent_cents
                )
            )
        ).one()
        head = (
            await db.scalar(text("SELECT version_num FROM alembic_version"))
            if db.get_bind().dialect.name == "postgresql"
            else "sqlite-test"
        )
        return dict(
            counts=counts, kinds=kinds, budget=list(budget), schema=head, total=sum(counts.values())
        )
