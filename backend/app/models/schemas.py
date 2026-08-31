# backend/app/models/schemas.py
from datetime import UTC, datetime
from enum import Enum
from pydantic import BaseModel, Field
from pydantic import model_validator

class SeverityClass(str, Enum):
    SAFETY = "safety"
    OPERATIONAL = "operational"


class HazardType(str, Enum):
    BELOW_MINIMA = "below_minima"
    MAINTENANCE_OVERDUE = "maintenance_overdue"
    DUTY_HOUR_BREACH = "duty_hour_breach"


class AgentFinding(BaseModel):
    """Base shape every one of the 7 agents returns."""

    agent_name: str
    flight_id: str | None = None
    aircraft_id: str | None = None

    severity_class: SeverityClass
    hazard_type: HazardType | None = None

    hard_block: bool = False
    summary: str
    factors: dict[str, float | str] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    @model_validator(mode="after")
    def check_safety_has_hazard_type(self) -> "AgentFinding":
        if (
            self.severity_class == SeverityClass.SAFETY
            and self.hazard_type is None
        ):
            raise ValueError("safety findings must set hazard_type")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: str
    email: str
    role: str



# class AgentFinding(AgentFinding):  # noqa — shown separately for clarity, merge into class above in real file
#     @model_validator(mode="after")
#     def check_safety_has_hazard_type(self) -> "AgentFinding":
#         if self.severity_class == SeverityClass.SAFETY and self.hazard_type is None:
#             raise ValueError("safety findings must set hazard_type")
#         return self