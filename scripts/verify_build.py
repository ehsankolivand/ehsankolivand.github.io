#!/usr/bin/env python3
"""Definition-of-Done verifier for the generated site.

Asserts the success criteria on the built _site/: content + SEO in static HTML, single
<h1>, valid JSON-LD, complete index links + sitemap, no template tokens, and the
portfolio index.html byte-identical to the repo copy OUTSIDE the managed "Field notes"
region (the <!--LATEST-NOTES:*--> markers, which the build regenerates from the latest
posts). Exit non-zero on any failure.
"""
from __future__ import annotations
import argparse
import base64
import datetime as dt
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blog import config, content, markdown_render  # noqa: E402

_LINK_SLUG_RE = re.compile(r'href="/blog/([^"/]+)/"')  # captures <slug> from /blog/<slug>/ links


def _template_token_names() -> set:
    """Names of the `{{TOKEN}}` slots that actually appear in the design templates/partials.

    These are the ONLY tokens the build substitutes, so they are the only ones whose survival in
    a built page is a real "unfilled slot" defect. Author body text such as `{{user}}`, `{{count}}`,
    or `{{ctx.value}}` (Handlebars/Mustache/Angular interpolation — realistic on a dev-tooling blog)
    is intentionally preserved verbatim by the renderer's single-pass substitution (sub_tokens) and
    is NOT in this set, so it no longer trips a false "unresolved template tokens" failure (BUG-011)."""
    names: set = set()
    tdir = config.TEMPLATES_DIR
    if tdir.exists():
        for f in sorted(tdir.rglob("*.html")):
            names.update(re.findall(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}", f.read_text(encoding="utf-8")))
    return names


# A built page must contain NONE of the design's own template-slot tokens (an unfilled slot is a
# DoD failure) and none of the bundle's `<sc-if>`/`<sc-for>` runtime directives. Scoping the scan
# to the real slot vocabulary lets legitimate author `{{interpolation}}` content render without
# a false positive, while a genuinely-forgotten slot like `{{TITLE}}` still fails (BUG-011).
_TEMPLATE_TOKENS = _template_token_names()
TOKEN_RE = re.compile(
    (r"\{\{(?:" + "|".join(re.escape(n) for n in sorted(_TEMPLATE_TOKENS)) + r")\}\}|"
     if _TEMPLATE_TOKENS else "")
    + r"<sc-(?:if|for)\b")


def _all_jsonld(h):
    """All JSON-LD objects on a page, flattening any @graph. Returns None on a parse error."""
    out = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if isinstance(obj, dict) and "@graph" in obj:
            out.extend(obj["@graph"])
        elif isinstance(obj, list):
            out.extend(obj)
        else:
            out.append(obj)
    return out


def _portfolio_identity(repo_index_text):
    """Parse the portfolio's canonical Person + WebSite from index.html JSON-LD.
    Returns (person_dict|None, website_dict|None). Used to assert the blog's grounded identity
    EQUALS the portfolio's (no fabrication, no drift) — feature 003."""
    objs = _all_jsonld(repo_index_text)
    if not objs:
        return None, None
    person = next((o for o in objs if o.get("@type") == "Person"), None)
    website = next((o for o in objs if o.get("@type") == "WebSite"), None)
    return person, website


def _unicode_ranges(zone_text):
    """Parse all `unicode-range:` declarations in a font-zone CSS string into a set of (lo,hi)
    codepoint intervals. Single codepoints become (cp,cp). Used by the font-fidelity proof."""
    ranges = set()
    for ur in re.findall(r"unicode-range:\s*([^;]+);", zone_text):
        for tok in ur.split(","):
            m = re.match(r"[Uu]\+([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]+))?$", tok.strip())
            if not m:
                continue
            lo = int(m.group(1), 16)
            hi = int(m.group(2), 16) if m.group(2) else lo
            ranges.add((lo, hi))
    return ranges


def _covered(ranges, cp):
    return any(lo <= cp <= hi for lo, hi in ranges)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site")
    ap.add_argument("--repo-root", default=str(config.REPO_ROOT))
    ap.add_argument("--base-url", default=config.DEFAULT_BASE_URL)
    args = ap.parse_args(argv)

    out = Path(args.out).resolve()
    repo = Path(args.repo_root).resolve()
    errors: list[str] = []
    checks = 0

    def ok(cond, msg):
        nonlocal checks
        checks += 1
        if not cond:
            errors.append(msg)

    cats = content.load_categories(config.CONTENT_DIR / "categories.yml")
    posts = content.load_posts(config.CONTENT_DIR, cats, args.base_url, include_drafts=False)
    cat_labels = {c.name: c.label for c in cats}

    # ---- per-post checks ----
    for p in posts:
        page = out / "blog" / p.slug / "index.html"
        ok(page.exists(), f"missing post page: {page}")
        if not page.exists():
            continue
        h = page.read_text(encoding="utf-8")
        ok(h.count("<h1") == 1, f"{p.slug}: expected exactly one <h1> (found {h.count('<h1')})")
        ok(p.title.split(" — ")[0][:24] in h or _esc_in(p.title, h), f"{p.slug}: title not in page")
        ok("<title>" in h, f"{p.slug}: missing <title>")
        ok('name="description"' in h, f"{p.slug}: missing meta description")
        ok('rel="canonical"' in h and p.slug + "/" in h, f"{p.slug}: missing/incorrect canonical")
        ok('property="og:title"' in h and 'property="og:url"' in h and 'property="og:image"' in h,
           f"{p.slug}: missing Open Graph tags")
        ok('name="twitter:card"' in h, f"{p.slug}: missing Twitter card")
        ok(cat_labels[p.category] in h, f"{p.slug}: category chip label missing")
        ok(p.display_date() in h, f"{p.slug}: date missing")
        ok(p.read_time in h, f"{p.slug}: read time missing")
        ok(not TOKEN_RE.search(h), f"{p.slug}: unresolved template tokens present")
        # JSON-LD parses and is a BlogPosting with required fields
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)
        ok(bool(m), f"{p.slug}: no JSON-LD")
        if m:
            try:
                obj = json.loads(m.group(1))
                ok(obj.get("@type") == "BlogPosting", f"{p.slug}: JSON-LD @type != BlogPosting")
                for fld in ("headline", "author", "datePublished", "articleSection"):
                    ok(bool(obj.get(fld)), f"{p.slug}: JSON-LD missing {fld}")
            except json.JSONDecodeError as e:
                ok(False, f"{p.slug}: JSON-LD invalid: {e}")
        # rendered body content present, scoped to the body container so the dek <p>
        # can't satisfy it. (005: body block partials no longer carry data-reveal — the
        # per-element reveal was shed as a slop tell — so detect a real body block element.)
        mbody = re.search(r"<!-- body blocks -->(.*?)<!-- end / signature -->", h, re.S)
        ok(bool(mbody) and bool(re.search(r"<(?:p|h2|h3|h4|pre|ul|ol|blockquote|figure|table|aside)[ >]", mbody.group(1))),
           f"{p.slug}: no rendered body content in the body container")
        # related "more notes" resolve to real anchors when declared
        if p.related:
            for r in p.related:
                ok(f'href="/blog/{r.slug}/"' in h, f"{p.slug}: more-notes link to {r.slug} missing")

        # ---- feature 002: enriched per-page SEO/GEO ----
        canon = config.abs_url(args.base_url, p.url)
        ok(f'rel="canonical" href="{canon}"' in h, f"{p.slug}: canonical not exact ({canon})")
        ok('property="og:image:width"' in h and 'property="og:image:height"' in h
           and 'property="og:image:alt"' in h, f"{p.slug}: incomplete og:image metadata")
        ok('name="twitter:image:alt"' in h, f"{p.slug}: missing twitter:image:alt")
        ok(f'<time datetime="{p.date.isoformat()}"' in h,
           f"{p.slug}: missing/incorrect <time datetime> (expected {p.date.isoformat()})")
        ok('type="application/atom+xml"' in h, f"{p.slug}: missing Atom feed autodiscovery link")
        objs = _all_jsonld(h)
        ok(objs is not None, f"{p.slug}: a JSON-LD block failed to parse")
        if objs:
            bp = next((o for o in objs if o.get("@type") == "BlogPosting"), None)
            ok(bp is not None, f"{p.slug}: no BlogPosting JSON-LD")
            if bp:
                for key, day in (("datePublished", p.date), ("dateModified", p.updated)):
                    try:
                        stamp = dt.datetime.fromisoformat(bp.get(key, ""))
                    except (TypeError, ValueError):
                        stamp = None
                    ok(stamp is not None and stamp.tzinfo is not None and stamp.date() == day,
                       f"{p.slug}: incorrect or incomplete {key}")
                ok(isinstance(bp.get("wordCount"), int) and bp["wordCount"] > 0,
                   f"{p.slug}: BlogPosting wordCount missing/zero")
                ok(bp.get("url") == canon, f"{p.slug}: BlogPosting url != canonical")
                ok(isinstance(bp.get("author"), dict) and bp["author"].get("@id") == config.PERSON_ID,
                   f"{p.slug}: BlogPosting author.@id != PERSON_ID (identity not unified)")
                ok(bp.get("inLanguage") == config.LOCALE, f"{p.slug}: BlogPosting inLanguage missing")
                # feature 003: grounded Android-engineer positioning on every post (read in isolation)
                auth = bp.get("author") if isinstance(bp.get("author"), dict) else {}
                ok(auth.get("jobTitle") == config.AUTHOR_ROLE,
                   f"{p.slug}: author.jobTitle != '{config.AUTHOR_ROLE}' (positioning signal missing)")
                ok(auth.get("knowsAbout") == list(config.AUTHOR_KNOWS_ABOUT),
                   f"{p.slug}: author.knowsAbout != grounded AUTHOR_KNOWS_ABOUT (positioning)")
            bc = next((o for o in objs if o.get("@type") == "BreadcrumbList"), None)
            ok(bc is not None, f"{p.slug}: no BreadcrumbList JSON-LD")
            if bc:
                items = bc.get("itemListElement", [])
                ok(len(items) == 3, f"{p.slug}: breadcrumb should have 3 items (got {len(items)})")
                ok(bool(items) and items[-1].get("item") == canon,
                   f"{p.slug}: breadcrumb does not end at the post canonical")
        # image-cover posts must carry intrinsic dimensions (no CLS); code covers have no <img>
        if p.cover.kind == "image":
            ok("width=" in h and "height=" in h, f"{p.slug}: image cover missing intrinsic dimensions")

        # ---- feature 003: author/locale consistency (carried-over fix #3, FR-013-class) ----
        ok(f'name="author" content="{html.escape(config.AUTHOR_NAME, quote=True)}"' in h,
           f"{p.slug}: <meta name=author> missing or != AUTHOR_NAME")
        ok(f'property="og:locale" content="{config.OG_LOCALE}"' in h,
           f"{p.slug}: og:locale missing or != OG_LOCALE")

        # ---- feature 003: per-post tag -> keyword + article:tag presence (carried-over fix #3) ----
        if p.tags:
            mk = re.search(r'name="keywords" content="([^"]*)"', h)
            ok(bool(mk), f"{p.slug}: tagged post missing meta keywords")
            if mk:
                kw = html.unescape(mk.group(1))
                for t in p.tags:
                    ok(t in kw, f"{p.slug}: tag '{t}' missing from meta keywords")
            for t in p.tags:
                ok(f'property="article:tag" content="{html.escape(t, quote=True)}"' in h,
                   f"{p.slug}: missing article:tag for '{t}'")
            mbp = re.search(r'<script type="application/ld\+json">(.*?)</script>', h, re.S)
            if mbp:
                try:
                    kwj = json.loads(mbp.group(1)).get("keywords", "")
                    for t in p.tags:
                        ok(t in kwj, f"{p.slug}: tag '{t}' missing from BlogPosting.keywords")
                except json.JSONDecodeError:
                    pass

        # ---- feature 003: deterministic, unique, present heading anchors (FR-009..011) ----
        body_html = mbody.group(1) if mbody else h
        heads = re.findall(r'<(h[234])\s+id="([^"]*)"[^>]*>(.*?)</\1>', body_html, re.S)
        hids = [hid for _t, hid, _txt in heads]
        top_level = [hid for level, hid, _ in heads if level == "h2"]
        if len(top_level) >= 3:
            toc = re.search(r'<nav aria-label="In this article">(.*?)</nav>', h, re.S)
            ok(bool(toc) and re.findall(r'href="#([^"]+)"', toc[1]) == top_level,
               f"{p.slug}: contents must link to the visible sections in order")
        ok(all(hid.strip() for hid in hids), f"{p.slug}: a body heading has an empty id")
        ok(len(hids) == len(set(hids)),
           f"{p.slug}: duplicate heading anchor id(s): {sorted({x for x in hids if hids.count(x) > 1})}")
        for _t, hid, txt in heads:
            vis = html.unescape(re.sub(r"<[^>]+>", "", txt)).strip()
            base = markdown_render.heading_slug(vis)
            if base:
                ok(hid == base or hid.startswith(base + "-"),
                   f"{p.slug}: heading id '{hid}' not deterministically derived from '{vis[:40]}'")
            else:
                ok(hid.startswith("section-"),
                   f"{p.slug}: empty-slug heading id '{hid}' is not a stable section-<n> fallback")
        ok("<h1" not in body_html, f"{p.slug}: an <h1> appears inside the body (only the title may be h1)")

    # ---- index ----
    idx = out / "blog" / "index.html"
    ok(idx.exists(), "missing blog index")
    if idx.exists():
        hi = idx.read_text(encoding="utf-8")
        ok(hi.count("<h1") == 1, f"index: expected one <h1> (found {hi.count('<h1')})")
        ok(not TOKEN_RE.search(hi), "index: unresolved template tokens present")
        for p in posts:
            ok(f'href="/blog/{p.slug}/"' in hi, f"index: missing crawlable link to {p.slug}")
        for c in cats:
            ok(f'data-cat="{c.name}"' in hi, f"index: missing category nav entry {c.name}")
        # ---- feature 002: index structured-data graph identity ----
        iobjs = _all_jsonld(hi)
        ok(iobjs is not None, "index: a JSON-LD block failed to parse")
        if iobjs:
            ws = next((o for o in iobjs if o.get("@type") == "WebSite"), None)
            ok(ws is not None and ws.get("@id") == config.WEBSITE_ID,
               "index: WebSite @id != WEBSITE_ID (identity not unified with portfolio)")
            blog = next((o for o in iobjs if o.get("@type") == "Blog"), None)
            ok(blog is not None and isinstance(blog.get("author"), dict)
               and blog["author"].get("@id") == config.PERSON_ID, "index: Blog.author.@id != PERSON_ID")
            # feature 003: index author carries the grounded Android-engineer signals too
            if blog is not None and isinstance(blog.get("author"), dict):
                ba = blog["author"]
                ok(ba.get("jobTitle") == config.AUTHOR_ROLE,
                   "index: Blog.author.jobTitle missing/wrong (positioning)")
                ok(ba.get("knowsAbout") == list(config.AUTHOR_KNOWS_ABOUT),
                   "index: Blog.author.knowsAbout != grounded AUTHOR_KNOWS_ABOUT")
            ok(blog is not None and blog.get("inLanguage") == config.LOCALE,
               "index: Blog.inLanguage != LOCALE")
            ibc = next((o for o in iobjs if o.get("@type") == "BreadcrumbList"), None)
            ok(ibc is not None and len(ibc.get("itemListElement", [])) == 2,
               "index: missing 2-item BreadcrumbList")
        ok("SearchAction" not in hi, "index: SearchAction must be omitted (no search endpoint)")
        # ---- feature 003: index author/locale consistency + empty-category readiness (FR-006/013) ----
        ok(f'name="author" content="{html.escape(config.AUTHOR_NAME, quote=True)}"' in hi,
           "index: <meta name=author> missing or != AUTHOR_NAME")
        ok(f'property="og:locale" content="{config.OG_LOCALE}"' in hi, "index: og:locale missing")
        post_cats = {p.category for p in posts}
        for c in cats:
            ok(re.search(r'<a [^>]*data-cat="' + re.escape(c.name) + r'"', hi) is not None,
               f"index: category '{c.name}' nav entry is not a crawlable <a> anchor")
        for name in [c.name for c in cats if c.name not in post_cats]:
            ok(f'data-cat="{name}"' in hi,
               f"index: empty category '{name}' absent from nav (positioning scaffold not ready)")

    # ---- sitemap ----
    sm = out / "sitemap.xml"
    ok(sm.exists(), "missing sitemap.xml")
    if sm.exists():
        hs = sm.read_text(encoding="utf-8")
        # Match complete, namespaced URLs. A substring check for the homepage
        # would pass even if the only entry were a nested article or an image.
        try:
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
                  "i": "http://www.google.com/schemas/sitemap-image/1.1"}
            entries = ET.fromstring(hs).findall("s:url", ns)
            addresses = [el.findtext("s:loc", "", ns) for el in entries]
            expected_urls = [config.abs_url(args.base_url, path)
                             for path in ("/", config.BLOG_PATH, config.GAME_PATH, *(p.url for p in posts))]
            ok(sorted(addresses) == sorted(expected_urls),
               "sitemap: expected each canonical page exactly once")
            game_url = config.abs_url(args.base_url, config.GAME_PATH)
            for entry, loc in zip(entries, addresses):
                if loc == game_url:
                    ok(entry.findtext("s:lastmod", "", ns) == config.GAME_LASTMOD.isoformat(),
                       "sitemap: wrong game release date")
                    ok(entry.findtext("i:image/i:loc", "", ns) == config.abs_url(args.base_url, config.GAME_IMAGE),
                       "sitemap: missing game screenshot")
        except ET.ParseError as exc:
            ok(False, f"sitemap: invalid XML ({exc})")
        for p in posts:
            ok(config.abs_url(args.base_url, p.url) in hs, f"sitemap: {p.slug} missing")
        # ---- feature 002: lastmod correctness ----
        for p in posts:
            loc = config.abs_url(args.base_url, p.url)
            m = re.search(re.escape(f"<loc>{loc}</loc>") + r"\s*<lastmod>([0-9-]+)</lastmod>", hs)
            ok(bool(m) and m.group(1) == p.updated.isoformat(),
               f"sitemap: {p.slug} lastmod != updated ({p.updated.isoformat()})")
        newest = max((p.updated for p in posts), default=None)
        if newest:
            home_loc = config.abs_url(args.base_url, "/")
            mh = re.search(re.escape(f"<loc>{home_loc}</loc>") + r"\s*<lastmod>([0-9-]+)</lastmod>", hs)
            expected = max(config.PORTFOLIO_LASTMOD, newest).isoformat()
            ok(bool(mh) and mh.group(1) == expected,
               f"sitemap: home lastmod != max(portfolio, newest) ({expected})")

    game_path = out / config.GAME_PATH.lstrip("/") / "index.html"
    ok(game_path.is_file(), "RIVET: missing game page")
    ok((out / config.GAME_IMAGE.lstrip("/")).is_file(), "RIVET: missing social preview")
    if game_path.is_file():
        game_html = game_path.read_text(encoding="utf-8")
        canonical = config.abs_url(config.DEFAULT_BASE_URL, config.GAME_PATH)
        ok(game_html.count(f'rel="canonical" href="{canonical}"') == 1, "RIVET: wrong canonical")
        ok(f'property="og:url" content="{canonical}"' in game_html, "RIVET: inconsistent social URL")
        ok(len(re.findall(r"<h1\b", game_html)) == 1, "RIVET: expected a single heading")
        graph = _all_jsonld(game_html) or []
        game = next((node for node in graph if node.get("@type") == "VideoGame"), {})
        ok(game.get("url") == canonical, "RIVET: inconsistent VideoGame identity")
        ok(game.get("author", {}).get("@id") == config.PERSON_ID, "RIVET: missing author link")
        ok(game.get("dateModified") == config.GAME_LASTMOD.isoformat(), "RIVET: stale sitemap date")
        ok(f'href="{config.GAME_PATH}"' in (out / "index.html").read_text(encoding="utf-8"),
           "RIVET: portfolio must link to the game")

    # ---- feature 002: Atom feed ----
    feed_path = out / "blog" / "feed.xml"
    ok(feed_path.exists(), "missing blog/feed.xml")
    if feed_path.exists():
        try:
            froot = ET.parse(feed_path).getroot()
            ns = {"a": "http://www.w3.org/2005/Atom"}
            fid, ftitle, fupd = (froot.find("a:id", ns), froot.find("a:title", ns),
                                 froot.find("a:updated", ns))
            ok(fid is not None and ftitle is not None and fupd is not None,
               "feed: missing required feed-level id/title/updated")
            entries = froot.findall("a:entry", ns)
            ok(len(entries) == len(posts), f"feed: {len(entries)} entries != {len(posts)} posts")
            entry_ids = {e.find("a:id", ns).text for e in entries if e.find("a:id", ns) is not None}
            for p in posts:
                # feed entry id == the post canonical (honors a frontmatter override), matching
                # og:url / JSON-LD url (BUG-010); equals abs_url(base_url, p.url) with no override.
                ok(p.canonical in entry_ids, f"feed: missing entry id for {p.slug}")
            newest = max((p.updated for p in posts), default=None)
            if newest and fupd is not None:
                ok(fupd.text == newest.isoformat() + "T00:00:00Z",
                   "feed: feed-level updated != max(post updated)")
        except ET.ParseError as e:
            ok(False, f"feed: not well-formed XML: {e}")

    # ---- feature 002: generated llms.txt ----
    llms_path = out / "llms.txt"
    ok(llms_path.exists(), "missing generated llms.txt")
    if llms_path.exists():
        lt = llms_path.read_text(encoding="utf-8")
        first_line = lt.splitlines()[0] if lt.splitlines() else ""
        ok(config.AUTHOR_NAME in first_line, "llms.txt: missing author H1 from the base")
        if posts:
            ok("## Writing" in lt, "llms.txt: missing '## Writing' section")
            for p in posts:
                ok(config.abs_url(args.base_url, p.url) in lt,
                   f"llms.txt: missing post URL for {p.slug}")

    # ---- portfolio: unchanged OUTSIDE the managed "Field notes" section; ----
    # ---- inside, the latest 3 posts + a /blog/ link are present. ----
    # Stays consistent with build_blog.py, which injects only when index.html exists,
    # carries both markers, AND there are posts — and otherwise prints a NOTE and
    # succeeds. Verify mirrors that tolerance (and never crashes on an absent index).
    START, END = "<!--LATEST-NOTES:START-->", "<!--LATEST-NOTES:END-->"
    out_idx_path, repo_idx_path = out / "index.html", repo / "index.html"
    if not repo_idx_path.exists():
        print("  NOTE: repo index.html absent; skipping portfolio comparison")
    elif not out_idx_path.exists():
        ok(False, "portfolio index.html present in repo but missing from output")
    else:
        out_idx = out_idx_path.read_text(encoding="utf-8")
        repo_idx = repo_idx_path.read_text(encoding="utf-8")

        def strip_region(s: str) -> str:
            i, j = s.find(START), s.find(END)
            return (s[:i] + s[j + len(END):]) if (i != -1 and j != -1) else s

        ok(strip_region(out_idx) == strip_region(repo_idx),
           "portfolio index.html changed OUTSIDE the managed notes section")
        # Structured article and profile metadata use explicit time zones.
        # Visible dates and sitemap entries stay at calendar-day precision.
        profile = next((node for node in _all_jsonld(out_idx) or []
                        if node.get("@type") == "ProfilePage"), {})
        for field in ("dateCreated", "dateModified"):
            try:
                stamp = dt.datetime.fromisoformat(profile.get(field, ""))
            except (TypeError, ValueError):
                stamp = None
            ok(stamp is not None and stamp.tzinfo is not None,
               f"portfolio: ProfilePage {field} needs a timestamp with a time zone")
        m = re.search(re.escape(START) + r"(.*?)" + re.escape(END), out_idx, re.S)
        if m and posts:
            region = m.group(1)
            for p in posts[:3]:
                ok(f'href="/blog/{p.slug}/"' in region, f"homepage: missing latest-post card link to {p.slug}")
            ok('href="/blog/"' in region, "homepage: missing 'Read all notes' link to /blog/")
            ok(region.count("data-homenote") >= min(3, len(posts)),
               "homepage: expected 3 note cards in the section")
        elif posts and not m:
            print("  NOTE: index.html has no LATEST-NOTES markers; homepage notes not injected (build tolerates this)")

    # ---- assets ----
    ok((out / "blog/assets/blog.css").exists(), "missing blog.css")
    ok((out / "blog/assets/blog.js").exists(), "missing blog.js")
    fonts = list((out / "blog/assets/fonts").glob("*.woff2")) if (out / "blog/assets/fonts").exists() else []
    ok(len(fonts) >= 1, "missing self-hosted fonts")
    ok((out / ".nojekyll").exists(), "missing .nojekyll")
    # required SEO/branding companions (Constitution V/VII)
    for name in config.ROOT_REQUIRED:
        ok((out / name).exists(), f"missing required root companion file: {name}")

    # ---- feature 002: no dangling internal links (committed source + built pages) ----
    valid_slugs = {p.slug for p in posts}
    SEED = {"spec-driven-android", "custom-layouts-compose", "mvi-that-scales"}
    repo_idx = repo / "index.html"
    if repo_idx.exists():
        rtext = repo_idx.read_text(encoding="utf-8")
        repo_slugs = set(_LINK_SLUG_RE.findall(rtext))
        ok(not (SEED & repo_slugs),
           f"committed index.html still links to a deleted seed post: {sorted(SEED & repo_slugs)}")
        for s in sorted(repo_slugs):
            ok(s in valid_slugs, f"committed index.html links to nonexistent post /blog/{s}/")
    built_pages = (list((out / "blog").glob("*/index.html"))
                   + [out / "blog" / "index.html", out / "index.html"])
    for pg in built_pages:
        if not pg.exists():
            continue
        for s in sorted(set(_LINK_SLUG_RE.findall(pg.read_text(encoding="utf-8")))):
            ok(s in valid_slugs,
               f"{pg.relative_to(out)} links to nonexistent post /blog/{s}/")

    # ---- feature 002: robots references the sitemap (C1) ----
    robots = out / "robots.txt"
    if robots.exists():
        ok(config.abs_url(args.base_url, "/sitemap.xml") in robots.read_text(encoding="utf-8"),
           "robots.txt does not reference the sitemap URL")
        ok("Sitemap: " + config.abs_url(args.base_url, config.BLOG_FEED_PATH)
           in robots.read_text(encoding="utf-8"), "robots.txt does not reference the article feed")

    # ---- feature 002: unique <title> across built blog pages (C2) ----
    titles = []
    for pg in (sorted((out / "blog").glob("*/index.html")) + [out / "blog" / "index.html"]):
        if pg.exists():
            mt = re.search(r"<title>(.*?)</title>", pg.read_text(encoding="utf-8"), re.S)
            if mt:
                titles.append(mt.group(1))
    ok(len(titles) == len(set(titles)), "duplicate <title> among built blog pages")

    # ---- portfolio media: every /assets/ URL the committed index.html references must ship ----
    if repo_idx_path.exists():
        ptext = repo_idx_path.read_text(encoding="utf-8")
        refs = sorted(set(re.findall(r'(?:src|href)="(/assets/[^"]+)"', ptext)))
        ok(bool(refs), "portfolio: no /assets/ media referenced by index.html (portrait missing?)")
        for ref in refs:
            ok((out / ref.lstrip("/")).is_file(),
               f"portfolio: index.html references {ref} but it is missing from the output")

    # ---- feature 003: grounded identity EQUALS the portfolio (FR-002/FR-004/FR-017) ----
    repo_index = repo / "index.html"
    if repo_index.exists():
        rtext = repo_index.read_text(encoding="utf-8")
        person, website = _portfolio_identity(rtext)
        if person is None:
            print("  NOTE: portfolio Person JSON-LD not found; skipping identity-vs-portfolio checks")
        else:
            ok(person.get("sameAs") == list(config.AUTHOR_SAMEAS),
               "identity: AUTHOR_SAMEAS != portfolio Person.sameAs (unified identity would split)")
            ok(person.get("knowsAbout") == list(config.AUTHOR_KNOWS_ABOUT),
               "identity: AUTHOR_KNOWS_ABOUT != portfolio Person.knowsAbout (not grounded verbatim)")
            ok(person.get("jobTitle") == config.AUTHOR_ROLE,
               "identity: AUTHOR_ROLE != portfolio Person.jobTitle")
            ok(person.get("@id") == config.PERSON_ID, "identity: PERSON_ID != portfolio Person.@id")
            ok(website is not None and website.get("@id") == config.WEBSITE_ID,
               "identity: WEBSITE_ID != portfolio WebSite.@id")
        ok("Spec-driven development" in config.AUTHOR_KNOWS_ABOUT
           and "Agentic code generation" in config.AUTHOR_KNOWS_ABOUT,
           "identity: bridge topics (Spec-driven development / Agentic code generation) missing")

        # ---- feature 003: portfolio font-fidelity proof (prove-or-defer; FR-012..014) ----
        SF, EF = "<!--PORTFOLIO-FONTS:START-->", "<!--PORTFOLIO-FONTS:END-->"
        if SF in rtext or EF in rtext:
            ok(rtext.count(SF) == 1 and rtext.count(EF) == 1 and rtext.find(SF) < rtext.find(EF),
               "font: malformed PORTFOLIO-FONTS markers in index.html")
            baseline = repo / "assets" / "portfolio-fonts" / "index.baseline.html"
            ok(baseline.exists(),
               "font: zone present but baseline assets/portfolio-fonts/index.baseline.html missing")
            if baseline.exists() and rtext.count(SF) == 1 and rtext.count(EF) == 1:
                btext = baseline.read_text(encoding="utf-8")
                ok(btext.count(SF) == 1 and btext.count(EF) == 1 and btext.find(SF) < btext.find(EF),
                   "font: malformed PORTFOLIO-FONTS markers in baseline")
                if btext.count(SF) == 1 and btext.count(EF) == 1:
                    def _split(s):
                        i, j = s.find(SF), s.find(EF)
                        return s[:i], s[i + len(SF):j], s[j + len(EF):]
                    cpre, czone, csuf = _split(rtext)
                    bpre, bzone, bsuf = _split(btext)
                    # (b) outside-zone byte-identical vs the recoverable baseline
                    ok(cpre == bpre and csuf == bsuf,
                       "font: index.html changed OUTSIDE the PORTFOLIO-FONTS zone (not just font data)")
                    # Check actual output bytes, including external fonts reused from the
                    # blog. Reconstitute each data URL before comparing the entire rule.
                    cur_faces = re.findall(r"@font-face\s*\{.*?\}", czone, re.S)
                    def embed_font(match):
                        file = out / "blog/assets/fonts" / match[1]
                        if not file.is_file():
                            return match[0]  # fails equality with the inline baseline
                        payload = base64.b64encode(file.read_bytes()).decode("ascii")
                        return "url(data:font/woff2;base64," + payload + ")"
                    restored = [re.sub(r"url\(/blog/assets/fonts/([a-f0-9-]+\.woff2)\)",
                                       embed_font, face) for face in cur_faces]
                    ok(bool(restored) and all(face in bzone for face in restored),
                       "font: a retained face or its binary differs from the original baseline")
                    expected = [face for face in re.findall(r"@font-face\s*\{.*?\}", bzone, re.S)
                                if "unicode-range: U+0000-00FF" in face or "unicode-range: U+0100-02BA" in face]
                    ok(restored == expected, "font: missing, reordered or extra Latin faces")
                    cover_base = _unicode_ranges(bzone)
                    cover_cur = _unicode_ranges(czone)
                    ok(cover_cur <= cover_base,
                       "font: current unicode-range set is not a subset of baseline (not a pure removal)")
                    # (a) glyph coverage: no rendered, originally-covered codepoint loses coverage.
                    # V = codepoints in index.html minus the base64 payloads (conservative superset).
                    no_b64 = re.sub(r"url\(data:font/woff2;base64,[^)]*\)", "", rtext)
                    V = {ord(ch) for ch in no_b64}
                    lost = sorted(cp for cp in V if _covered(cover_base, cp) and not _covered(cover_cur, cp))
                    ok(not lost,
                       f"font: {len(lost)} rendered codepoint(s) lost coverage: {[hex(c) for c in lost[:8]]}")
                    saved = len(btext) - len(rtext)
                    print(f"  font: optimization APPLIED — {len(cur_faces)} faces kept (baseline "
                          f"{len(re.findall(r'@font-face', bzone))}); index.html −{saved} bytes "
                          f"({saved // 1024} KB); 0 glyphs lost.")
        else:
            print("  NOTE: PORTFOLIO-FONTS optimization not applied (no markers) — deferred path, skipped")

    # ============================================================================
    # feature 004: technical-writing canvas. Asserted on the REAL built site AND on
    # synthetic Markdown fixtures rendered in-process through markdown_render (no
    # content/blog/*.md file is added — honors the "no content authored" scope).
    # ============================================================================
    def _render(md: str) -> str:
        return markdown_render.render(md, lambda s, a: ("/blog/assets/media/" + s.lstrip("./"), 800, 600))

    # (1) real built page: the AnkiVoice ```bash block is highlighted + escaped (no breakout)
    anki = out / "blog" / "ankivoice-offline-audio-anki-decks" / "index.html"
    if anki.exists():
        at = anki.read_text(encoding="utf-8")
        mcode = re.search(r"<pre[^>]*>(.*?)</pre>", at, re.S)
        ok(bool(mcode) and 'class="tok-' in mcode.group(1),
           "ankivoice: built bash code block is not syntax-highlighted")
        ok("<BOT_TOKEN>" not in at, "ankivoice: raw <BOT_TOKEN> leaked (escaping breakout)")

    # (2) blog.css ships the new body-content classes (design fidelity: classes, not inline restyle)
    css = out / "blog" / "assets" / "blog.css"
    if css.exists():
        ct = css.read_text(encoding="utf-8")
        for cls in (".tok-keyword", ".tok-string", ".tok-comment", ".cl--hl",
                    ".callout--warning", ".footnotes", ".fnref", ".pquote", ".mdtable"):
            ok(cls in ct, f"blog.css missing class {cls}")

    # (3) per-language highlighting + verbatim coverage (no char lost or duplicated)
    LANG_FIX = {
        "kotlin": "fun f() { val x = 1 }", "java": "class A { int x = 0xFF; }",
        "python": "def f():\n    return 1", "bash": "echo hi  # c", "json": '{"k": true}',
        "yaml": "k: v", "markup": '<a href="x">y</a>', "javascript": "const x = 1;",
        "typescript": "let x: number = 1;", "sql": "SELECT 1 FROM t",
    }
    for lang, code in LANG_FIX.items():
        h = _render(f"```{lang}\n{code}\n```")
        ok('class="tok-' in h, f"fixture {lang}: no syntax highlighting emitted")
        mp = re.search(r"<pre[^>]*>(.*?)</pre>", h, re.S)
        recovered = html.unescape(re.sub(r"<[^>]+>", "", mp.group(1))) if mp else ""
        ok(recovered == code, f"fixture {lang}: code text not preserved verbatim (coverage)")

    # (4) unknown language -> safe escape-only fallback (no spans, no build error)
    hf = _render("```nope\nx<y & z\n```")
    ok("tok-" not in hf and "x&lt;y" in hf, "fixture: unknown language not safe escape-only fallback")

    # (5) rich code blocks: filename label + line-emphasis + legacy caption
    hr = _render('```python title="m.py" {2}\na=1\nb=2\n```')
    ok("m.py" in hr, "fixture: code filename label missing")
    ok(hr.count("cl--hl") == 1, "fixture: line-emphasis not applied to exactly one line")
    ok("// cap" in _render("```// cap\nx\n```"), "fixture: legacy caption not preserved")

    # (6) callouts: known kind labeled+role; unknown kind degrades to note
    hc = _render("> [!warning] Heads\n> body")
    ok('class="callout callout--warning"' in hc and 'role="note"' in hc, "fixture: warning callout malformed")
    ok("callout--note" in _render("> [!bogus] x\n> y"), "fixture: unknown callout kind not degraded to note")

    # (7) footnotes: ref + section + backref present; undefined ref leaves no dangling anchor
    hfn = _render("Claim.[^1]\n\n[^1]: a note")
    ok('class="fnref"' in hfn and 'id="fn-1"' in hfn and 'class="fn-back"' in hfn
       and 'role="doc-endnotes"' in hfn, "fixture: footnote ref/section/backref missing")
    ok('href="#fn-x"' not in _render("Undefined.[^x]"), "fixture: undefined footnote left a dangling anchor")

    # (8) hardened tables: alignment, inline markup in cells, single column
    ht = _render("| L | R |\n|:--|--:|\n| `c` | |\n| x | y | z |")
    ok("text-align:right" in ht and "text-align:left" in ht, "fixture: table column alignment missing")
    ok("<code" in ht, "fixture: inline markup not rendered inside a table cell")
    ok("<table" in _render("| H |\n|---|\n| v |"), "fixture: single-column table not recognized")

    # (9) security re-proven at the integration layer
    ok("javascript:" not in _render("[x](javascript:alert(1))"), "fixture: javascript: URL not neutralized")
    ok("{{BODY}}" in _render("```\n{{BODY}}\n```"), "fixture: {{TOKEN}} injection not inert in a code block")
    ok("&lt;/span&gt;" in _render("```python\nx = '</span>'\n```"), "fixture: </span> in code not escaped")

    # ============================================================================
    # feature 005: design-fingerprint differentiation IN-BOUNDS proof (constitution
    # v1.5.0, Principles III & VII bounded exceptions). Proves the fingerprint change
    # stayed within scope on BOTH surfaces — no new font/colour system, tokens shared,
    # tells shed, marker zones + canonical identity + single h1 intact, robots present.
    # ============================================================================
    if css.exists():
        ct = css.read_text(encoding="utf-8")
        # (a) shared token layer scoped to #blog-root; names existing palette hexes only
        ok("#blog-root" in ct and "--signal" in ct, "005: blog token layer not present/scoped to #blog-root")
        for tok in ("--signal:#34E6A0", "--sand:#E7D2A6", "--paper:#07090A", "--ink:#EDF2EF"):
            ok(tok.replace(" ", "") in ct.replace(" ", ""), f"005: blog token {tok} missing")
        # (b) fingerprint classes shipped (editorial index, code frame, divider, pressed-ink)
        for cls in (".cf", ".ei__row", ".fa-rule", ".press"):
            ok(cls in ct, f"005: blog.css missing fingerprint class {cls}")
        # (c) NO new @font-face family beyond the three fixed faces
        fams = set(re.findall(r"@font-face\s*\{[^}]*?font-family:\s*'([^']+)'", ct, re.S))
        ok(fams <= {"JetBrains Mono", "Manrope", "Space Grotesk"},
           f"005: blog.css introduced a new @font-face family: {sorted(fams)}")
    repo_index = repo / "index.html"
    if repo_index.exists():
        it = repo_index.read_text(encoding="utf-8")
        # (d) the SAME named token layer on the portfolio (#ek-root) — one shared fingerprint
        ok("#ek-root" in it, "005: portfolio token layer scope #ek-root missing")
        for tok in ("--signal:#34E6A0", "--sand:#E7D2A6", "--paper:#07090A"):
            ok(tok.replace(" ", "") in it.replace(" ", ""), f"005: portfolio token {tok} missing (shared fingerprint)")
        # (e) exactly one <h1>; gradient-clip headline tell shed
        ok(it.count("<h1") == 1, f"005: portfolio expected exactly one <h1> (found {it.count('<h1')})")
        ok("background-clip:text" not in it, "005: portfolio still uses a gradient-clipped headline (slop tell)")
        # (f) both marker zones present + paired exactly once
        for mk in ("<!--LATEST-NOTES:START-->", "<!--LATEST-NOTES:END-->",
                   "<!--PORTFOLIO-FONTS:START-->", "<!--PORTFOLIO-FONTS:END-->"):
            ok(it.count(mk) == 1, f"005: portfolio marker {mk} not present exactly once")
        # (g) canonical Person/WebSite @id identity intact
        ok('#person"' in it and '#website"' in it, "005: portfolio canonical @id identity missing")
        # (h) protected robots present on the portfolio (reskin-only, never removed)
        for hook in ("data-reactor", "data-chase", "data-logo", "data-cursor", "data-parallax"):
            ok(hook in it, f"005: portfolio robot hook {hook} missing (must be preserved)")
    # (i) protected robots present on the blog templates: the shell carries the
    # scroll-reactor + magnetic cursor + ambient background; the index carries the
    # hero companion; the article carries the robot author-avatar.
    base_tpl = repo / "templates" / "blog" / "base.html"
    if base_tpl.exists():
        bt = base_tpl.read_text(encoding="utf-8")
        for hook in ("data-reactor", "data-reactor-cap", "data-cursor", "data-ambient"):
            ok(hook in bt, f"005: blog shell robot hook {hook} missing (must be preserved)")
    idx_tpl = repo / "templates" / "blog" / "index.html"
    if idx_tpl.exists():
        ok("data-companion" in idx_tpl.read_text(encoding="utf-8"),
           "005: blog hero companion (data-companion) missing (must be preserved)")
    # (j) built blog index sheds the gradient-clip headline
    bidx = out / "blog" / "index.html"
    if bidx.exists():
        ok("background-clip:text" not in bidx.read_text(encoding="utf-8"),
           "005: built blog index still uses a gradient-clipped headline")

    # ---- report ----
    print(f"verify_build: {checks} checks, {len(errors)} failure(s)")
    if errors:
        for e in errors:
            print("  FAIL:", e)
        return 1
    print(f"  OK: {len(posts)} posts verified, portfolio intact, SEO + content static, sitemap complete.")
    return 0


def _esc_in(title: str, h: str) -> bool:
    import html as _h
    return _h.escape(title, quote=True) in h or _h.escape(title, quote=False) in h


if __name__ == "__main__":
    raise SystemExit(main())
