# Said versus done: a nightly review (design, not built here)

The orchestrator forgets or misreads things the human said, and a later message sometimes clarifies an earlier one that
nobody caught. The idea is a nightly pass over everything the human said against everything the agents actually did.

**Two datasets.**
- SAID: every human message, verbatim, split into asks.
- DONE: every action any agent took, pulled deterministically from records and not from what agents claimed: tool calls
  in transcripts (files written, commands with side effects, messages sent, pages published), commit logs, pull request
  events, the card ledger. The agents' own replies are kept as *claims* ("merged", "done") to be checked against actions.

Free joins: a message joins to the turn that followed it; agent work joins by card id, branch or file path; the rest by topic.

**Cheap models fill a database; a frontier model judges it.**
1. A cheap pass extracts asks into a table (verbatim quote mandatory; the model only labels kind and topic), links later
   messages that clarify, supersede or repeat earlier ones (a repeat is itself a signal: it had to be said twice), and
   attaches deterministic evidence with a guess of done, partial, misread, dropped or open. It creates no tasks.
2. A frontier pass reads the database, not the transcripts: the low-confidence and not-done rows and each topic's whole
   chain. It writes verdicts (kept; the cheap layer never overwrites them), tasks, and patterns. A misread that recurs
   becomes a proposed rule.
3. A morning report lists tasks first, then misreads with both quotes side by side, then patterns. Report only; the human
   picks what becomes work.

Open before building: evaluate the extractor against known misses and pick local versus hosted by that result, and cap the
frontier pass by letting it read only non-done rows and chains.

The ledger in `ledger.md` is the DONE dataset's card-level part.
