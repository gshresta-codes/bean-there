from pydantic import BaseModel


class Cafe(BaseModel):
    id: str
    name: str
    address: str | None
    locality: str | None
    style: str
    price_tier: int
    vibes: list[str]
    attr_source: str
    lon: float
    lat: float


class CafeDetail(Cafe):
    website: str | None
    category: str
    confidence: float


class Activity(BaseModel):
    id: str
    name: str
    category: str
    address: str | None
    interests: list[str]
    lon: float
    lat: float
    distance_m: int
    walk_min: int


class Filters(BaseModel):
    styles: dict[str, int]
    vibes: dict[str, int]
    prices: dict[str, int]
    interests: dict[str, int]
