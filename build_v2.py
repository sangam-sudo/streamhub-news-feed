"""News API v2: everything the app shows, already laid out, as static JSON files for GitHub Pages.

v1 (api/feed.json) is raw data and every app works out tabs, sections and filters itself.
v2 does that work here, so the app only draws what it gets:

  api/v2/tabs.json                     the tab bar, and where the main Home "News" row lives
  api/v2/home-row.json                 the News row on the app's main Home page
  api/v2/<tab>/<filter>/<page>.json    one page of a tab: filter chips + sections to draw in order

Each page links to its filters and the next page by URL (relative to the site root), so the app
never builds a URL itself. The rules match the Android app's v1 behaviour exactly.
"""
import json
import re
import shutil
from pathlib import Path

PAGE_SIZE = 20
BIG_EVERY = 3            # every 3rd article with a photo is shown big (16:9)
EXCERPT_LENGTH = 160
CATCH_UP_SIZE = 10
HOME_ROW_SIZE = 10

NE, EN, WORLD = "ne", "en", "world"
TABS = [  # id, title, kind
    ("home", "Home", "home"),
    ("top", "Top stories", "top"),
    ("video", "Video", "video"),
    (NE, "नेपाली", "articles"),
    (EN, "English", "articles"),
    (WORLD, "World", "articles"),
]
GROUP_TITLES = {NE: "नेपाली", EN: "English", WORLD: "World"}
ALL = "all"


def url(tab, filter_id=ALL, page=1):
    return f"api/v2/{tab}/{filter_id}/{page}.json"


def safe_id(value):
    return re.sub(r"[^A-Za-z0-9_-]", "_", value)


class Feed:
    """v1 data plus the same lookups the app used to do."""

    def __init__(self, data):
        self.data = data
        self.sources = {s["id"]: s for s in data["sources"]}
        self.channels = {c["id"]: c for c in data["channels"]}
        self.items = data["items"]
        self.by_id = {i["id"]: i for i in self.items}
        self.videos = data["videos"]

    def group_of(self, item):
        return (self.sources.get(item["src"]) or {}).get("group")

    def stories(self):
        out = []
        for cluster in self.data["clusters"]:
            members = [self.by_id[i] for i in cluster["items"] if i in self.by_id]
            if not members:
                continue
            lead = next((m for m in members if m.get("img")), members[0])
            others = [m for m in members if m["id"] != lead["id"]]
            out.append({"lead": lead, "others": others, "count": max(cluster["sources"], len(members))})
        return out

    def articles(self, group=None, source_id=None):
        return [i for i in self.items
                if (group is None or self.group_of(i) == group) and (source_id is None or i["src"] == source_id)]

    def video_list(self, filter_id=None, shorts=False):
        def matches(v):
            channel = self.channels.get(v["ch"]) or {}
            return filter_id is None or v["ch"] == filter_id or channel.get("group") == filter_id
        return [v for v in self.videos if v["short"] == shorts and matches(v)]

    def working_sources(self, group):
        return [s for s in self.data["sources"] if s.get("group") == group and s.get("ok")]

    def channels_with_videos(self):
        with_videos = {v["ch"] for v in self.videos if not v["short"]}
        return [c for c in self.data["channels"] if c["id"] in with_videos]

    # ---- output objects ----

    def source_json(self, item):
        s = self.sources.get(item["src"]) or {"id": item["src"], "name": item["src"]}
        return {"id": s["id"], "name": s["name"], "color": s.get("color")}

    def article_json(self, item, layout="row", story=None):
        excerpt = (item.get("excerpt") or "")[:EXCERPT_LENGTH]
        out = {
            "id": item["id"],
            "title": item["title"],
            "excerpt": excerpt or None,
            "url": item["url"],
            "image": item.get("img") or None,
            "published": item.get("published"),
            "lang": item.get("lang"),
            "section": GROUP_TITLES.get(self.group_of(item)),
            "source": self.source_json(item),
            "layout": layout,
        }
        if story is not None:
            others = sorted(story["others"], key=lambda i: i.get("published") or "", reverse=True)
            members = [story["lead"]] + story["others"]
            out["story"] = {
                "source_count": story["count"],
                "article_count": len(members),
                "updated": max((m.get("published") or "" for m in members), default="") or None,
                "others": [self.article_json(o) for o in others],
            }
        return out

    def video_json(self, video):
        c = self.channels.get(video["ch"]) or {"id": video["ch"], "name": video["ch"]}
        return {
            "id": video["id"],
            "title": video["title"],
            "published": video.get("published"),
            "is_short": video["short"],
            "thumb": video.get("thumb"),
            "views": video.get("views"),
            "url": video.get("url"),
            "lang": video.get("lang"),
            "channel": {"id": c["id"], "name": c["name"], "color": c.get("color")},
        }


class Layout:
    """Lead / big / row for each article, counted down the whole list (across sections and pages)."""

    def __init__(self):
        self.since_big = 0

    def lead(self):
        self.since_big = 0
        return "lead"

    def next(self, item):
        if self.since_big >= BIG_EVERY - 1 and item.get("img"):
            self.since_big = 0
            return "big"
        self.since_big += 1
        return "row"


def section(type_, title=None, more_tab=None, **content):
    out = {"type": type_, "title": title}
    if more_tab:
        out["more"] = {"title": "More ›", "tab": more_tab}
    out.update(content)
    return out


def home_sections(feed):
    sections, used, layout = [], set(), Layout()

    def take(items, count):
        picked = [i for i in items if i["id"] not in used][:count]
        used.update(i["id"] for i in picked)
        return picked

    def articles(title, items, more_tab=None):
        if items:
            sections.append(section("articles", title, more_tab,
                                    articles=[feed.article_json(i, layout.next(i)) for i in items]))

    def videos(title, items, shorts):
        if items:
            sections.append(section("video_row", title, shorts=shorts, videos=[feed.video_json(v) for v in items]))

    stories = feed.stories()
    seen, catch_up = set(), []
    for item in [s["lead"] for s in stories] + feed.items:
        if item.get("img") and item["id"] not in seen:
            seen.add(item["id"])
            catch_up.append(item)
    if catch_up:
        sections.append(section("catch_up", "Catch up", action={"title": "Flip through ›"},
                                articles=[feed.article_json(i) for i in catch_up[:CATCH_UP_SIZE]]))
    if stories:
        sections.append(section("story_carousel", "Top stories", "top",
                                articles=[feed.article_json(s["lead"], story=s) for s in stories]))
        used.update(m["id"] for s in stories for m in [s["lead"]] + s["others"])

    articles("Latest", take([i for i in feed.items if feed.group_of(i) != WORLD], 5))
    videos("Shorts", feed.video_list(shorts=True)[:15], shorts=True)
    videos("Watch", feed.video_list(NE)[:8], shorts=False)
    articles("नेपाली", take(feed.articles(NE), 4), NE)
    articles("English", take(feed.articles(EN), 4), EN)
    articles("World", take(feed.articles(WORLD), 3), WORLD)
    world_videos = [v for v in feed.video_list() if (feed.channels.get(v["ch"]) or {}).get("group") != NE][:8]
    videos("World video", world_videos, shorts=False)
    articles("More headlines", take(feed.items, 8))
    return sections


def top_sections(feed):
    layout = Layout()
    rows = [feed.article_json(s["lead"], layout.lead() if n == 0 else layout.next(s["lead"]), story=s)
            for n, s in enumerate(feed.stories())]
    return [section("articles", articles=rows)] if rows else []


def pages(items, to_json):
    """Splits a list into pages of PAGE_SIZE; always at least one (possibly empty) page."""
    chunks = [items[i:i + PAGE_SIZE] for i in range(0, len(items), PAGE_SIZE)] or [[]]
    return [[to_json(x) for x in chunk] for chunk in chunks]


def page_json(tab, filter_id, page, total, filters, sections):
    return {
        "tab": tab,
        "filter": filter_id,
        "page": page,
        "total_pages": total,
        "next_url": url(tab, filter_id, page + 1) if page < total else None,
        "filters": filters,
        "sections": sections,
    }


def filter_list(tab, options, selected):
    return [{"id": fid, "title": title, "url": url(tab, fid), "selected": fid == selected}
            for fid, title in options]


def article_tab(feed, tab, group):
    options = [(ALL, "All")] + [(safe_id(s["id"]), s["name"]) for s in feed.working_sources(group)]
    source_of = {safe_id(s["id"]): s["id"] for s in feed.working_sources(group)}
    for fid, _ in options:
        items = feed.articles(group, source_of.get(fid))
        layout = Layout()
        layouts = [layout.lead() if n == 0 else layout.next(i) for n, i in enumerate(items)]
        laid_out = list(zip(items, layouts))
        chunks = pages(laid_out, lambda pair: feed.article_json(pair[0], pair[1]))
        filters = filter_list(tab, options, fid)
        for n, chunk in enumerate(chunks, start=1):
            sections = [section("articles", articles=chunk)] if chunk else []
            yield url(tab, fid, n), page_json(tab, fid, n, len(chunks), filters, sections)


def video_tab(feed, tab):
    groups = [(ALL, "All"), (NE, GROUP_TITLES[NE]), (EN, GROUP_TITLES[EN]), (WORLD, GROUP_TITLES[WORLD])]
    channels = [(safe_id(c["id"]), c["name"]) for c in feed.channels_with_videos()]
    channel_of = {safe_id(c["id"]): c["id"] for c in feed.channels_with_videos()}
    options = groups + channels
    for fid, _ in options:
        source_filter = None if fid == ALL else channel_of.get(fid, fid)
        chunks = pages(feed.video_list(source_filter), feed.video_json)
        filters = filter_list(tab, options, fid)
        is_group = fid in dict(groups)
        shorts = feed.video_list(source_filter, shorts=True)[:15] if is_group else []
        for n, chunk in enumerate(chunks, start=1):
            sections = []
            if n == 1 and shorts:
                sections.append(section("video_row", "Shorts", shorts=True, videos=[feed.video_json(v) for v in shorts]))
            if chunk:
                sections.append(section("video_cards", "Video" if n == 1 and shorts else None, videos=chunk))
            yield url(tab, fid, n), page_json(tab, fid, n, len(chunks), filters, sections)


def home_row(feed):
    stories = feed.stories()
    used = {m["id"] for s in stories for m in [s["lead"]] + s["others"]}
    latest = [{"lead": i, "others": [], "count": 1} for i in feed.items
              if i["id"] not in used and feed.group_of(i) != WORLD]
    picked = (stories + latest)[:HOME_ROW_SIZE]
    return {
        "title": "News",
        "all_title": "All news",
        "articles": [feed.article_json(s["lead"], story=s) for s in picked],
    }


def build(data):
    """Returns {path: json} for every v2 file."""
    feed = Feed(data)
    files = {}
    tabs = []
    for tab_id, title, kind in TABS:
        tabs.append({"id": tab_id, "title": title, "url": url(tab_id)})
        if kind == "home":
            files[url(tab_id)] = page_json(tab_id, ALL, 1, 1, [], home_sections(feed))
        elif kind == "top":
            files[url(tab_id)] = page_json(tab_id, ALL, 1, 1, [], top_sections(feed))
        elif kind == "video":
            files.update(video_tab(feed, tab_id))
        else:
            files.update(article_tab(feed, tab_id, tab_id))
    files["api/v2/tabs.json"] = {
        "version": 2,
        "updated_at": data["fetched_at"],
        "tabs": tabs,
        "home_row": {"title": "News", "url": "api/v2/home-row.json"},
    }
    files["api/v2/home-row.json"] = home_row(feed)
    return files


def write(data, public_dir):
    out = Path(public_dir)
    v2 = out / "api" / "v2"
    if v2.exists():
        shutil.rmtree(v2)  # drop pages of filters that no longer exist
    files = build(data)
    for path, content in files.items():
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return len(files)


if __name__ == "__main__":
    import sys
    # python build_v2.py <feed.json> [public dir]: rebuild v2 from an existing v1 file, no scraping.
    source = Path(sys.argv[1])
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent / "public"
    count = write(json.loads(source.read_text(encoding="utf-8")), target)
    print(f"{count} v2 files -> {target / 'api' / 'v2'}")
