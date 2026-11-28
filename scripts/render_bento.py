#!/usr/bin/env python3
"""Render Linear/GitHub minimalist dark & light Bento SVGs for GitHub profile README."""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.json"

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', "
    "'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
)
FONT_MONO = (
    "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, "
    "'Liberation Mono', monospace"
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "card_bg": "#0f131a",
        "surface": "#161b22",
        "surface_hover": "#1c222b",
        "border": "#262c36",
        "sheen": "#ffffff",
        "sheen_opacity": "0.05",
        "divider": "#21262d",
        "text_strong": "#f0f6fc",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "faint": "#656d76",
        "green": "#3fb950",
        "green_pill_bg": "#12261e",
        "green_pill_border": "#1f4a32",
        "purple": "#a371f7",
        "purple_pill_bg": "#1e1730",
        "blue": "#58a6ff",
        "blue_pill_bg": "#132033",
        "amber": "#d29922",
        "pink": "#fb7299",
        "bar_empty": "#1b212a",
    },
    "light": {
        "card_bg": "#ffffff",
        "surface": "#f6f8fa",
        "surface_hover": "#eef2f6",
        "border": "#d8dee4",
        "sheen": "#ffffff",
        "sheen_opacity": "0.0",
        "divider": "#eaeef2",
        "text_strong": "#111827",
        "text": "#1f2328",
        "muted": "#57606a",
        "faint": "#8c959f",
        "green": "#1a7f37",
        "green_pill_bg": "#dafbe1",
        "green_pill_border": "#aceebb",
        "purple": "#8250df",
        "purple_pill_bg": "#fbefff",
        "blue": "#0969da",
        "blue_pill_bg": "#ddf4ff",
        "amber": "#9a6700",
        "pink": "#fb7299",
        "bar_empty": "#ebedf0",
    },
}

LANG_COLORS: dict[str, str] = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "Shell": "#89e051",
    "Java": "#b07219",
    "Kotlin": "#A97BFF",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "C++": "#f34b7d",
    "C": "#555555",
    "C#": "#178600",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SCSS": "#c6538c",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "Swift": "#F05138",
    "Dart": "#00B4AB",
    "PHP": "#4F5D95",
    "Ruby": "#701516",
    "Lua": "#000080",
    "PowerShell": "#012456",
    "Dockerfile": "#384d54",
    "Makefile": "#427819",
    "NSIS": "#8b949e",
    "Batchfile": "#C1F12E",
}

WMO_WEATHER: dict[int, tuple[str, str]] = {
    0: ("晴", "clear"),
    1: ("晴朗", "clear"),
    2: ("多云", "partly"),
    3: ("阴", "cloud"),
    45: ("雾", "cloud"),
    48: ("雾", "cloud"),
    51: ("毛毛雨", "rain"),
    53: ("小雨", "rain"),
    55: ("小雨", "rain"),
    56: ("冻雨", "rain"),
    57: ("冻雨", "rain"),
    61: ("小雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "rain"),
    66: ("冻雨", "rain"),
    67: ("冻雨", "rain"),
    71: ("小雪", "snow"),
    73: ("中雪", "snow"),
    75: ("大雪", "snow"),
    77: ("雪粒", "snow"),
    80: ("阵雨", "rain"),
    81: ("阵雨", "rain"),
    82: ("暴雨", "rain"),
    85: ("阵雪", "snow"),
    86: ("阵雪", "snow"),
    95: ("雷雨", "storm"),
    96: ("雷雨", "storm"),
    99: ("雷雨", "storm"),
}


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def char_unit(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.82
    if ch in "ilI1|.,:;'`! ":
        return 0.52
    if ch in "°%+-/":
        return 0.68
    if ch in "mwMW@#":
        return 1.25
    if ch.isupper():
        return 1.05
    return 0.92


def visual_units(text: str) -> float:
    return sum(char_unit(ch) for ch in text)


def truncate_visual(text: str, max_units: float) -> str:
    clean = " ".join((text or "").split())
    if visual_units(clean) <= max_units:
        return clean
    acc = 0.0
    out: list[str] = []
    limit = max(1.0, max_units - 1.5)
    for ch in clean:
        w = char_unit(ch)
        if acc + w > limit:
            break
        out.append(ch)
        acc += w
    result = "".join(out)
    # Trim partial trailing ASCII word if there is a clean space near the end
    if result and result[-1].isascii() and result[-1].isalnum() and len(clean) > len(result):
        next_ch = clean[len(result)]
        if next_ch.isascii() and next_ch.isalnum():
            last_sep = max(result.rfind(" "), result.rfind(","))
            if last_sep > len(result) * 0.6:
                result = result[:last_sep]
    return result.rstrip(" ,.;:-_/") + "…"


def fmt_num(n: int) -> str:
    return f"{int(n):,}"


def http_json(
    url: str,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 20,
) -> Any:
    req_headers = {"User-Agent": "bento-profile-renderer"}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def gh_rest(path: str, params: dict[str, Any] | None, token: str, retries: int = 2) -> Any:
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params, safe=":")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return http_json(url, headers=headers, timeout=20)
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (401, 404, 422):
                raise
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GitHub REST failed for {path}: {last_err}")


def gh_graphql(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    res = http_json(
        "https://api.github.com/graphql",
        headers=headers,
        payload={"query": query, "variables": variables},
        timeout=25,
    )
    if res.get("errors"):
        raise RuntimeError(f"GitHub GraphQL errors: {res['errors']}")
    return res["data"]


def compute_streak(days_desc: list[tuple[str, int]], today_iso: str) -> int:
    """Compute current consecutive active days from (date_str, count) sorted newest->oldest."""
    if not days_desc:
        return 0
    by_date = {d: c for d, c in days_desc}
    today_dt = datetime.strptime(today_iso, "%Y-%m-%d").date()
    start_dt = today_dt if by_date.get(today_iso, 0) > 0 else (today_dt - timedelta(days=1))
    streak = 0
    cursor = start_dt
    while by_date.get(cursor.strftime("%Y-%m-%d"), 0) > 0:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def fetch_weather(lat: float, lon: float, now_local: datetime) -> dict[str, Any]:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,weather_code,is_day"
        "&timezone=Asia%2FShanghai"
    )
    is_day_fallback = 6 <= now_local.hour < 19
    try:
        data = http_json(url, timeout=6)
        cur = data.get("current") or {}
        temp = cur.get("temperature_2m")
        code = int(cur.get("weather_code", 0))
        is_day = bool(cur.get("is_day", 1 if is_day_fallback else 0))
        label, kind = WMO_WEATHER.get(code, ("晴" if is_day else "晴", "clear"))
        if kind == "clear" and not is_day:
            kind = "moon"
        elif kind == "partly" and not is_day:
            kind = "moon_cloud"
        if temp is not None:
            return {
                "available": True,
                "temp": f"{round(float(temp))}°C",
                "label": label,
                "icon": kind,
                "is_day": is_day,
            }
    except Exception as exc:
        print(f"[warn] Weather fetch skipped ({exc}); using time fallback.", file=sys.stderr)

    return {
        "available": False,
        "temp": now_local.strftime("%H:%M"),
        "label": "日间" if is_day_fallback else "夜间",
        "icon": "clear" if is_day_fallback else "moon",
        "is_day": is_day_fallback,
    }


def fetch_latest_public_activity(username: str, token: str, fallback_repo: dict[str, Any]) -> dict[str, str]:
    try:
        events = gh_rest(f"/users/{username}/events/public", {"per_page": 25}, token)
    except Exception:
        events = []

    for ev in events or []:
        etype = ev.get("type", "")
        repo_name = (ev.get("repo") or {}).get("name", "")
        created = (ev.get("created_at") or "")[:10]
        short_date = created[5:] if len(created) == 10 else ""
        payload = ev.get("payload") or {}

        if etype == "PushEvent":
            commits = payload.get("commits") or []
            msg = ""
            if commits:
                msg = (commits[-1].get("message") or "").splitlines()[0].strip()
            elif payload.get("head") and repo_name:
                try:
                    cobj = gh_rest(f"/repos/{repo_name}/commits/{payload['head']}", None, token, retries=0)
                    msg = ((cobj.get("commit") or {}).get("message") or "").splitlines()[0].strip()
                except Exception:
                    msg = ""
            if not msg:
                size = payload.get("size") or payload.get("distinct_size") or 1
                msg = f"Pushed {size} commit{'s' if size != 1 else ''}"
            return {
                "kind": "Push",
                "color_key": "green",
                "repo": repo_name,
                "detail": msg,
                "date": short_date,
            }

        if etype == "PullRequestEvent":
            pr = payload.get("pull_request") or {}
            title = (pr.get("title") or "").strip()
            num = pr.get("number") or payload.get("number")
            if not title and num and repo_name:
                try:
                    probj = gh_rest(f"/repos/{repo_name}/pulls/{num}", None, token, retries=0)
                    title = (probj.get("title") or "").strip()
                except Exception:
                    title = ""
            if not title and num:
                title = f"Pull Request #{num}"
            elif not title:
                action = (payload.get("action") or "updated").capitalize()
                title = f"{action} pull request"
            return {
                "kind": "PR",
                "color_key": "purple",
                "repo": repo_name,
                "detail": title,
                "date": short_date,
            }

        if etype == "IssuesEvent":
            issue = payload.get("issue") or {}
            title = (issue.get("title") or "").strip() or "Updated issue"
            return {
                "kind": "Issue",
                "color_key": "blue",
                "repo": repo_name,
                "detail": title,
                "date": short_date,
            }

        if etype == "CreateEvent" and payload.get("ref_type") in ("repository", "tag"):
            ref = payload.get("ref") or ""
            detail = payload.get("description") or (f"Created {payload.get('ref_type')} {ref}".strip())
            return {
                "kind": "New",
                "color_key": "blue",
                "repo": repo_name,
                "detail": detail,
                "date": short_date,
            }

    return {
        "kind": "Repo",
        "color_key": "blue",
        "repo": f"{username}/{fallback_repo['name']}",
        "detail": fallback_repo.get("description") or "Active repository",
        "date": (fallback_repo.get("pushed_at") or "")[5:10],
    }


def fetch_public_calendar_html(username: str) -> list[tuple[str, int]]:
    """Fallback for unauthenticated local preview: parse GitHub's public contributions fragment."""
    url = f"https://github.com/users/{username}/contributions"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "bento-profile-renderer"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return []

    # Map td id -> date, and tool-tip for="id" -> count
    id_to_date: dict[str, str] = {}
    date_to_level: dict[str, int] = {}
    for m in re.finditer(r"<td\b([^>]+)>", body):
        attrs = m.group(1)
        dm = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', attrs)
        if not dm:
            continue
        date_str = dm.group(1)
        lm = re.search(r'data-level="(\d+)"', attrs)
        date_to_level[date_str] = int(lm.group(1)) if lm else 0
        im = re.search(r'id="([^"]+)"', attrs)
        if im:
            id_to_date[im.group(1)] = date_str

    date_to_count: dict[str, int] = {}
    for m in re.finditer(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]+)</tool-tip>', body):
        tid, txt = m.group(1), m.group(2).strip()
        date_str = id_to_date.get(tid)
        if not date_str:
            continue
        cm = re.search(r"(\d+)\s+contribution", txt)
        date_to_count[date_str] = int(cm.group(1)) if cm else 0

    if not date_to_count and date_to_level:
        date_to_count = {d: (lvl * 2 if lvl > 0 else 0) for d, lvl in date_to_level.items()}

    return sorted(date_to_count.items(), key=lambda x: x[0])


def collect_via_graphql(cfg: dict[str, Any], token: str, now_local: datetime, tz: timezone) -> dict[str, Any]:
    username = cfg["username"]
    today_start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    today_from_utc = today_start_local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    now_utc = now_local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Step 1: profile basics, recent 365-day calendar, today's contributions, pinned items & owned repos
    base_query = """
    query($login: String!, $todayFrom: DateTime!, $todayTo: DateTime!) {
      user(login: $login) {
        createdAt
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
          totalCount
          nodes {
            name
            description
            stargazerCount
            isFork
            isPrivate
            pushedAt
            url
            primaryLanguage { name color }
            languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
        pinnedItems(first: 6, types: REPOSITORY) {
          nodes {
            ... on Repository {
              name
              description
              stargazerCount
              isFork
              isPrivate
              pushedAt
              url
              primaryLanguage { name color }
            }
          }
        }
        today: contributionsCollection(from: $todayFrom, to: $todayTo) {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalIssueContributions
        }
        recent: contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    data = gh_graphql(
        base_query,
        {"login": username, "todayFrom": today_from_utc, "todayTo": now_utc},
        token,
    )
    user = data["user"]
    created_year = int(user["createdAt"][:4])
    current_year = now_local.year

    # Step 2: batched all-time contributions by year (1 HTTP request)
    year_fragments: list[str] = []
    for y in range(created_year, current_year + 1):
        y_from = datetime(y, 1, 1, 0, 0, 0, tzinfo=tz).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if y == current_year:
            y_to = now_utc
        else:
            y_to = datetime(y, 12, 31, 23, 59, 59, tzinfo=tz).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        year_fragments.append(
            f'y{y}: contributionsCollection(from: "{y_from}", to: "{y_to}") '
            "{ totalCommitContributions restrictedContributionsCount "
            "totalPullRequestContributions totalIssueContributions }"
        )
    years_query = (
        f"query($login: String!) {{ user(login: $login) {{ {' '.join(year_fragments)} }} }}"
    )
    years_data = gh_graphql(years_query, {"login": username}, token)["user"]

    commits_total = 0
    prs_total = 0
    issues_total = 0
    for y in range(created_year, current_year + 1):
        col = years_data.get(f"y{y}") or {}
        commits_total += int(col.get("totalCommitContributions") or 0) + int(
            col.get("restrictedContributionsCount") or 0
        )
        prs_total += int(col.get("totalPullRequestContributions") or 0)
        issues_total += int(col.get("totalIssueContributions") or 0)

    today_col = user["today"] or {}
    commits_today = int(today_col.get("totalCommitContributions") or 0) + int(
        today_col.get("restrictedContributionsCount") or 0
    )
    prs_today = int(today_col.get("totalPullRequestContributions") or 0)
    issues_today = int(today_col.get("totalIssueContributions") or 0)

    # Calendar -> streak + last 14 days
    cal_days: list[tuple[str, int]] = []
    for week in (user["recent"]["contributionCalendar"]["weeks"] or []):
        for day in week.get("contributionDays") or []:
            cal_days.append((day["date"], int(day["contributionCount"])))
    cal_days.sort(key=lambda x: x[0])
    today_iso = now_local.strftime("%Y-%m-%d")
    # Sync today's bar with UTC+8 today count if higher
    if cal_days and cal_days[-1][0] == today_iso:
        cal_days[-1] = (today_iso, max(cal_days[-1][1], commits_today))
    streak = compute_streak(list(reversed(cal_days)), today_iso)
    last_14 = [c for _, c in cal_days[-14:]]
    while len(last_14) < 14:
        last_14.insert(0, 0)

    # Owned repos -> stars + languages (privacy-safe aggregation)
    repos = (user["repositories"].get("nodes") or [])
    stars_total = sum(int(r.get("stargazerCount") or 0) for r in repos)
    repos_total = int(user["repositories"].get("totalCount") or len(repos))
    followers_total = int(user["followers"].get("totalCount") or 0)

    non_fork_langs: dict[str, tuple[float, str]] = {}
    balanced_langs: dict[str, tuple[float, str]] = {}
    for r in repos:
        if r.get("name", "").lower() == username.lower():
            continue
        edges = ((r.get("languages") or {}).get("edges") or [])
        repo_total = sum(int(e.get("size") or 0) for e in edges)
        if repo_total <= 0:
            continue
        weight = 2.0 if not r.get("isFork") else 1.0
        for edge in edges:
            size = int(edge.get("size") or 0)
            node = edge.get("node") or {}
            lname = node.get("name")
            lcolor = node.get("color") or LANG_COLORS.get(lname, "#8b949e")
            if not lname or size <= 0:
                continue
            share = (size / repo_total) * weight
            prev_bal = balanced_langs.get(lname, (0.0, lcolor))[0]
            balanced_langs[lname] = (prev_bal + share, lcolor)
            if not r.get("isFork"):
                prev_nf = non_fork_langs.get(lname, (0.0, lcolor))[0]
                non_fork_langs[lname] = (prev_nf + size, lcolor)

    lang_source = non_fork_langs if len(non_fork_langs) >= 2 else balanced_langs
    top_langs = build_top_languages(lang_source)

    # Featured repo (strictly public!)
    pinned_public = [
        p for p in (user.get("pinnedItems", {}).get("nodes") or [])
        if p and not p.get("isPrivate")
    ]
    featured = pick_featured_repo_graphql(cfg, pinned_public, repos)
    latest_activity = fetch_latest_public_activity(username, token, featured)

    return {
        "commits_today": commits_today,
        "commits_total": commits_total,
        "prs_today": prs_today,
        "prs_total": prs_total,
        "issues_today": issues_today,
        "issues_total": issues_total,
        "stars": stars_total,
        "followers": followers_total,
        "repos": repos_total,
        "streak": streak,
        "last_14": last_14,
        "top_langs": top_langs,
        "featured_repo": featured,
        "latest_activity": latest_activity,
    }


def pick_featured_repo_graphql(
    cfg: dict[str, Any],
    pinned_public: list[dict[str, Any]],
    repos: list[dict[str, Any]],
) -> dict[str, Any]:
    prefer_pinned = bool(cfg.get("featured_repo_prefer_pinned", True))
    target_name = cfg.get("featured_repo", "").strip()

    chosen: dict[str, Any] | None = None
    if prefer_pinned:
        # Prefer first non-fork public pinned repo so it matches authored work cleanly
        non_fork_pinned = [p for p in pinned_public if not p.get("isFork")]
        if non_fork_pinned:
            chosen = non_fork_pinned[0]
    if chosen is None and target_name:
        for r in repos:
            if not r.get("isPrivate") and r.get("name", "").lower() == target_name.lower():
                chosen = r
                break
    if chosen is None and pinned_public:
        chosen = pinned_public[0]
    if chosen is None:
        public_non_profile = [
            r for r in repos
            if not r.get("isPrivate") and r.get("name", "").lower() != cfg["username"].lower()
        ]
        chosen = public_non_profile[0] if public_non_profile else {
            "name": target_name or cfg["username"],
            "description": "",
            "stargazerCount": 0,
            "pushedAt": "",
            "primaryLanguage": {"name": "Shell", "color": LANG_COLORS["Shell"]},
        }

    pl = chosen.get("primaryLanguage") or {}
    lang_name = pl.get("name") or ""
    lang_color = pl.get("color") or LANG_COLORS.get(lang_name, "#8b949e")
    return {
        "name": chosen.get("name") or target_name,
        "description": (chosen.get("description") or "").strip(),
        "stars": int(chosen.get("stargazerCount") or 0),
        "language": lang_name,
        "language_color": lang_color,
        "pushed_at": (chosen.get("pushedAt") or "")[:10],
    }


def build_top_languages(lang_bytes: dict[str, tuple[float, str]]) -> list[dict[str, Any]]:
    if not lang_bytes:
        return []
    ranked = sorted(lang_bytes.items(), key=lambda item: item[1][0], reverse=True)
    top = ranked[:4]
    total = sum(v[0] for _, v in top) or 1
    out: list[dict[str, Any]] = []
    for name, (size, color) in top:
        out.append({
            "name": name,
            "pct": round(size * 100.0 / total, 1),
            "color": color or LANG_COLORS.get(name, "#8b949e"),
        })
    return out


def collect_via_public_rest(cfg: dict[str, Any], token: str, now_local: datetime) -> dict[str, Any]:
    username = cfg["username"]
    since_text = now_local.replace(hour=0, minute=0, second=0, microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%S+08:00"
    )

    user = gh_rest(f"/users/{username}", None, token)
    repos = gh_rest(f"/users/{username}/repos", {"per_page": 100, "sort": "pushed", "type": "owner"}, token)

    def safe_search(path: str, q: str) -> int:
        try:
            return int(gh_rest(path, {"q": q, "per_page": 1}, token).get("total_count") or 0)
        except Exception:
            return 0

    commits_today = safe_search("/search/commits", f"author:{username} committer-date:>={since_text}")
    commits_total = safe_search("/search/commits", f"author:{username}")
    prs_today = safe_search("/search/issues", f"author:{username} type:pr created:>={since_text}")
    prs_total = safe_search("/search/issues", f"author:{username} type:pr")
    issues_today = safe_search("/search/issues", f"author:{username} type:issue created:>={since_text}")
    issues_total = safe_search("/search/issues", f"author:{username} type:issue")

    stars_total = sum(int(r.get("stargazers_count") or 0) for r in repos)
    repos_total = int(user.get("public_repos") or len(repos))
    followers_total = int(user.get("followers") or 0)

    # Languages from non-fork repos first; supplement with normalized recent repos if < 2 languages
    non_fork_langs: dict[str, tuple[float, str]] = {}
    balanced_langs: dict[str, tuple[float, str]] = {}
    for idx, r in enumerate(repos):
        if r.get("name", "").lower() == username.lower():
            continue
        is_fork = bool(r.get("fork"))
        if is_fork and idx >= 8:
            continue
        lmap: dict[str, int] = {}
        try:
            lmap = gh_rest(f"/repos/{username}/{r['name']}/languages", None, token)
        except Exception:
            pl = r.get("language")
            if pl:
                lmap = {pl: 1}
        repo_total = sum(int(v) for v in lmap.values())
        if repo_total <= 0:
            continue
        weight = 2.0 if not is_fork else 1.0
        for lname, sz in lmap.items():
            share = (int(sz) / repo_total) * weight
            color = LANG_COLORS.get(lname, "#8b949e")
            balanced_langs[lname] = (balanced_langs.get(lname, (0.0, color))[0] + share, color)
            if not is_fork:
                non_fork_langs[lname] = (non_fork_langs.get(lname, (0.0, color))[0] + int(sz), color)

    lang_source = non_fork_langs if len(non_fork_langs) >= 2 else balanced_langs
    top_langs = build_top_languages(lang_source)

    # Featured repo
    target_name = cfg.get("featured_repo", "").strip().lower()
    chosen = None
    for r in repos:
        if r.get("name", "").lower() == target_name:
            chosen = r
            break
    if chosen is None:
        non_forks = [r for r in repos if not r.get("fork") and r.get("name", "").lower() != username.lower()]
        chosen = non_forks[0] if non_forks else (repos[0] if repos else {})
    pl = chosen.get("language") or ""
    featured = {
        "name": chosen.get("name") or cfg.get("featured_repo", username),
        "description": (chosen.get("description") or "").strip(),
        "stars": int(chosen.get("stargazers_count") or 0),
        "language": pl,
        "language_color": LANG_COLORS.get(pl, "#8b949e"),
        "pushed_at": (chosen.get("pushed_at") or "")[:10],
    }

    # Public contributions calendar for streak & 14-day sparkline
    cal_days = fetch_public_calendar_html(username)
    today_iso = now_local.strftime("%Y-%m-%d")
    streak = compute_streak(list(reversed(cal_days)), today_iso)
    last_14 = [c for _, c in cal_days[-14:]]
    while len(last_14) < 14:
        last_14.insert(0, 0)

    latest_activity = fetch_latest_public_activity(username, token, featured)

    return {
        "commits_today": commits_today,
        "commits_total": commits_total,
        "prs_today": prs_today,
        "prs_total": prs_total,
        "issues_today": issues_today,
        "issues_total": issues_total,
        "stars": stars_total,
        "followers": followers_total,
        "repos": repos_total,
        "streak": streak,
        "last_14": last_14,
        "top_langs": top_langs,
        "featured_repo": featured,
        "latest_activity": latest_activity,
    }


def collect_data(cfg: dict[str, Any]) -> dict[str, Any]:
    tz = timezone(timedelta(hours=int(cfg.get("timezone_offset", 8))))
    now_local = datetime.now(tz)

    stats_token = os.environ.get("STATS_TOKEN", "").strip()
    gh_token = os.environ.get("GITHUB_TOKEN", "").strip()
    tokens_to_try: list[tuple[str, str]] = []
    if stats_token:
        tokens_to_try.append(("STATS_TOKEN", stats_token))
    if gh_token and gh_token != stats_token:
        tokens_to_try.append(("GITHUB_TOKEN", gh_token))

    stats: dict[str, Any] | None = None
    for label, tok in tokens_to_try:
        try:
            stats = collect_via_graphql(cfg, tok, now_local, tz)
            print(f"[info] Collected stats via GraphQL ({label}).")
            break
        except Exception as exc:
            print(f"[warn] GraphQL with {label} failed: {exc}", file=sys.stderr)

    if stats is None:
        print("[info] Falling back to public GitHub REST API.")
        stats = collect_via_public_rest(cfg, gh_token, now_local)

    weather = fetch_weather(
        float(cfg.get("latitude", 31.2304)),
        float(cfg.get("longitude", 121.4737)),
        now_local,
    )
    stats["weather"] = weather
    stats["updated_full"] = now_local.strftime("%Y-%m-%d %H:%M")
    stats["updated_time"] = now_local.strftime("%H:%M")
    stats["tz_label"] = f"UTC+{int(cfg.get('timezone_offset', 8))}"
    return stats


def card_shell(x: float, y: float, w: float, h: float, t: dict[str, str], r: int = 12) -> str:
    sheen = ""
    if float(t["sheen_opacity"]) > 0:
        sheen = (
            f'<line x1="{x + r}" y1="{y + 0.8:.1f}" x2="{x + w - r}" y2="{y + 0.8:.1f}" '
            f'stroke="{t["sheen"]}" stroke-opacity="{t["sheen_opacity"]}" stroke-width="1"/>'
        )
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" '
        f'fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f"{sheen}"
    )


def weather_icon_svg(kind: str, cx: float, cy: float, t: dict[str, str]) -> str:
    """Minimal 1.6px-stroke geometric weather icons."""
    c_sun = t["amber"]
    c_cloud = t["muted"]
    c_rain = t["blue"]
    c_moon = t["purple"]

    if kind == "clear":
        rays = []
        for dx1, dy1, dx2, dy2 in [
            (0, -10.5, 0, -8),
            (0, 8, 0, 10.5),
            (-10.5, 0, -8, 0),
            (8, 0, 10.5, 0),
            (-7.4, -7.4, -5.6, -5.6),
            (5.6, 5.6, 7.4, 7.4),
            (-7.4, 7.4, -5.6, 5.6),
            (5.6, -5.6, 7.4, -7.4),
        ]:
            rays.append(
                f'<line x1="{cx + dx1:.1f}" y1="{cy + dy1:.1f}" '
                f'x2="{cx + dx2:.1f}" y2="{cy + dy2:.1f}" '
                f'stroke="{c_sun}" stroke-width="1.6" stroke-linecap="round"/>'
            )
        return (
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.6" fill="none" '
            f'stroke="{c_sun}" stroke-width="1.6"/>' + "".join(rays)
        )

    if kind == "moon":
        return (
            f'<path d="M{cx + 5.8:.1f} {cy + 2.2:.1f} '
            f'A 7.2 7.2 0 1 1 {cx - 1.2:.1f} {cy - 7.0:.1f} '
            f'A 5.6 5.6 0 0 0 {cx + 5.8:.1f} {cy + 2.2:.1f} Z" '
            f'fill="none" stroke="{c_moon}" stroke-width="1.6" stroke-linejoin="round"/>'
        )

    if kind == "moon_cloud":
        return (
            f'<path d="M{cx - 4.5:.1f} {cy - 7.5:.1f} A 4.8 4.8 0 0 0 {cx + 1.8:.1f} {cy - 2.4:.1f} '
            f'A 5.4 5.4 0 1 1 {cx - 4.5:.1f} {cy - 7.5:.1f} Z" '
            f'fill="none" stroke="{c_moon}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<path d="M{cx - 7:.1f} {cy + 7:.1f} H{cx + 6.5:.1f} '
            f'a 3.8 3.8 0 0 0 0.4 -7.5 a 5.0 5.0 0 0 0 -9.6 -1.1 '
            f'a 3.6 3.6 0 0 0 -4.3 3.5 a 3.6 3.6 0 0 0 0 5.1 Z" '
            f'fill="{t["card_bg"]}" stroke="{c_cloud}" stroke-width="1.6" stroke-linejoin="round"/>'
        )

    if kind == "partly":
        return (
            f'<circle cx="{cx - 3.5:.1f}" cy="{cy - 3.8:.1f}" r="3.8" fill="none" '
            f'stroke="{c_sun}" stroke-width="1.5"/>'
            f'<path d="M{cx - 6.5:.1f} {cy + 7.2:.1f} H{cx + 6.5:.1f} '
            f'a 3.6 3.6 0 0 0 0.3 -7.2 a 4.8 4.8 0 0 0 -9.2 -1.0 '
            f'a 3.4 3.4 0 0 0 -4.1 3.3 a 3.4 3.4 0 0 0 0 4.9 Z" '
            f'fill="{t["card_bg"]}" stroke="{c_cloud}" stroke-width="1.6" stroke-linejoin="round"/>'
        )

    if kind in ("rain", "storm", "snow"):
        drops = (
            f'<line x1="{cx - 4:.1f}" y1="{cy + 6.5:.1f}" x2="{cx - 5.2:.1f}" y2="{cy + 10:.1f}" '
            f'stroke="{c_rain}" stroke-width="1.6" stroke-linecap="round"/>'
            f'<line x1="{cx + 0.5:.1f}" y1="{cy + 6.5:.1f}" x2="{cx - 0.7:.1f}" y2="{cy + 10:.1f}" '
            f'stroke="{c_rain}" stroke-width="1.6" stroke-linecap="round"/>'
            f'<line x1="{cx + 5:.1f}" y1="{cy + 6.5:.1f}" x2="{cx + 3.8:.1f}" y2="{cy + 10:.1f}" '
            f'stroke="{c_rain}" stroke-width="1.6" stroke-linecap="round"/>'
        )
        return (
            f'<path d="M{cx - 7.5:.1f} {cy + 3.8:.1f} H{cx + 7:.1f} '
            f'a 3.8 3.8 0 0 0 0.3 -7.5 a 5.2 5.2 0 0 0 -9.9 -1.1 '
            f'a 3.6 3.6 0 0 0 -4.9 3.4 a 3.6 3.6 0 0 0 0 5.2 Z" '
            f'fill="none" stroke="{c_cloud}" stroke-width="1.6" stroke-linejoin="round"/>'
            + drops
        )

    # Default cloud
    return (
        f'<path d="M{cx - 7.5:.1f} {cy + 5.8:.1f} H{cx + 7.2:.1f} '
        f'a 4.0 4.0 0 0 0 0.3 -7.9 a 5.4 5.4 0 0 0 -10.3 -1.2 '
        f'a 3.8 3.8 0 0 0 -4.7 3.7 a 3.8 3.8 0 0 0 0 5.4 Z" '
        f'fill="none" stroke="{c_cloud}" stroke-width="1.6" stroke-linejoin="round"/>'
    )


def load_asset_data_uri(rel_path: str) -> str:
    p = ROOT_DIR / rel_path
    if not p.exists():
        return ""
    raw = p.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    mime = "image/png" if p.suffix.lower() == ".png" else "image/webp"
    return f"data:{mime};base64,{b64}"


def render_row1_hero(cfg: dict[str, Any], stats: dict[str, Any], theme_name: str) -> str:
    """Row 1 (880x184): Left Identity + DeepSeek-chan (574px) + 12px gap + Right Shanghai Live Card (292px)."""
    t = THEMES[theme_name]
    w, h = 880, 184

    # Skill pills layout (keep clean clearance on right for DeepSeek-chan illustration)
    pills_svg: list[str] = []
    px = 26.0
    py = 136.0
    for skill in cfg.get("skills", [])[:6]:
        label = str(skill)
        pw = max(54.0, round(visual_units(label) * 7.0 + 20.0))
        if px + pw > 416:
            break
        pills_svg.append(
            f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="24" rx="6" '
            f'fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{px + pw / 2:.1f}" y="{py + 15.8:.1f}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="11.5" font-weight="500" '
            f'fill="{t["muted"]}">{esc(label)}</text>'
        )
        px += pw + 7.0

    # Optional DeepSeek-chan transparent cutout art on the right side of Left Card
    art_uri = load_asset_data_uri(cfg.get("hero_art", "assets/deepseek-chan.png"))
    art_svg = ""
    if art_uri:
        glow_opacity = "0.14" if theme_name == "dark" else "0.08"
        art_svg = f"""
  <g clip-path="url(#hero-left-clip)">
    <ellipse cx="498" cy="112" rx="76" ry="72" fill="#4d6bfe" fill-opacity="{glow_opacity}"/>
    <image href="{art_uri}" x="424" y="8" width="144" height="175" preserveAspectRatio="xMidYMax meet"/>
    <rect x="412" y="164" width="164" height="20" fill="url(#hero-art-fade)"/>
  </g>"""

    # Right card: Shanghai weather + streak + 14-day sparkline
    rx = 587.5
    weather = stats["weather"]
    icon_svg = weather_icon_svg(weather["icon"], rx + 33, 72, t)
    temp_text = weather["temp"]
    wlabel = weather["label"]
    temp_offset = round(visual_units(temp_text) * 14.2) + 8

    # 14-day sparkline bars
    last_14: list[int] = stats["last_14"]
    max_c = max(last_14) if any(last_14) else 1
    bars_svg: list[str] = []
    bar_x0 = rx + 146.0
    bar_bottom = 160.0
    bar_max_h = 30.0
    for idx, cnt in enumerate(last_14):
        bx = bar_x0 + idx * 8.5
        if cnt > 0:
            bh = max(6.0, round((cnt / max_c) * bar_max_h, 1))
            fill = t["green"]
            opacity = "0.55" if cnt < max_c * 0.45 else "0.95"
        else:
            bh = 4.0
            fill = t["bar_empty"]
            opacity = "1"
        bars_svg.append(
            f'<rect x="{bx:.1f}" y="{bar_bottom - bh:.1f}" width="5.5" height="{bh:.1f}" '
            f'rx="2" fill="{fill}" fill-opacity="{opacity}"/>'
        )

    display_name = cfg.get("display_name", cfg["username"])
    name_w = round(visual_units(display_name) * 17.5)
    handle_x = 26 + name_w + 14

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  <defs>
    <clipPath id="hero-left-clip">
      <rect x="1" y="1" width="573" height="{h - 2}" rx="11.5"/>
    </clipPath>
    <linearGradient id="hero-art-fade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['card_bg']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{t['card_bg']}" stop-opacity="0.88"/>
    </linearGradient>
  </defs>
  <style>
    @keyframes breathe {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    .dot-live {{ animation: breathe 3.2s ease-in-out infinite; }}
  </style>

  <!-- Left Card: Identity -->
  {card_shell(0.5, 0.5, 574, h - 1, t)}
  {art_svg}

  <circle cx="30" cy="30" r="3.5" fill="{t['green']}" class="dot-live"/>
  <text x="41" y="34" font-family="{FONT_MONO}" font-size="11.5" fill="{t['muted']}">{esc(cfg.get('location_en', 'Shanghai'))} · {esc(stats['tz_label'])}</text>

  <text x="26" y="78" font-family="{FONT_SANS}" font-size="28" font-weight="700" letter-spacing="-0.4" fill="{t['text_strong']}">{esc(display_name)}</text>
  <text x="{handle_x}" y="77" font-family="{FONT_MONO}" font-size="13.5" fill="{t['faint']}">@{esc(cfg['username'])}</text>

  <text x="26" y="108" font-family="{FONT_SANS}" font-size="13" fill="{t['muted']}">{esc(truncate_visual(cfg.get('bio', ''), 52))}</text>

  {"".join(pills_svg)}

  <!-- Right Card: Shanghai Live Status -->
  {card_shell(rx, 0.5, 292, h - 1, t)}
  <text x="{rx + 22:.1f}" y="33" font-family="{FONT_SANS}" font-size="12" font-weight="600" fill="{t['muted']}">{esc(cfg.get('location_zh', '上海'))}</text>
  <text x="{rx + 270:.1f}" y="33" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{t['faint']}">{esc(stats['updated_time'])}</text>

  {icon_svg}
  <text x="{rx + 56:.1f}" y="80" font-family="{FONT_SANS}" font-size="25" font-weight="700" letter-spacing="-0.4" fill="{t['text_strong']}">{esc(temp_text)}</text>
  <text x="{rx + 56 + temp_offset:.1f}" y="79" font-family="{FONT_SANS}" font-size="13" fill="{t['muted']}">{esc(wlabel)}</text>

  <line x1="{rx + 22:.1f}" y1="108" x2="{rx + 270:.1f}" y2="108" stroke="{t['divider']}" stroke-width="1"/>

  <text x="{rx + 22:.1f}" y="132" font-family="{FONT_SANS}" font-size="11" fill="{t['faint']}">连续提交</text>
  <text x="{rx + 22:.1f}" y="159" font-family="{FONT_MONO}" font-size="18" font-weight="700" fill="{t['text_strong']}">{stats['streak']}<tspan font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{t['muted']}" dx="4">天</tspan></text>

  {"".join(bars_svg)}
</svg>
"""


def render_row3_telemetry(cfg: dict[str, Any], stats: dict[str, Any], theme_name: str) -> str:
    """Row 3 (880x220): Left Activity Stats (518px) + 12px gap + Right Top Languages & Latest Activity (348px)."""
    t = THEMES[theme_name]
    w, h = 880, 220

    # Left Card rows
    metrics = [
        ("提交", "COMMITS", stats["commits_today"], stats["commits_total"], t["green"], t["green_pill_bg"], t["green_pill_border"]),
        ("PR", "PULL REQUESTS", stats["prs_today"], stats["prs_total"], t["purple"], t["purple_pill_bg"], t["border"]),
        ("Issue", "ISSUES", stats["issues_today"], stats["issues_total"], t["blue"], t["blue_pill_bg"], t["border"]),
    ]

    rows_svg: list[str] = []
    base_y = 92
    step_y = 32
    for i, (label_zh, label_en, today_val, total_val, dot_col, pill_bg, pill_border) in enumerate(metrics):
        ry = base_y + i * step_y
        if i > 0:
            rows_svg.append(
                f'<line x1="22" y1="{ry - 21}" x2="496" y2="{ry - 21}" '
                f'stroke="{t["divider"]}" stroke-width="1"/>'
            )
        en_x = 42 + round(visual_units(label_zh) * 7.4) + 8
        if today_val > 0:
            today_str = fmt_num(today_val)
            pw = max(36, round(len(today_str) * 8.2 + 20))
            today_svg = (
                f'<rect x="{352 - pw / 2:.1f}" y="{ry - 15}" width="{pw}" height="21" rx="6" '
                f'fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>'
                f'<text x="352" y="{ry}" text-anchor="middle" font-family="{FONT_MONO}" '
                f'font-size="13.5" font-weight="700" fill="{t["text_strong"]}">{today_str}</text>'
            )
        else:
            today_svg = (
                f'<text x="352" y="{ry}" text-anchor="middle" font-family="{FONT_MONO}" '
                f'font-size="13.5" font-weight="600" fill="{t["faint"]}">0</text>'
            )

        rows_svg.append(
            f'<circle cx="28" cy="{ry - 4.5}" r="3.5" fill="{dot_col}"/>'
            f'<text x="41" y="{ry}" font-family="{FONT_SANS}" font-size="13" font-weight="600" fill="{t["text"]}">{esc(label_zh)}</text>'
            f'<text x="{en_x}" y="{ry - 0.5}" font-family="{FONT_MONO}" font-size="10.5" fill="{t["faint"]}">{esc(label_en)}</text>'
            f'{today_svg}'
            f'<text x="492" y="{ry}" text-anchor="end" font-family="{FONT_MONO}" font-size="14" font-weight="700" fill="{t["text_strong"]}">{fmt_num(total_val)}</text>'
        )

    # Bottom summary pills on Left Card
    summary_items = [
        ("Stars", stats["stars"], t["blue"]),
        ("Followers", stats["followers"], t["green"]),
        ("Repos", stats["repos"], t["purple"]),
    ]
    spills: list[str] = []
    sx = 22.0
    sy = 182.0
    for s_label, s_val, s_col in summary_items:
        val_txt = fmt_num(s_val)
        pw = round(visual_units(s_label) * 6.8 + len(val_txt) * 7.2 + 34)
        spills.append(
            f'<rect x="{sx:.1f}" y="{sy:.1f}" width="{pw}" height="23" rx="11.5" '
            f'fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<circle cx="{sx + 12:.1f}" cy="{sy + 11.5:.1f}" r="3" fill="{s_col}"/>'
            f'<text x="{sx + 20:.1f}" y="{sy + 15.2:.1f}" font-family="{FONT_SANS}" font-size="11.5" fill="{t["muted"]}">{esc(s_label)}</text>'
            f'<text x="{sx + pw - 11:.1f}" y="{sy + 15.2:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{t["text_strong"]}">{val_txt}</text>'
        )
        sx += pw + 8.0

    # Right Card: Top Languages segmented bar + 2x2 legend + Latest Public Activity
    rx = 531.5
    top_langs: list[dict[str, Any]] = stats["top_langs"]
    bar_x = rx + 22.0
    bar_y = 50.0
    bar_w = 304.0
    bar_h = 8.0

    segs_svg: list[str] = []
    if top_langs:
        cur_x = bar_x
        total_pct = sum(l["pct"] for l in top_langs) or 100.0
        for idx, lang in enumerate(top_langs):
            seg_w = bar_w - (cur_x - bar_x) if idx == len(top_langs) - 1 else round(bar_w * (lang["pct"] / total_pct), 1)
            seg_w = max(2.0, seg_w)
            segs_svg.append(
                f'<rect x="{cur_x:.1f}" y="{bar_y:.1f}" width="{seg_w:.1f}" height="{bar_h:.1f}" fill="{esc(lang["color"])}"/>'
            )
            cur_x += seg_w
    else:
        segs_svg.append(
            f'<rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="{t["bar_empty"]}"/>'
        )

    legend_svg: list[str] = []
    for idx, lang in enumerate(top_langs[:4]):
        col = idx % 2
        row = idx // 2
        lx = rx + 22.0 + col * 158.0
        ly = 80.0 + row * 24.0
        legend_svg.append(
            f'<circle cx="{lx + 4:.1f}" cy="{ly - 4:.1f}" r="3.5" fill="{esc(lang["color"])}"/>'
            f'<text x="{lx + 14:.1f}" y="{ly:.1f}" font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{t["text"]}">{esc(truncate_visual(lang["name"], 13))}</text>'
            f'<text x="{lx + 144:.1f}" y="{ly:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{t["muted"]}">{lang["pct"]:.1f}%</text>'
        )

    act = stats["latest_activity"]
    badge_text = act["kind"]
    badge_color = t.get(act.get("color_key", "green"), t["green"])
    badge_w = max(34, round(len(badge_text) * 7.2 + 14))
    act_repo = truncate_visual(act["repo"], 29)
    act_detail = truncate_visual(act["detail"], 38)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="4"/>
    </clipPath>
  </defs>

  <!-- Left Card: Activity Telemetry -->
  {card_shell(0.5, 0.5, 518, 219, t)}
  <rect x="22" y="19" width="3" height="14" rx="1.5" fill="{t['blue']}"/>
  <text x="33" y="30.5" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['text_strong']}">活跃度统计</text>
  <text x="496" y="30" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">更新于 {esc(stats['updated_full'])} · {esc(stats['tz_label'])}</text>

  <text x="24" y="56" font-family="{FONT_SANS}" font-size="11" fill="{t['faint']}">指标</text>
  <text x="352" y="56" text-anchor="middle" font-family="{FONT_SANS}" font-size="11" fill="{t['faint']}">今日</text>
  <text x="492" y="56" text-anchor="end" font-family="{FONT_SANS}" font-size="11" fill="{t['faint']}">累计</text>
  <line x1="22" y1="64" x2="496" y2="64" stroke="{t['divider']}" stroke-width="1"/>

  {"".join(rows_svg)}
  {"".join(spills)}

  <!-- Right Card: Languages & Latest Public Activity -->
  {card_shell(rx, 0.5, 348, 219, t)}
  <rect x="{rx + 22:.1f}" y="19" width="3" height="14" rx="1.5" fill="{t['purple']}"/>
  <text x="{rx + 33:.1f}" y="30.5" font-family="{FONT_SANS}" font-size="13.5" font-weight="700" fill="{t['text_strong']}">语言分布</text>
  <text x="{rx + 326:.1f}" y="30" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">Top {len(top_langs)}</text>

  <g clip-path="url(#lang-bar-clip)">
    {"".join(segs_svg)}
  </g>
  {"".join(legend_svg)}

  <line x1="{rx + 22:.1f}" y1="126" x2="{rx + 326:.1f}" y2="126" stroke="{t['divider']}" stroke-width="1"/>

  <text x="{rx + 22:.1f}" y="148" font-family="{FONT_SANS}" font-size="11" fill="{t['faint']}">最近公开动态</text>
  <text x="{rx + 326:.1f}" y="148" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">{esc(act['date'])}</text>

  <rect x="{rx + 22:.1f}" y="160" width="{badge_w}" height="19" rx="5" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
  <text x="{rx + 22 + badge_w / 2:.1f}" y="173" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="{badge_color}">{esc(badge_text)}</text>
  <text x="{rx + 22 + badge_w + 8:.1f}" y="173.5" font-family="{FONT_MONO}" font-size="12" font-weight="600" fill="{t['text_strong']}">{esc(act_repo)}</text>

  <text x="{rx + 22:.1f}" y="198" font-family="{FONT_SANS}" font-size="12" fill="{t['muted']}">{esc(act_detail)}</text>
</svg>
"""


def render_row4_repo(stats: dict[str, Any], theme_name: str) -> str:
    """Row 4 Left (440x124, card 433px wide + 6px right transparent gutter)."""
    t = THEMES[theme_name]
    w, h = 440, 124
    repo = stats["featured_repo"]
    name = truncate_visual(repo["name"], 32)
    desc = truncate_visual(repo["description"] or "Open-source repository", 56)
    lang = repo.get("language") or ""
    lang_col = repo.get("language_color") or t["muted"]
    stars = fmt_num(repo.get("stars", 0))
    pushed = repo.get("pushed_at", "")

    meta_parts: list[str] = []
    mx = 24.0
    if lang:
        meta_parts.append(
            f'<circle cx="{mx + 4:.1f}" cy="100" r="3.5" fill="{esc(lang_col)}"/>'
            f'<text x="{mx + 13:.1f}" y="104" font-family="{FONT_SANS}" font-size="11.5" fill="{t["muted"]}">{esc(lang)}</text>'
        )
        mx += round(visual_units(lang) * 6.8) + 28

    # Minimal star outline icon
    meta_parts.append(
        f'<path d="M{mx + 5.5:.1f} 94.5 L{mx + 7.1:.1f} 97.8 L{mx + 10.7:.1f} 98.3 '
        f'L{mx + 8.1:.1f} 100.8 L{mx + 8.7:.1f} 104.4 L{mx + 5.5:.1f} 102.7 '
        f'L{mx + 2.3:.1f} 104.4 L{mx + 2.9:.1f} 100.8 L{mx + 0.3:.1f} 98.3 '
        f'L{mx + 3.9:.1f} 97.8 Z" fill="none" stroke="{t["muted"]}" stroke-width="1.2" stroke-linejoin="round"/>'
        f'<text x="{mx + 15:.1f}" y="104" font-family="{FONT_MONO}" font-size="11.5" fill="{t["muted"]}">{stars}</text>'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  {card_shell(0.5, 0.5, 433, 123, t)}

  <!-- Minimal Repo Icon -->
  <path d="M24 21.5 H33.5 V32.5 H24 Z M26.5 21.5 V32.5" stroke="{t['muted']}" stroke-width="1.3" stroke-linejoin="round"/>
  <text x="41" y="30.5" font-family="{FONT_SANS}" font-size="11.5" font-weight="500" fill="{t['muted']}">精选仓库</text>
  <path d="M405 22 H412 V29 M412 22 L404 30" stroke="{t['faint']}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>

  <text x="24" y="57" font-family="{FONT_MONO}" font-size="15.5" font-weight="700" fill="{t['text_strong']}">{esc(name)}</text>
  <text x="24" y="79" font-family="{FONT_SANS}" font-size="12" fill="{t['muted']}">{esc(desc)}</text>

  {"".join(meta_parts)}
  <text x="412" y="104" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">{esc(pushed)}</text>
</svg>
"""


def render_row4_social(cfg: dict[str, Any], theme_name: str) -> str:
    """Row 4 Right (440x124, 6px left transparent gutter + card 433px wide)."""
    t = THEMES[theme_name]
    w, h = 440, 124
    bili = cfg.get("bilibili") or {}
    uid = str(bili.get("uid", "544645801"))
    bname = str(bili.get("name", cfg.get("display_name", "sodo")))
    short_url = f"space.bilibili.com/{uid}"
    x0 = 6.5

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none">
  {card_shell(x0, 0.5, 433, 123, t)}

  <!-- Minimal Bilibili TV Icon -->
  <rect x="{x0 + 22:.1f}" y="22.5" width="13" height="9.5" rx="2.2" stroke="{t['pink']}" stroke-width="1.35"/>
  <path d="M{x0 + 25.5:.1f} 20 L{x0 + 27.5:.1f} 22.5 M{x0 + 31.5:.1f} 20 L{x0 + 29.5:.1f} 22.5" stroke="{t['pink']}" stroke-width="1.3" stroke-linecap="round"/>
  <circle cx="{x0 + 26.2:.1f}" cy="27.2" r="0.9" fill="{t['pink']}"/>
  <circle cx="{x0 + 30.8:.1f}" cy="27.2" r="0.9" fill="{t['pink']}"/>

  <text x="{x0 + 42:.1f}" y="30.5" font-family="{FONT_SANS}" font-size="11.5" font-weight="500" fill="{t['muted']}">Bilibili</text>
  <path d="M{x0 + 404:.1f} 22 H{x0 + 411:.1f} V29 M{x0 + 411:.1f} 22 L{x0 + 403:.1f} 30" stroke="{t['faint']}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>

  <text x="{x0 + 22:.1f}" y="57" font-family="{FONT_SANS}" font-size="16" font-weight="700" fill="{t['text_strong']}">{esc(bname)}</text>
  <text x="{x0 + 22:.1f}" y="79" font-family="{FONT_MONO}" font-size="12" fill="{t['muted']}">{esc(short_url)}</text>

  <circle cx="{x0 + 26:.1f}" cy="100" r="3.5" fill="{t['pink']}"/>
  <text x="{x0 + 35:.1f}" y="104" font-family="{FONT_SANS}" font-size="11.5" fill="{t['muted']}">个人空间</text>
  <text x="{x0 + 411:.1f}" y="104" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{t['faint']}">UID {esc(uid)}</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Bento GitHub profile SVGs.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to config.json")
    parser.add_argument("--out", default="dist", help="Output directory")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    stats = collect_data(cfg)

    for theme in ("dark", "light"):
        (out_dir / f"row1-hero-{theme}.svg").write_text(
            render_row1_hero(cfg, stats, theme), encoding="utf-8"
        )
        (out_dir / f"row3-telemetry-{theme}.svg").write_text(
            render_row3_telemetry(cfg, stats, theme), encoding="utf-8"
        )
        (out_dir / f"row4-repo-{theme}.svg").write_text(
            render_row4_repo(stats, theme), encoding="utf-8"
        )
        (out_dir / f"row4-social-{theme}.svg").write_text(
            render_row4_social(cfg, theme), encoding="utf-8"
        )

    print(
        f"[ok] Rendered Bento SVGs into {out_dir} "
        f"(commits today={stats['commits_today']}, total={stats['commits_total']}, "
        f"streak={stats['streak']}d, featured={stats['featured_repo']['name']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
