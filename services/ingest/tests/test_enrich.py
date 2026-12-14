import struct

import pytest

from ingest.enrich import INTERESTS, STYLES, VIBES, enrich, interests_for, normalise
from ingest.overture import to_record


def cafe(name, category="coffee_shop", taxonomy=None, alternates=()):
    return {"name": name, "category": category, "taxonomy": taxonomy or category, "alternates": list(alternates)}


@pytest.mark.parametrize(
    "record, style, price",
    [
        (cafe("Tim Hortons"), "chain", 1),
        (cafe("McCafé"), "chain", 1),
        (cafe("Starbucks Coffee Company"), "chain", 2),
        (cafe("Pilot Coffee Roasters", alternates=["coffee_roastery"]), "roastery", 3),
        (cafe("Dark Horse Espresso Bar"), "espresso_bar", 3),
        (cafe("Chatime", category="non_alcoholic_beverage_venue", taxonomy="bubble_tea_shop"), "bubble_tea", 2),
        (cafe("Pluck Tea", category="non_alcoholic_beverage_venue", taxonomy="tea_room"), "tea_house", 2),
        (cafe("Café Bakery Lune", category="cafe"), "bakery_cafe", 2),
        (cafe("Neighbourhood Cafe"), "independent", 2),
        (cafe("Kowloon Diner", alternates=["hong_kong_style_cafe"]), "hk_style", 1),
    ],
)
def test_cafe_style_and_price(record, style, price):
    e = enrich(record)
    assert e.kind == "cafe"
    assert e.style == style
    assert e.price_tier == price
    assert e.attr_source == "rules"


def test_vibes_are_known_and_sorted():
    for name in ["Tim Hortons", "Boxcar Social", "Book Nook Cafe", "Pilot Coffee Roasters", "Real Fruit Bubble Tea"]:
        vibes = enrich(cafe(name)).vibes
        assert vibes == sorted(vibes)
        assert set(vibes) <= set(VIBES)
        assert vibes, name


def test_specific_vibes():
    assert enrich(cafe("Tim Hortons")).vibes == ["quick_grab"]
    assert "social" in enrich(cafe("Boxcar Social")).vibes
    assert "study_friendly" in enrich(cafe("Book Nook Cafe")).vibes
    assert "specialty" in enrich(cafe("Sam James Espresso")).vibes


def test_style_list_covers_every_outcome():
    for name in ["Tim Hortons", "Gong Cha", "Neighbourhood Cafe"]:
        assert enrich(cafe(name)).style in STYLES


def test_activities_map_to_interests():
    e = enrich({"name": "AGO", "category": "art_gallery"})
    assert e.kind == "activity" and e.interests == ["art"]
    assert interests_for("books_music_and_video_store") == ["books", "music"]
    assert set(interests_for("park")) <= set(INTERESTS)


def test_irrelevant_places_are_dropped():
    assert enrich({"name": "Some Dentist", "category": "dental_clinic"}) is None


def test_normalise_strips_accents_and_punctuation():
    assert normalise("McCafé!") == "mccafe"


def wkb_point(lon, lat):
    return struct.pack("<BIdd", 1, 1, lon, lat)


def overture_row(**overrides):
    row = {
        "id": "abc",
        "geometry": wkb_point(-79.4, 43.65),
        "confidence": 0.9,
        "websites": ["https://example.com"],
        "addresses": [{"freeform": "1 King St W", "locality": "Toronto"}],
        "names": {"primary": "Test Cafe"},
        "operating_status": "open",
        "basic_category": "coffee_shop",
        "taxonomy": {"primary": "coffee_shop", "alternates": ["cafe"]},
        "brand": None,
    }
    row.update(overrides)
    return row


def test_to_record_reads_overture_rows():
    r = to_record(overture_row())
    assert r["lon"] == -79.4 and r["lat"] == 43.65
    assert r["address"] == "1 King St W"
    assert r["alternates"] == ["cafe"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"confidence": 0.2},
        {"operating_status": "permanently_closed"},
        {"basic_category": "dental_clinic"},
        {"names": {"primary": None}},
    ],
)
def test_to_record_filters(overrides):
    assert to_record(overture_row(**overrides)) is None
