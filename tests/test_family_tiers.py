"""Who sees what: the owner, the other adults, and the children.

The owner (the first profile, made with the setup code) reads the whole
book. Other adults read everything but radiology and send the owner
suggested edits. Children read only the modules for ages 3 to 13. Every case
runs against a throwaway database, each person in their own browser.
"""

import pytest
from fastapi.testclient import TestClient

import primer.server as srv
from primer import access
from primer.learner import LearnerStore
from primer.wiki import WikiService


@pytest.fixture
def family(tmp_path, monkeypatch):
    db = str(tmp_path / "test.db")
    monkeypatch.setattr(srv, "learner", LearnerStore(db))
    monkeypatch.setattr(srv, "wiki", WikiService(db))
    monkeypatch.setattr(srv, "BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setattr(srv, "_maintenance_loop", lambda *_a: None)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)
    clients = []

    def browser():
        c = TestClient(srv.app)
        c.__enter__()
        clients.append(c)
        return c

    owner = browser()
    r = owner.post("/api/profiles/setup", json={"name": "Peter", "pin": "1357"})
    assert r.status_code == 200, r.text
    people = {"owner": (owner, r.json()["profile"]["id"])}
    for key, name, role, pin in (("adult", "Anna", "parent", "2468"),
                                 ("adult2", "Ben", "parent", "1122"),
                                 ("child", "Kit", "child", "3344")):
        r = owner.post("/api/family", json={"name": name, "role": role, "pin": pin})
        assert r.status_code == 200, r.text
        rid = r.json()["profile"]["id"]
        c = browser()
        assert c.post("/api/profiles/sign-in", json={"id": rid, "pin": pin}).status_code == 200
        people[key] = (c, rid)
    for key, age in (("owner", 40), ("adult", 38), ("adult2", 35), ("child", 8)):
        c = people[key][0]
        r = c.post("/api/profile", json={"name": "x", "age": age, "hours_per_week": 4,
                                         "breadth": "balanced", "domains": ["math", "biology"]})
        assert r.status_code == 200, r.text
    yield {k: v[0] for k, v in people.items()}, {k: v[1] for k, v in people.items()}
    for c in clients:
        c.__exit__(None, None, None)


def _full():
    return srv.curr.unfiltered


def _some(pred):
    return next(n["id"] for n in _full().nodes.values() if pred(n))


RAD = lambda n: n["domain"] == "radiology"
OLDER = lambda n: n["domain"] == "math" and n["stage"] == 3
YOUNG = lambda n: n["domain"] == "math" and n["stage"] == 1


def test_each_profile_knows_its_tier(family):
    who, _ = family
    for key, tier in (("owner", "owner"), ("adult", "adult"), ("child", "child")):
        assert who[key].get("/api/account").json()["tier"] == tier
        assert who[key].get("/api/state").json()["reader_tier"] == tier


def test_the_owner_reads_radiology(family):
    who, _ = family
    owner = who["owner"]
    assert "radiology" in [d["id"] for d in owner.get("/api/state").json()["domains"]]
    assert owner.get("/api/radiology/modules").status_code == 200
    assert owner.get("/api/curriculum/node/" + _some(RAD)).status_code == 200


@pytest.mark.parametrize("key", ["adult", "child"])
def test_radiology_does_not_exist_for_anyone_else(family, key):
    who, _ = family
    c = who[key]
    rad = _some(RAD)
    assert "radiology" not in [d["id"] for d in c.get("/api/state").json()["domains"]]
    assert c.get("/api/radiology/modules").status_code == 404
    assert c.get("/api/radiology/modules/" + rad).status_code == 404
    assert c.get("/api/curriculum/node/" + rad).status_code == 404
    assert c.get("/api/curriculum/node/" + rad + "/navigation").status_code == 404
    assert c.get("/api/quiz/" + rad).status_code == 404
    graph = c.get("/api/curriculum").json()
    assert not [n for n in graph["nodes"] if n["domain"] == "radiology"]
    assert not [d for d in graph["domains"] if d["id"] == "radiology"]


def test_a_child_sees_only_the_modules_for_ages_3_to_13(family):
    who, _ = family
    child = who["child"]
    graph = child.get("/api/curriculum").json()
    assert graph["nodes"] and max(n["stage"] for n in graph["nodes"]) <= access.CHILD_MAX_STAGE
    older = _some(OLDER)
    assert child.get("/api/curriculum/node/" + older).status_code == 404
    assert child.get("/api/quiz/" + older).status_code == 404
    assert child.get("/api/curriculum/node/" + _some(YOUNG)).status_code == 200
    # An adult still reads the older module.
    assert who["adult"].get("/api/curriculum/node/" + older).status_code == 200


def _node_ids(value, found):
    """Every string anywhere in a JSON reply that names a curriculum node."""
    if isinstance(value, dict):
        for k, v in value.items():
            _node_ids(k, found)
            _node_ids(v, found)
    elif isinstance(value, list):
        for v in value:
            _node_ids(v, found)
    elif isinstance(value, str) and value in _full().nodes:
        found.add(value)
    return found


@pytest.mark.parametrize("key", ["adult", "child"])
def test_no_main_page_names_a_hidden_module(family, key):
    c = family[0][key]
    tier = c.get("/api/account").json()["tier"]
    for path in ("/api/state", "/api/today", "/api/roadmap", "/api/review/due",
                 "/api/journal", "/api/story", "/api/curriculum",
                 "/api/curriculum/visuals", "/api/curriculum/mathematics/illustrations",
                 "/api/placement/next", "/api/summary"):
        r = c.get(path)
        assert r.status_code < 500, (path, r.status_code, r.text[:300])
        if r.headers.get("content-type", "").startswith("application/json"):
            hidden = [n for n in _node_ids(r.json(), set())
                      if not access.node_visible(tier, _full().nodes[n])]
            assert not hidden, (path, hidden[:5])


def test_the_full_curriculum_is_untouched_by_a_narrowed_request(family):
    who, _ = family
    before = len(_full().nodes)
    who["child"].get("/api/curriculum")
    assert len(_full().nodes) == before
    assert len(srv.curr.nodes) == before          # outside a request: everything


def test_nobody_else_can_remove_or_take_over_the_owner(family):
    who, ids = family
    adult = who["adult"]
    assert adult.delete("/api/family/%d" % ids["owner"]).status_code == 409
    assert adult.post("/api/family/%d" % ids["owner"], json={"pin": "0000"}).status_code == 403
    assert adult.post("/api/family/%d" % ids["owner"], json={"name": "Not Peter"}).status_code == 403
    # Other adults keep their parent powers over everyone else.
    assert adult.post("/api/family/%d" % ids["child"], json={"pin": "5566"}).status_code == 200
    # The owner manages their own profile.
    assert who["owner"].post("/api/family/%d" % ids["owner"], json={"name": "Peter D"}).status_code == 200
    fam = who["owner"].get("/api/family").json()
    assert fam["owner"] == ids["owner"] and fam["i_am_owner"] is True
    assert adult.get("/api/family").json()["i_am_owner"] is False


def test_adults_suggest_and_the_owner_answers(family):
    who, ids = family
    adult, adult2, owner, child = who["adult"], who["adult2"], who["owner"], who["child"]
    young = _some(YOUNG)
    r = adult.post("/api/feedback", json={"body": "The second example has a typo.", "node_id": young})
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["status"] == "new" and item["node_id"] == young and item["node_title"]
    assert "author" not in item

    # A hidden module is not something an adult can file against.
    r = adult.post("/api/feedback", json={"body": "About a module I cannot see.", "node_id": _some(RAD)})
    assert r.json()["item"]["node_id"] is None
    assert adult.post("/api/feedback", json={"body": "   "}).status_code == 400

    # Each adult sees only their own.
    assert len(adult.get("/api/feedback").json()["items"]) == 2
    assert adult2.get("/api/feedback").json()["items"] == []

    # The owner sees everything, with who sent it, and a count waiting.
    inbox = owner.get("/api/feedback").json()
    assert inbox["owner"] is True and len(inbox["items"]) == 2
    assert {i["author"] for i in inbox["items"]} == {"Anna"}
    assert owner.get("/api/state").json()["feedback_open"] == 2

    # Only the owner answers.
    assert adult.post("/api/feedback/%d" % item["id"], json={"status": "implemented"}).status_code == 403
    r = owner.post("/api/feedback/%d" % item["id"], json={"status": "implemented", "note": "Fixed, thanks."})
    assert r.status_code == 200 and r.json()["item"]["status"] == "implemented"
    mine = {i["id"]: i for i in adult.get("/api/feedback").json()["items"]}
    assert mine[item["id"]]["status"] == "implemented"
    assert mine[item["id"]]["note"] == "Fixed, thanks."
    assert owner.get("/api/state").json()["feedback_open"] == 1
    assert owner.post("/api/feedback/99999", json={"status": "declined"}).status_code == 404

    # Children have no feedback page.
    assert child.get("/api/feedback").status_code == 403
    assert child.post("/api/feedback", json={"body": "hi"}).status_code == 403
    page = child.get("/feedback", follow_redirects=False)
    assert page.status_code == 303
    assert adult.get("/feedback").status_code == 200


def test_removing_an_adult_removes_their_suggestions(family):
    who, ids = family
    who["adult2"].post("/api/feedback", json={"body": "One thought."})
    assert len(who["owner"].get("/api/feedback").json()["items"]) == 1
    assert who["owner"].delete("/api/family/%d" % ids["adult2"]).status_code == 200
    assert who["owner"].get("/api/feedback").json()["items"] == []


def test_a_book_without_profiles_is_its_owners(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "learner", LearnerStore(str(tmp_path / "solo.db")))
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv(srv.ACCESS_PASSWORD_ENV, raising=False)
    with TestClient(srv.app) as c:
        assert c.get("/api/account").json()["tier"] == "owner"
        assert c.get("/api/radiology/modules").status_code == 200
