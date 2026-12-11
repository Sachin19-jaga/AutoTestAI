
from typing import Optional, Literal
from pydantic import BaseModel, Field


# PHASE 2 MODELS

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


# PHASE 3 MODELS

AuthMode = Literal["valid", "none", "invalid", "other_user"]


class TestCase(BaseModel):
    id: str = ""
    endpoint: str
    method: str
    path: str
    name: str
    category: str
    auth: AuthMode = "valid"

    path_params: dict = Field(default_factory=dict)
    query: dict = Field(default_factory=dict)
    body: Optional[dict] = None

    setup: list[str] = Field(default_factory=list)

    expected_status: int = Field(ge=100, le=599)
    source: str = "rule"


class LLMCase(BaseModel):
    name: str
    auth: AuthMode = "valid"

    path_params: dict = Field(default_factory=dict)
    query: dict = Field(default_factory=dict)
    body: Optional[dict] = None

    expected_status: int = Field(ge=100, le=599)


class LLMCases(BaseModel):
    cases: list[LLMCase] = Field(default_factory=list)
