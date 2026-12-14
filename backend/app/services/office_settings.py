from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.office import OfficeSetting


async def approval_levels(db: AsyncSession, org_id: int) -> int:
    """优先读取组织持久化配置，未配置时兼容环境变量默认值。"""
    setting = await db.get(OfficeSetting, org_id)
    if setting is not None:
        return setting.approval_levels
    return get_settings().office_approval_levels.get(org_id, 1)
