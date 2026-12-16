"""固定模板为线性阶段及可选条件，拒绝客户端脚本、任意跳转和越权改线。"""

from typing import Literal
from pydantic import Field, PositiveInt, model_validator
from app.schemas.office import Input, Version

Kind = Literal[
    "data_export",
    "leave",
    "general",
    "expense",
    "certificate",
    "seal",
    "asset",
    "repair",
    "attendance",
    "project",
    "report",
    "supervision",
    "onboard",
    "regularize",
    "transfer",
    "offboard",
    "vacancy", "candidate", "training", "care", "purchase",
]
# 各业务拥有自己的动作，执行环节不得排在审批前。
PERSONNEL = frozenset({"onboard", "regularize", "transfer", "offboard"})
EXTENDED = ("data_export", "vacancy", "candidate", "training", "care", "purchase")
INDEPENDENT = ("approve", "register", "assess", "quote", "order", "receive")
TAIL = {
    "training": ["checkin", "assess"],
    "care": ["feedback"],
    "purchase": ["quote", "order", "receive"],
    **{kind: ["register"] for kind in PERSONNEL},
    "supervision": ["handover", "accept"],
    "repair": ["repair", "accept", "rate"],
    "asset": ["issue", "sign", "return", "inspect"],
    "project": ["handover", "confirm", "accept"],
}


class FlowNode(Input):
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    name: str = Field(min_length=1, max_length=80)
    action: Literal[
        "approve",
        "cc",
        "repair",
        "accept",
        "rate",
        "issue",
        "sign",
        "return",
        "inspect",
        "handover",
        "register",
        "checkin", "assess", "feedback", "quote", "order", "receive",
        "confirm",
    ] = "approve"
    source: Literal[
        "manager", "director", "members", "role", "position", "department", "department_head", "applicant"
    ] = "manager"
    members: list[PositiveInt] = Field(default_factory=list, max_length=100)
    target_id: PositiveInt | None = None
    role: str | None = Field(default=None, max_length=64)
    mode: Literal["sequence", "all", "any", "quorum"] = "all"
    quorum: PositiveInt | None = None
    min_cents: int | None = Field(default=None, ge=0, le=2147483647)
    max_cents: int | None = Field(default=None, ge=0, le=2147483647)
    unit_id: PositiveInt | None = None
    match: Literal["all", "any"] = "all"
    parallel_group: str | None = Field(None, pattern=r"^[a-zA-Z0-9_一-龥-]{1,24}$")
    min_quantity: int | None = Field(None, strict=True, ge=1, le=1000000)
    deputy_id: PositiveInt | None = None
    escalation_id: PositiveInt | None = None
    hours: int = Field(default=24, ge=1, le=720)
    return_to: str | None = None

    @model_validator(mode="after")
    def valid(self):
        if (
            self.source == "members"
            and not self.members
            or self.source == "role"
            and not self.role
            or self.source in ("department", "position")
            and not self.target_id
        ):
            raise ValueError("办理人来源不完整")
        if self.source == "applicant" and self.action not in (
            "accept", "checkin", "feedback",
            "rate",
            "sign",
            "return",
            "confirm",
            "cc",
        ):
            raise ValueError("禁止自审")
        if self.mode == "quorum" and (not self.quorum or self.action != "approve"):
            raise ValueError("仅审批可设置通过人数")
        if self.mode == "sequence" and self.source in ("role", "department", "position"):
            raise ValueError("顺序办理须明确人员顺序")
        if (
            self.min_cents is not None
            and self.max_cents is not None
            and self.min_cents > self.max_cents
        ):
            raise ValueError("金额区间无效")
        return self


class Scope(Input):
    kind: Kind
    unit_id: int = Field(default=0, ge=0)
    expected_revision: int = Field(ge=0)
    reason: str = Field(default="", max_length=300)


class Template(Scope):
    draft_token: str | None = Field(default=None, max_length=64)
    nodes: list[FlowNode] = Field(min_length=1, max_length=32)


class Preview(Template):
    quantity: int = Field(default=0, ge=0, le=1000000)
    applicant_id: PositiveInt
    amount_cents: int = Field(default=0, ge=0)


class TaskAction(Version):
    node_task_id: PositiveInt
    action: Literal["claim", "complete", "back"]
    comment: str = Field(default="", max_length=500)
    rating: int | None = Field(default=None, ge=1, le=5)
    score: int | None = Field(default=None, strict=True, ge=0, le=100)
    price_cents: int | None = Field(default=None, strict=True, ge=1, le=2147483647)


class Submit(Version):
    route_token: str | None = Field(default=None, max_length=64)
