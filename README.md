# StreamHub news feed

Temporary host for the StreamHub News feed until the StreamHub backend serves it.

A GitHub Actions workflow runs every 15 minutes: `build_feed.py` fetches the publishers' RSS feeds and
YouTube channel feeds (`server.py`), keeps headlines, excerpts of at most 160 characters and links, groups the
same story from several publishers, and publishes the result with GitHub Pages.

Headline + source + link-out only. No article bodies are stored or served.

## Two APIs, same data

**v1: raw data** (unchanged, still published for older app builds)

    https://sangam-sudo.github.io/streamhub-news-feed/api/feed.json

**v2: ready to draw** (`build_v2.py`). Tabs, filter chips, sections, card styles and paging are decided here,
so the apps only draw what they get. Start at:

    https://sangam-sudo.github.io/streamhub-news-feed/api/v2/tabs.json

| File | What it is |
|---|---|
| `api/v2/tabs.json` | The tab bar (id, title, url of each tab) and the URL of the main Home "News" row |
| `api/v2/home-row.json` | The News row on the app's main Home page (up to 10 stories) |
| `api/v2/<tab>/<filter>/<page>.json` | One page of a tab: `filters` (chips, each with its own `url`), `sections` to draw in order, `next_url` |

Section types: `catch_up`, `story_carousel`, `articles`, `video_row`, `video_cards`. Each article says how to
draw it (`layout`: `lead`, `big` or `row`) and carries its source; story articles also carry the other
publishers' versions. URLs in responses are relative to the site root, so a backend can later return absolute
URLs without app changes. See `news-ios-implementation.md` in the app workspace for the full contract.

## Run locally

- `python3 build_feed.py`: scrape and write `public/api/feed.json` and `public/api/v2/`.
- `python3 build_v2.py public/api/feed.json`: rebuild only v2 from an existing `feed.json` (no scraping).
- `python3 server.py`: the old local dev server (v1 only).
