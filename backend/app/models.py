
from typing import Optional
from pydantic import BaseModel, Field


class Param(BaseModel):
    name: str
    location: str
    type: str = "string"
    required: bool = False
    constraints: dict = Field(default_factory=dict)


class Endpoint(BaseModel):
    method: str
    path: str
    summary: str = ""
    description: str = ""
    params: list[Param] = Field(default_factory=list)
    response_codes: list[str] = Field(default_factory=list)


class Rule(BaseModel):
    field: Optional[str] = None
    rule: str
    expected_status: int = Field(ge=100, le=599)
    source: str = "llm"


class LLMOutput(BaseModel):
    requires_auth: bool = False
    rules: list[Rule] = Field(default_factory=list)


class EndpointRequirements(BaseModel):
    method: str
    path: str
    requires_auth: bool
    params: list[Param] = Field(default_factory=list)
    rules: list[Rule] = Field(default_factory=list)
