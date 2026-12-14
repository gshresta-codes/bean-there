"""Rule-based enrichment: turn raw place records into café and activity attributes.

Open place data has names, categories and locations, but no price level, coffee
style or vibe. Until users vote on vibes (and an LLM tagger lands in milestone 3),
these rules give every café a transparent first guess. Each enriched row is marked
with ``attr_source = "rules"`` so the UI can say the values are estimates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CAFE_CATEGORIES = {"coffee_shop", "cafe", "non_alcoholic_beverage_venue"}

# Coffee styles shown as filters in the UI.
STYLES = (
    "chain",
    "espresso_bar",
    "roastery",
    "independent",
    "bakery_cafe",
    "bubble_tea",
    "tea_house",
    "hk_style",
)

VIBES = ("quick_grab", "cozy", "study_friendly", "social", "aesthetic", "specialty")

# Interests a person can pick, and the place categories that satisfy each one.
# Left out on purpose after spot checks of Toronto data: arts_and_entertainment
# (mostly production companies and offices) and beach/lake/river/marina (many
# user-made check-ins, e.g. a "beach" in the middle of downtown).
INTEREST_CATEGORIES: dict[str, set[str]] = {
    "art": {"art_gallery", "museum", "cultural_center"},
    "books": {"library", "books_music_and_video_store"},
    "music": {"music_venue", "musical_instrument_and_pro_audio_store", "books_music_and_video_store"},
    "nature": {"park", "recreational_trail_or_path", "dog_park"},
    "games": {"arcade", "gaming_venue", "toys_and_games_store", "amusement_park"},
    "crafts": {"arts_crafts_and_hobby_store"},
    "thrifting": {"second_hand_store", "market", "farmers_market"},
    "film_and_theatre": {"movie_theater", "theatre_venue", "performing_arts_venue", "comedy_club"},
    "history": {"historic_site", "monument"},
    "active": {"skating_rink", "sport_court", "skate_park", "swimming_pool", "fitness_studio"},
}
INTERESTS = tuple(INTEREST_CATEGORIES)
ACTIVITY_CATEGORIES = set().union(*INTEREST_CATEGORIES.values())

# Large chains, matched on a normalised name prefix. Price tier: 1 = $, 2 = $$, 3 = $$$.
_BUDGET_CHAINS = ("tim hortons", "mccafe", "country style", "coffee time", "coffee culture")
_MID_CHAINS = (
    "starbucks",
    "second cup",
    "timothy",
    "aroma espresso",
    "bridgehead",
    "teavana",
    "davidstea",
    "panera",
    "good earth",
    "cafe landwer",
    "balzac",
)
_BUBBLE_TEA_CHAINS = (
    "real fruit bubble tea",
    "chatime",
    "gong cha",
    "coco fresh",
    "kung fu tea",
    "the alley",
    "presotea",
    "tiger sugar",
    "palgong",
    "tea shop 168",
    "bubble tea shop",
)

_ACCENTS = str.maketrans("éèêàâîïôûüç", "eeeaaiiouuc")


def normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", name.lower().translate(_ACCENTS)).strip()


def _has(name: str, *words: str) -> bool:
    return any(re.search(rf"\b{w}", name) for w in words)


@dataclass
class Enriched:
    kind: str  # "cafe" or "activity"
    style: str | None = None
    price_tier: int | None = None
    vibes: list[str] = field(default_factory=list)
    interests: list[str] = field(default_factory=list)
    attr_source: str = "rules"


def cafe_style(name: str, taxonomy: str | None, alternates: list[str]) -> str:
    n = normalise(name)
    tags = {taxonomy, *alternates}
    if n.startswith(_BUDGET_CHAINS + _MID_CHAINS):
        return "chain"
    if n.startswith(_BUBBLE_TEA_CHAINS) or "bubble_tea_shop" in tags or _has(n, "boba", "bubble"):
        return "bubble_tea"
    if "hong_kong_style_cafe" in tags:
        return "hk_style"
    if "coffee_roastery" in tags or _has(n, "roast"):
        return "roastery"
    if _has(n, "espresso"):
        return "espresso_bar"
    if "tea_room" in tags or _has(n, "tea", "matcha", "chai"):
        return "tea_house"
    if _has(n, "bakery", "patisserie", "boulangerie", "bake", "dessert", "gelato", "crepe", "donut"):
        return "bakery_cafe"
    return "independent"


def cafe_price(name: str, style: str) -> int:
    n = normalise(name)
    if n.startswith(_BUDGET_CHAINS):
        return 1
    if style in ("roastery", "espresso_bar"):
        return 3
    if style == "hk_style":
        return 1
    return 2


def cafe_vibes(name: str, style: str) -> list[str]:
    n = normalise(name)
    vibes: set[str] = set()
    if n.startswith(_BUDGET_CHAINS):
        vibes.add("quick_grab")
    elif style == "chain":
        vibes |= {"quick_grab", "study_friendly"}
    if style in ("roastery", "espresso_bar"):
        vibes.add("specialty")
    if style == "independent":
        vibes |= {"cozy", "study_friendly"}
    if style in ("bubble_tea", "bakery_cafe"):
        vibes |= {"aesthetic", "social"}
    if style in ("tea_house", "hk_style"):
        vibes |= {"cozy", "social"}
    if _has(n, "social", "bar", "lounge", "club", "kitchen", "eatery", "bistro"):
        vibes.add("social")
    if _has(n, "library", "study", "book", "reading", "workspace", "cowork"):
        vibes.add("study_friendly")
    if _has(n, "cozy", "cosy", "nook", "house", "home", "cottage", "den"):
        vibes.add("cozy")
    return sorted(vibes)


def interests_for(category: str | None) -> list[str]:
    return sorted(i for i, cats in INTEREST_CATEGORIES.items() if category in cats)


def enrich(record: dict) -> Enriched | None:
    """Classify a snapshot record. Returns None for places the app doesn't use."""
    category = record.get("category")
    name = record.get("name") or ""
    if category in CAFE_CATEGORIES:
        style = cafe_style(name, record.get("taxonomy"), record.get("alternates") or [])
        return Enriched(
            kind="cafe",
            style=style,
            price_tier=cafe_price(name, style),
            vibes=cafe_vibes(name, style),
        )
    if category in ACTIVITY_CATEGORIES:
        return Enriched(kind="activity", interests=interests_for(category))
    return None
