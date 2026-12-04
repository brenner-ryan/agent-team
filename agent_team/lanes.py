"""Lane routing: pick the model first, then the cheapest lane that serves it and may see the data.

A lane is a way to run a model (a CLI, a proxy). The catalog says which model does which role and what the
model's provider does with prompts. Nothing here names a lane: the order is by cost category, and a lane that
refuses (limit, payment, key) is out until its window ends. No caps in our code: the provider enforces limits,
we only react to refusals.
"""
from __future__ import annotations

import datetime as dt

from . import ledger
from .config import Config

CATEGORY_ORDER = ["free", "subscription", "paid", "local"]


def may_see_private(model: dict) -> bool:
    """Private data goes only to a model that is stated to neither retain nor train. Unknown counts as yes."""
    return model.get("retains") is False and model.get("trains") is False


def out_lanes(cfg: Config, now: dt.datetime | None = None) -> set[str]:
    """Lanes a runner reported out (ledger kind=lane-out) that are still inside their out window."""
    now = now or dt.datetime.now(dt.timezone.utc)
    res = set()
    for r in ledger.rows(cfg.ledger):
        if r.get("kind") != "lane-out":
            continue
        t = ledger.parse_ts(r.get("ts"))
        lane = r.get("lane")
        if not t or lane not in cfg.lanes:
            continue
        hours = float(cfg.lanes[lane].get("out_hours", 1))
        if now < t + dt.timedelta(hours=hours):
            res.add(lane)
    return res


def run_id(model_name: str, model: dict, lane: str) -> str | None:
    if lane not in model.get("lanes", []):
        return None
    return model.get("ids", {}).get(lane, model_name)


def pick(cfg: Config, role: str, allowed: list[str], tried: list[str] | tuple = (), *, tier: str | None = None,
         author_family: str | None = None, author_model: str | None = None, private: bool = False,
         out: set[str] | None = None) -> tuple[str, str] | None:
    """Return (lane, model run id) or None (the card waits). Pure given the config and the out set."""
    out = out_lanes(cfg) if out is None else out
    usable = [x for x in allowed if x in cfg.lanes and x not in tried and x not in out]
    tiers = (tier,) if tier else cfg.roles.get(role, ())
    for t in tiers:
        for name, model in cfg.models.items():
            if model.get("tier") != t:
                continue
            if private and not may_see_private(model):
                continue
            if role == "check" and author_family and model.get("family") == author_family:
                continue  # a reviewer is never the author's family
            if role == "adversary" and author_model and author_model == name:
                continue
            served = [x for x in usable if run_id(name, model, x)]
            if not served:
                continue
            served.sort(key=lambda x: CATEGORY_ORDER.index(cfg.lanes[x]["category"]))
            return served[0], run_id(name, model, served[0])
    return None


def model_family(cfg: Config, run: str) -> str | None:
    for name, model in cfg.models.items():
        if run == name or run in model.get("ids", {}).values():
            return model.get("family")
    return None
