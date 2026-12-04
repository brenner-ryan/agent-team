# Lifecycle: the one path every piece of work takes

```
IDEA -> CARD -> SPEC -> BUILD -> VERIFY -> RELEASE -> MAINTAIN
any failure after SPEC -> ESCAPE: one row saying which check should have caught it, then change the check, then fix it
```

- **Elicitation first (features and systems only).** Interview the human one question at a time, argue both ways, state in
  plain words what you understand and get a yes or no, and draw a use-case diagram they sign off on. Only then make the
  card. Trivial and small changes skip this and stay fast. The difference between engineering and vibe coding is writing it down.
- **IDEA / CARD.** A card is the anti-forgetting step. Nothing else is required of an idea yet.
- **SPEC.** Requirements (scenarios plus non-functional limits), a design, and tasks. The spec carries an **edges table**:
  one row per component, call, loop, list or read, with a limit that has a number and a unit, what happens past the limit
  (truncate, raise, retry, fall back, refuse, cut with notice), every ending and who hears it, a live proof or an explicit
  `UNPROVED`, the inputs refused, and where the default and the real value live.
- **BUILD.** Code is tagged with the requirement and scenario ids it satisfies.
- **VERIFY.** Tests cite scenario ids and a tracing tool is green. Then a **break pass**: every scenario's `Then` gets one
  attempt to make it false, written down before it runs with what counts as broken. At least one attempt per outside claim
  runs at real size and real duration, or the row says `UNPROVED`. Done means "tried and could not break it".
- **ESCAPE.** A failure found after the spec was signed writes a row first. A class of failure that repeats is a defect in
  the lifecycle, not in the card.
- **RELEASE / MAINTAIN.** The spec's own deploy runs; a later change re-enters at SPEC by adding a scenario.
- **A change updates its spec and diagrams in the same piece**, whoever makes it.
- **Done means the gate passed.** A card is not done because its turn returned. A check over the card's own records must
  print released; a failed gate is the card's state whatever the notes say.
- **Roles.** Each pass holds one role (author, reviewer, verifier). The verifier is never the author, writes acceptance
  tests from the spec before seeing the code, and its block cannot be overruled. Reviewers have no seat cap but a usage
  budget scaled by risk and size, cheapest qualifying model first; security and verifier seats are never dropped.
- **Flat-rate before metered.** Subscriptions come before metered API in every tier table.
