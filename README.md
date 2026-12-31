# Codex Developer Wrapped

**Your year with Codex, in nine slides.** A private, offline recap of your local Codex chats:
total tokens, reading comparisons, daily activity, biggest month, top projects, peak hour,
catchphrase, model lineup, and a share card.

## Get yours in one message

Send your coding agent:

> Hey, give me my wrapped: *paste this repo's link*

The agent clones the repo into a temporary folder, follows [AGENTS.md](AGENTS.md), runs the
script, and opens your slides in your browser. No packages to install and no logs to upload.
The agent needs access to the computer where your Codex sessions are stored.

## Run it yourself

Python **3.10+**, standard library only. `.python-version` selects 3.14 for built-in zstd support.

```sh
python3 -m venv venv
venv/bin/python wrapped.py --open --png
```

On Windows use `venv\Scripts\python.exe`.

- `out/wrapped.html` — nine slides with Back/Next, clickable dots, arrow keys, and touch scrolling.
- `out/card.png` — a 1080 × 1350 PNG rendered with local Chrome, Chromium, Edge, or Brave.

The last slide shows the 540 × 675 share card. **Share** uses the system share sheet, then the
image clipboard, then a download. **Download image** creates the PNG offline in your browser,
even without Chrome installed. Nothing is posted automatically.

```sh
venv/bin/python wrapped.py --scan
venv/bin/python wrapped.py --year 2026 --open --png
venv/bin/python wrapped.py --all --redact-projects --open --png
```

The default is the current **calendar year in your local timezone**. `--year` and `--all` are
mutually exclusive. `--scan` counts source files without reading their contents.

## What it reads

Only local Codex sessions under `$CODEX_HOME` (defaults to `~/.codex`):

- `sessions/**/*.jsonl` and `sessions/**/*.jsonl.zst`
- `archived_sessions/**/*.jsonl` and `archived_sessions/**/*.jsonl.zst`

There is no web-history import or export-upload workflow. Python 3.14 streams compressed logs
with `compression.zstd`; earlier versions use the local `zstd` CLI. Missing compression support
fails visibly. The recap can only include history still present on your machine.

## Privacy

The script reads local files and writes local results. It has no network client, analytics,
API calls, or upload code. The page has no external scripts, fonts, images, or styles; its
content security policy blocks network connections.

Agents must **never open your logs, auth/config files, or generated `out/`**. Only the script
reads private data. The terminal summary contains aggregate totals, without prompts, project
names, plan labels, account details, or personal paths.

The slides include project folder names and frequent phrases. `--redact-projects` replaces
project labels with Project A, B, C…; it does not censor phrase text. Review your card yourself
before sharing. The plan is shown only if a known subscription label is detectable in local
Codex login/configuration; no credentials or account claims are embedded.

`out/`, `venv/`, bytecode, ZIPs, and conversation exports are ignored by Git. Never commit
history or personal results. Regeneration removes a stale PNG from the previous run.

## How it counts

- **Tokens:** `event_msg/token_count` records supply `info.total_token_usage`. Events are merged
  by session and time across active and archived files. Duplicate snapshots are ignored, and
  cumulative counters are converted to deltas before filtering to the selected year. A decrease
  in input or output counters starts a new segment.
- **Fresh input:** `input_tokens` minus `cached_input_tokens`. Total tokens = fresh input + cached
  input + cache-write input + output. Reasoning is a subset of output and is not added again.
- **Sessions:** unique local session IDs with retained usage or typed prompts in the period.
- **Prompts:** completed `UserMessage` items, with legacy `user_message` events supported and
  duplicate representations removed. Injected text starting with `<` is skipped, and IDE request
  wrappers are stripped. Large pastes count as prompts but are excluded from phrase analysis
  above 1,500 characters.
- **Activity:** days and hours use local time. Active days have usage or a typed prompt. All
  charts are weighted by tokens. Empty months between first and last activity are included.
  “After 10pm” means 22:00–23:59.
- **Projects:** working-directory names, with worktrees folded into their main repository via
  `.git` metadata where possible. Home and scratch directories are excluded. Full paths and
  session IDs are never embedded in the output.
- **Comparisons:** fresh tokens at approximately 0.75 words/token. A complete Harry Potter series
  is 1,084,170 words; Sorcerer's Stone is 76,944 words; English Wikipedia is ~4.5B words. The
  “entire internet” tile uses FineWeb's 15-trillion-token public-web crawl as a rough benchmark;
  the internet has no fixed, measured token total. Reading time uses output at 250 words/minute.
  Figures use two decimal places, with extra precision for small Wikipedia and internet ratios.
  The assumptions appear in a note below the tiles. Output can include reasoning and tool calls.

The parser follows the public [Codex protocol](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs)
and [message types](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/items.rs).
See the [Codex configuration guide](https://developers.openai.com/codex/config-advanced/) for
`CODEX_HOME`. Formats can evolve; malformed lines, unreadable files, and counter resets are
reported as counts. Missing history, unusual forks, or edited logs can affect attribution.

MIT licensed. Independent community project.
