from app.main import interleave_by_interest

DOWNTOWN = "-79.41,43.63,-79.38,43.66"


def ids(resp):
    assert resp.status_code == 200, resp.text
    return {r["id"] for r in resp.json()}


def test_healthz(client):
    r = client.get("/api/healthz")
    assert r.json() == {"status": "ok", "places": 7}


def test_filters_counts(client):
    f = client.get("/api/filters").json()
    assert f["styles"] == {"independent": 1, "chain": 1, "roastery": 1}
    assert f["prices"] == {"1": 1, "2": 1, "3": 1}
    assert f["vibes"]["cozy"] == 1
    assert f["interests"]["nature"] == 2


def test_cafes_bbox(client):
    assert ids(client.get("/api/cafes", params={"bbox": DOWNTOWN})) == {"c-indie", "c-chain"}
    assert ids(client.get("/api/cafes")) == {"c-indie", "c-chain", "c-far"}


def test_cafes_filters(client):
    assert ids(client.get("/api/cafes", params={"vibe": "cozy,study_friendly"})) == {"c-indie"}
    assert ids(client.get("/api/cafes", params={"vibe": "cozy,quick_grab"})) == set()
    assert ids(client.get("/api/cafes", params={"style": "chain,roastery"})) == {"c-chain", "c-far"}
    assert ids(client.get("/api/cafes", params={"price_max": 1})) == {"c-chain"}
    assert ids(client.get("/api/cafes", params={"hide_chains": True})) == {"c-indie", "c-far"}
    assert ids(client.get("/api/cafes", params={"q": "roast"})) == {"c-far"}


def test_bad_bbox(client):
    assert client.get("/api/cafes", params={"bbox": "1,2,3"}).status_code == 422
    assert client.get("/api/cafes", params={"bbox": "5,5,1,1"}).status_code == 422


def test_cafe_detail(client):
    r = client.get("/api/cafes/c-indie").json()
    assert r["name"] == "Fixture Indie Cafe" and r["category"] == "coffee_shop"
    assert client.get("/api/cafes/a-park").status_code == 404  # activities aren't cafés


def test_nearby_by_interest(client):
    r = client.get("/api/cafes/c-indie/nearby", params={"interests": "art,books", "order": "closest"})
    rows = r.json()
    assert [a["id"] for a in rows] == ["a-gallery", "a-books"]
    assert all(a["walk_min"] >= 1 for a in rows)
    assert rows[0]["distance_m"] <= rows[1]["distance_m"]


def test_nearby_radius_excludes_far_places(client):
    got = ids(client.get("/api/cafes/c-indie/nearby", params={"radius_m": 3000}))
    assert got == {"a-gallery", "a-books", "a-park"}


def test_nearby_unknown_cafe(client):
    assert client.get("/api/cafes/nope/nearby").status_code == 404


def test_interleave_by_interest():
    rows = [{"id": i, "interests": [k]} for i, k in enumerate(["art", "art", "art", "nature", "books"])]
    assert [r["id"] for r in interleave_by_interest(rows)] == [0, 3, 4, 1, 2]
