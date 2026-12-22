from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# --- Auth ---
class TeamLoginRequest(BaseModel):
    team_code: str = Field(..., min_length=2, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class AdminLoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


# --- Groups ---
class GroupCreate(BaseModel):
    group_code: str = Field(..., min_length=1, max_length=16)
    group_name: str = Field(..., min_length=1, max_length=64)


class GroupUpdate(BaseModel):
    group_name: Optional[str] = Field(None, min_length=1, max_length=64)
    status: Optional[str] = None


# --- Teams ---
class TeamCreate(BaseModel):
    team_code: str = Field(..., min_length=2, max_length=32)
    team_name: str = Field(..., min_length=1, max_length=128)
    group_id: int
    password: str = Field(..., min_length=4, max_length=128)
    starting_budget: Optional[int] = Field(None, ge=0, le=100000)


class TeamUpdate(BaseModel):
    team_name: Optional[str] = Field(None, min_length=1, max_length=128)
    group_id: Optional[int] = None
    password: Optional[str] = Field(None, min_length=4, max_length=128)
    is_active: Optional[bool] = None
    wallet_adjustment: Optional[int] = None
    adjustment_reason: Optional[str] = None


class BulkGenerateTeamsRequest(BaseModel):
    count_per_group: int = Field(10, ge=1, le=25)
    starting_budget: Optional[int] = Field(None, ge=0, le=100000)
    prefix: str = Field("SM", min_length=1, max_length=8)


# --- Categories & Products ---
class CategoryCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=128)
    description: str = ""
    sequence_number: int = Field(..., ge=1)
    base_price: int = Field(..., ge=0)


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=128)
    description: Optional[str] = None
    base_price: Optional[int] = Field(None, ge=0)


class ProductCreate(BaseModel):
    category_id: int
    product_name: str = Field(..., min_length=1, max_length=128)
    description: str = ""
    base_price: int = Field(..., ge=0)
    available_slots: int = Field(2, ge=1, le=50)
    is_active: bool = True


class ProductUpdate(BaseModel):
    product_name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = None
    base_price: Optional[int] = Field(None, ge=0)
    available_slots: Optional[int] = Field(None, ge=1, le=50)
    is_active: Optional[bool] = None


# --- Settings ---
class EventSettingsUpdate(BaseModel):
    event_name: Optional[str] = Field(None, min_length=2, max_length=128)
    tagline: Optional[str] = Field(None, min_length=2, max_length=255)
    starting_budget: Optional[int] = Field(None, ge=0, le=100000)
    min_bid_increment: Optional[int] = Field(None, ge=1, le=1000)
    auction_duration_seconds: Optional[int] = Field(None, ge=10, le=3600)
    extension_seconds: Optional[int] = Field(None, ge=5, le=600)
    anti_snipe_enabled: Optional[bool] = None
    anti_snipe_window_seconds: Optional[int] = Field(None, ge=1, le=60)
    anti_snipe_extend_seconds: Optional[int] = Field(None, ge=1, le=120)


# --- Auction Controls & Bidding ---
class StartAuctionRequest(BaseModel):
    group_id: int
    product_id: Optional[int] = None
    duration_seconds: Optional[int] = Field(None, ge=10, le=3600)
    min_increment: Optional[int] = Field(None, ge=1, le=1000)


class ExtendAuctionRequest(BaseModel):
    seconds: Optional[int] = Field(None, ge=5, le=600)


class PlaceBidRequest(BaseModel):
    amount: int = Field(..., ge=0)
    idempotency_key: Optional[str] = Field(None, max_length=128)


class ManualAllocationRequest(BaseModel):
    group_id: int
    team_id: int
    product_id: int
    price: int = Field(..., ge=0)
    reason: str = Field("Controlled final allocation", min_length=3, max_length=255)
    allow_override: bool = False


class AuctionOverrideRequest(BaseModel):
    winner_team_id: Optional[int] = None
    winning_amount: Optional[int] = Field(None, ge=0)
    reason: str = Field(..., min_length=5, max_length=300)


class ResetEventRequest(BaseModel):
    confirmation_phrase: str
    keep_teams: bool = True
    reset_balances: bool = True
