"""Request bodies (responses are documented in /shared/API_SCHEMA.md)."""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class Leg(BaseModel):
    type: Literal["call", "put", "stock"]
    side: Literal["long", "short"]
    strike: Optional[float] = None
    expiration: Optional[str] = Field(None, description="YYYY-MM-DD; required for call/put")
    quantity: int = Field(1, ge=1, le=10000, description="contracts for options, shares for stock")
    premium: Optional[float] = Field(None, ge=0, description="per-share price; filled from the chain if omitted")
    iv: Optional[float] = Field(None, gt=0, le=5, description="decimal IV; filled from the chain if omitted")


class SimulateRequest(BaseModel):
    ticker: str
    legs: List[Leg] = Field(..., min_length=1, max_length=8)
    spot: Optional[float] = Field(None, gt=0, description="scenario underlying price; defaults to live")
    iv_shift: float = Field(0.0, ge=-1, le=2, description="scenario IV change, e.g. -0.10 = IV 10%p lower")


class PositionCreate(BaseModel):
    ticker: str
    strategy_name: str = Field(..., min_length=1, max_length=80)
    legs: List[Leg] = Field(..., min_length=1, max_length=8)
    note: Optional[str] = Field(None, max_length=500)
