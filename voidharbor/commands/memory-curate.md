---
name: memory-curate
description: Use when the user asks to clean up, curate or audit what Claude remembers across sessions, says their memory has drifted or gone stale, asks what Claude believes that is no longer true, or wants recent sessions mined for facts worth keeping. Proposes only. Nothing is written until specific numbered items are approved.
---

# Memory curation

Audit the per-project memory stores under `~/.claude/projects/*/memory/` and propose changes.
The scan lists every store it finds. Most people have one main store that holds nearly
everything and a few small satellites.

**This is a curator, not a miner.** The default failure mode of anything that reads transcripts
and writes memory is monotonic growth: it only ever adds, the index stops being scannable, and
every session in every project pays context tax for facts the user already knew. Pruning,
correcting and merging matter more than adding. **A run that proposes zero additions and four
archives is a good run.**

## Hard rules

1. **Never write anything until the user approves specific numbered items.** Present the full
   list, wait for a reply, then apply only what was picked.
2. **Additions may only come from the user's own typed words**, and you must quote the turn you
   took it from. Never create a memory from something *you* or a subagent concluded. Transcripts
   are full of claims that got corrected an hour later. An assistant claim can be used to
   *contradict* an existing memory, never to assert a new one.
3. **Archive, never delete.** `ARCHIVE` moves the file to `<store>/_archive/` with a dated
   suffix and removes its index line, which may sit in `MEMORY.md` or in a hub (see below). Use
   a suffix that says what happened: `<name>-archived-YYYYMMDD.md`, `<name>-merged-YYYYMMDD.md`
   for a file merged into a survivor, `<name>-history-YYYYMMDD.md` for the whole original of a
   split.
4. **Snapshot before writing.** `cp -R <store> <store>.bak-YYYYMMDD-HHMM` first, for every
   store you will touch. Even a large store copies in a second or two.
5. **Cap additions at 5 per run** and state how many candidates the cap dropped. Never truncate
   silently.
6. Never edit `MEMORY.md` or a `hub-*.md` beyond adding, removing, moving or rewording index
   lines.

## The index has a load limit

Claude Code loads only the first 200 lines or 25KB of `MEMORY.md` at session start, whichever
comes first. Whatever sits past that point is dropped on the next load, so a memory whose index
line falls below the cut is never seen, however good the file behind it is.

The scan reports `index-over-cap` once `MEMORY.md` passes 22,000 bytes or 180 lines, which
leaves room to act before anything is cut. When a store is over or close, propose a two-tier
index:

- `MEMORY.md` keeps what every session needs: standing rules and preferences first (every
  `feedback` and `user` memory), then one line per hub, then live items (a deadline, an open
  question, work in progress).
- `hub-*.md` files (`type: reference`) each hold one index line per cold topic memory, grouped
  by subject. A hub holds index lines only. `MEMORY.md` points at each hub with a single line
  that says when to read it.

Keep index hooks to about 110 characters. Moving a quiet line from `MEMORY.md` into its hub is
an index move inside one store, not a `PROMOTE` or `DEMOTE`. The scan counts every file a hub
lists as indexed, provided `MEMORY.md` lists the hub.

## Step 1: scan

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/memory-scan.py" --days 30 --top 120
```

`--days N` for a different window, `--top N` to widen the candidate pool, `--json` to
post-process. The script is deterministic and read-only. It inventories every store, runs
structural checks, verifies every filesystem path named inside memory, and ranks the user's typed
turns by durability markers.

It deliberately filters out anything the user did not type. Skill bodies, command output and
subagent turns are marked `isMeta` / `sourceToolUseID` / `isSidechain` in the transcript, so
excluding them is exact rather than heuristic. That is what makes rule 2 a guarantee.

## Step 2: read the corpus

Every `.md` in the largest store (listed first in the scan output) gets read in full, plus the
index of each satellite. Skip `_archive/`. You need the whole corpus to judge duplication and
contradiction.

The scan prints each store's size. Up to a few hundred KB, read it yourself in one pass. A
larger store does not fit in one context, so split the read:

- Read `MEMORY.md` and every `hub-*.md` yourself.
- Fan the file read out to read-only subagents, batched by topic at roughly 150 to 250 KB each.
  Each returns one row per file: verdict, evidence as `file.md:line` with the quoted text, the
  exact change, and a one-line index hook.
- Re-check every cited line yourself before you propose anything.
- A subagent's conclusion is evidence for `UPDATE`, `MERGE`, `SPLIT` or `ARCHIVE` only. It is
  never an `ADD` (rule 2).
- Keep the working files and the proposal document somewhere that outlives the session. A temp
  directory can be cleared between the proposal and the approval.

For anything flagged as a stale filesystem ref, **confirm it yourself before proposing a
change**. The path may have moved rather than vanished, and paths on a remote host, a container
or another machine are correct as written but will still show up. `ls` the parent directory.

## Step 3: build proposals

| Type | When |
|---|---|
| `ADD` | A durable fact in the user's own words that no existing memory covers. Max 5. |
| `UPDATE` | An existing memory is stale, wrong, or was superseded. Show a before/after diff and the evidence. |
| `SPLIT` | A file has grown past ~15 KB and stopped being one fact. Propose the split and the resulting index lines. Applied as: the whole original moves to `_archive/` untouched, and a short core replaces it (current state, standing facts, the user's decisions, traps, open items). |
| `MERGE` | Two files cover the same thing. |
| `ARCHIVE` | Obsolete: the project shipped, the question resolved, the one-off passed. |
| `PROMOTE` | A genuinely global fact is trapped in a project store where it only loads if the user happens to open that folder. |
| `DEMOTE` | A narrowly project-specific fact sits in the main store, taxing every session. |

Evidence is mandatory on every item: either `file.md:line` for corpus-derived items, or a quoted
turn with its date for transcript-derived ones.

**Do not propose churn.** Rewording a memory that is still accurate is not an improvement. If
nothing is wrong, say so.

### Watch the boundaries

If the user works across separate clients, employers or organisations, a `PROMOTE`/`DEMOTE` can
move information somewhere it should not be, because a project store gets opened on shared
screens. Flag any cross-boundary move as a decision for the user rather than applying it
silently.

## Step 4: present

Numbered list grouped by type, ordered by impact: corrections to things that are actively wrong
first, cosmetics last. Per item: the claim, the evidence, and the exact change. Keep it terse.

End with: reply with the numbers to apply (`1-4, 7, 9`), `all`, or `none`.

## Step 5: apply

Only after the reply. Snapshot first, then apply only the approved numbers, then report what
changed in one short block: files touched, index lines moved, archive contents. If an item turned
out to be unapplyable, say which and why rather than quietly skipping it.

Other sessions may write to the store while you work. Before you replace a file or the index,
diff it against the snapshot and fold in anything a live session added since. Finish by running
the scan again: the store should show no `not-in-index`, no `index-points-nowhere` and no
`index-over-cap`.

## Requirements

Python 3 and a Claude Code install that has written transcripts. Transcripts are read strictly
read-only; nothing under `~/.claude/projects/*/memory/` is written without approval.
