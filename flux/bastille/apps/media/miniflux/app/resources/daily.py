"""serve one private atom feed through miniflux's opt-in application proxy."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from html import escape
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import logging
import random
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

URL = "http://home-ops-daily.invalid/feed.atom"
DAY = timedelta(days=1)
SITE = "https://github.com/topics/k8s-at-home"
TOPICS = (
    "audiobookshelf", "authelia", "cilium", "envoy", "flux", "grafana", "immich", "kanidm", "kopiur",
    "miniflux", "openbao", "pocket id", "rook", "talos", "victoriametrics", "volsync",
)
NOISE = re.compile(
    r"\b(?:renovate|dependabot|deps|bump|bot|digest|monorepo|pinning)\b|"
    r"\bupdate config\b|^(?:build|ci|docs|style|test|merge|release)\b|"
    r"\b(?:update|upgrade|pin|refresh)\b.*(?:\d+\.\d+|sha256|image|chart|version| to v?\d)|"
    r"\d+\s*(?:→|->)\s*v?\d+|^chore\((?:container|helm|images?)\)",
    re.I,
)
DECISION = re.compile(
    r"\b(?:migrate|replace|switch|move|retire|remove|drop|restore|recover|roll back|"
    r"revert|isolate|restrict|deploy|enable|disable|split|adopt|rotate|enforce)\b", re.I,
)


def github(path, **params):
    request = Request(
        f"https://api.github.com/{path}?{urlencode(params)}",
        headers={"User-Agent": "home-ops-daily"},
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response), int(response.headers.get("X-RateLimit-Remaining", "60"))


def repositories(end):
    start = end - 7 * DAY
    query = f"topic:k8s-at-home,kubesearch archived:false fork:false pushed:>={start.date()}"
    results, _ = github("search/repositories", q=query, sort="stars", per_page=100)
    names = [r["full_name"] for r in results["items"] if not r["private"]]
    if results["incomplete_results"] or not names:
        raise ValueError("incomplete github search")
    # leave headroom under github's shared unauthenticated hourly limit.
    tail = names[25:]
    random.Random(end.date().isoformat()).shuffle(tail)
    return names[:25] + tail[:15]


@dataclass
class Sample:
    remaining: list
    rows: list = field(default_factory=list)
    count: int = 0
    capped: int = 0

    def collect(self, end):
        while self.remaining:
            repo = self.remaining[0]
            try:
                commits, quota = github(
                    f"repos/{repo}/commits", since=(end - 7 * DAY).isoformat(),
                    until=end.isoformat(), per_page=100,
                )
            except HTTPError as error:
                if error.code not in (404, 409):
                    raise
                self.remaining.pop(0)
                continue
            for item in commits:
                if len(item["parents"]) > 1 or (item["author"] or {}).get("type") == "Bot":
                    continue
                commit = item["commit"]
                date = datetime.fromisoformat(commit["committer"]["date"])
                subject = commit["message"].partition("\n")[0][:512]
                self.rows.append((date, repo, item["sha"], subject))
            self.count += 1
            self.capped += len(commits) == 100
            self.remaining.pop(0)
            if quota <= 10:
                break
        if not self.count:
            raise ValueError("no readable repositories")


def digest(end, rows, count, capped):
    topics = defaultdict(dict)
    today = defaultdict(dict)
    seen = set()
    for date, repo, sha, subject in sorted(rows, reverse=True):
        if not end - 7 * DAY <= date < end or sha in seen or NOISE.search(subject):
            continue
        seen.add(sha)
        text = re.sub(r"^(?:feat|fix|refactor|chore|perf)(?:\(([^)]+)\))?!?:\s*",
                      lambda m: f"{m[1]} — " if m[1] else "", subject, flags=re.I)
        text = re.sub(r"\s*\(#\d+\)$", "", text.strip())
        text = "".join(c for c in text if c.isprintable())[:160]
        if len(text) < 14:
            continue
        link = f"https://github.com/{repo}/commit/{sha}"
        recent = date >= end - DAY
        matches = [t for t in TOPICS if re.search(rf"\b{t}\b", subject, re.I)]
        owner = repo.split("/")[0]
        for topic in matches:
            topics[topic].setdefault(owner, (recent, link))
        if recent:
            rollback = bool(re.search(r"\b(?:roll back|rollback|revert)\b", text, re.I))
            score = 3 * rollback + 3 * bool(DECISION.search(text)) + bool(matches)
            score += 4 * bool(re.search(r"\b(?:verify|snapshot|back up|backup|ingress|egress)\b", text, re.I))
            today[repo].setdefault(text, (score, link))

    parts = []
    trends = []
    for topic, peers in sorted(topics.items(), key=lambda item: -len(item[1])):
        if len(peers) < 3 or not any(recent for recent, _ in peers.values()):
            continue
        examples = [f'<a href="{url}">{owner}</a>' for owner, (_, url) in peers.items()]
        trends.append(f"<li>{topic} · {len(peers)} owners including {', '.join(examples[:3])}</li>")
    if trends:
        parts.extend(["<h3>this week across peers</h3><ul>", *trends[:4], "</ul>"])

    parts.append("<h3>new today</h3>")
    ranked = {}
    for repo, items in today.items():
        ranked[repo] = sorted(items.items(), key=lambda item: -item[1][0])[:3]

    def priority(repo):
        scores = [score for _, (score, _) in ranked[repo]]
        return max(scores) * 2 + sum(scores)

    for repo in sorted(ranked, key=priority, reverse=True)[:6]:
        parts.append(f'<p><strong><a href="https://github.com/{repo}">{repo}</a></strong></p><ul>')
        for text, (_, link) in ranked[repo]:
            parts.append(f'<li><a href="{link}">{escape(text)}</a></li>')
        parts.append("</ul>")
    if not ranked:
        parts.append("<p>no changes passed the filters today.</p>")
    parts.append(f"<p>24 hours ending {end:%Y-%m-%d %H:%M} utc · sampled {count}"
                 f" of up to 40 repositories · {capped} reached the 100-commit limit</p>")
    return "".join(parts)


def atom(end, issues):
    root = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
    stamp = end.isoformat()
    ET.SubElement(root, "id").text = URL
    ET.SubElement(root, "title").text = "home-ops daily"
    ET.SubElement(root, "updated").text = stamp
    ET.SubElement(root, "link", href=URL, rel="self")
    ET.SubElement(root, "link", href=SITE)
    ET.SubElement(ET.SubElement(root, "author"), "name").text = "home-ops daily"
    for date, body in sorted(issues.items(), reverse=True):
        entry = ET.SubElement(root, "entry")
        ET.SubElement(entry, "id").text = f"{URL}#{date.date()}"
        ET.SubElement(entry, "title").text = f"home-ops daily · {date.date()}"
        ET.SubElement(entry, "updated").text = date.isoformat()
        ET.SubElement(entry, "link", href=f"{SITE}?o=desc&s=updated#{date.date()}")
        ET.SubElement(entry, "content", type="html").text = body
    return ET.tostring(root, "utf-8", xml_declaration=True)


class Feed(BaseHTTPRequestHandler):
    content = None
    timeout = 5

    def do_GET(self):
        # accept only this absolute proxy request. never dial a client-supplied url.
        if self.path != URL:
            self.send_error(404)
            return
        data = self.content
        if not data:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/atom+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def cutoff(now):
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
    return noon if now >= noon else noon - DAY


def refresh(latest, issues, pending):
    for cache in (issues, pending):
        for date in list(cache):
            if date <= latest - 7 * DAY:
                del cache[date]

    # start today's issue first. rotate unfinished samples on hourly retries.
    if latest not in issues and latest not in pending:
        end = latest
    elif pending:
        end = next(iter(pending))
    else:
        return
    sample = pending.pop(end, None)
    pending[end] = sample
    if sample is None or not sample.remaining:
        sample = pending[end] = Sample(repositories(end))
    previous = sample.count
    try:
        sample.collect(end)
    finally:
        if sample.count > previous:
            issues[end] = digest(end, sample.rows, sample.count, sample.capped)
            Feed.content = atom(max(issues), issues)
            print(f"published {end.date()} (sample size {sample.count})", flush=True)
    if not sample.remaining:
        del pending[end]


def serve():
    server = HTTPServer(("127.0.0.1", 8282), Feed)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    issues = {}
    pending = {}
    while True:
        latest = cutoff(datetime.now(UTC))
        try:
            refresh(latest, issues, pending)
        except (OSError, HTTPException, ValueError, KeyError) as error:
            logging.error("github collection failed: %s", error)
        until_noon = (latest + DAY - datetime.now(UTC)).total_seconds()
        time.sleep(max(1, min(3600, until_noon) if pending else until_noon))


if __name__ == "__main__":
    serve()
