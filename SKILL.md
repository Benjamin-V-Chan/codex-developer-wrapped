---
name: codex-developer-wrapped
description: Generate a private, offline calendar-year recap of local Codex chats, with nine slides and a PNG share card.
---

# Codex Developer Wrapped

When the user asks for their Wrapped with this repo's link, clone it into a fresh temporary
folder and follow [AGENTS.md](AGENTS.md). If source was supplied, use that copy.

Create `venv/` with Python 3.10+; nothing is installed from pip. Run:

```sh
venv/bin/python wrapped.py --open --png
```

Respect `--year`, `--all`, and `--redact-projects`. `--scan` counts available source files without
reading their contents. Only local Codex sessions under `CODEX_HOME` are used.

Never open private history, credentials, or `out/` yourself. Never upload or post data. Only the
local script reads private files. Report its totals-only summary in short paragraphs without
bullet points, offer project redaction before sharing, and let the user inspect and share their
own result.

See [README.md](README.md) for counting, compression support, and privacy.
