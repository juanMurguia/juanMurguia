"""Generates neofetch.svg: ASCII portrait on the left, profile info and live GitHub stats on the right.

Usage:
    python generate.py            # real stats, needs GITHUB_TOKEN (or ACCESS_TOKEN)
    MOCK=1 python generate.py     # fake stats, for local preview
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

USER = "juanMurguia"
ROOT = Path(__file__).parent

# ---------- profile data (edit here) ----------
HOST = "juan@murguia"
INFO = [
    ("sec", "Profile"),
    ("kv", "Role", "Full Stack Product Engineer"),
    ("kv", "Company", "Finvisor (fintech, remote, US team)"),
    ("kv", "Location", "Argentina"),
    ("kv", "Path", "Design > Frontend > Product Engineering"),
    ("blank",),
    ("kv", "Languages.Programming", "TypeScript, JavaScript, SQL"),
    ("kv", "Stack.Frontend", "React, Next.js, Tailwind"),
    ("kv", "Stack.Backend", "Node.js, PostgreSQL, Supabase"),
    ("kv", "Stack.AI", "LLMs, AI agents, MCP servers"),
    ("kv", "Languages.Real", "Español, English (C1)"),
    ("blank",),
    ("kv", "Hobbies.Software", "Three.js, side projects"),
    ("blank",),
    ("sec", "Contact"),
    ("kv", "Email.Personal", "juancruzmur@gmail.com"),
    ("kv", "Website", "juancruzz.com"),
    ("kv", "LinkedIn", "juan-cruz-murguia"),
    ("kv", "X", "juancruzz"),
    ("blank",),
    ("sec", "GitHub Stats"),
    ("stats",),
]
# ----------------------------------------------

TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")


def gql(query, variables=None, retries=4):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    for attempt in range(retries):
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body,
            headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            if "errors" in data:
                raise RuntimeError(data["errors"])
            return data["data"]
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def fetch_stats():
    u = gql(
        """query($login:String!){ user(login:$login){
            id createdAt followers{totalCount}
            repositoriesContributedTo(first:1, contributionTypes:[COMMIT,PULL_REQUEST,REPOSITORY]){totalCount}
        }}""",
        {"login": USER},
    )["user"]
    uid = u["id"]

    # owned repos (paginated)
    repos, cursor = [], None
    while True:
        d = gql(
            """query($login:String!,$after:String){ user(login:$login){
                repositories(ownerAffiliations:OWNER, first:100, after:$after){
                  totalCount pageInfo{hasNextPage endCursor}
                  nodes{ nameWithOwner isFork stargazerCount defaultBranchRef{name} }
                }}}""",
            {"login": USER, "after": cursor},
        )["user"]["repositories"]
        repos += d["nodes"]
        if not d["pageInfo"]["hasNextPage"]:
            break
        cursor = d["pageInfo"]["endCursor"]
    total_repos = d["totalCount"]
    stars = sum(r["stargazerCount"] for r in repos if not r["isFork"])

    # commits per year
    start_year = int(u["createdAt"][:4])
    now = datetime.now(timezone.utc)
    commits = 0
    for year in range(start_year, now.year + 1):
        c = gql(
            """query($login:String!,$from:DateTime!,$to:DateTime!){ user(login:$login){
                contributionsCollection(from:$from,to:$to){
                  totalCommitContributions restrictedContributionsCount }}}""",
            {"login": USER, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"},
        )["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]

    # lines of code added/removed by me, on default branches of owned non-fork repos
    added = removed = 0
    for r in repos:
        if r["isFork"] or not r["defaultBranchRef"]:
            continue
        owner, name = r["nameWithOwner"].split("/")
        cursor = None
        while True:
            try:
                h = gql(
                    """query($o:String!,$n:String!,$id:ID!,$after:String){ repository(owner:$o,name:$n){
                        defaultBranchRef{ target{ ... on Commit{
                          history(first:100, after:$after, author:{id:$id}){
                            pageInfo{hasNextPage endCursor} nodes{additions deletions}}}}}}}""",
                    {"o": owner, "n": name, "id": uid, "after": cursor},
                )["repository"]["defaultBranchRef"]["target"]["history"]
            except Exception:
                break  # empty or inaccessible repo: skip
            for n in h["nodes"]:
                added += n["additions"]
                removed += n["deletions"]
            if not h["pageInfo"]["hasNextPage"]:
                break
            cursor = h["pageInfo"]["endCursor"]

    return {
        "repos": total_repos,
        "contributed": u["repositoriesContributedTo"]["totalCount"],
        "stars": stars,
        "commits": commits,
        "followers": u["followers"]["totalCount"],
        "added": added,
        "removed": removed,
    }


def mock_stats():
    return {"repos": 70, "contributed": 12, "stars": 18, "commits": 2431,
            "followers": 14, "added": 523178, "removed": 76902}


# ---------- rendering ----------
WIDTH_CHARS = 62          # characters per line in the info column
FONT_INFO = 13
LINE_INFO = 18
FONT_ART = 7.2
LINE_ART = 8.6
C_TEXT, C_KEY, C_VAL, C_DOT = "#c9d1d9", "#ffa657", "#a5d6ff", "#6e7681"
C_ADD, C_DEL, C_ART = "#3fb950", "#f85149", "#e6edf3"


def span(text, color):
    return f'<tspan fill="{color}">{escape(text)}</tspan>'


def kv_line(key, value):
    prefix = ". "
    dots = max(2, WIDTH_CHARS - len(prefix) - len(key) - 2 - len(value) - 1)
    return (span(prefix, C_DOT) + span(key, C_KEY) + span(":", C_TEXT)
            + span(" " + "." * dots + " ", C_DOT) + span(value, C_VAL))


def kv_stats_line(key, parts):
    """parts: list of (text, color). Right-aligned like kv_line."""
    plain = "".join(t for t, _ in parts)
    dots = max(2, WIDTH_CHARS - 2 - len(key) - 2 - len(plain) - 1)
    return (span(". ", C_DOT) + span(key, C_KEY) + span(":", C_TEXT)
            + span(" " + "." * dots + " ", C_DOT) + "".join(span(t, c) for t, c in parts))


def sec_line(title):
    dashes = max(2, WIDTH_CHARS - len(title) - 3)
    return span("- ", C_TEXT) + span(title, C_TEXT) + span(" " + "-" * dashes, C_DOT)


def host_line():
    dashes = max(2, WIDTH_CHARS - len(HOST) - 1)
    return span(HOST, C_KEY) + span(" " + "-" * dashes, C_DOT)


def fmt(n):
    return f"{n:,}"


def build_info_lines(s):
    out = [host_line()]
    for item in INFO:
        kind = item[0]
        if kind == "blank":
            out.append("")
        elif kind == "sec":
            out.append(sec_line(item[1]))
        elif kind == "kv":
            out.append(kv_line(item[1], item[2]))
        elif kind == "stats":
            out.append(kv_stats_line("Repos", [(fmt(s["repos"]), C_VAL), (" {Contributed: " + fmt(s["contributed"]) + "}", C_VAL)]))
            out.append(kv_stats_line("Stars", [(fmt(s["stars"]), C_VAL)]))
            out.append(kv_stats_line("Commits", [(fmt(s["commits"]), C_VAL)]))
            out.append(kv_stats_line("Followers", [(fmt(s["followers"]), C_VAL)]))
            out.append(kv_stats_line("Lines of Code", [
                (fmt(s["added"] - s["removed"]), C_VAL), (" ( ", C_TEXT),
                (fmt(s["added"]) + "++", C_ADD), (", ", C_TEXT),
                (fmt(s["removed"]) + "--", C_DEL), (" )", C_TEXT)]))
    return out


def braille_dots(art):
    """Decode braille text into a set of (x, y) dot coordinates plus grid size."""
    bits = [(0, 0, 0x01), (0, 1, 0x02), (0, 2, 0x04), (1, 0, 0x08),
            (1, 1, 0x10), (1, 2, 0x20), (0, 3, 0x40), (1, 3, 0x80)]
    dots = set()
    for r, line in enumerate(art):
        for c, ch in enumerate(line):
            v = ord(ch) - 0x2800
            if 0 < v <= 0xFF:
                for dx, dy, b in bits:
                    if v & b:
                        dots.add((c * 2 + dx, r * 4 + dy))
    return dots


def render(stats):
    art = (ROOT / "art.txt").read_text().rstrip("\n").split("\n")
    while art and not art[0].strip("\u2800 "):
        art.pop(0)
    while art and not art[-1].strip("\u2800 "):
        art.pop()
    dots = braille_dots(art)
    min_x = min(x for x, _ in dots)
    max_x = max(x for x, _ in dots)
    min_y = min(y for _, y in dots)
    max_y = max(y for _, y in dots)
    info = build_info_lines(stats)
    target_h = len(info) * LINE_INFO
    pitch = target_h / (max_y - min_y + 1)
    art_w = (max_x - min_x + 1) * pitch
    info_x = 24 + art_w + 36
    info_w = WIDTH_CHARS * FONT_INFO * 0.602
    width = int(info_x + info_w + 24)
    height = int(target_h + 48)
    info_y0 = 24

    d = "".join(
        f"M{24 + (x - min_x) * pitch + pitch / 2:.1f} {24 + (y - min_y) * pitch + pitch / 2:.1f}h0"
        for x, y in sorted(dots, key=lambda p: (p[1], p[0]))
    )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Juan Cruz Murguia - Full Stack Product Engineer">',
        f'<rect width="{width}" height="{height}" rx="10" fill="#0d1117"/>',
        '<style>text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono",monospace;white-space:pre}</style>',
        f'<path d="{d}" stroke="{C_ART}" stroke-width="{pitch * 0.82:.2f}" stroke-linecap="round" fill="none"/>',
        f'<text font-size="{FONT_INFO}" fill="{C_TEXT}" xml:space="preserve">',
    ]
    for i, line in enumerate(info):
        parts.append(f'<tspan x="{info_x:.1f}" y="{info_y0 + (i + 1) * LINE_INFO:.1f}">{line}</tspan>')
    parts.append("</text></svg>")
    (ROOT / "neofetch.svg").write_text("\n".join(parts))
    print(f"neofetch.svg written ({width}x{height}, {len(dots)} dots)")


if __name__ == "__main__":
    render(mock_stats() if os.environ.get("MOCK") else fetch_stats())
