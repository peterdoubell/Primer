"""Who may see which part of the book.

Three kinds of reader share one copy:

- the owner, the first profile ever made (the one created with the setup
  code), sees the whole Primer;
- every other adult (a parent profile) sees everything except the
  radiology field, and can send the owner suggested edits;
- a child sees only the modules written for ages 3 to 13: Seedling, Sprout
  and Sapling (stages 0 to 2), and no radiology.

A local book nobody has made profiles for, and the Basic setup-code door,
are the owner.

The server enforces this in one place rather than route by route: `curr` in
server.py is a TieredCurriculum. Each request names its viewer, and every
route that asks the curriculum for a node, a domain or a list of either gets
the viewer's own copy, in which a hidden module simply does not exist. A
direct link to one is a 404, the same as a typo.
"""
import contextvars
from typing import Callable, Dict, Optional

OWNER, ADULT, CHILD = "owner", "adult", "child"
TIERS = (OWNER, ADULT, CHILD)

# Fields only the owner reads.
OWNER_ONLY_DOMAINS = frozenset({"radiology"})
# Seedling 3-5, Sprout 6-9, Sapling 10-13.
CHILD_MAX_STAGE = 2

# Paths no one but the owner reaches, whatever the curriculum says.
OWNER_ONLY_PREFIX = "/api/radiology"

_viewer: contextvars.ContextVar = contextvars.ContextVar("primer_viewer", default=None)


class _Viewer:
    """Resolves the request's tier the first time anything asks, so a
    request that never touches the curriculum never pays for the lookup."""

    __slots__ = ("_resolve", "_tier")

    def __init__(self, resolve: Callable[[], str]):
        self._resolve = resolve
        self._tier: Optional[str] = None

    @property
    def tier(self) -> str:
        if self._tier is None:
            tier = self._resolve()
            self._tier = tier if tier in TIERS else CHILD
        return self._tier


def set_viewer(resolve: Callable[[], str]):
    """Name this request's viewer. Returns the token to reset with."""
    return _viewer.set(_Viewer(resolve))


def reset_viewer(token) -> None:
    _viewer.reset(token)


def current_tier() -> str:
    viewer = _viewer.get()
    # Outside a request (start-up, tools, tests calling the curriculum
    # directly) there is no reader to hide anything from.
    return viewer.tier if viewer is not None else OWNER


def domain_visible(tier: str, domain_id: str) -> bool:
    return tier == OWNER or domain_id not in OWNER_ONLY_DOMAINS


def node_visible(tier: str, node: Dict) -> bool:
    if tier == OWNER:
        return True
    if node.get("domain") in OWNER_ONLY_DOMAINS:
        return False
    if tier == CHILD and int(node.get("stage") or 0) > CHILD_MAX_STAGE:
        return False
    return True


def path_allowed(tier: str, path: str) -> bool:
    if tier == OWNER:
        return True
    return not (path == OWNER_ONLY_PREFIX or path.startswith(OWNER_ONLY_PREFIX + "/"))


def _strip_owner_media(node: Dict) -> Dict:
    """A copy of the node without lesson media that opens the radiology
    reference (source galleries load /api/radiology/modules/...)."""
    media = node.get("lesson_media") or []
    kept = [m for m in media if not (isinstance(m, dict) and m.get("investigation_ids"))]
    if len(kept) == len(media):
        return node
    out = dict(node)
    out["lesson_media"] = kept
    return out


def _view(base, tier: str):
    """A Curriculum that holds only what `tier` may see. The node dicts are
    shared with the base (they are read-only after load), so a view costs a
    few dicts and lists, built once per tier per load."""
    view = object.__new__(type(base))
    view.__dict__.update(base.__dict__)
    nodes = {nid: _strip_owner_media(n) for nid, n in base.nodes.items()
             if node_visible(tier, n)}
    view.nodes = nodes
    by_stage: Dict[str, Dict[int, list]] = {}
    for domain, stages in base._by_domain_stage.items():
        for stage, members in stages.items():
            kept = [nodes[n["id"]] for n in members if n["id"] in nodes]
            if kept:
                by_stage.setdefault(domain, {})[stage] = kept
    view._by_domain_stage = by_stage
    domains = []
    for d in base.domains:
        if not domain_visible(tier, d["id"]) or d["id"] not in by_stage:
            continue
        dd = dict(d)
        dd["node_count"] = sum(len(v) for v in by_stage[d["id"]].values())
        domains.append(dd)
    view.domains = domains
    visible_domains = {d["id"] for d in domains}
    view._domain_by_article = {t: dom for t, dom in base._domain_by_article.items()
                               if dom in visible_domains}
    return view


class TieredCurriculum:
    """Stands where server.py's `curr` always stood. Attribute reads go to
    the curriculum the current request's viewer may see; writes go to the
    full one, which is what tests that patch it expect."""

    def __init__(self, base):
        object.__setattr__(self, "_base", base)
        object.__setattr__(self, "_views", {})

    @property
    def unfiltered(self):
        return object.__getattribute__(self, "_base")

    def view(self, tier: str):
        base = object.__getattribute__(self, "_base")
        if tier == OWNER:
            return base
        views = object.__getattribute__(self, "_views")
        # A reload replaces base.nodes; rebuild the views against the new one.
        key = (tier, id(base.nodes), len(base.nodes))
        cached = views.get(tier)
        if cached is None or cached[0] != key:
            cached = (key, _view(base, tier))
            views[tier] = cached
        return cached[1]

    def __getattr__(self, name):
        return getattr(self.view(current_tier()), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_base"), name, value)
        object.__getattribute__(self, "_views").clear()

    def __delattr__(self, name):
        delattr(object.__getattribute__(self, "_base"), name)
        object.__getattribute__(self, "_views").clear()
