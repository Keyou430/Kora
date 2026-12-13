from datetime import UTC, date, datetime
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
    step_id: int
    action: Literal["approve", "reject"]
    comment: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def reason_required(self):
        if self.action == "reject" and not self.comment:
            raise ValueError("驳回时请填写意见")
        return self


class ReassignInput(Version):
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
    allowed_actions: list[str]
    created_at: OfficeTime
    submitted_at: OfficeTime | None
    completed_at: OfficeTime | None
    kind: str
    leave_type: str
    start_date: date
    end_date: date
    reason: str
    steps: list[StepView]
