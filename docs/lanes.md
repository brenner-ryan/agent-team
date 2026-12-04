# Lanes and the router

A **lane** is a way to run a model: a CLI in non-interactive mode, a local proxy, a script. A **model** is catalog data:
its family, its tier, which lanes serve it under which id, and what its provider does with prompts.

Selection (`agent_team/lanes.py: pick`):

1. Take the role's tiers in preference order (`build`: free-draft then mid; `check`: mid then frontier; `adversary`: frontier).
2. For each tier, each model of that tier: skip it if the data is private and the model is not stated to neither retain
   nor train; skip it for `check` if it shares the author's family; skip it for `adversary` if it is the author's model.
3. The lanes serving that model that are allowed (the card's `.card-lanes` or the config default), not yet tried on this
   card, and not out. The cheapest category wins: free, subscription, paid, local.
4. No candidate: the router prints `wait` and the card waits. That is a state, not a failure.

Out handling: a lane run whose output matches `out_pattern` (a free daily limit, 402, key refused, out of credits) writes a
`lane-out` row and the card moves to the next lane on the same workspace. The lane stays out for `out_hours` (default 1;
set a day for a lane that resets daily). Nothing in code caps usage; keys do.

Why model first, then lane: the same model is often reachable by several lanes at different prices, and "who may review
whom" and "who may see private data" are properties of the model, not the lane.

Known gap: the router has no notion of a share. A healthy cheap lane is used until it refuses. An earlier plan to level
usage across lanes (target share minus actual share over the recent pieces, with 429 rates lowering a lane's slots as
back-pressure) was designed and never wired; see `why.md`.
