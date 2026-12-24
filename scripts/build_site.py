#!/usr/bin/env python3
"""Build play.ipe.rest, the ipe games portal. Static site, Python 3.8+ stdlib only.

Sources
  content/i18n/<lang>.json          UI strings and home copy (same keys in every language, see KEYS; AI-translated languages
                                    also MT_KEYS: the AI-translation notice, the link to the English original, "Journal (in English)")
  content/games.json                the games (ten as of 2026-11-19): facts, links and the en/ko card copy (text keyed by
                                    language; a link with no entry for a language falls back to the English one). Every game has
                                    site {"url", "live"}: the game's own site (an ipe.rest subdomain, never a store) -- the card
                                    shows the link only while live is true, so a site that is not up yet keeps its url in the data
                                    and goes live when one flag flips
  content/i18n/games/<lang>.json    the card copy of the AI-translated languages (see GAME_TEXT); game names stay as in English
  content/pages/<lang>/<page>.md    about / privacy / contact (front matter title + description + updated,
                                    Markdown body, placeholders {{OPERATOR}} {{EMAIL}} {{EFFECTIVE}})
  content/journal/<slug>.<lang>.md  journal posts (en + ko pair per slug; front matter title, description, published
                                    [KST, YYYY-MM-DDTHH:MM+09:00], optional updated / excerpt, copy_review "iris YYYY-MM-DD"
                                    (required from 2026-11-14 on); Markdown body)
  vendor/ipe_web_kit/               ipe-web-kit (pinned tag copy; esc, hreflang links, JSON-LD script, ipe-localtime inlined into
                                    pages with <time data-ipe-time>: stored in KST, shown in the reader's time zone)

Output (generated, never edit by hand)
  en lives at the root, every other language under /<lang>/ (decision 0087: en ko ja zh es pt id ru vi fr de):
  /  /about/  /privacy/  /contact/  /ko/ /ja/ ... same ...  /404.html  /sitemap.xml  /robots.txt  /llms.txt
  A language is built only when all of its sources are there (i18n + games text + the three pages); each page, sitemap entry
  and hreflang set lists only the languages that really have that page.
  en + ko are written by people; the other nine are AI translations of the English original: every page says so and links
  to the English page (MT_KEYS).
  Journal (JOURNAL_LANGS = en + ko only): /journal/  /journal/<slug>/  /journal/feed.xml  and  /ko/journal/ ... (list, posts,
  RSS; the home page shows the newest 3). AI-translated languages get no journal pages of their own: their journal links go to
  the English journal (marked hreflang="en", "Journal (in English)"), and their home page has no journal cards.
  The footer links to the common terms of use (TERMS_URL, ipe.rest/legal); each game links to its own site and terms.

Usage
  python3 scripts/build_site.py                 # build into the repo root
  python3 scripts/build_site.py --check         # validate sources only, write nothing
  python3 scripts/build_site.py --root DIR      # another repo-shaped folder (tests)
  python3 scripts/build_site.py --now 2026-11-01   # as of that KST date ($PLAY_NOW does the same); default: today in KST
  Date gate: a journal post whose published date is after the build date is validated but written nowhere (no page, list, home card,
  RSS item, sitemap entry or llms.txt line). The daily workflow rebuilds at 12:05 KST, so a post goes live on its publish date.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vendor"))  # ipe_web_kit (private kit, installed from vendor/ipe_web_kit.lock by scripts/kit_lock.py)
try:
    from ipe_web_kit import languages as kit_languages  # noqa: E402
    from ipe_web_kit import localtime as kit_localtime  # noqa: E402
    from ipe_web_kit import seo as kit_seo  # noqa: E402
except ImportError:
    sys.exit("ipe_web_kit is not installed (private, not in this repo). Run: python3 scripts/kit_lock.py sync --kit <local ipe_web_kit clone>")

SITE = "https://play.ipe.rest"
KST = dt.timezone(dt.timedelta(hours=9))
ASSET_V = "20261224c"  # keep in sync: bump when assets/play.css or play.js change
SITE_UPDATED = "2026-11-11"  # Last edited date for shared pages without their own source date.
HOME_UPDATED = "2026-12-24"  # Last edited date for the home catalog, independent of the journal.
OPERATOR = "Davy Kim (ipe Studio)"
TERMS_URL = "https://ipe.rest/legal/terms/"  # the common ipe() terms; the portal has no terms page of its own
EMAIL = "ipe.haven@gmail.com"
EFFECTIVE = "2026-11-01"
# GA4 (same property as ipe.rest). Inserted once into every page by render(); the privacy policy (section 2), the contact FAQ,
# llms.txt and CLAUDE.md say so -> change them together with this.
GA_MEASUREMENT_ID = "G-XG4BH800J0"
GA_SNIPPET = (
    "<script>(function(){var GA_ID='%s';"
    # local preview (localhost / 127.0.0.1 / file:// = empty hostname): no gtag load, no events
    "var H=location.hostname;if(!H||H==='localhost'||H==='127.0.0.1')return;"
    "var s=document.createElement('script');s.async=true;s.src='https://www.googletagmanager.com/gtag/js?id='+GA_ID;document.head.appendChild(s);"
    "window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments)};"
    "window.gtag('js',new Date());window.gtag('config',GA_ID);"
    # game-card buttons and footer game links point to *.ipe.rest, which the outbound handler skips -> own event (game id + link address + card|footer)
    "function track(e){if(e.type==='auxclick'&&e.button!==1)return;"
    "var a=e.target.closest&&e.target.closest('a[href^=\"http\"]');if(!a)return;"
    "var g=a.getAttribute('data-game');"
    "if(g){window.gtag('event','select_game',{game:g,placement:a.getAttribute('data-placement')||'card',link_url:a.href,transport_type:'beacon'});return}"
    "var h=a.hostname;if(h==='ipe.rest'||/\\.ipe\\.rest$/.test(h))return;"
    "window.gtag('event','outbound_click',{link_url:a.href,link_domain:h,transport_type:'beacon'})}"
    "document.addEventListener('click',track);document.addEventListener('auxclick',track)})();</script>") % GA_MEASUREMENT_ID
ORG_ID = "https://ipe.rest/#organization"
ORG = {"@type": "Organization", "@id": ORG_ID, "name": "ipe()", "url": "https://ipe.rest/"}
GEN_MARK = "generated by scripts/build_site.py"
OG_IMAGE = "/assets/og-image.png"
TITLE_MAX, DESC_MAX = 60, 160

# The language list is the ipe kit's (ipe_web_kit.languages): tags, order (= switcher order) and native names. A language is
# built only when its sources are complete, so zh-Hant, th and tr (no translation yet) read as English. Ended languages
# (zh-Hans, ru) keep their source files but are not built.
LANG_FORMAT = {"en": ("en_US", "EN"), "ko": ("ko_KR", "KO"), "ja": ("ja_JP", "JA"), "zh-Hant": ("zh_TW", "ZH"), "es": ("es_ES", "ES"),
               "pt-BR": ("pt_BR", "PT"), "fr": ("fr_FR", "FR"), "de": ("de_DE", "DE"), "id": ("id_ID", "ID"), "th": ("th_TH", "TH"),
               "vi": ("vi_VN", "VI"), "tr": ("tr_TR", "TR")}
LANGS = {l: (kit_languages.NAMES[l], LANG_FORMAT[l][0], "ltr", LANG_FORMAT[l][1]) for l in kit_languages.SUPPORTED}
EN_NAMES = {"en": "English", "ko": "Korean", "ja": "Japanese", "zh-Hant": "Chinese (Traditional)", "es": "Spanish",
            "pt-BR": "Portuguese (Brazil)", "fr": "French", "de": "German", "id": "Indonesian", "th": "Thai", "vi": "Vietnamese",
            "tr": "Turkish"}  # llms.txt is in English
# source files keep their old short names: content/i18n/<name>.json, content/pages/<name>/, content/i18n/games/<name>.json
SRC_OF = {"pt-BR": "pt"}
TAG_OF_SRC = {"pt": "pt-BR", "zh": "zh-Hans"}
# old home paths of renamed or ended languages: each gets a noindex redirect page
LEGACY_PATHS = {"pt": "/pt-BR/", "zh": "/", "ru": "/"}
MAIN_LANGS = ("en", "ko")  # written (and checked) by people; must always be complete
SOURCE_LANG = "en"  # the original every AI translation is made from (and links back to)
MT_LANGS = tuple(l for l in LANGS if l not in MAIN_LANGS)  # AI translations, shown with a label + a link to the original
JOURNAL_LANGS = MAIN_LANGS  # journal posts are written in en + ko only
# translated card copy of a game (content/i18n/games/<lang>.json); name and sub are names, they stay as in English
GAME_TEXT = ("status", "platform", "pricing", "tagline")
PAGE_SLUGS = ("about", "privacy", "contact")
JOURNAL_DIR = "journal"
RESERVED_SLUGS = {"feed"}  # /journal/feed.xml is the RSS file, no post may take that URL segment
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PUBLISHED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\+09:00$")  # published time is always recorded in KST
COPY_REVIEW_FROM = dt.datetime(2026, 11, 14, tzinfo=KST)  # journal posts from this time on publish only after copy review
HOME_CARDS = 3
EXCERPT_MAX = 200
# order = how soon you can touch the game (hub-0009, Davy 2026-11-13): TestFlight builds in progress first, then in development
GAME_IDS = ("iltonggi", "inkisle", "patchland", "claimball", "sunmeld", "tottertop", "mossgarden", "duskblocks", "bottledmarbles",
            "tentrunk", "blushlab", "todaydate", "mongsil", "petalrampart", "stampost", "shoopa",
            "strawmaze", "acornvoy", "railthump", "pongdang", "gullseye", "rallydot")
CATEGORY_IDS = ("strategy", "puzzle", "arcade", "casual")
# the "which one fits" lines (choose_N in i18n) belong to a game, not to a position in the list
CHOOSE_KEY = {"iltonggi": "choose_1", "inkisle": "choose_2", "sunmeld": "choose_3", "claimball": "choose_4", "patchland": "choose_5",
              "tottertop": "choose_6", "mossgarden": "choose_7", "duskblocks": "choose_8", "bottledmarbles": "choose_9",
              "blushlab": "choose_10", "tentrunk": "choose_tentrunk", "mongsil": "choose_mongsil",
              "petalrampart": "choose_petalrampart", "stampost": "choose_stampost", "shoopa": "choose_shoopa",
              "strawmaze": "choose_strawmaze", "acornvoy": "choose_acornvoy", "railthump": "choose_railthump", "pongdang": "choose_pongdang"}
# which games keep which principle (docs ch.2). Sunmeld has no public round length, so it is not listed under principle 1.
# Tottertop (a round is about a minute) and Moss Garden (a short drop-in tending) keep principle 1; the two TestFlight games
# (Dusk Blocks, Bottled Marbles) and Blushlab (in development) are not listed under 1/2/3 yet (unverified). Principle 4 (say
# what's true, including what isn't) is kept by every game: every card says where its release stands.
PRINCIPLE_GAMES = {1: ("iltonggi", "inkisle", "claimball", "patchland", "tottertop", "mossgarden", "stampost"),
                   2: ("iltonggi", "inkisle", "sunmeld", "claimball", "patchland", "tottertop", "mossgarden", "shoopa"),
                   3: ("iltonggi", "inkisle", "sunmeld", "claimball"),
                   4: GAME_IDS,
                   5: ("iltonggi", "inkisle", "sunmeld", "claimball")}
COMPARE_ROWS = "oneline style length difficulty players platform offline pricing languages status".split()
# first-paint theme: runs before the stylesheet so data-theme (and the address-bar colour) is right on the first frame
THEME_HEAD_SCRIPT = ("<script>(function(){var t,C={light:'#fbfcfe',dark:'#0c1118',noir:'#0a0810'};try{t=localStorage.getItem('play-theme')}catch(e){}"
                     "if(({light:1,dark:1,noir:1})[t]!==1)t=matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light';"
                     "document.documentElement.setAttribute('data-theme',t);var m=document.querySelectorAll('meta[name=theme-color]');"
                     "for(var i=0;i<m.length;i++)m[i].content=C[t]})()</script>")
_ICO = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"%s aria-hidden="true" focusable="false">%s</svg>'
GLOBE_ICON = _ICO % ("", '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>')
THEME_ICONS = (
    ("light", _ICO % ("", '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>')),
    ("dark", _ICO % ("", '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>')),
    ("noir", _ICO % (' stroke-linejoin="round"', '<path d="M6 4h12l4 6-10 11L2 10z"/><path d="M2 10h20M9 4l3 6 3-6M12 10v11"/>')),
)
KEYS = (
    "nav_home nav_games nav_about nav_journal nav_contact nav_privacy skip lang_label theme_label theme_light theme_dark theme_noir updated_label crumb_home "
    "home_title home_desc hero_code hero_h1 hero_sub hero_cta "
    "phil_h phil_rest phil_kept p1_h p1_p p2_h p2_p p3_h p3_p p4_h p4_p p5_h p5_p "
    "games_h games_lead filter_aria filter_all filter_strategy filter_puzzle filter_arcade filter_casual filter_results "
    "g_likes g_nots g_details g_visit g_terms g_blog g_status g_prerelease g_live g_testflight g_appstore g_released "
    "compare_h compare_lead compare_note compare_game row_oneline row_style row_length row_difficulty row_players "
    "row_platform row_offline row_pricing row_languages row_status "
    "choose_h choose_lead choose_go "
    "made_h made_lead made_now made_feed made_read ipe_h ipe_p ipe_studio ipe_music ipe_contact "
    "footer_line footer_code footer_tm footer_site footer_about footer_terms nf_h nf_p "
    "journal_h journal_lead journal_all journal_empty journal_desc journal_rss journal_back journal_feed_title en_mark"
).split() + list(CHOOSE_KEY.values())
MT_KEYS = ("ai_note", "ai_original", "journal_en")  # required in the AI-translated languages; en.json holds the English source
# keys whose {n} is filled at run time by play.js (assets/play.js), not at build time: their HTML keeps the raw template
TEMPLATE_KEYS = ("filter_results",)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# a released game's store link (games.json storeUrl): an App Store app page only. This is the one place a store link may
# appear on the hub -- the card's download button, click-tracked with a campaign token (ct=hub_card), never a ratings/price card.
# The value lands in an href, in JSON-LD sameAs and in llms.txt, so it must be an exact, unbroken string: fullmatch + \Z
# reject a trailing newline, and the negative class rejects control characters, spaces, quotes, angle brackets and non-ASCII.
STORE_URL_RE = re.compile(r"\Ahttps://apps\.apple\.com/app/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+\Z")
# the clean App Store link (campaign tokens stripped) for JSON-LD sameAs and llms.txt; the card button keeps ct=hub_card
STORE_QUERY_KEEP = ("id",)


def store_display_url(url):
    """the store link with campaign params (ct=, mt=, ...) dropped: only the path and the app id stay"""
    base, sep, query = url.partition("?")
    if not sep:
        return url
    kept = [(k, v) for k, v in parse_qsl(query, keep_blank_values=True) if k in STORE_QUERY_KEEP]
    return base + ("?" + urlencode(kept) if kept else "")
# link targets that may become an href: http(s), a site path (not protocol-relative), a fragment, mailto
HREF_OK = re.compile(r"^(?:https?://[^\s/]|/(?![/\\])|#|mailto:[^\s])", re.I)
FENCE = re.compile(r"^(`{3,})[ \t]*[\w+-]*[ \t]*$")
# never in public text: local paths, internal tools, secrets
FORBIDDEN = ("/Users/", "ipe-harness", "ipe-room", "claude.ai/", "AuthKey_", "api_key", "sk-ant", "SLACK_BOT_TOKEN", ".env")
# brand / policy rules for every public text: no trademarked game names (the sunmeld list plus the other well-known
# drop / merge / ball games), no emoji
BANNED_WORDS = re.compile(r"\bsuika\b|수박\s?게임|watermelon game|\bpong\b|\bbreakout\b|\barkanoid\b|\bsplatoon\b|\bclash of clans\b", re.I)
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
BOTS = ("GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-Web", "anthropic-ai", "PerplexityBot",
        "Google-Extended", "Applebot-Extended", "CCBot", "Bytespider", "Amazonbot", "cohere-ai", "Meta-ExternalAgent")
PRICE = re.compile(r"[$€₩]\s?\d|\d\s?(?:USD|KRW|원)\b|\d+\+? (?:downloads|reviews|ratings)|(?:다운로드|리뷰|평점)\s?\d", re.I)


esc = kit_seo.esc


def valid_date(value):
    """'2026-11-01' -> True only for a real calendar date (2026-13-45 and 2026-02-30 are not)"""
    if not DATE_RE.match(value or ""):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def text_problems(where, text):
    """policy checks on any public text -> list of errors"""
    errs = ["%s: forbidden text %r" % (where, bad) for bad in FORBIDDEN if bad in text]
    if BANNED_WORDS.search(text):
        errs.append("%s: banned word %r" % (where, BANNED_WORDS.search(text).group(0)))
    if EMOJI.search(text):
        errs.append("%s: emoji are not allowed" % where)
    if PRICE.search(text):
        errs.append("%s: prices, ratings and download counts are not allowed" % where)
    return errs


# ---------------------------------------------------------------- paths
def lp(lang):
    return "" if lang == "en" else "/" + lang


def path_home(lang):
    return lp(lang) + "/"


def path_page(lang, slug):
    return "%s/%s/" % (lp(lang), slug)


def path_journal(lang):
    return "%s/%s/" % (lp(lang), JOURNAL_DIR)


def path_post(lang, slug):
    return "%s/%s/%s/" % (lp(lang), JOURNAL_DIR, slug)


def path_feed(lang):
    return path_journal(lang) + "feed.xml"


def url(path):
    return SITE + path


# ---------------------------------------------------------------- front matter + markdown
def parse_front(text):
    m = re.match(r"^---\n(.*?)\n---[ \t]*\n?(.*)$", text, re.S)
    if not m:
        raise ValueError("no front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        k, sep, v = line.partition(":")
        if not sep:
            raise ValueError("bad front matter line: %r" % line)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        meta[k.strip()] = v
    return meta, m.group(2).strip("\n")


def link(m):
    """[text](url) -> <a> only for an allowed href (see HREF_OK); anything else (javascript:, data:, ...) keeps just the text.
    Runs on already-escaped text, so quotes and ampersands in the url are entities and cannot leave the attribute."""
    text, href = m.group(1), m.group(2)
    if not HREF_OK.match(href):
        return text
    return '<a href="%s"%s>%s</a>' % (href, ' rel="noopener"' if href.lower().startswith("http") else "", text)


def inline(s):
    codes = []
    s = s.replace("\x00", "")  # \x00 marks stashed code spans below; source text must not forge it

    def stash(m):
        codes.append("<code>%s</code>" % esc(m.group(1)))
        return "\x00%d\x00" % (len(codes) - 1)

    s = re.sub(r"`([^`]+)`", stash, s)
    s = esc(s)
    # the url may hold one level of balanced parentheses, e.g. https://en.wikipedia.org/wiki/Go_(game)
    s = re.sub(r"\[([^\]]+)\]\(((?:[^()\s\x00]|\([^()\s\x00]*\))+)\)", link, s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<em>\1</em>", s)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)


def markdown(text):
    """Small Markdown subset: paragraphs, ## to #### headings, lists, blockquotes, hr, ``` code fences, inline code/links/bold/italic.
    Not supported (write around them): nested lists, images, tables, raw HTML (it is shown as text)."""
    lines = text.split("\n")
    out, i, n = [], 0, len(lines)
    para = []

    def flush():
        if para:
            out.append("<p>%s</p>" % inline(" ".join(x.strip() for x in para)))
            para.clear()

    while i < n:
        ln = lines[i]
        s = ln.strip()
        if not s:
            flush(); i += 1; continue
        fm = FENCE.match(s)
        if fm:  # fenced code: everything up to the closing fence is literal text
            flush(); code = []; i += 1
            while i < n and not re.match(r"^`{%d,}[ \t]*$" % len(fm.group(1)), lines[i].strip()):
                code.append(lines[i].rstrip("\r")); i += 1
            i += 1  # the closing fence (an unclosed fence runs to the end of the text)
            out.append("<pre><code>%s</code></pre>" % esc("\n".join(code)))
            continue
        m = re.match(r"^(#{2,4})\s+(.*)$", s)
        if m:
            flush(); lvl = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lvl, inline(m.group(2)), lvl)); i += 1; continue
        if s.startswith(">"):
            flush(); quote = []
            while i < n and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^>\s?", "", lines[i].strip())); i += 1
            out.append("<blockquote>%s</blockquote>" % markdown("\n".join(quote)))
            continue
        if re.match(r"^-{3,}$", s):
            flush(); out.append("<hr>"); i += 1; continue
        if re.match(r"^[-*]\s+", s) or re.match(r"^\d+\.\s+", s):
            flush(); ordered = bool(re.match(r"^\d+\.", s)); items = []
            start = int(re.match(r"\d+", s).group(0)) if ordered else 1
            while i < n and re.match(r"^(?:[-*]|\d+\.)\s+", lines[i].strip()):
                items.append(re.sub(r"^(?:[-*]|\d+\.)\s+", "", lines[i].strip())); i += 1
            tag = "ol" if ordered else "ul"
            attr = ' start="%d"' % start if ordered and start != 1 else ""  # a list split by a blank line keeps counting
            out.append("<%s%s>%s</%s>" % (tag, attr, "".join("<li>%s</li>" % inline(x) for x in items), tag))
            continue
        para.append(ln); i += 1
    flush()
    return "\n".join(out)


# ---------------------------------------------------------------- loading
def load_i18n(root):
    d, errs = {}, []
    for f in sorted((Path(root) / "content" / "i18n").glob("*.json")):
        lang = TAG_OF_SRC.get(f.stem, f.stem)
        if kit_languages.is_ended(lang):
            continue  # kept on disk, not built
        if lang not in LANGS:
            errs.append("i18n/%s.json: unknown language" % f.stem); continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as ex:
            errs.append("i18n/%s.json: %s" % (lang, ex)); continue
        need = list(KEYS) + (list(MT_KEYS) if lang in MT_LANGS else [])
        miss = [k for k in need if not str(data.get(k, "")).strip()]
        extra = [k for k in data if k not in KEYS and k not in MT_KEYS]
        if miss:
            errs.append("i18n/%s.json: missing %s" % (lang, ", ".join(miss)))
        if extra:
            errs.append("i18n/%s.json: unknown keys %s" % (lang, ", ".join(extra)))
        for k, v in data.items():
            errs += text_problems("i18n/%s.json %s" % (lang, k), str(v))
        for k in ("home_title",):
            if len(data.get(k, "")) > TITLE_MAX:
                errs.append("i18n/%s.json: %s longer than %d characters" % (lang, k, TITLE_MAX))
        if len(data.get("home_desc", "")) > DESC_MAX:
            errs.append("i18n/%s.json: home_desc longer than %d characters" % (lang, DESC_MAX))
        if not miss:
            d[lang] = data
    return d, errs


def load_pages(root):
    pages, errs = {}, []
    for lang in LANGS:
        for slug in PAGE_SLUGS:
            f = Path(root) / "content" / "pages" / SRC_OF.get(lang, lang) / (slug + ".md")
            if not f.is_file():
                continue
            try:
                meta, body = parse_front(f.read_text(encoding="utf-8"))
            except ValueError as ex:
                errs.append("%s: %s" % (f, ex)); continue
            for k in ("title", "description", "updated"):
                if not meta.get(k):
                    errs.append("%s/%s: missing %s" % (lang, f.name, k))
            if meta.get("updated") and not valid_date(meta["updated"]):
                errs.append("%s/%s: updated must look like 2026-10-31" % (lang, f.name))
            if len(meta.get("description", "")) > DESC_MAX:
                errs.append("%s/%s: description longer than %d characters" % (lang, f.name, DESC_MAX))
            if len(meta.get("title", "")) + len(" — play.ipe.rest") > TITLE_MAX:
                errs.append("%s/%s: title too long for the <title> limit" % (lang, f.name))
            errs += text_problems("%s/%s" % (lang, slug), meta.get("title", "") + meta.get("description", "") + body)
            pages[(lang, slug)] = (meta, body)
    return pages, errs


def parse_published(value):
    """'2026-11-01T09:30+09:00' -> aware datetime in KST, or None when it is not a real KST time"""
    if not PUBLISHED_RE.match(value or ""):
        return None
    try:
        return dt.datetime.fromisoformat(value).astimezone(KST)  # a real calendar date and clock time, at +09:00
    except ValueError:
        return None


def resolve_today(now=None):
    """the build's reference date (a KST calendar date): `now` (date / 'YYYY-MM-DD' / datetime) > $PLAY_NOW > the current KST date"""
    now = now or os.environ.get("PLAY_NOW") or dt.datetime.now(KST)
    if isinstance(now, str):
        if not valid_date(now):
            raise ValueError("--now / PLAY_NOW must be a real date like 2026-11-01, got %r" % now)
        return dt.date.fromisoformat(now)
    return now.astimezone(KST).date() if isinstance(now, dt.datetime) else now


def released(post, today):
    """a post is public from its KST publish date on (the whole day: the daily build runs once, at noon KST)"""
    return post["published"][:10] <= today.isoformat()


def copy_review_ok(value):
    m = re.fullmatch(r"iris (\d{4}-\d{2}-\d{2})", value or "")
    return bool(m and valid_date(m.group(1)))


def copy_review_gap(post):
    """files of a post published on/after COPY_REVIEW_FROM that lack `copy_review: iris YYYY-MM-DD` (held back, not an error)"""
    if parse_published(post["published"]) < COPY_REVIEW_FROM:
        return []
    return [v["file"] for v in post["langs"].values() if not copy_review_ok(v["copy_review"])]


def load_journal(root):
    """content/journal/<slug>.<lang>.md -> (posts newest first, errors).
    post = {slug, published, updated, langs: {lang: {title, description, excerpt, body}}}; every post has both journal languages.
    Builders never index p["langs"][lang] blindly: they go through post_langs() / ctx.posts_in(), so a page is made only for the
    languages a post really has."""
    jdir = Path(root) / "content" / JOURNAL_DIR
    errs, found = [], {}
    for f in sorted(jdir.glob("*.md")) if jdir.is_dir() else []:
        stem, _, lang = f.stem.rpartition(".")
        tag = "journal/" + f.name
        if not stem or lang not in JOURNAL_LANGS:
            errs.append("%s: file name must be <slug>.<%s>.md (journal posts are written in %s only)" % (
                tag, "|".join(JOURNAL_LANGS), " + ".join(JOURNAL_LANGS))); continue
        if not SLUG_RE.match(stem) or stem in RESERVED_SLUGS:
            errs.append("%s: slug %r must be lowercase letters, digits and single hyphens (and not %s)" % (tag, stem, "/".join(sorted(RESERVED_SLUGS)))); continue
        try:
            meta, body = parse_front(f.read_text(encoding="utf-8"))
        except ValueError as ex:
            errs.append("%s: %s" % (tag, ex)); continue
        if not meta.get("published") and meta.get("published_at"):
            meta["published"] = meta["published_at"]  # alias used by the manuscript drafts
        n0 = len(errs)
        for k in ("title", "description", "published"):
            if not meta.get(k):
                errs.append("%s: missing %s" % (tag, k))
        pub = parse_published(meta.get("published"))
        if meta.get("published") and not pub:
            errs.append("%s: published must be a KST time like 2026-11-01T09:30+09:00" % tag)
        upd = meta.get("updated") or (meta["published"][:10] if meta.get("published") else "")
        if upd and not (valid_date(upd) and (not pub or upd >= meta["published"][:10])):
            errs.append("%s: updated must look like 2026-11-01 and not be before published" % tag)
        if len(meta.get("description", "")) > DESC_MAX:
            errs.append("%s: description longer than %d characters" % (tag, DESC_MAX))
        if len(meta.get("excerpt", "")) > EXCERPT_MAX:
            errs.append("%s: excerpt longer than %d characters" % (tag, EXCERPT_MAX))
        if len(meta.get("title", "")) > TITLE_MAX:
            errs.append("%s: title longer than %d characters" % (tag, TITLE_MAX))
        if meta.get("lang") and meta["lang"] != lang:
            errs.append("%s: front matter lang %r does not match the file name" % (tag, meta["lang"]))
        if not body.strip():
            errs.append("%s: empty body" % tag)
        if re.search(r"(?m)^#\s", re.sub(r"(?ms)^`{3,}.*?(?:^`{3,}[ \t]*$|\Z)", "", body)):  # '# ' inside a code fence is fine
            errs.append("%s: body must not contain a '# ' heading (the title is the h1); use ## and below" % tag)
        errs += text_problems(tag, meta.get("title", "") + " " + meta.get("description", "") + " " + meta.get("excerpt", "") + " " + body)
        if len(errs) == n0:
            found.setdefault(stem, {})[lang] = {"title": meta["title"], "description": meta["description"],
                                                "excerpt": meta.get("excerpt") or meta["description"], "body": body,
                                                "published": meta["published"], "updated": upd,
                                                "file": f.name, "copy_review": meta.get("copy_review", "")}
    posts = []
    for slug, langs in found.items():
        missing = [l for l in MAIN_LANGS if l not in langs]
        if missing:
            errs.append("journal/%s: missing the %s version (every post needs en and ko)" % (slug, "/".join(missing))); continue
        if len({v["published"] for v in langs.values()}) != 1:
            errs.append("journal/%s: en and ko must have the same published time" % slug); continue
        posts.append({"slug": slug, "published": langs["en"]["published"], "updated": max(v["updated"] for v in langs.values()), "langs": langs})
    posts.sort(key=lambda p: (parse_published(p["published"]), p["slug"]), reverse=True)
    return posts, errs


def _bilingual(v, tag, errs):
    if not isinstance(v, dict) or any(not str(v.get(l, "")).strip() for l in MAIN_LANGS):
        errs.append("%s: needs a non-empty text for each of %s" % (tag, "/".join(MAIN_LANGS)))
        return
    for l in MAIN_LANGS:
        errs += text_problems("%s.%s" % (tag, l), str(v[l]))


def load_games(root):
    f = Path(root) / "content" / "games.json"
    if not f.is_file():
        return [], ["content/games.json: missing"]
    try:
        raw = json.loads(f.read_text(encoding="utf-8"))["games"]
    except (ValueError, KeyError, TypeError) as ex:
        return [], ["content/games.json: %s" % ex]
    errs = []
    ids = [g.get("id") for g in raw]
    if tuple(ids) != GAME_IDS:
        errs.append("games.json: games must be exactly %s in this order, got %s" % (", ".join(GAME_IDS), ids))
    for g in raw:
        tag = "games.json %s" % g.get("id")
        for k in ("name", "sub", "status", "platform", "pricing", "tagline"):
            _bilingual(g.get(k), "%s %s" % (tag, k), errs)
        if not isinstance(g.get("use_app_status", False), bool):
            errs.append("%s: use_app_status must be a boolean" % tag)
        if g.get("app_status") is not None:
            _bilingual(g["app_status"], "%s app_status" % tag, errs)
        if g.get("storeUrl") is not None:
            if not isinstance(g["storeUrl"], str) or not STORE_URL_RE.match(g["storeUrl"]):
                errs.append("%s: storeUrl must be an App Store link (https://apps.apple.com/app/...)" % tag)
        s = g.get("site")
        site_url = s.get("url") if isinstance(s, dict) else None
        site_host = r"https://%s\.ipe\.rest(?:/[^\s]*)?" % re.escape(str(g.get("id", "")))
        if not isinstance(s, dict) or not isinstance(site_url, str) or not isinstance(s.get("live"), bool):
            errs.append("%s: site must be an object with url (string) and live (boolean)" % tag)
        elif not re.fullmatch(site_host, site_url):
            errs.append("%s: site url must be https://%s.ipe.rest (the game's own site, never a store)" % (tag, g.get("id")))
        else:
            for key in ("localized", "localized_paths"):
                if not isinstance(s.get(key, False), bool):
                    errs.append("%s: site.%s must be a boolean" % (tag, key))
            pages = s.get("pages", {})
            if not isinstance(pages, dict) or any(
                l not in {SRC_OF.get(lang, lang) for lang in LANGS if lang != SOURCE_LANG}
                or not isinstance(href, str) or not re.fullmatch(site_host, href)
                for l, href in pages.items()
            ):
                errs.append("%s: site.pages must map supported non-English source languages to the game's own site" % tag)
        if not (Path(root) / "assets" / "games" / str(g.get("icon", "-"))).is_file():
            errs.append("%s: icon file missing" % tag)
        if g.get("category") not in CATEGORY_IDS:
            errs.append("%s: category must be one of %s" % (tag, ", ".join(CATEGORY_IDS)))
        if not (isinstance(g.get("accent"), list) and len(g["accent"]) == 2 and all(re.match(r"^#[0-9a-fA-F]{6}$", c) for c in g["accent"])):
            errs.append("%s: accent must be two #rrggbb colors" % tag)
        brief = g.get("pros") == [] and g.get("cons") == []
        for key, want in (("pros", 0 if brief else 3), ("cons", 0 if brief else 2)):
            items = g.get(key)
            if not isinstance(items, list) or len(items) != want:
                errs.append("%s: %s needs %d items" % (tag, key, want)); continue
            for i, it in enumerate(items):
                _bilingual(it.get("h"), "%s %s[%d].h" % (tag, key, i), errs)
                _bilingual(it.get("p"), "%s %s[%d].p" % (tag, key, i), errs)
        for key in ("privacy", "terms"):
            if g.get(key) is not None:
                _bilingual(g[key], "%s %s" % (tag, key), errs)
        j = g.get("journal") or {}
        journal_urls = []
        if g.get("journal") is not None:
            for k in ("label", "url"):
                _bilingual(j.get(k), "%s journal.%s" % (tag, k), errs)
            if isinstance(j.get("url"), dict):
                journal_urls.extend(j["url"].values())
            if "feed" in j:
                feed = j["feed"]
                if not isinstance(feed, dict) or not feed.get(SOURCE_LANG):
                    errs.append("%s: journal.feed needs an English fallback when present" % tag)
                else:
                    journal_urls.extend(feed.values())
        c = g.get("compare") or {}
        for row in COMPARE_ROWS:
            _bilingual(c.get(row), "%s compare.%s" % (tag, row), errs)
        if not g.get("platforms") or not g.get("genre"):
            errs.append("%s: platforms and genre are needed for JSON-LD" % tag)
        urls = [site_url if isinstance(site_url, str) else ""] + [x for k in ("privacy", "terms") if g.get(k) for x in g[k].values()] + journal_urls
        for u in urls:
            if not re.fullmatch(site_host, str(u)):
                errs.append("%s: link %s is not on the game's own site" % (tag, u))
    return raw, errs


def load_game_text(root, games):
    """content/i18n/games/<lang>.json -> merges the translated card copy into the games (g[field][lang]);
    -> (languages complete, errors).
    Shape: {"<game id>": {status, platform, pricing, tagline, pros: [{h, p}] x3, cons: [{h, p}] x2, journal_label, compare: {row: text}}}.
    Names stay as in English (no translated game names)."""
    done, errs = [], []
    by_id = {g.get("id"): g for g in games}
    for lang in MT_LANGS:
        f = Path(root) / "content" / "i18n" / "games" / (SRC_OF.get(lang, lang) + ".json")
        if not f.is_file():
            continue
        tag = "i18n/games/%s.json" % lang
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as ex:
            errs.append("%s: %s" % (tag, ex)); continue
        n0 = len(errs)
        if sorted(data) != sorted(by_id):
            errs.append("%s: needs exactly the games %s" % (tag, ", ".join(sorted(by_id)))); continue
        for gid, d in data.items():
            g, where = by_id[gid], "%s %s" % (tag, gid)

            def text(v, name):
                if not isinstance(v, str) or not v.strip():
                    errs.append("%s: %s is missing" % (where, name)); return ""
                errs.extend(text_problems("%s %s" % (where, name), v))
                return v
            vals = {k: text(d.get(k), k) for k in GAME_TEXT}
            items = {}
            for key in ("pros", "cons"):
                src = d.get(key)
                if not isinstance(src, list) or len(src) != len(g.get(key) or []):
                    errs.append("%s: %s needs %d items" % (where, key, len(g.get(key) or []))); continue
                items[key] = [(text((it or {}).get("h"), "%s[%d].h" % (key, i)), text((it or {}).get("p"), "%s[%d].p" % (key, i))) for i, it in enumerate(src)]
            label = text(d.get("journal_label"), "journal_label") if g.get("journal") else ""
            cmp_ = d.get("compare") if isinstance(d.get("compare"), dict) else {}
            cells = {r: text(cmp_.get(r), "compare." + r) for r in COMPARE_ROWS}
            if len(errs) > n0:
                continue
            for k, v in vals.items():
                g[k][lang] = v
            for key, pairs in items.items():
                for it, (h, p_) in zip(g[key], pairs):
                    it["h"][lang], it["p"][lang] = h, p_
            if g.get("journal"):
                g["journal"]["label"][lang] = label
            for r, v in cells.items():
                g["compare"][r][lang] = v
            g["name"][lang] = g["name"][SOURCE_LANG]  # names stay as in English
            if "sub" in g:
                g["sub"][lang] = g["sub"][SOURCE_LANG]
        if len(errs) == n0:
            done.append(lang)
    return done, errs


EN_LINK = ' hreflang="%s"' % SOURCE_LANG  # an <a> whose target is the English page of a game site / the journal


def loc_link(ctx, links, lang):
    """(href, attrs, mark) of a game link: the language's own page, else the English one -- which is then said openly: hreflang="en"
    and a localized "(in English)" mark (en_mark)"""
    if links.get(SRC_OF.get(lang, lang)):
        return links[SRC_OF.get(lang, lang)], "", ""
    mark = ctx.t(lang, "en_mark")
    return links[SOURCE_LANG], EN_LINK, (mark if mark.startswith("（") else " " + mark) if mark else ""


# ---------------------------------------------------------------- html pieces
def inline_js(root, name, langs=None):
    """assets/<name> without its leading comment, one line, for an inline <script> (no external load)"""
    src = (Path(root) / "assets" / name).read_text(encoding="utf-8")
    src = re.sub(r"/\*.*?\*/", "", src, count=1, flags=re.S)
    if langs is not None:
        src = src.replace("/*SUPPORTED*/[]", json.dumps(list(langs)))
    return re.sub(r"\s*\n\s*", "", src).strip()


def localtime_script():
    """ipe-localtime (kit copy, byte for byte, sha256-pinned by the kit) inlined: <time data-ipe-time> is stored in KST
    and shown in the reader's time zone. Inline on purpose (no external load)."""
    return kit_localtime.script_tag()


def time_tag(published):
    """<time> of a post time: ISO with +09:00 for machines, '2026-11-01 09:30 KST' as the static text (no JS / crawlers)"""
    return '<time datetime="%s" data-ipe-time dir="ltr">%s %s KST</time>' % (esc(published), esc(published[:10]), esc(published[11:16]))


class Ctx:
    def __init__(self, root, i18n, pages, games, langs, posts=()):
        self.root, self.i18n, self.pages, self.games, self.langs, self.posts = root, i18n, pages, games, langs, list(posts)
        self.journal_langs = [l for l in langs if l in JOURNAL_LANGS]

    def t(self, lang, key):
        # substitution keys {n} -> the whole catalog size (text that names the total). A key that play.js fills in at run
        # time (data-template: the count changes as the filter does) keeps its raw {n} in the HTML; the screen shows the right
        # number on first paint because play.js always runs update() once.
        if key in TEMPLATE_KEYS:
            return self.i18n[lang][key]
        return self.i18n[lang][key].replace("{n}", str(len(self.games)))

    def posts_in(self, lang):
        """posts that have a version in this language (newest first); [] for a language with no journal"""
        return [p for p in self.posts if lang in self.journal_langs and lang in p["langs"]]

    def journal_lang(self, lang):
        """the language whose journal a page in `lang` links to: its own, else the English original (decision 0087: en is the default)"""
        return lang if lang in self.journal_langs else SOURCE_LANG

    def sub(self, text):
        return (text.replace("{{OPERATOR}}", OPERATOR).replace("{{EMAIL}}", EMAIL).replace("{{EFFECTIVE}}", EFFECTIVE)
                .replace("{{SITE}}", SITE))


def post_langs(ctx, p):
    """the built languages this post has a version in"""
    return [l for l in ctx.journal_langs if l in p["langs"]]


def render(ctx, lang, *, path, title, desc, body, graph, alt, updated, og_type="website", noindex=False, hreflang=True, nav=""):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    name, og_loc, direction, short = LANGS[lang]
    jl = ctx.journal_lang(lang)  # en for a language without a journal of its own
    jattr = ' hreflang="%s"' % jl if jl != lang else ""
    canonical = url(path)
    head = ['<meta charset="utf-8">', '<meta name="viewport" content="width=device-width,initial-scale=1">',
            "<title>%s</title>" % esc(title), '<meta name="description" content="%s">' % esc(desc)]
    head.append('<meta name="robots" content="%s">' % ("noindex,follow" if noindex else "index,follow,max-image-preview:large"))
    head.append('<link rel="canonical" href="%s">' % esc(canonical))
    if hreflang and len(alt) > 1:
        head.append(kit_seo.alternate_links({l: url(pth) for l, pth in alt.items()}, url(alt.get("en", next(iter(alt.values()))))))
    head += ['<meta property="og:type" content="%s">' % og_type, '<meta property="og:site_name" content="ipe() Games">',
             '<meta property="og:title" content="%s">' % esc(title), '<meta property="og:description" content="%s">' % esc(desc),
             '<meta property="og:url" content="%s">' % esc(canonical), '<meta property="og:locale" content="%s">' % og_loc,
             '<meta property="og:image" content="%s">' % (SITE + OG_IMAGE), '<meta property="og:image:width" content="1200">',
             '<meta property="og:image:height" content="630">', '<meta name="twitter:card" content="summary_large_image">',
             '<meta name="twitter:title" content="%s">' % esc(title), '<meta name="twitter:description" content="%s">' % esc(desc),
             '<meta name="twitter:image" content="%s">' % (SITE + OG_IMAGE),
             '<meta name="theme-color" content="#fbfcfe" media="(prefers-color-scheme: light)">',
             '<meta name="theme-color" content="#0c1118" media="(prefers-color-scheme: dark)">',
             '<meta name="color-scheme" content="light dark">',
             THEME_HEAD_SCRIPT,
             '<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">',
             '<link rel="apple-touch-icon" href="/assets/icon-180.png">',
             '<link rel="preload" href="/assets/fonts/inter-400.woff2" as="font" type="font/woff2" crossorigin>',
             '<link rel="alternate" type="application/rss+xml" title="%s" href="%s">' % (esc(ctx.t(jl, "journal_feed_title")), esc(path_feed(jl))),
             '<link rel="stylesheet" href="/assets/play.css?v=%s">' % ASSET_V]
    if path == "/":
        head.append("<script>%s</script>" % inline_js(ctx.root, "langpick.js", ctx.langs))
    head.append(kit_seo.jsonld_script({"@context": "https://schema.org", "@graph": graph}))
    # language select (header): each option is this page in that language, or that language's home when this page has no version
    # there (a journal page in ja -> /ja/), never a page that does not exist. play.js un-hides it; without JS the same links sit in a <noscript> menu
    switch = "".join('<li><a href="%s" hreflang="%s" lang="%s"%s>%s</a></li>' % (
        esc(alt.get(l) or path_home(l)), l, l, ' aria-current="true"' if l == lang else "", esc(LANGS[l][0])) for l in ctx.langs)
    opts = "".join('<option value="%s" data-lang="%s" lang="%s"%s>%s</option>' % (
        esc(alt.get(l) or path_home(l)), l, l, " selected" if l == lang else "", esc(LANGS[l][0])) for l in ctx.langs)
    langsw = ('<select id="lang-select" class="langsel" autocomplete="off" aria-label="%s">%s</select>'
              '<script>%s</script>'
              '<noscript><style>.langsel{display:none}</style><details class="langsw"><summary aria-label="%s: %s">%s<span class="langsw__cur" aria-hidden="true">%s</span></summary>'
              '<ul class="langsw__list" aria-label="%s">%s</ul></details></noscript>') % (
        esc(t("lang_label")), opts, inline_js(ctx.root, "langsel.js"), esc(t("lang_label")), esc(name), GLOBE_ICON, esc(short), esc(t("lang_label")), switch)
    jhref, jnav_attr, jnav_mark = loc_link(ctx, {jl: path_journal(jl)}, lang)  # a language without its own journal says "(in English)" here too
    navlinks = [(path_home(lang) + "#games", t("nav_games"), "games", ""), (path_page(lang, "about"), t("nav_about"), "about", ""),
                (jhref, t("nav_journal") + jnav_mark, "journal", jnav_attr), (path_page(lang, "contact"), t("nav_contact"), "contact", "")]
    nav_html = "".join('<a href="%s"%s%s>%s</a>' % (esc(h), a, ' aria-current="page"' if nav == k else "", esc(label)) for h, label, k, a in navlinks)
    theme_btns = "".join('<button type="button" data-theme-set="%s" aria-pressed="false" aria-label="%s" title="%s">%s</button>' % (
        k, esc(t("theme_" + k)), esc(t("theme_" + k)), svg) for k, svg in THEME_ICONS)
    header = ('<header class="site-header"><div class="wrap bar"><a class="brand" href="%s" aria-label="ipe() Games"><span class="logo">ipe()</span>'
              '<span class="brand-sub">games</span></a><nav class="nav" aria-label="main">%s</nav>'
              '<div class="tools">%s<div class="themesw" role="group" aria-label="%s">%s</div></div></div></header>') % (
        esc(path_home(lang)), nav_html, langsw, esc(t("theme_label")), theme_btns)
    site_links = ('<li><a href="https://ipe.rest/" rel="noopener">ipe.rest</a></li><li><a href="%s">%s</a></li><li><a href="%s"%s>%s</a></li>'
                  '<li><a href="%s">%s</a></li><li><a href="%s">%s</a></li><li><a href="%s" rel="noopener">%s</a></li>') % (
        esc(path_page(lang, "about")), esc(t("footer_about")), esc(path_journal(jl)), jattr, esc(t("nav_journal") if jl == lang else t("journal_en")),
        esc(path_page(lang, "contact")), esc(t("nav_contact")),
        esc(path_page(lang, "privacy")), esc(t("nav_privacy")), esc(TERMS_URL), esc(t("footer_terms")))
    # footer (hub-0017/0018): the shape of the ipe.rest footer; the only links that leave the portal are ipe.rest and the common terms (games and their terms live on the cards)
    footer = ('<footer class="site-footer"><div class="wrap"><div class="foot-grid">'
              '<div class="foot-brand"><span class="logo">ipe()</span><p>%s<br>\u00a9 2026 %s</p><p class="mono small">%s</p><p class="small">%s</p></div>'
              '<div><h2 class="foot-h">%s</h2><ul>%s</ul></div>'
              '</div></div></footer>') % (
        esc(t("footer_line")), esc(OPERATOR), esc(t("footer_code")), esc(t("footer_tm")), esc(t("footer_site")), site_links)
    last = '<p class="updated mono">%s: <time datetime="%s">%s</time></p>' % (esc(t("updated_label")), esc(updated), esc(updated))
    # decision 0087: the nine non-native languages are AI translations -> a visible label + a link to the English original
    mt = ""
    if lang in MT_LANGS:
        mt = '<div class="mtnote" role="note"><div class="wrap"><p>%s <a href="%s" hreflang="%s">%s</a></p></div></div>' % (
            esc(t("ai_note")), esc(alt[SOURCE_LANG]), SOURCE_LANG, esc(t("ai_original")))
    return ('<!doctype html>\n<!-- %s -->\n<html lang="%s" dir="%s"><head>%s</head><body>'
            '<a class="skip" href="#main">%s</a>%s<main id="main">%s%s<div class="wrap">%s</div></main>%s'
            '<script src="/assets/play.js?v=%s" defer></script>%s%s</body></html>\n') % (
        GEN_MARK, lang, direction, "\n".join(head), esc(t("skip")), header, mt, body, last, footer, ASSET_V,
        localtime_script() if "data-ipe-time" in body else "", GA_SNIPPET)


def breadcrumb_html(items):
    return '<nav class="crumbs" aria-label="breadcrumb">%s</nav>' % " › ".join(
        '<a href="%s">%s</a>' % (esc(h), esc(l)) if h else "<span>%s</span>" % esc(l) for h, l in items)


def breadcrumb_ld(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": l, **({"item": url(h)} if h else {})} for i, (h, l) in enumerate(items)]}


def website_ld(lang):
    return {"@type": "WebSite", "@id": SITE + "/#website", "url": SITE + "/", "name": "ipe() Games", "inLanguage": lang,
            "publisher": {"@id": ORG_ID}}


def game_ld(g, lang):
    # Confirmed facts only. A game without a public site is still listed on the hub.
    site = g["site"]
    return {"@type": "VideoGame", "@id": SITE + "/#" + g["id"], "name": g["name"]["en"],
            **({"url": site["url"]} if site["live"] else {}),
            **({"sameAs": store_display_url(g["storeUrl"])} if g.get("storeUrl") else {}),
            "description": g["tagline"][lang], "inLanguage": lang, "genre": g["genre"],
            "applicationCategory": "GameApplication", "gamePlatform": g["platforms"],
            "image": SITE + game_icon(g), "creator": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID}}


def num(n):
    return "%02d" % n


# ---------------------------------------------------------------- page builders
def game_icon(g):
    path = "/assets/games/" + g["icon"]
    return path + "?v=" + g["icon_version"] if g.get("icon_version") else path


def game_status(ctx, g, lang, *, comparison=False):
    # a released game (storeUrl) says so, not "coming soon", in the card badge, the compare table and the compare cards alike
    # (the badge uses game_card's own app_status path; these callers share this one so no cell can drift from the badge)
    if g.get("storeUrl"):
        fields = g["compare"] if comparison else g
        return fields["status"][lang]
    if g["site"]["live"] and not g.get("use_app_status"):
        return ctx.t(lang, "g_live")
    fields = g["compare"] if comparison else g
    return fields["status"][lang]


def game_card(ctx, lang, g):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    pros = "".join("<li><strong>%s</strong> %s</li>" % (esc(x["h"][lang]), esc(x["p"][lang])) for x in g["pros"])
    cons = "".join("<li><strong>%s</strong> %s</li>" % (esc(x["h"][lang]), esc(x["p"][lang])) for x in g["cons"])
    details = ('<details class="game-details"><summary>%s</summary><div class="cols"><div><h4>%s</h4><ol>%s</ol></div>'
               '<div><h4>%s</h4><ol>%s</ol></div></div></details>' %
               (esc(t("g_details")), esc(t("g_likes")), pros, esc(t("g_nots")), cons)) if pros else ""
    pricing = g["pricing"][lang]
    price = '<p class="price">%s</p>' % esc(pricing) if pricing != "—" else ""
    j = g.get("journal")
    # the visit button renders only while site.live is true: the url is always in the data, so a site that is not up yet
    # needs no change besides flipping the flag when it goes live
    buttons = []
    links = []
    site = g["site"]
    if site["live"]:
        url, attrs, mark = site["url"], "", ""
        if "pages" in site:
            url, attrs, mark = loc_link(ctx, {SOURCE_LANG: url, **site["pages"]}, lang)
        elif lang != SOURCE_LANG:
            if site.get("localized"):
                url = f"{url.rstrip('/')}/{lang}/"
            elif site.get("localized_paths"):
                url = f"{url.rstrip('/')}/{lang.lower()}/"
        button_class = "btn ghost" if g.get("storeUrl") else "btn"
        mark_html = '<span class="site-lang">%s</span>' % esc(mark) if mark else ""
        buttons.append('<a class="%s" href="%s" rel="noopener" data-game="%s" data-placement="card"%s><span class="btn-label">%s<span class="sr-only">: %s</span>%s</span> <span aria-hidden="true">→</span></a>' % (
            button_class, esc(url), esc(g["id"]), attrs, esc(t("g_visit")), esc(g["name"][lang]), mark_html))
    if j:
        h, a, m = loc_link(ctx, j["url"], lang)
        links.append('<a class="textlink" href="%s" rel="noopener"%s>%s</a>' % (esc(h), a, esc("%s: %s%s" % (j["label"][lang], t("g_blog"), m))))
    for key, label in (("privacy", "nav_privacy"), ("terms", "g_terms")):
        if g.get(key):
            h, a, m = loc_link(ctx, g[key], lang)
            links.append('<a class="textlink" href="%s" rel="noopener"%s>%s</a>' % (esc(h), a, esc(t(label) + m)))
    sub = g["sub"][lang] if g["sub"][lang] != g["name"][lang] else ""
    live = site["live"]
    # the status badge: a released game says so. A per-game app_status (en/ko) wins; other languages, and any game without
    # one, use the language's own g_released so the release mark reads in all 12 languages instead of falling back to English.
    if g.get("storeUrl"):
        status = (g.get("app_status") or {}).get(lang) or t("g_released")
    else:
        status = game_status(ctx, g, lang)
    status_style = ' style="font-size:inherit"' if g.get("use_app_status") else ""
    pre = "" if live or not details or g["status"]["en"] in ("Coming soon", "Website in preparation") else '<span class="badge pre">%s</span>' % esc(t("g_prerelease"))
    beta = '<span class="badge beta">%s</span>' % esc(t("g_testflight")) if "testflight" in g["status"]["en"].lower() else ""
    # a released game's store button: the App Store link with its campaign token, tracked like every other card button
    store = ('<a class="btn store" href="%s" rel="noopener" data-game="%s" data-placement="card" data-store="appstore">%s <span aria-hidden="true">→</span></a>' % (
        esc(g["storeUrl"]), esc(g["id"]), esc(t("g_appstore")))) if g.get("storeUrl") else ""
    if store:
        buttons.insert(0, store)
    action_group = '<div class="game-actions">%s</div>' % "".join(buttons) if buttons else ""
    link_group = '<p class="links">%s</p>' % " ".join(links)
    return ('<article class="game" id="%s" data-category="%s" style="--a:%s;--a2:%s"><header class="game-head"><img class="game-icon" src="%s" width="64" height="64" alt="">'
            '<div class="game-heading"><h3>%s</h3>%s</div><p class="meta"><span class="game-category">%s</span><span class="badge"%s>%s</span>%s%s<span class="plat">%s</span></p></header>'
            '<div class="game-intro"><p class="tagline">%s</p>%s%s</div>%s%s</article>') % (
        g["id"], g["category"], g["accent"][0], g["accent"][1], esc(game_icon(g)), esc(g["name"][lang]),
        ('<p class="sub">%s</p>' % esc(sub)) if sub else "", esc(t("filter_" + g["category"])), status_style, esc(status),
        pre, beta, esc(g["platform"][lang]),
        esc(g["tagline"][lang]), price, details, link_group, action_group)


def compare_cell(ctx, g, row, lang):
    if row == "status":
        return game_status(ctx, g, lang, comparison=True)
    return g["compare"][row][lang]


def compare_html(ctx, lang):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    row_heading = ' style="position:sticky;left:0;background:var(--bg)"'
    head = "".join('<th scope="col" style="--a:%s;--a2:%s;min-width:9rem">%s</th>' % (
        g["accent"][0], g["accent"][1], esc(g["name"][lang])) for g in ctx.games)
    rows = ""
    for r in COMPARE_ROWS:
        rows += '<tr><th scope="row"%s>%s</th>%s</tr>' % (
            row_heading, esc(t("row_" + r)), "".join("<td>%s</td>" % esc(compare_cell(ctx, g, r, lang)) for g in ctx.games))
    table = ('<div class="cmp-wide" role="region" aria-label="%s" tabindex="0"><table class="cmp"><caption class="sr-only">%s</caption>'
             '<thead><tr><th scope="col"%s><span class="sr-only">%s</span></th>%s</tr></thead>'
             '<tbody>%s</tbody></table></div>') % (esc(t("compare_h")), esc(t("compare_h")), row_heading, esc(t("compare_game")), head, rows)
    cards = ""
    for g in ctx.games:
        dl = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (esc(t("row_" + r)), esc(compare_cell(ctx, g, r, lang))) for r in COMPARE_ROWS)
        cards += '<article class="cmp-card" style="--a:%s;--a2:%s"><h3>%s</h3><dl>%s</dl></article>' % (g["accent"][0], g["accent"][1], esc(g["name"][lang]), dl)
    return table + '<div class="cmp-cards">%s</div>' % cards


def build_home(ctx, lang):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    cards = list(ctx.games)
    by_id = {g["id"]: g for g in cards}
    hero = ('<section class="hero"><div class="wrap"><p class="code mono">%s</p><h1>%s</h1><p class="hero-sub">%s</p>'
            '<p class="hero-actions"><a class="btn" href="#games">%s <span aria-hidden="true">↓</span></a></p></div></section>') % (
        esc(t("hero_code")), esc(t("hero_h1")), esc(t("hero_sub")), esc(t("hero_cta")))
    counts = {c: sum(g["category"] == c for g in cards) for c in CATEGORY_IDS}
    filter_buttons = "".join(
        '<button type="button" data-filter="%s" aria-pressed="%s" aria-controls="game-list">%s <span class="filter-count" aria-hidden="true">%d</span></button>' % (
            c, "true" if c == "all" else "false", esc(t("filter_" + c)), len(cards) if c == "all" else counts[c])
        for c in ("all",) + CATEGORY_IDS)
    filters = ('<div class="catalog-tools"><div class="filters" data-filters role="group" aria-label="%s" hidden>%s</div>'
               '<p class="filter-results" data-filter-results data-template="%s" role="status" aria-live="polite" aria-atomic="true" hidden>%s</p></div>') % (
        esc(t("filter_aria")), filter_buttons,
        # data-template stays the raw "{n}" template play.js fills in; the node text is the whole-catalog count for the first paint
        esc(t("filter_results")), esc(t("filter_results").replace("{n}", str(len(cards)))))
    principles = ""
    for n in range(1, 6):
        kept = "".join('<li><img src="%s" width="24" height="24" alt="">%s</li>' % (esc(game_icon(by_id[i])), esc(by_id[i]["name"][lang])) for i in PRINCIPLE_GAMES[n])
        principles += ('<li class="principle"><span class="pn mono">%s</span><div><h3>%s</h3><p>%s</p><p class="kept"><span class="mono">%s</span></p><ul class="chips">%s</ul></div></li>') % (
            num(n), esc(t("p%d_h" % n)), esc(t("p%d_p" % n)), esc(t("phil_kept")), kept)
    phil = ('<section class="sec" id="philosophy"><div class="wrap"><h2><span class="sn mono">02</span>%s</h2><p class="rest">%s</p>'
            '<ol class="principles">%s</ol></div></section>') % (esc(t("phil_h")), esc(t("phil_rest")), principles)
    games = ('<section class="sec tint" id="games"><div class="wrap"><h2><span class="sn mono">01</span>%s</h2><p class="lead">%s</p>%s'
             '<div class="game-list" id="game-list">%s</div></div></section>') % (
        esc(t("games_h")), esc(t("games_lead")), filters, "".join(game_card(ctx, lang, g) for g in ctx.games))
    cmp_ = ('<section class="sec" id="compare"><div class="wrap"><h2><span class="sn mono">03</span>%s</h2><p class="lead">%s</p>%s<p class="note">%s</p></div></section>') % (
        esc(t("compare_h")), esc(t("compare_lead")), compare_html(ctx, lang), esc(t("compare_note")))
    choose_items = "".join('<li><span>%s</span><a class="btn ghost" href="#%s">%s <span aria-hidden="true">→</span></a></li>' % (
        esc(t(CHOOSE_KEY[g["id"]]) if g["id"] in CHOOSE_KEY else g["tagline"][lang]), g["id"], esc(g["name"][lang])) for g in ctx.games)
    choose = ('<section class="sec tint" id="choose"><div class="wrap"><h2><span class="sn mono">04</span>%s</h2><p class="lead">%s</p><ul class="choose">%s</ul></div></section>') % (
        esc(t("choose_h")), esc(t("choose_lead")), choose_items)
    made_items = ""
    for g in ctx.games:
        j = g.get("journal")
        if not j:
            continue
        jh, ja_, jm = loc_link(ctx, j["url"], lang)
        feed_link = ""
        if j.get("feed"):
            fh, fa, fm = loc_link(ctx, j["feed"], lang)
            feed_link = ' <a class="textlink" href="%s" rel="noopener"%s>%s</a>' % (esc(fh), fa, esc(t("made_feed") + fm))
        made_items += (
            '<li style="--a:%s;--a2:%s"><div><h3>%s</h3><p class="meta"><span class="badge">%s</span></p></div><p class="links">'
            '<a class="textlink" href="%s" rel="noopener"%s>%s</a>%s</p></li>') % (
            g["accent"][0], g["accent"][1], esc(g["name"][lang]), esc(t("made_now")), esc(jh), ja_,
            esc(j["label"][lang] + ": " + t("made_read") + jm), feed_link)
    made = ('<section class="sec" id="made"><div class="wrap"><h2><span class="sn mono">05</span>%s</h2><p class="lead">%s</p><ul class="made">%s</ul></div></section>') % (
        esc(t("made_h")), esc(t("made_lead")), made_items)
    # recent posts only where the journal is written in this language (en/ko): an English card list inside a page that says
    # lang="ja" would mix languages; the ja reader still reaches the English journal from the nav and footer
    posts = ctx.posts_in(lang)
    journal = journal_section(ctx, lang, num(6), posts) if posts else ""
    studio = ('<section class="sec%s" id="studio"><div class="wrap"><h2><span class="sn mono">%s</span>%s</h2><p class="lead">%s</p>'
              '<p class="links"><a class="textlink" href="https://ipe.rest/" rel="noopener">%s</a> <a class="textlink" href="https://idle.ipe.rest/" rel="noopener">%s</a> '
              '<a class="textlink" href="%s">%s</a></p></div></section>') % (
        "" if posts else " tint", num(7 if posts else 6), esc(t("ipe_h")), esc(t("ipe_p")), esc(t("ipe_studio")), esc(t("ipe_music")), esc(path_page(lang, "contact")), esc(t("ipe_contact")))
    graph = [ORG, website_ld(lang)] + [game_ld(g, lang) for g in ctx.games]
    alt = {l: path_home(l) for l in ctx.langs}
    return path_home(lang), render(ctx, lang, path=path_home(lang), title=t("home_title"), desc=t("home_desc"), body=hero + games + phil + cmp_ + choose + made + journal + studio,
                                   graph=graph, alt=alt, updated=home_updated(ctx, lang), nav="")


def home_updated(ctx, lang):
    return max([HOME_UPDATED] + [p["langs"][lang]["updated"] for p in ctx.posts_in(lang)])


def post_card(lang, p):
    v = p["langs"][lang]  # callers pass only posts from ctx.posts_in(lang)
    return ('<article class="journal-card"><a class="journal-card__link" href="%s">%s<h3>%s</h3><p>%s</p></a></article>') % (
        esc(path_post(lang, p["slug"])), time_tag(p["published"]), esc(v["title"]), esc(v["excerpt"]))


def journal_section(ctx, lang, number, posts):
    """home: the newest HOME_CARDS posts in this language, generated from the same sources as the list (no JS)"""
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    cards = "".join(post_card(lang, p) for p in posts[:HOME_CARDS])
    return ('<section class="sec tint" id="journal"><div class="wrap"><div class="journal__head"><h2><span class="sn mono">%s</span>%s</h2>'
            '<a class="textlink journal__all" href="%s">%s <span aria-hidden="true">→</span></a></div><p class="lead">%s</p>'
            '<div class="journal__grid">%s</div></div></section>') % (
        number, esc(t("journal_h")), esc(path_journal(lang)), esc(t("journal_all")), esc(t("journal_lead")), cards)


def journal_title(ctx, lang, title):
    full = "%s — play.ipe.rest" % title
    return full if len(full) <= TITLE_MAX else title


def build_journal_list(ctx, lang):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    pth = path_journal(lang)
    crumbs = [(path_home(lang), t("crumb_home")), (None, t("journal_h"))]
    posts = ctx.posts_in(lang)
    if posts:
        items = "".join('<li class="jitem">%s<h2><a href="%s">%s</a></h2><p>%s</p></li>' % (
            time_tag(p["published"]), esc(path_post(lang, p["slug"])), esc(p["langs"][lang]["title"]), esc(p["langs"][lang]["excerpt"])) for p in posts)
        main = '<ol class="jlist">%s</ol>' % items
    else:
        main = '<p class="jempty">%s</p>' % esc(t("journal_empty"))
    body = ('<div class="wrap">%s<section class="prose jhead"><h1>%s</h1><p class="lead">%s</p></section>%s'
            '<p class="jfoot"><a class="textlink" href="%s">%s</a></p></div>') % (
        breadcrumb_html(crumbs), esc(t("journal_h")), esc(t("journal_lead")), main, esc(path_feed(lang)), esc(t("journal_rss")))
    page_ld = {"@type": "CollectionPage", "@id": url(pth) + "#page", "url": url(pth), "name": t("journal_h"), "description": t("journal_desc"),
               "inLanguage": lang, "isPartOf": {"@id": SITE + "/#website"}}
    if posts:
        page_ld["mainEntity"] = {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": url(path_post(lang, p["slug"]))} for i, p in enumerate(posts)]}
    updated = max([p["langs"][lang]["updated"] for p in posts] or [SITE_UPDATED])
    return pth, render(ctx, lang, path=pth, title="%s — play.ipe.rest" % t("journal_h"), desc=t("journal_desc"), body=body,
                       graph=[ORG, website_ld(lang), page_ld, breadcrumb_ld(crumbs)], alt={l: path_journal(l) for l in ctx.journal_langs},
                       updated=updated, noindex=not posts, nav="journal")


def build_post(ctx, lang, p):
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    v = p["langs"][lang]
    pth = path_post(lang, p["slug"])
    crumbs = [(path_home(lang), t("crumb_home")), (path_journal(lang), t("journal_h")), (None, v["title"])]
    body = ('<div class="wrap">%s<article class="prose post"><h1>%s</h1><p class="post-meta">%s</p>%s'
            '<p class="jfoot"><a class="textlink" href="%s"><span aria-hidden="true">←</span>&nbsp;%s</a></p></article></div>') % (
        breadcrumb_html(crumbs), esc(v["title"]), time_tag(p["published"]), markdown(ctx.sub(v["body"])), esc(path_journal(lang)), esc(t("journal_back")))
    ld = {"@type": "BlogPosting", "@id": url(pth) + "#article", "url": url(pth), "mainEntityOfPage": {"@type": "WebPage", "@id": url(pth)},
          "headline": v["title"], "description": v["description"], "inLanguage": lang, "datePublished": p["published"],
          "dateModified": p["published"] if v["updated"] == p["published"][:10] else v["updated"], "image": SITE + OG_IMAGE,
          "isAccessibleForFree": True, "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID}, "isPartOf": {"@id": SITE + "/#website"}}
    return pth, render(ctx, lang, path=pth, title=journal_title(ctx, lang, v["title"]), desc=v["description"], body=body,
                       graph=[ORG, website_ld(lang), ld, breadcrumb_ld(crumbs)], alt={l: path_post(l, p["slug"]) for l in post_langs(ctx, p)},
                       updated=v["updated"], og_type="article", nav="journal")


def rfc822(published):
    d = parse_published(published)
    return "%s, %02d %s %d %02d:%02d:00 +0900" % ("Mon Tue Wed Thu Fri Sat Sun".split()[d.weekday()], d.day,
                                                  "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[d.month - 1], d.year, d.hour, d.minute)


def build_feed(ctx, lang):
    """RSS 2.0 of the journal in one language; lastBuildDate = newest post (deterministic, not the build time)"""
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', "<!-- %s -->" % GEN_MARK,
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
            "<title>%s</title>" % esc(t("journal_feed_title")), "<link>%s</link>" % esc(url(path_journal(lang))),
            '<atom:link href="%s" rel="self" type="application/rss+xml"/>' % esc(url(path_feed(lang))),
            "<description>%s</description>" % esc(t("journal_desc")), "<language>%s</language>" % lang]
    posts = ctx.posts_in(lang)
    if posts:
        rows.append("<lastBuildDate>%s</lastBuildDate>" % rfc822(posts[0]["published"]))
    for p in posts:
        link = esc(url(path_post(lang, p["slug"])))
        rows.append("<item><title>%s</title><link>%s</link><guid isPermaLink=\"true\">%s</guid><pubDate>%s</pubDate><description>%s</description></item>" % (
            esc(p["langs"][lang]["title"]), link, link, rfc822(p["published"]), esc(p["langs"][lang]["excerpt"])))
    rows.append("</channel></rss>")
    return "\n".join(rows) + "\n"


def build_page(ctx, lang, slug):
    meta, md = ctx.pages[(lang, slug)]
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    crumbs = [(path_home(lang), t("crumb_home")), (None, meta["title"])]
    body = '<div class="wrap">%s<article class="prose"><h1>%s</h1>%s</article></div>' % (
        breadcrumb_html(crumbs), esc(meta["title"]), markdown(ctx.sub(md)))
    page_ld = {"@type": {"about": "AboutPage", "contact": "ContactPage"}.get(slug, "WebPage"), "@id": url(path_page(lang, slug)) + "#page",
               "url": url(path_page(lang, slug)), "name": meta["title"], "description": meta["description"], "inLanguage": lang,
               "dateModified": meta["updated"], "isPartOf": {"@id": SITE + "/#website"}}
    graph = [ORG, website_ld(lang), page_ld, breadcrumb_ld(crumbs)]
    alt = {l: path_page(l, slug) for l in ctx.langs if (l, slug) in ctx.pages}
    return path_page(lang, slug), render(ctx, lang, path=path_page(lang, slug), title="%s — play.ipe.rest" % meta["title"],
                                         desc=meta["description"], body=body, graph=graph, alt=alt, updated=meta["updated"],
                                         nav=slug if slug in ("about", "contact") else "")


def build_404(ctx):
    lang = "en"
    t = lambda k: ctx.t(lang, k)  # noqa: E731
    body = '<div class="wrap prose"><h1>404</h1><p class="lead">%s</p><p><a class="btn" href="/">%s</a></p></div>' % (esc(t("nf_p")), esc(t("nav_home")))
    return render(ctx, lang, path="/404.html", title="404 — play.ipe.rest", desc=t("nf_h"), body=body, graph=[ORG, website_ld(lang)],
                  alt={"en": "/"}, updated=SITE_UPDATED, noindex=True, hreflang=False).replace(
        '<link rel="canonical" href="%s">' % (SITE + "/404.html"), "")


# ---------------------------------------------------------------- site files
def sitemap_entries(ctx):
    """[(path, lastmod, {lang: path})]"""
    ents = []
    for l in ctx.langs:
        ents.append((path_home(l), home_updated(ctx, l), {x: path_home(x) for x in ctx.langs}))
    for slug in PAGE_SLUGS:
        for l in ctx.langs:
            if (l, slug) in ctx.pages:
                ents.append((path_page(l, slug), ctx.pages[(l, slug)][0]["updated"], {x: path_page(x, slug) for x in ctx.langs if (x, slug) in ctx.pages}))
    # the journal exists in JOURNAL_LANGS only; a journal list with no post is noindex and stays out of the sitemap
    jl = [l for l in ctx.journal_langs if ctx.posts_in(l)]
    for l in jl:
        ents.append((path_journal(l), max(p["langs"][l]["updated"] for p in ctx.posts_in(l)), {x: path_journal(x) for x in jl}))
    for p in ctx.posts:
        pl = post_langs(ctx, p)
        for l in pl:
            ents.append((path_post(l, p["slug"]), p["langs"][l]["updated"], {x: path_post(x, p["slug"]) for x in pl}))
    return ents


def build_sitemap(ctx):
    rows = ['<?xml version="1.0" encoding="UTF-8"?>', "<!-- %s -->" % GEN_MARK,
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for pth, lm, alts in sitemap_entries(ctx):
        rows.append("<url><loc>%s</loc><lastmod>%s</lastmod>" % (esc(url(pth)), lm))
        if len(alts) > 1:
            for l, ap in alts.items():
                rows.append('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (l, esc(url(ap))))
            rows.append('<xhtml:link rel="alternate" hreflang="x-default" href="%s"/>' % esc(url(alts.get("en", next(iter(alts.values()))))))
        rows.append("</url>")
    rows.append("</urlset>")
    return "\n".join(rows) + "\n"


def build_robots():
    rows = ["# %s" % GEN_MARK, "User-agent: *", "Allow: /", ""]
    for b in BOTS:
        rows += ["User-agent: %s" % b, "Allow: /", ""]
    rows += ["Sitemap: %s/sitemap.xml" % SITE, ""]
    return "\n".join(rows)


def build_llms(ctx):
    en = ctx.i18n["en"]
    ngames = len(ctx.games)
    public_sites = sum(g["site"]["live"] for g in ctx.games)
    rows = ["# ipe() Games", "", "> %s" % ctx.t("en", "home_desc"), "",
            "play.ipe.rest is the portal for the games made by ipe() (https://ipe.rest/). It lists %d games and links to %d official game sites. "
            "The portal has no accounts or ads and collects only basic visit statistics through Google Analytics. The footer links to the common ipe() terms. "
            "The journal covers turn-based games, games for short breaks and how ipe() makes games." % (ngames, public_sites), "",
            "## The games", ""]
    for g in ctx.games:
        name, site = g["name"]["en"], g["site"]
        title = "[%s](%s)" % (name, site["url"]) if site["live"] else name
        if g.get("storeUrl"):
            status = g["app_status"]["en"] if g.get("app_status") else ctx.t("en", "g_released")
            store = store_display_url(g["storeUrl"])
            if "appstore" in store or "apps.apple.com" in store:
                status += " — %s" % store
        else:
            status = game_status(ctx, g, "en")
        pricing = g["pricing"]["en"]
        price = " Pricing: %s." % pricing.rstrip(".") if pricing != "—" else ""
        rows.append("- %s: %s Status: %s. Platform: %s.%s" % (
            title, g["tagline"]["en"], status, g["platform"]["en"].rstrip("."), price))
    rows += ["", "## How ipe makes games", ""]
    for n in range(1, 6):
        rows.append("- %s: %s" % (en["p%d_h" % n], en["p%d_p" % n]))
    if ctx.posts:
        rows += ["", "## Journal", "", "RSS: %s%s" % (SITE, path_feed("en")), ""]
        rows += ["- [%s](%s%s): %s" % (p["langs"]["en"]["title"], SITE, path_post("en", p["slug"]), p["langs"]["en"]["description"]) for p in ctx.posts]
    rows += ["", "## Pages", "", "- [Home](%s/): %s" % (SITE, en["hero_h1"]),
             "- [About](%s%s): what this portal is and who makes the games" % (SITE, path_page("en", "about")),
             "- [Contact](%s%s): email and questions" % (SITE, path_page("en", "contact")),
             "- [Journal](%s%s): %s" % (SITE, path_journal("en"), en["journal_lead"]),
             "- [Privacy Policy](%s%s)" % (SITE, path_page("en", "privacy")), "",
             "## Languages", "", "The site is available in %d languages: %s. English is at the root; every other language lives under /<code>/ "
             "(for example /ko/, /ja/). English and Korean are written by ipe(); %s are AI translations of the English original, "
             "marked as such on every page. The journal is written in %s only." % (
                 len(ctx.langs), ", ".join("%s (%s)" % (EN_NAMES[l], l) for l in ctx.langs),
                 ", ".join(EN_NAMES[l] for l in ctx.langs if l in MT_LANGS) or "no languages",
                 " and ".join(EN_NAMES[l] for l in ctx.journal_langs)), "",
             "## Contact and operator", "", "%s — %s" % (OPERATOR, EMAIL), ""]
    return "\n".join(rows)


# ---------------------------------------------------------------- orchestration
def make_ctx(root, now=None):
    root = Path(root)
    i18n, errs = load_i18n(root)
    pages, e2 = load_pages(root)
    games, e3 = load_games(root)
    game_langs, e5 = load_game_text(root, games) if not e3 else ([], [])
    posts, e4 = load_journal(root)
    today = resolve_today(now)
    total = len(posts)
    dated = [p for p in posts if released(p, today)]  # the date gate: a post dated after `today` (KST) is on no page, feed or sitemap
    gaps = {p["slug"]: copy_review_gap(p) for p in dated}
    posts = [p for p in dated if not gaps[p["slug"]]]
    errs += e2 + e3 + e5 + e4

    def has(l):
        return {"i18n": l in i18n, "pages": all((l, s) in pages for s in PAGE_SLUGS), "games": l in MAIN_LANGS or l in game_langs}
    langs = [l for l in LANGS if all(has(l).values())]
    if "en" not in langs or "ko" not in langs:
        errs.append("en and ko must both be complete (i18n + %s)" % " + ".join(PAGE_SLUGS))
    for l in MT_LANGS:  # a language is built whole or not at all: half a translation is an error, not a silent skip
        h = has(l)
        started = l in i18n or any((l, s) in pages for s in PAGE_SLUGS) or (Path(root) / ("content/i18n/games/%s.json" % SRC_OF.get(l, l))).is_file()
        if started and not all(h.values()):
            errs.append("%s: translation is incomplete — missing %s" % (l, ", ".join(k for k, v in h.items() if not v)))
    ctx = Ctx(root, i18n, pages, games, langs, posts)
    ctx.today, ctx.scheduled = today, total - len(dated)
    ctx.held = [f for p in dated for f in gaps[p["slug"]]]
    return ctx, errs


def build_all(ctx):
    """-> {relative file path: text}"""
    files = {}

    def put(path, text):
        files[path.lstrip("/") + "index.html" if path.endswith("/") else path.lstrip("/")] = text

    for l in ctx.langs:
        put(*build_home(ctx, l))
        for slug in PAGE_SLUGS:
            put(*build_page(ctx, l, slug))
    for l in ctx.journal_langs:  # no /ja/journal/: the journal is en + ko only
        put(*build_journal_list(ctx, l))
        files[path_feed(l).lstrip("/")] = build_feed(ctx, l)
        for p in ctx.posts_in(l):
            put(*build_post(ctx, l, p))
    for old, target in LEGACY_PATHS.items():
        for slug in [""] + list(PAGE_SLUGS):
            files[old + "/" + slug + ("/" if slug else "") + "index.html"] = build_legacy_stub(target + slug + ("/" if slug else ""))
    files["404.html"] = build_404(ctx)
    files["sitemap.xml"] = build_sitemap(ctx)
    files["robots.txt"] = build_robots()
    files["llms.txt"] = build_llms(ctx)
    return files


def build_legacy_stub(target):
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="robots" content="noindex,follow"><link rel="canonical" href="https://play.ipe.rest%s">'
            '<meta http-equiv="refresh" content="0; url=%s"><title>play.ipe.rest</title></head>'
            '<body><p><a href="%s">play.ipe.rest</a></p></body></html>\n') % (target, target, target)


def clean(root):
    root = Path(root)
    for name in list(PAGE_SLUGS) + [JOURNAL_DIR] + [l for l in LANGS if l != "en"] + list(LEGACY_PATHS):
        d = root / name
        if d.is_dir():
            shutil.rmtree(d)
    for name in ("index.html", "404.html", "sitemap.xml", "robots.txt", "llms.txt"):
        f = root / name
        if f.is_file():
            f.unlink()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--check", action="store_true", help="validate sources only")
    ap.add_argument("--now", metavar="YYYY-MM-DD", help="build as of this KST date: posts dated later stay out of every page, feed and sitemap "
                    "(default: $PLAY_NOW, else today in KST)")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    try:
        ctx, errs = make_ctx(root, a.now)
    except ValueError as ex:
        print("build_site: %s" % ex, file=sys.stderr)
        return 2
    if errs:
        print("build_site: %d problem(s)\n  %s" % (len(errs), "\n  ".join(errs)), file=sys.stderr)
        return 1
    for f in ctx.held:
        print("build_site: warning: %s has no copy_review (iris YYYY-MM-DD) — not published" % f, file=sys.stderr)
    files = build_all(ctx)
    if a.check:
        print("build_site: sources OK — %d language(s), %d game(s), %d file(s) would be written, %d journal post(s) live, %d scheduled (as of %s)" % (len(ctx.langs), len(ctx.games), len(files), len(ctx.posts), ctx.scheduled, ctx.today))
        return 0
    clean(root)
    for rel, text in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    print("build_site: wrote %d file(s) — %d language(s), %d game(s), %d journal post(s) live, %d scheduled (as of %s)" % (len(files), len(ctx.langs), len(ctx.games), len(ctx.posts), ctx.scheduled, ctx.today))
    return 0


if __name__ == "__main__":
    sys.exit(main())
