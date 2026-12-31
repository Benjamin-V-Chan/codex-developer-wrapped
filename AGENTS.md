# Make the user's Codex Developer Wrapped

When the user asks for their Wrapped with this repository or its link, follow these steps.
Everything runs locally with Python 3.10+ and the standard library. Do not pip install anything.

## Privacy

- **Never open the user's logs, auth/config files, or anything in `out/`.** Anything you read can
  reach your model provider. Do not preview, screenshot, attach, search, or inspect those files
  with a browser tool. Only the local script reads private data and prints aggregate totals.
- Never upload, post, push, or publish the user's logs or results. Never send them to a remote
  browser, image tool, API, or another agent. Leave sharing to the user.
- Open results locally using `--open`. Do not inspect the result yourself.
- Before the user shares, offer `--redact-projects`. This hides project labels, not phrase text.
  Ask the user to review their own card. This offer must not block generation.
- Report only source counts and aggregate totals. Do not print personal paths, plan labels,
  prompts, project names, or account identifiers. Do not edit Codex settings.

## Steps

0. **If given only a link, clone it into a fresh temporary folder first.** Use the supplied URL:

   ```sh
   wrapped_dir=$(mktemp -d "${TMPDIR:-/tmp}/codex-wrapped.XXXXXX")
   git clone <supplied-link> "$wrapped_dir"
   cd "$wrapped_dir"
   ```

   If source files are already provided, use that checkout.
1. **Set up:** `python3 -m venv venv`. Prefer Python 3.14 if available. On Windows, use
   `venv\Scripts\python.exe` instead of `venv/bin/python`.
2. **Generate and open:** `venv/bin/python wrapped.py --open --png`.
   Honor a requested `--year YEAR`, `--all`, or `--redact-projects`. Default to the current local
   calendar year. `CODEX_HOME` is honored automatically. Read only local Codex session history;
   do not import web histories, conversation exports, or any other product's logs.
3. **If no activity is found:** use `--all` or the requested year. `--scan` is an optional
   metadata-only diagnostic. If no local Codex logs exist, explain that this workflow needs
   access to the computer where the user ran Codex. Do not invent data.
   Compressed logs need Python 3.14+ or an already-installed `zstd` CLI. Never skip them silently.
4. **Report the printed totals.** The results are `out/wrapped.html` and `out/card.png`.
   Use short paragraphs without bullet points. If Chrome is unavailable, the card's Download
   image button still generates its PNG offline.
5. **Offer project redaction before sharing.** If accepted, rerun with `--redact-projects`.

## Source

- `wrapped.py`: discovers local Codex sessions, counts cumulative token deltas and typed prompts,
  aggregates charts, detects a label-only plan, and generates HTML plus an optional PNG.
- `template.html`: nine offline slides, generic Codex headlines, a model lineup, and a native
  canvas share card. `#card` shows only the card for the local headless screenshot.

When changing source, keep all personal data out of Git and use synthetic data for any preview.
Never hard-code this repository's own URL. Keep the repository small: no test suite or CI setup.
