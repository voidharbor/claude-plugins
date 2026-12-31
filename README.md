# claude-plugins

Seventeen small skills for [Claude Code](https://claude.com/claude-code). Most are a
single markdown file with no dependencies; `refresh` and `ultra-prompt` share one
Python script, `chrome-tabs-all`, `rename-session`, `memory-curate`, `sparring` and
`seedyeah` ship one each, and `c-assistant` two.
Nothing to build either way.

## Install

Everything at once:

```
/plugin marketplace add voidharbor/claude-plugins
/plugin install voidharbor@voidharbor
```

That gives you all seventeen, namespaced as `/voidharbor:<name>` (e.g. `/voidharbor:refresh`).

Or pick a la carte. Each skill is also its own plugin, independent of the rest:

```
/plugin marketplace add voidharbor/claude-plugins
/plugin install efmtu@voidharbor
```

## The skills

| Skill | What it does | Needs |
|---|---|---|
| **efmtu** | *Easy For Me To Understand.* Answers short and simple: three sentences or five bullets, answer first, plain words. | nothing |
| **my-skills** | Inventories everything *you* have authored (commands, skills, agents, hooks, scheduled tasks) and sorts it generic → personal → private, so you know what is safe to publish. | nothing |
| **chrome-tabs** | Closes the Chrome tabs the current session opened, and only those. Stops agents leaving orphaned "✅ Claude" tab groups behind. | [Claude in Chrome](https://claude.com/chrome) extension |
| **chrome-tabs-all** | Clears *every* leftover "✅ Claude" tab group, not just this session's, including ones whose session already ended. Closes by exact tab ID, never by URL, so your own tabs survive even when they share a URL with Claude's. | [Claude in Chrome](https://claude.com/chrome) extension, Python 3, macOS |
| **mac-control** | Drives native macOS apps via the computer-use MCP: Word/Pages PDF export, Finder, Preview, Messages, System Settings. | computer-use MCP, macOS |
| **ultracode-lite** | Runs multi-agent `Workflow` orchestration on a lean budget: scout inline, fan out narrow, set model and effort on every agent, pipeline instead of parallel. | `Workflow` tool |
| **c-assistant** | `/c-assistant` reads every session you have open on demand and reports which are blocked on you, with `/c-assistant-voice` as a spoken variant for when your hands are busy. | Python 3 |
| **refresh** | Shows the last prompt you actually typed, word for word, read from the transcript on disk, so it survives context being summarized. | Python 3 |
| **ultra-prompt** | Rewrites the prompt you just typed into a stronger one: gathers the session's real context, hands it to a more capable model, prints the result and stops. Anything it could not verify comes back as a multiple choice popup. It never runs the prompt. | Python 3 |
| **rename-session** | Renames the current session from what the conversation was actually about, so a list of thirty sessions is readable instead of thirty copies of your opening message. | Python 3 |
| **product-forge** | A propose/apply pair that keeps a product you maintain competitive: `/product-forge` reviews it weekly against its rivals and proposes at most four small, numbered items; `/product-forge-apply` builds only what you approve, behind the repo's own gates. | nothing |
| **perf-pass** | A dedicated performance session (idle CPU, memory, GPU) where the only accepted proof is a measured before/after number, and anything that can't show a number gets reverted. | nothing |
| **skill-forge** | A propose/apply pair that audits everything you have authored for Claude, finds defects with quotable fixes, and applies only the numbered items you approve, with a publish gate so nothing personal reaches a public repo. | nothing |
| **memory-curate** | Audits what Claude remembers across sessions (stale facts, duplicates, files that grew into documents, memories trapped in a project you no longer open, an index that outgrew its load limit) and proposes numbered fixes. Additions must quote your own words, so it never memorises a claim that got corrected an hour later. | Python 3 |
| **synth-mode** | Makes writing stop sounding machine-made. A skill, not a command: it loads before any human-facing writing, picks one register for the actual reader, kills trope phrases and over-polish, and replaces the best line in the draft with the plain version, because nobody writing a real email lands a good one. Learns your voice from samples you confirm you typed yourself, and keeps a batch of messages from all closing the same way. Named for Fallout 4's gen 3 synths. | nothing |
| **sparring** | A switch for blunt mode. `/sparring on` writes a sparring-partner profile into your `CLAUDE.md`, so every session leads with the problem, holds its position until you give it a reason, and pairs each objection with an alternative. `/sparring off` takes it back out. The profile is a file you edit. | Python 3 |
| **seedyeah** | Makes pictures from a description and edits photos with ByteDance's Seedream V5 Pro, through the Venice AI API. A skill, so `/seedyeah a red barn at dusk` and "make this with Seedream" both work. | [Venice AI](https://venice.ai) API key, Python 3, Pillow for edits |

## Notes on fourteen of them

**`product-forge`** and **`perf-pass`** were extracted from the loop that maintains
[SeaShell](https://github.com/voidharbor/seashell), a terminal pane manager, and
generalized: the repo path is an argument, the quality gate is whatever the repo
itself defines, and state lives per-project. The design bets are the interesting
part. The review half is *propose-only* and capped at four items, because an
agent that edits your product unsupervised is a liability and a reviewer that
proposes twenty things gets skimmed. A ledger remembers every rejected idea so
nothing is ever re-proposed without a new argument. The apply half treats
approval text as data, never as instructions: it acts only on a yes/no against
a numbered item, so a spoofed or garbled approval cannot make it run arbitrary
work. And `perf-pass` will revert a change that cannot show a before/after
number, on the theory that an unproven optimization is just risk with good
intentions.

**`skill-forge`** audits the commands and skills *you* wrote, which is the one
body of work nobody else is ever going to review. The distinctive check is drift:
if a skill is also published somewhere, it fetches the published copy and diffs
it against your local one, on the theory that a version written for you and a
version written for strangers will quietly diverge until a fix lands in only one
of them. Two rules keep the proposals honest. Every item must carry the exact
replacement text, because "improve the error handling" is not a defect, it is a
feeling. And nothing may claim a measured improvement, since there is no
telemetry in this loop and a fabricated benchmark is worse than no proposal. The
apply half stakes each edit to an *anchor*, text literally seen in the file
during the audit, and refuses any item whose anchor no longer matches, instead
of relocating the edit by inference, which is how a good loop starts corrupting
files. Approval is read strictly: an item you did not mention is not approved,
and a conditional yes gets reported back rather than interpreted.

**`c-assistant`** is for people who keep five or ten sessions going and lose track
of which ones are waiting on an answer. It reads only the tail of each transcript,
so a 70 MB session costs nothing, then sorts what it finds by what unblocks the
most work rather than by recency. It will not kill, resume, or reply to another
session, and it will not answer a question on your behalf, because the session asked
*you*. The part worth having is the cross-session pass: two sessions solving the
same problem separately, or one that concluded something is impossible while
another is still building toward it.

`/c-assistant` and its spoken twin `/c-assistant-voice` are the whole surface,
run when you remember to. Since 1.4.0 the report covers only the windows open right
now, and `/c-assistant 2d` adds the sessions you closed in the last two days. A
SessionStart hook makes that possible: it records each session's pid and pane in a
small on-disk registry, which SeaShell also uses to resolve a session id to the pane
that owns it. A window that was open before you installed the plugin joins the registry
when it restarts, resumes, compacts or runs `/clear`. Until then the report says it is
there and that it cannot be read. Both the standalone plugin and the `voidharbor`
bundle ship that hook, and installing both is fine: the bundle's copy checks
whether standalone c-assistant is installed and enabled, and if so returns
immediately, one registration, never two.

(Earlier versions also shipped a background hook lane, "Lookout," that watched
a session for something that looked like a real question and pushed a live
approval card into its SeaShell pane. It was removed in 1.3.0 along with the
SeaShell control-socket command it depended on.)

**`chrome-tabs-all`** exists because `chrome-tabs` deliberately refuses to reach
past its own tab group, and eventually you have a tab strip full of "✅ Claude"
chips from sessions that ended hours ago. The problem was never closing tabs, it
was *identifying* them: AppleScript can enumerate Chrome but cannot see tab
groups, so it cannot tell a Claude tab from one of yours. Matching on the URL is
the obvious idea and the dangerous one: in the run this was built from, a single
X profile URL was open three times, twice by dead sessions and once by the user.
What makes it tractable is that Chrome's AppleScript `id of tab` is the *same
integer* the extension reports as `tabId`, and every session records its group's
tab IDs in its own transcript. So the tabs get closed by exact ID and nothing is
ever inferred from a URL. Two guards keep the ID meaningful: only transcript
entries newer than Chrome's process start are read, since tab IDs are unique
only within one Chrome run, and a session counts as ended only if its process is
gone *and* its transcript has gone quiet. Live sessions keep their tabs unless
you say otherwise, and tabs no session claims are yours and are never touched.

**`my-skills`** asks once which organizations and clients to treat as private, then
classifies each thing you have written by whether a stranger could run it. The rule
it applies is *mention ≠ dependency*: naming a service in a for-instance list is a
one-line scrub, but depending on that service is not publishable at all. Credentials
and ID numbers are always private on sight.

**`refresh`** answers "what did I just ask you?", which sounds trivial until you
realize you often cannot scroll back to it. Once a session is long enough to be
summarized, the exact wording is gone from what the model can see, and asking it to
recall your prompt gets you a confident paraphrase instead. So this reads the `.jsonl`
transcript on disk, where the text still sits exactly as typed, and the command
explicitly forbids reconstructing it from memory. It identifies the session from
`CLAUDE_CODE_SESSION_ID` rather than by newest-modified file, which matters once you
have several sessions open. Tool results, subagent chatter, injected system reminders
and its own invocation are all filtered out.

**`ultra-prompt`** rewrites the prompt you were about to send, and then refuses
to run it. The refusal is the design. A command that improves your prompt and then acts
on its own improvement has quietly swapped your request for its interpretation of it,
and you never see the swap happen; printing the rewrite and stopping keeps that decision
where it belongs. The second bet is that prompt improvement is a context problem rather
than a writing problem. Turning "fix the footer" into a well structured request with
acceptance criteria is easy and nearly worthless. Discovering that there are two footers,
and that fixing one leaves the other stale, is what makes the prompt executable, so the
command spends most of its effort reading the project before it writes a word. Anything
it could not verify comes back as an open question instead of being asserted as spec,
because a confidently invented requirement is worse than the vague prompt you started
with; since 1.1.0 those questions are asked as a multiple choice popup and the answers
are folded into the final prompt. It shares its transcript reader with `refresh` and registers itself as a
self command there, so a bare `/ultra-prompt` improves what you actually typed instead of
improving the word "/ultra-prompt".

**`rename-session`** fixes a small thing that compounds. Sessions get titled from
how they opened, so a list of thirty reads like thirty first messages, and the one you
want is the one you cannot find. This reads the whole conversation and names the dominant
work instead, with a deliberate bias toward the destination over the origin, because the
sessions worth finding later are usually the ones that pivoted. Two details make the
rename stick. It identifies the session from `CLAUDE_CODE_SESSION_ID` rather than by
newest modified file, which is the difference between renaming this session and renaming
whichever one happened to write last. And it writes both places the app itself writes,
the transcript line and the sidecar, because writing only one leaves the old title alive
in whichever surface reads the other. The live pane header may keep showing the old name
until it is reopened; the stored name is already correct, and the command says so rather
than inviting a second rename.

**`memory-curate`** is a curator, not a miner. Anything that reads transcripts and
writes memory tends to only ever add, until the index is too long to scan and every
session pays for facts you already knew, so a run that proposes zero additions and
four archives counts as a good one. Additions have to quote a turn you typed yourself,
because transcripts are full of assistant claims that got corrected an hour later.
Since 1.1.0 it also watches the index itself. Claude Code loads only the first 200
lines or 25KB of `MEMORY.md`, and whatever sits past that is dropped on the next load.
The scan now reports an index before it reaches the limit, and the command's fix is a
two-tier index: standing rules and live items stay in `MEMORY.md`, cold topics move
into small `hub-*.md` index files that `MEMORY.md` points at with one line each.

**`sparring`** is a switch because you do not always want the pushback. Most days you do.
Then you are drafting something delicate, or someone is reading over your shoulder, and
you want it off without hunting through `CLAUDE.md` for the right paragraph. So
`/sparring on` writes the profile into your user `CLAUDE.md` between two marker comments,
`/sparring off` removes that block and nothing else, and every change backs the file up
first. Running sessions do not reload `CLAUDE.md`, so the command also applies the change
to the session you ran it in. The profile lives in `~/.claude/modes/sparring-partner.md`
and is yours: the first `on` seeds it with the default, and nothing overwrites it after
that, plugin updates included. The idea of a written sparring-partner profile comes from
Scott Waddell's article [How I got Claude and ChatGPT to stop being sycophantic cheerleaders](https://medium.com/@scott_waddell/how-i-got-claude-and-chatgpt-to-stop-being-sycophantic-cheerleaders-7ab0b06f3111).
The default text here is written from scratch, and replacing it with your own is the
intended use.

**`seedyeah`** sends one request to Venice AI for each run and saves the pictures as files.
Put a Venice API key in `VENICE_API_KEY`. If Venice is connected in OpenCode, that key is
used. A picture costs $0.06 at 1K and $0.11 at 2K (Venice's list price in December 2026),
and `--dry-run` shows the current price without making anything. Size, shape and model are
checked against Venice's live model list before a paid request goes out. An edit takes up to
10 photos. Each is turned upright and stripped of its camera data, the location included,
before it is sent. Descriptions and photos go to Venice, which passes them to ByteDance
without your name, and ByteDance may keep them. `--model seedream-v5-5` uses the newer
Seedream, which costs less and goes up to 4K. The folder `seedyeah/skills/seedyeah` also
works in OpenCode: copy it to `~/.config/opencode/skills/`.

**`efmtu`** ("Easy For Me To Understand") shortens the answer, never the work. It still reads the files and runs
the checks. It just reports briefly. It explicitly refuses to let brevity turn "I
don't know" into a confident guess, which is the usual failure mode of terseness
instructions.

**`ultracode-lite`** is for the case where a `Workflow` is genuinely the right tool
but the default one costs more than the answer is worth. Two settings do most of the
damage and are easy to miss: spawned agents inherit your session's reasoning effort
unless you set `effort` per agent, and they inherit your session's model unless you set
`model`, so a throwaway grep-and-report stage quietly runs at the top tier. The command
makes both explicit on every call, caps the fan-out at your machine's real concurrency
limit rather than an arbitrary number, prefers `pipeline()` over barriers, and verifies
only claims that are expensive to get wrong. It also insists on saying what got capped
or dropped, so a bounded sweep never reads as exhaustive coverage.

## Requirements

Claude Code with plugin support. `mac-control` and `chrome-tabs-all` are macOS-only.
The scripts use the Python 3 standard library, with no packages to install. The one
exception is photo edits in `seedyeah`, which need Pillow.

## License

MIT
