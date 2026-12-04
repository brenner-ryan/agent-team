# Why it is shaped this way

Distilled from the plans this was extracted from. Each item is a decision that replaced something that did not work.

**One orchestrator, fresh workers.** The first design had standing agents per area of the system. A standing agent
carries yesterday's context into today's task; a fresh worker carries only this one's. Areas survived as templates a
worker is built from. The orchestrator stays clean because it never does the work and never reads a worker's transcript,
only its hand-back.

**The workspace is built by code, not by a model.** Agents were reading four copies of the same files that drifted (a
read-only mirror, the orchestrator's copy, a filed copy, whatever the prompt pasted). Many failures were agents working
on versions they could not see. The orchestrator now names what a card needs and deterministic code builds the workspace.
That is `prep`: a fresh clone, a branch, no push remote.

**Route in a tool, not in the model's head.** Routing by what the orchestrating model decides in the moment raised total
usage: Claude was used less but everything else was used much more. Routing is a deterministic call, so the orchestrator
does not hold that context at all.

**Fix the class, not the lane.** Lane special cases piled up (one lane pin-only, one throttled by hand, review routing by
a hard-coded flag), each a fix for one lane. The intended fix was one table of lanes and models with target shares and
data facts, and no lane name in dispatch code. The share part was never wired; the data-facts part was, and is what
`models.*.retains/trains` is.

**Privacy is a property of the model.** The first version flagged lanes as safe or not per lane, and free meant unsafe.
The better test: does the model's provider retain prompts, does it train on them. Unknown counts as yes. A free model
failed on the model, and paid ones can pass.

**Canary every lane with a real task.** Every lane was tested with fakes and met its real limits in use. One draft
harness had a 4000-token completion cap, so every multi-file draft ended truncated; another path would have failed every
task with files because an allow-list was empty. The root cause was the missing real end-to-end check.

**Local model as an overnight lane.** A small local model is slow (single digit tokens per second decode) and an agent's
system prompt alone can take minutes to read at that speed. The honest fit is one-file mechanical changes with a test that
decides success, run unattended. Slow beats none, if you do not wait on it.

**Mirroring with a scan gate.** Before publishing any repo, scan the full history, not the tip, and publish a filtered
copy rather than rewriting the original. A scan of one early commit found live tokens that later commits had removed.
That is why this repo's safety gate scans history and why it runs as a test.
