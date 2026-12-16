from datetime import UTC, date, datetime
import re
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


# SQLite 读取时间时会丢失时区，应用写入和数据库默认时间都按 UTC 处理。
def utc_time(value: datetime) -> datetime:
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


OfficeTime = Annotated[datetime, AfterValidator(utc_time)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Version(Input):
    version: int = Field(ge=1)


class LeaveInput(Input):
    kind: Literal["leave"] = "leave"
    leave_type: Literal["annual", "personal", "sick", "compensatory"]
    start_date: date
    end_date: date
    reason: str = Field(default="", max_length=500)
    previous_id: int | None = None

    @model_validator(mode="after")
    def valid_range(self):
        if self.end_date < self.start_date:
            raise ValueError("结束日期不能早于开始日期")
        return self


class BusinessInput(Input):
    kind: Literal[
        "certificate", "attendance", "general", "seal", "repair", "asset", "expense",
        "supervision", "onboard", "regularize", "transfer", "offboard",
        "vacancy", "candidate", "training", "care", "purchase",
    ]
    reason: str = Field(min_length=1, max_length=500)
    fields: dict = Field(default_factory=dict)
    previous_id: int | None = None

    @model_validator(mode="after")
    def validate_template(self):
        f = self.fields
        # 只接受对应模板的业务输入。工单状态、办理人和评价均由后续动作写入。
        keys = {
            "supervision": {"title", "deadline"},
            "onboard": {"position_id", "candidate_id"},
            "vacancy": {"position_id", "slots"},
            "candidate": {"vacancy_id", "profile"},
            "training": {"title", "date", "plan_id"},
            "care": {"title", "date"},
            "purchase": {"item", "quantity", "unit"},
            "regularize": {"summary"},
            "transfer": {"position_id"},
            "offboard": {"handover"},
            "certificate": {"document"},
            "general": {"category"},
            "seal": {"document", "purpose"},
            "repair": {"description"},
            "attendance": {"action", "clock_time", "date"},
            "expense": {"category", "amount_cents", "purpose"},
            "asset": {"asset_id"},
        }[self.kind]
        if f.keys() - keys or keys - {"purpose", "candidate_id", "plan_id"} - f.keys():
            raise ValueError("申请字段与模板不符")
        for key, value in f.items():
            if key in ("asset_id", "amount_cents", "position_id", "candidate_id", "vacancy_id", "slots", "quantity", "plan_id"):
                if type(value) is not int or not 1 <= value <= 2147483647:
                    raise ValueError("金额、岗位或资产编号无效")
            elif (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > (80 if key == "category" else 500)
            ):
                raise ValueError("请填写有效的业务字段")
            else:
                f[key] = value.strip()
        if f.get("quantity", 0) > 1000000 or f.get("slots", 0) > 10000:
            raise ValueError("申请数量超出上限")
        if self.kind == "supervision":
            f["deadline"] = date.fromisoformat(f["deadline"]).isoformat()
        if self.kind in ("attendance", "training", "care"):
            f["date"] = date.fromisoformat(f["date"]).isoformat()
        if self.kind == "expense":
            amount = f.get("amount_cents")
            if (
                not isinstance(amount, int)
                or isinstance(amount, bool)
                or amount < 1
                or amount > 2_147_483_647
                or not f.get("category")
            ):
                raise ValueError("费用需提供有效科目和 1 至 2147483647 分整数金额")
        elif self.kind == "asset" and not isinstance(f.get("asset_id"), int):
            raise ValueError("请选择有效资产")
        elif self.kind == "repair" and not f.get("description"):
            raise ValueError("请填写报修内容")
        elif self.kind == "attendance":
            if (
                f.get("action") not in ("in", "out")
                or not f.get("date")
                or not isinstance(f.get("clock_time"), str)
                or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", f["clock_time"])
            ):
                raise ValueError("补签需提供日期、上班/下班类型和 HH:MM 时间")
        elif self.kind in ("certificate", "seal") and not f.get("document"):
            raise ValueError("请填写办理事项")
        return self


class BusinessEditInput(Version):
    reason: str | None = Field(default=None, max_length=500)
    fields: dict | None = None


class EditInput(Version):
    leave_type: Literal["annual", "personal", "sick", "compensatory"] | None = None
    start_date: date | None = None
    end_date: date | None = None
    reason: str | None = Field(default=None, max_length=500)


class StepView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    step_order: int
    reviewer_id: int
    reviewer_name: str
    status: str
    comment: str | None
    decided_at: OfficeTime | None


class DecisionInput(Version):
    node_task_id: int | None = None
    step_id: int
    action: Literal["approve", "reject", "back"]
    comment: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def reason_required(self):
        if self.action in ("reject", "back") and not self.comment:
            raise ValueError("驳回或退回时请填写意见")
        return self


class ReassignInput(Version):
    node_task_id: int | None = None
    step_id: int
    reviewer_id: int
    reason: str = Field(min_length=1, max_length=300)


class RequestView(BaseModel):
    id: int
    number: str
    applicant_id: int
    applicant_name: str
    previous_id: int | None
    status: str
    version: int
    current_step_id: int | None
    node_task_id: int | None = None
    workflow: dict | None = None
    allowed_actions: list[str]
    created_at: OfficeTime
    submitted_at: OfficeTime | None
    completed_at: OfficeTime | None
    kind: str
    leave_type: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    reason: str
    fields: dict = Field(default_factory=dict)
    steps: list[StepView]
