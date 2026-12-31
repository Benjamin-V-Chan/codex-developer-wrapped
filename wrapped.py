#!/usr/bin/env python3
"""Make an offline Codex Developer Wrapped. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import base64
import contextlib
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import webbrowser
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOKEN_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens")
STOP = set("""a an the and or of to in on at for from with as by is are was were be been being
i me my mine we us our you your it its this that these those they them their he she his her
can could would should will do does did not no yes if then else so but just also please
want need like have has had how what why when where which who all any some more very
get got make use using let's lets now here there into out up down about than too okay ok""".split())
PLAN_NAMES = {"free": "Free", "go": "Go", "plus": "Plus", "pro": "Pro", "team": "Team",
              "business": "Business", "enterprise": "Enterprise", "edu": "Edu"}


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()


def discover(home: Path) -> list[Path]:
    return sorted({p for name in ("sessions", "archived_sessions")
                   for p in (home / name).rglob("*")
                   if p.is_file() and (p.name.endswith(".jsonl") or p.name.endswith(".jsonl.zst"))})


@contextlib.contextmanager
def text_stream(path: Path):
    """Stream zstd without a pip dependency, or fail visibly rather than undercount."""
    if path.suffix != ".zst":
        with path.open(encoding="utf-8", errors="replace") as stream:
            yield stream
        return
    try:
        from compression import zstd
    except ImportError:
        zstd = None
    if zstd is not None:
        try:
            with zstd.open(path, "rt", encoding="utf-8", errors="replace") as stream:
                yield stream
        except zstd.ZstdError as exc:
            raise RuntimeError("Could not decompress a session. Check the local archive.") from exc
    else:
        binary = shutil.which("zstd")
        if not binary:
            raise RuntimeError("Compressed sessions need Python 3.14+ or the zstd CLI. No files were skipped silently.")
        with subprocess.Popen([binary, "-dc", "--", str(path)], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as process:
            assert process.stdout is not None
            with io.TextIOWrapper(process.stdout, encoding="utf-8", errors="replace") as stream:
                yield stream
            if process.wait() != 0:
                raise RuntimeError("Could not decompress a session. Check the local archive.")


def local_dt(value):
    try:
        if isinstance(value, (float, int)):
            return datetime.fromtimestamp(value, timezone.utc).astimezone()
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        return None


def text_parts(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(p if isinstance(p, str) else p.get("text", "")
                         for p in value if isinstance(p, str) or
                         (isinstance(p, dict) and p.get("type", "text").lower() in ("text", "input_text")))
    return ""


def clean_prompt(text: str) -> str:
    text = text.strip()
    if text.startswith("<"):
        return ""
    # Strip the IDE's context block, retaining only the explicitly typed request.
    marker = re.search(r"(?im)^#{1,3}\s*My request(?: for Codex)?\s*:\s*", text)
    if marker:
        text = text[marker.end():].strip()
    return "" if text.startswith("<") else text


def project_name(cwd) -> str:
    """Resolve Git worktrees using .git metadata only; never inspect source files."""
    if not isinstance(cwd, str) or not cwd:
        return ""
    p = Path(cwd).expanduser()
    if p == Path.home() or p == Path(p.anchor):
        return ""
    parts = p.parts
    if any(part.lower() in ("tmp", "temp", "scratch", "scratchpad") for part in parts):
        return ""
    # Existing worktrees, including the Codex worktree pool.
    for parent in (p, *p.parents):
        marker = parent / ".git"
        if marker.is_file():
            try:
                value = marker.read_text(encoding="utf-8").strip()
                if value.startswith("gitdir:"):
                    gitdir = (parent / value[7:].strip()).resolve()
                    common = gitdir / "commondir"
                    if common.is_file():
                        main_git = (gitdir / common.read_text().strip()).resolve()
                        if main_git.name == ".git":
                            return main_git.parent.name
            except (OSError, ValueError):
                pass
        elif marker.is_dir():
            return parent.name
    # Worktrees for deleted/moved repositories, where .git no longer exists.
    s = str(p).replace("\\", "/")
    match = re.search(r"/(?:\.(?:codex|claude)/worktrees|\.worktrees|worktrees)/[^/]+", s)
    if match:
        prefix = s[:match.start()]
        if prefix and Path(prefix) != Path.home():
            return Path(prefix).name
        tail = s[match.end():].strip("/").split("/")
        return tail[0] if tail and tail[0] else ""
    return p.name if p.name.lower() not in ("home", "desktop", "documents", "projects") else ""


def number(value) -> int:
    return max(0, int(value)) if isinstance(value, (int, float)) and math.isfinite(value) else 0


def parse_codex(path: Path, warnings: Counter):
    """Keep only usage and typed prompts in memory; no raw transcript is emitted."""
    sid, cwd, model, turn = str(path), "", "Unknown model", ""
    usages, candidates = [], []
    with text_stream(path) as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                warnings["malformed_lines"] += 1
                continue
            if not isinstance(record, dict) or not isinstance(record.get("payload"), dict):
                continue
            payload = record["payload"]
            kind = record.get("type")
            stamp = record.get("timestamp")
            if kind == "session_meta":
                sid = str(payload.get("id") or sid)
                cwd = payload.get("cwd") or cwd
            elif kind == "turn_context":
                cwd = payload.get("cwd") or cwd
                model = payload.get("model") or model
                turn = payload.get("turn_id") or ""
            elif kind == "event_msg":
                event = payload.get("type")
                if event in ("task_started", "turn_started"):
                    turn = payload.get("turn_id") or ""
                if event == "token_count":
                    info = payload.get("info") or {}
                    usage = info.get("total_token_usage") if isinstance(info, dict) else None
                    if isinstance(usage, dict):
                        values = tuple(number(usage.get(k)) for k in TOKEN_KEYS)
                        usages.append((stamp, model, cwd, values))
                elif event == "item_completed":
                    item = payload.get("item") or {}
                    if isinstance(item, dict) and item.get("type") in ("UserMessage", "user_message"):
                        candidates.append((stamp, payload.get("turn_id") or turn, 1,
                                           item.get("id"), clean_prompt(text_parts(item.get("content")))))
                elif event == "user_message":
                    candidates.append((stamp, payload.get("turn_id") or turn, 0,
                                       payload.get("client_id"), clean_prompt(text_parts(payload.get("message")))))
    return sid, usages, [row for row in candidates if row[-1]]


def typed_prompts(rows):
    """Pair modern/legacy copies across archives without losing repeated typed text."""
    modern = [row for row in rows if row[2]]
    by_turn = {(turn, text) for _, turn, _, _, text in modern if turn}
    by_text = defaultdict(list)
    for stamp, turn, _, _, text in modern:
        dt = local_dt(stamp)
        if dt:
            by_text[text].append((dt, turn))
    for stamp, turn, is_modern, item, text in rows:
        if not is_modern:
            if turn and (turn, text) in by_turn:
                continue
            dt = local_dt(stamp)
            if dt and any(abs((dt - other).total_seconds()) <= 2 and (not turn or not other_turn)
                          for other, other_turn in by_text[text]):
                continue
        yield stamp, turn, item, text


def all_months(first: str, last: str):
    y, m = map(int, first[:7].split("-"))
    while (y, m) <= tuple(map(int, last[:7].split("-"))):
        yield f"{y:04d}-{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def aggregate(files, start: date, end: date, redact=False):
    warnings = Counter()
    grouped, prompts = defaultdict(list), defaultdict(list)
    for path in files:
        try:
            sid, usage, typed = parse_codex(path, warnings)
            grouped[sid].extend(usage)
            prompts[sid].extend(typed)
        except OSError:
            warnings["unreadable_files"] += 1
    totals = Counter(input=0, cache_read=0, cache_write=0, output=0)
    days, months, hours, models, projects, words, phrases = (Counter() for _ in range(7))
    active, sessions, seen_prompts = set(), set(), set()
    n_prompts = 0

    def in_range(stamp):
        dt = local_dt(stamp)
        return dt if dt and start <= dt.date() <= end else None

    def add_usage(dt, sid, model, project, fresh_input, cached, writes, output):
        values = dict(input=fresh_input, cache_read=cached, cache_write=writes, output=output)
        total = sum(values.values())
        if not total:
            return
        totals.update(values)
        key = dt.date().isoformat()
        days[key] += total
        months[key[:7]] += total
        hours[dt.hour] += total
        models[model] += total
        if project:
            projects[project] += total
        active.add(key)
        sessions.add(sid)

    def add_prompt(dt, sid, identity, text):
        nonlocal n_prompts
        key = (sid, identity)
        if not text or key in seen_prompts:
            return
        seen_prompts.add(key)
        n_prompts += 1
        sessions.add(sid)
        active.add(dt.date().isoformat())
        if len(text) > 1500:
            return
        ws = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text.lower(), re.UNICODE)
        words.update(w for w in ws if len(w) > 2 and w not in STOP)
        phrases.update(f"{a} {b}" for a, b in zip(ws, ws[1:])
                       if len(a) > 1 and len(b) > 1 and (a not in STOP or b not in STOP))

    for sid, rows in grouped.items():
        previous = (0, 0, 0, 0)
        seen = set()
        # Establish the baseline before filtering to a year, including resumed sessions.
        rows.sort(key=lambda r: local_dt(r[0]) or datetime.min.replace(tzinfo=timezone.utc))
        for stamp, model, cwd, current in rows:
            signature = (stamp, current)
            if signature in seen:
                continue
            seen.add(signature)
            reset = current[0] < previous[0] or current[3] < previous[3]
            delta = current if reset else tuple(max(0, a - b) for a, b in zip(current, previous))
            if reset:
                warnings["counter_resets"] += 1
            previous = current
            dt = in_range(stamp)
            if dt:
                inp, cached, writes, output = delta
                cached = min(inp, cached)
                add_usage(dt, "codex:" + sid, model, project_name(cwd), inp - cached, cached, writes, output)
    for sid, rows in prompts.items():
        for stamp, turn, item, text in typed_prompts(rows):
            dt = in_range(stamp)
            if dt:
                identity = item or (turn, stamp, text)
                add_prompt(dt, "codex:" + sid, identity, text)

    dates = sorted(active)
    if dates:
        months = Counter({m: months[m] for m in all_months(dates[0], dates[-1])})
    streak = current_streak = 0
    previous_day = None
    for value in dates:
        day = date.fromisoformat(value)
        current_streak = current_streak + 1 if previous_day and day - previous_day == timedelta(days=1) else 1
        streak = max(streak, current_streak)
        previous_day = day
    ranked_projects = projects.most_common(8)
    if redact:
        ranked_projects = [(f"Project {chr(65 + n)}", value) for n, (_, value) in enumerate(ranked_projects)]
    return dict(year=start.year if start.year == end.year else None, totals=dict(totals),
                total=sum(totals.values()), days=dict(days), months=dict(sorted(months.items())),
                hours={str(k): v for k, v in hours.items()}, models=models.most_common(),
                projects=ranked_projects, n_prompts=n_prompts, n_sessions=len(sessions),
                active_days=len(dates), streak=streak, top_words=words.most_common(8),
                top_phrases=phrases.most_common(8), first=dates[0] if dates else None,
                last=dates[-1] if dates else None, warnings=dict(warnings))


def detect_plan(home: Path) -> str:
    """Whitelist a plan label locally. Never print or embed credentials or JWT claims."""
    try:
        auth = json.loads((home / "auth.json").read_text(encoding="utf-8"))
        tokens = auth.get("tokens") or {}
        token = tokens.get("id_token", "")
        encoded = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        plan = (claims.get("https://api.openai.com/auth") or {}).get("chatgpt_plan_type", "")
        if plan in PLAN_NAMES:
            return PLAN_NAMES[plan]
    except (OSError, ValueError, IndexError, TypeError, AttributeError):
        pass
    try:
        # Python 3.10 fallback: inspect only an explicit top-level plan label.
        config = (home / "config.toml").read_text(encoding="utf-8").split("[", 1)[0]
        match = re.search(r'(?m)^\s*chatgpt_plan_type\s*=\s*["\']([a-z]+)["\']', config)
        return PLAN_NAMES.get(match[1], "") if match else ""
    except OSError:
        return ""


def render(data: dict, target: Path):
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    year = str(data["year"]) if data["year"] else f"{data['first'][:4]}–{data['last'][:4]}"
    template = (ROOT / "template.html").read_text(encoding="utf-8")
    target.write_text(template.replace("__YEAR__", year).replace("__DATA__", payload), encoding="utf-8")


def find_chrome():
    candidates = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]
    for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if root:
            candidates.extend(str(Path(root) / p) for p in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"))
    return next((p for p in candidates if Path(p).is_file()), None) or next(
        (shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge", "brave-browser") if shutil.which(n)), None)


def save_png(page: Path, target: Path) -> bool:
    chrome = find_chrome()
    if not chrome:
        print("PNG unavailable: use the card's offline Download image button, or install Chrome/Chromium.")
        return False
    with tempfile.TemporaryDirectory(prefix="wrapped-chrome-") as profile:
        try:
            result = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                                     "--no-first-run", "--disable-background-networking", "--disable-sync",
                                     "--no-default-browser-check", f"--user-data-dir={profile}",
                                     "--force-device-scale-factor=2", "--window-size=540,675",
                                     "--virtual-time-budget=2000", f"--screenshot={target.resolve()}",
                                     page.resolve().as_uri() + "#card"], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=45)
            if result.returncode == 0 and target.exists():
                with target.open("rb") as stream:
                    header = stream.read(24)
                if header[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", header[16:24]) == (1080, 1350):
                    return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    target.unlink(missing_ok=True)
    print("PNG unavailable: use the card's offline Download image button.")
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    years = parser.add_mutually_exclusive_group()
    years.add_argument("--year", type=int, help="calendar year (default: current local year)")
    years.add_argument("--all", action="store_true", help="all available calendar years")
    parser.add_argument("--scan", action="store_true", help="report source counts without reading transcripts")
    parser.add_argument("--open", action="store_true", help="open the offline deck in the default browser")
    parser.add_argument("--png", action="store_true", help="render #card with local headless Chrome")
    parser.add_argument("--redact-projects", action="store_true", help="replace project names with Project A, B, C…")
    args = parser.parse_args(argv)
    if args.year is not None and not 1 <= args.year <= 9999:
        parser.error("--year must be between 1 and 9999")
    home = codex_home()
    files = discover(home)
    print(f"Sources: {len(files):,} local Codex session files")
    if args.scan:
        return 0
    year = args.year or date.today().year
    start, end = (date.min, date.max) if args.all else (date(year, 1, 1), date(year, 12, 31))
    try:
        data = aggregate(files, start, end, args.redact_projects)
    except (RuntimeError, OSError, ValueError):
        print("Could not read local Codex sessions. Check permissions; .zst needs Python 3.14+ or zstd.")
        return 1
    if not data["active_days"]:
        print("No local Codex activity in this calendar year. Try --all or --year YEAR.")
        return 1
    data["plan"] = detect_plan(home)
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    page = out / "wrapped.html"
    # Never leave a previous run's private card beside a freshly generated deck.
    (out / "card.png").unlink(missing_ok=True)
    render(data, page)
    t = data["totals"]
    fresh = t["input"] + t["cache_write"] + t["output"]
    print(f"{data['total']:,} total tokens · {t['cache_read']:,} cached · {fresh:,} fresh · {t['output']:,} output")
    print(f"{data['n_sessions']:,} sessions · {data['n_prompts']:,} prompts · {data['active_days']:,} active days · {data['streak']:,}-day streak")
    for key, value in data["warnings"].items():
        print(f"Source note: {key.replace('_', ' ')}: {value:,}")
    print("Saved out/wrapped.html (local only).")
    if args.png and save_png(page, out / "card.png"):
        print("Saved out/card.png (1080 × 1350).")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
