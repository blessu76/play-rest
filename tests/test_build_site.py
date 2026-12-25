"""build_site: structure, policy rules (no store links / prices / ratings / emoji / banned words), SEO output."""
import hashlib
import html
import json
import re
import shutil
import unittest

from helpers import REPO, bs, build, jsonld, make_site

PAGES = ["", "about/", "privacy/", "contact/"]
GAMES = {"iltonggi": "https://iltonggi.ipe.rest", "inkisle": "https://inkisle.ipe.rest",
         "patchland": "https://patchland.ipe.rest", "claimball": "https://claimball.ipe.rest",
         "sunmeld": "https://sunmeld.ipe.rest", "tottertop": "https://tottertop.ipe.rest",
         "mossgarden": "https://mossgarden.ipe.rest", "duskblocks": "https://duskblocks.ipe.rest",
         "bottledmarbles": "https://bottledmarbles.ipe.rest",
         "tentrunk": "https://tentrunk.ipe.rest",
         "blushlab": "https://blushlab.ipe.rest", "todaydate": "https://todaydate.ipe.rest",
         "mongsil": "https://mongsil.ipe.rest/en/", "petalrampart": "https://petalrampart.ipe.rest/en/",
         "stampost": "https://stampost.ipe.rest/?lang=en", "shoopa": "https://shoopa.ipe.rest/?lang=en",
         "strawmaze": "https://strawmaze.ipe.rest", "acornvoy": "https://acornvoy.ipe.rest",
         "railthump": "https://railthump.ipe.rest", "pongdang": "https://pongdang.ipe.rest",
         "gullseye": "https://gullseye.ipe.rest", "rallydot": "https://rallydot.ipe.rest",
         "deepaw": "https://deepaw.ipe.rest"}
NOT_LIVE = ("strawmaze", "acornvoy", "gullseye")
LIVE = [gid for gid in GAMES if gid not in NOT_LIVE]
# the raw games.json, keyed by id: a released game carries a storeUrl (App Store) and a per-game app_status badge
SOURCE = {"games": {g["id"]: g for g in json.loads((REPO / "content" / "games.json").read_text(encoding="utf-8"))["games"]}}
RELEASED = sorted(gid for gid, g in SOURCE["games"].items() if g.get("storeUrl"))
APP_STATUS_IDS = {"duskblocks", "bottledmarbles", "mongsil", "petalrampart"}
APP_STATUS = {"en": "Coming soon", "ko": "출시 예정", "ja": "配信予定", "zh-Hant": "即將推出",
              "es": "Próximamente", "pt-BR": "Em breve", "fr": "Prochainement", "de": "Demnächst",
              "id": "Segera hadir", "th": "เร็ว ๆ นี้", "vi": "Sắp ra mắt", "tr": "Yakında"}
PINNED_ENGLISH = ("stampost", "shoopa")
NOT_RELEASED_PHRASES = {
    "*": ("None is released", "None of them is released", "none is released"),
    "en": ("not released yet",),
    "ja": ("まだどれも公開されて", "公開されておらず"),
    "ko": ("아직 출시된 게임은 없", "출시 전", "출시되지 않", "출시 안 됨"),
    "de": ("Noch ist keines erschienen", "bisher erschienen"),
    "es": ("Ninguno ha salido", "Aún no ha salido", "ha salido todavía"),
    "fr": ("Aucun n’est encore sorti", "Aucun des jeux n’est sorti", "Pas encore."),
    "id": ("Belum ada yang dirilis", "Belum dirilis", "Belum ada satu pun dari game ini yang dirilis"),
    "pt": ("Nenhum foi lançado ainda", "Ainda não lançado", "Nenhum dos jogos foi lançado"),
    "ru": ("Ни одна пока не вышла", "Ни одна из пяти игр", "Пока не вышла"),
    "vi": ("Chưa trò nào được phát hành", "Chưa phát hành", "Chưa trò nào trong các trò chơi được phát hành"),
    "zh": ("目前都尚未发布", "都尚未发布", "尚未发布"),
}


CLAIMBALL_PRICE_EN = "Free to try. One purchase unlocks everything. No ads, no subscription."
CLAIMBALL_PRICE_KO = "무료로 해 보고, 한 번 결제하면 전부 열려요. 광고도 구독도 없어요."


def expected_game_home(gid, lang):
    base = GAMES[gid]
    if gid == "mongsil":
        return base if lang == "en" else "https://mongsil.ipe.rest/" + ("" if lang == "ko" else f"{lang}/")
    if gid == "petalrampart" and lang == "ko":
        return "https://petalrampart.ipe.rest/ko/"
    if gid in PINNED_ENGLISH and lang != "en":
        return f"https://{gid}.ipe.rest/{lang}/"
    if gid == "tentrunk" and lang != "en":
        return f"{base}/{lang}/"
    if gid == "todaydate" and lang != "en":
        return f"{base}/{lang.lower()}/"
    if gid in ("rallydot", "railthump", "deepaw") and lang != "en":
        return f"{base}/{lang}/"
    return base


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = make_site()
        cls.ctx = build(cls.root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, True)

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def all_html(self):
        for lang_dir in ("", "ko/"):
            for p in PAGES:
                yield lang_dir + p, self.read(lang_dir + p + "index.html")
        yield "404.html", self.read("404.html")

    def test_required_pages_in_both_languages(self):
        for lang_dir in ("", "ko/"):
            for p in PAGES:
                self.assertTrue((self.root / (lang_dir + p) / "index.html").is_file(), lang_dir + p)
        for gone in ("terms", "releases", "support", "feed.xml"):
            self.assertFalse((self.root / gone).exists(), gone)
        self.assertEqual(self.ctx.langs, list(bs.LANGS))  # all 11 languages of decision 0087 are built

    def test_repo_basics(self):
        self.assertEqual((REPO / "CNAME").read_text().strip(), "play.ipe.rest")
        self.assertTrue((REPO / ".nojekyll").is_file())
        self.assertFalse((REPO / "docs").exists())

    def test_footer_and_last_updated_everywhere(self):
        for name, h in self.all_html():
            self.assertRegex(h, r'<p class="updated mono">[^<]+: <time datetime="\d{4}-\d{2}-\d{2}">\d{4}-\d{2}-\d{2}</time></p>', name)
            self.assertIn("Davy Kim (ipe Studio)", h, name)
            self.assertIn('href="https://ipe.rest/"', h, name)

    def test_title_and_description_lengths(self):
        for name, h in self.all_html():
            self.assertLessEqual(len(re.search(r"<title>(.*?)</title>", h).group(1)), bs.TITLE_MAX, name)
            self.assertLessEqual(len(re.search(r'<meta name="description" content="([^"]*)"', h).group(1)), bs.DESC_MAX, name)

    def test_hreflang_canonical_and_404(self):
        h = self.read("index.html")
        self.assertIn('<link rel="canonical" href="https://play.ipe.rest/">', h)
        for l, pth in (("en", "/"), ("ko", "/ko/"), ("x-default", "/")):
            self.assertIn('hreflang="%s" href="https://play.ipe.rest%s"' % (l, pth), h)
        self.assertIn('<html lang="ko"', self.read("ko/index.html"))
        self.assertIn('<link rel="canonical" href="https://play.ipe.rest/ko/about/">', self.read("ko/about/index.html"))
        n = self.read("404.html")
        self.assertIn("noindex", n)
        self.assertNotIn('rel="canonical"', n)

    def test_home_section_order(self):
        ids = re.findall(r'<section class="(?:hero|sec(?: tint)?)"(?: id="(\w+)")?', self.read("index.html"))
        self.assertEqual(ids, ["", "games", "philosophy", "compare", "choose", "made", "studio"])

    def test_hero_copy_is_the_confirmed_one(self):
        self.assertIn("<h1>When the round ends, that&#x27;s enough for today.</h1>", self.read("index.html"))
        self.assertIn("<h1>한 판이 끝나면, 오늘은 여기까지</h1>", self.read("ko/index.html"))

    def test_games_listed_and_live_ones_link_to_their_own_sites_without_store_links(self):
        self.assertEqual([g["id"] for g in self.ctx.games], list(GAMES))
        for lang in bs.LANGS:
            h = self.read(("" if lang == "en" else lang + "/") + "index.html")
            for gid in LIVE:
                href = expected_game_home(gid, lang)
                self.assertIn('href="%s"' % href, h, (lang, gid))
            # a store link appears only for a game that is released (storeUrl); nothing else on the hub points at a store
            for gid in RELEASED:
                card = h.partition('id="%s"' % gid)[2].split("</article>")[0]
                self.assertIn('href="%s"' % bs.esc(SOURCE["games"][gid]["storeUrl"]), card, (lang, gid))
        # no store links other than the released games' App Store pages (Google Play / iTunes / TestFlight never appear)
        # the card button carries the campaign token (ct=hub_card); JSON-LD sameAs and llms.txt carry the clean store link
        clean = {gid: bs.store_display_url(SOURCE["games"][gid]["storeUrl"]) for gid in RELEASED}
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            h = self.read(lang_dir + "index.html")
            for store in ("play.google.com", "itunes.apple.com", "testflight.apple.com"):
                self.assertNotIn(store, h.lower(), (lang_dir, "store host"))
            self.assertEqual(h.count('href="https://apps.apple.com/'), len(RELEASED), lang_dir)
            # card button = campaign link, JSON-LD sameAs = clean link: 2 occurrences per released game, none with ct=
            self.assertEqual(h.lower().count("apps.apple.com"), 2 * len(RELEASED), lang_dir)
            self.assertEqual(h.count("ct=hub_card"), len(RELEASED), lang_dir)
            for gid in RELEASED:
                self.assertNotIn('"sameAs":"%s' % bs.esc(SOURCE["games"][gid]["storeUrl"]), h, (lang_dir, gid))
                self.assertIn('"sameAs":"%s"' % bs.esc(clean[gid]), h, (lang_dir, gid))
        llms = self.read("llms.txt")
        self.assertNotIn("ct=", llms, "llms.txt")
        for gid in RELEASED:
            self.assertIn(clean[gid], llms, gid)
            self.assertNotIn(SOURCE["games"][gid]["storeUrl"], llms, gid)

    def test_patchland_has_terms_and_a_journal_without_a_feed(self):
        g = {x["id"]: x for x in self.ctx.games}["patchland"]
        self.assertEqual(g["terms"], {"en": "https://patchland.ipe.rest/terms/", "ko": "https://patchland.ipe.rest/ko/terms/"})
        self.assertNotIn("feed", g["journal"])
        for lang in bs.LANGS:
            prefix = "" if lang == "en" else lang + "/"
            h = self.read(prefix + "index.html")
            card = h.split('id="patchland"')[1].split("</article>")[0]
            self.assertIn('href="https://patchland.ipe.rest"', card, lang)
            terms = "https://patchland.ipe.rest/%sterms/" % ("ko/" if lang == "ko" else "")
            self.assertIn('href="%s"' % terms, card, lang)
            journal = 'href="https://patchland.ipe.rest/%sjournal/"' % prefix
            self.assertIn(journal, card, lang)
            made = h.split('id="made"')[1].split("</section>")[0]
            self.assertIn(journal, made, lang)
            self.assertNotIn("https://patchland.ipe.rest/%sjournal/feed.xml" % prefix, made, lang)

    def test_todaydate_card_links_to_localized_policies(self):
        for lang in bs.LANGS:
            root = "" if lang == "en" else lang + "/"
            card = self.read(root + "index.html").split('id="todaydate"')[1].split("</article>")[0]
            for policy in ("privacy", "terms"):
                self.assertIn(f'href="https://todaydate.ipe.rest/{lang.lower()}/{policy}/"', card)
            self.assertIn('src="/assets/games/todaydate.png"', card)
            self.assertIn('<span class="badge">%s</span>' % bs.esc(self.ctx.t(lang, "g_live")), card)
            self.assertIn("TestFlight", card)

    def test_terms_links_only_for_games_that_have_terms(self):
        h = self.read("index.html")
        for gid in ("iltonggi", "sunmeld", "claimball", "patchland", "tottertop", "duskblocks", "bottledmarbles", "blushlab"):
            self.assertRegex(h, r'href="https://%s\.ipe\.rest/(en/)?terms/"' % gid)
        self.assertNotIn("mossgarden.ipe.rest/terms", h)  # mossgarden and inkisle have no terms page yet (404 on 2026-11-19)
        self.assertNotIn("inkisle.ipe.rest/terms", h)
        self.assertNotIn("inkisle.ipe.rest/en/terms", h)
        self.assertNotIn('href="/terms/"', h)

    def test_claimball_card_links_to_localized_privacy_policy(self):
        for lang in bs.LANGS:
            with self.subTest(lang=lang):
                h = self.read(("" if lang == "en" else lang + "/") + "index.html")
                card = h.split('id="claimball"')[1].split("</article>")[0]
                url = "https://claimball.ipe.rest/" + ("ko/" if lang == "ko" else "") + "privacy/"
                self.assertIn('href="%s"' % url, card)

    def test_cards_without_privacy_policy_have_no_privacy_link(self):
        for lang_dir in ("", "ko/"):
            h = self.read(lang_dir + "index.html")
            for gid in ("patchland", "mossgarden"):
                with self.subTest(page=lang_dir + "index.html", game=gid):
                    card = h.split('id="%s"' % gid)[1].split("</article>")[0]
                    self.assertNotRegex(card, r'href="[^"]*/privacy(?:[/?#][^"]*)?"')

    def test_claimball_card_follows_the_brief(self):
        g = {x["id"]: x for x in self.ctx.games}["claimball"]
        blob = json.dumps(g, ensure_ascii=False)
        self.assertNotIn("Paid", blob)
        self.assertEqual(g["pricing"]["en"], CLAIMBALL_PRICE_EN)
        self.assertEqual(g["pricing"]["ko"], CLAIMBALL_PRICE_KO)
        self.assertIn("90", g["compare"]["length"]["en"])
        inkisle = {x["id"]: x for x in self.ctx.games}["inkisle"]
        self.assertEqual(inkisle["pricing"]["ko"], "출시 전 · 가격 미정")

    def test_claimball_pricing_is_the_free_to_try_one_purchase_wording_everywhere(self):
        pages = [(d + "index.html", CLAIMBALL_PRICE_EN if d == "" else CLAIMBALL_PRICE_KO) for d in ("", "ko/")]
        for f, want in pages:
            h = html.unescape(self.read(f))
            self.assertIn(want, h, f)
            self.assertGreaterEqual(h.count(want), 3, f)  # card line, third pro, compare table/card
        llms = self.read("llms.txt")
        self.assertIn("Pricing: " + CLAIMBALL_PRICE_EN, llms)
        for _, h in self.all_html():
            self.assertNotIn("Pricing will be announced", h)
            self.assertNotIn("가격은 출시 전에 공지", h)
        self.assertNotIn("Pricing will be announced", llms)
        # the 90 seconds / 6 rivals / 2 leagues figures keep their "may change" caveat
        en = html.unescape(self.read("index.html"))
        self.assertGreaterEqual(en.count("pre-launch proposal"), 3)
        self.assertGreaterEqual(html.unescape(self.read("ko/index.html")).count("출시 전 제안값"), 3)

    def test_pricing_copy_follows_the_2026_11_15_decision(self):
        # Davy 2026-11-15: only Tottertop is fully free; the rest are paid via in-app purchase; no rewarded ads; no price numbers
        free_no_ads = {"en": "No ads", "ko": "광고", "ja": "広告", "zh-Hant": "無廣告", "es": "Sin anuncios", "pt-BR": "Sem anúncios",
                       "fr": "Sans publicité", "de": "Keine Werbung", "id": "Tanpa iklan", "th": "ไม่มีโฆษณา", "vi": "Không quảng cáo",
                       "tr": "Reklam"}
        old_ad_terms = {"en": ("rewarded", "reward ad"), "ko": ("보상",), "ja": ("リワード", "報酬"), "zh-Hant": ("獎勵", "激勵"),
                        "es": ("recompensa",), "pt-BR": ("recompensa",), "fr": ("récompens",), "de": ("belohn", "prämie"),
                        "id": ("hadiah", "reward"), "th": ("รางวัล", "รีวอร์ด"), "vi": ("thưởng",), "tr": ("ödüllü",)}
        self.assertEqual(set(free_no_ads), set(bs.LANGS))
        self.assertEqual(set(old_ad_terms), set(bs.LANGS))
        games = {x["id"]: x for x in self.ctx.games}
        for lang in bs.LANGS:
            tt = games["tottertop"]
            for blob in (tt["pricing"][lang], tt["compare"]["pricing"][lang], tt["pros"][2]["p"][lang]):
                self.assertIn(free_no_ads[lang].lower(), blob.lower(), ("tottertop", lang, blob))
            for g in self.ctx.games:
                blob = json.dumps({k: v[lang] if isinstance(v, dict) and lang in v else v for k, v in g.items()}, ensure_ascii=False).lower()
                for term in old_ad_terms[lang]:
                    self.assertNotIn(term.lower(), blob, (g["id"], lang, term))
        self.assertEqual(games["mossgarden"]["pricing"]["en"], "In-app purchases; price not set.")
        self.assertEqual(games["inkisle"]["pricing"]["en"], "Before release · pricing not set")

    def test_cards_have_full_copy_in_all_12_languages(self):
        for g in self.ctx.games:
            gid = g["id"]
            wanted = {"url", "live"}
            if gid == "tentrunk":
                wanted.add("localized")
            elif gid in ("rallydot", "railthump", "deepaw"):
                wanted.add("localized")
            elif gid == "todaydate":
                wanted.add("localized_paths")
            elif gid in ("mongsil", "petalrampart", *PINNED_ENGLISH):
                wanted.add("pages")
            self.assertEqual(set(g["site"]), wanted, gid)
            self.assertEqual(g["site"]["url"], GAMES[gid])
            self.assertEqual(g["site"]["live"], gid not in NOT_LIVE, gid)
            for lang in bs.LANGS:
                for field in ("status", "platform", "pricing", "tagline"):
                    self.assertTrue(g[field][lang].strip(), (gid, lang, field))
                for key, want in (("pros", 3), ("cons", 2)):
                    self.assertEqual(len(g[key]), want, (gid, key))
                    for i, it in enumerate(g[key]):
                        for k in ("h", "p"):
                            self.assertTrue(it[k][lang].strip(), (gid, lang, key, i, k))
                for row in bs.COMPARE_ROWS:
                    self.assertTrue(g["compare"][row][lang].strip(), (gid, lang, row))

    def test_live_cards_never_say_in_development(self):
        for g in self.ctx.games:
            if not g["site"]["live"]:
                continue
            for lang in bs.LANGS:
                lang_dir = "" if lang == "en" else lang + "/"
                card = html.unescape(self.read(lang_dir + "index.html")).partition('id="%s"' % g["id"])[2].split("</article>")[0]
                self.assertNotIn("in development", card.lower(), (lang_dir, g["id"]))
                self.assertNotIn('class="badge pre"', card, (lang_dir, g["id"]))
                if g["id"] in RELEASED:  # a released game says so instead of the live/coming-soon badge
                    expected = (g.get("app_status") or {}).get(lang) or self.ctx.t(lang, "g_released")
                elif g["id"] in APP_STATUS_IDS:
                    expected = APP_STATUS[lang]
                else:
                    expected = self.ctx.t(lang, "g_live")
                self.assertEqual(re.findall(r'<span class="badge"[^>]*>([^<]+)</span>', card), [expected], (lang, g["id"]))

    def test_comparison_status_in_table_and_cards_in_every_language(self):
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            page = html.unescape(self.read(lang_dir + "index.html"))
            compare = page.partition('id="compare"')[2].split("</section>")[0]
            row = compare.partition('>%s</th>' % self.ctx.t(lang, "row_status"))[2].split("</tr>")[0]
            cells = [c.split("</td>")[0] for c in row.split("<td>")[1:]]
            cards = {c.partition("<h3>")[2].split("</h3>")[0]: c for c in compare.split('<article class="cmp-card"')[1:]}
            for i, g in enumerate(self.ctx.games):
                with self.subTest(lang=lang, game=g["id"]):
                    if g["id"] in RELEASED:  # a released game (storeUrl) reads released in the table and the cards
                        expected = g["compare"]["status"][lang]
                    elif g["id"] in APP_STATUS_IDS:
                        expected = APP_STATUS[lang]
                    elif g["site"]["live"]:
                        expected = self.ctx.t(lang, "g_live")
                    else:
                        expected = g["compare"]["status"][lang]
                    card_status = cards[g["name"][lang]].partition("<dt>%s</dt><dd>" % self.ctx.t(lang, "row_status"))[2].split("</dd>")[0]
                    self.assertEqual((cells[i], card_status), (expected, expected))
        # the compare cell and the card badge must not disagree: a released game is released in both
        tt = [g["id"] for g in self.ctx.games].index("tottertop")
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            page = html.unescape(self.read(lang_dir + "index.html"))
            compare = page.partition('id="compare"')[2].split("</section>")[0]
            card = page.partition('<article class="game" id="tottertop"')[2].split("</article>")[0]
            badge = re.findall(r'<span class="badge"[^>]*>([^<]+)</span>', card)[0]
            row = compare.partition('>%s</th>' % self.ctx.t(lang, "row_status"))[2].split("</tr>")[0]
            cells = [c.split("</td>")[0] for c in row.split("<td>")[1:]]
            self.assertNotEqual(badge, self.ctx.t(lang, "g_live"), lang)
            self.assertNotEqual(cells[tt], self.ctx.t(lang, "g_live"), lang)
            self.assertEqual(cells[tt], self.ctx.games[tt]["compare"]["status"][lang], lang)

    def test_app_status_opt_in_and_platform_copy(self):
        self.assertEqual(set(APP_STATUS), set(bs.LANGS))
        self.assertEqual({g["id"] for g in self.ctx.games if g.get("use_app_status")}, APP_STATUS_IDS)
        platform = "iOS · Android"
        for lang, status in APP_STATUS.items():
            page = html.unescape(self.read(bs.path_home(lang).lstrip("/") + "index.html"))
            compare = page.partition('id="compare"')[2].split("</section>")[0]
            label = self.ctx.t(lang, "row_platform")
            row = compare.partition(f">{label}</th>")[2].split("</tr>")[0]
            cells = re.findall(r"<td>(.*?)</td>", row)
            mobile = {c.partition("<h3>")[2].split("</h3>")[0]: c for c in compare.split('<article class="cmp-card"')[1:]}
            for i, g in enumerate(self.ctx.games):
                if g["id"] not in APP_STATUS_IDS:
                    continue
                with self.subTest(lang=lang, game=g["id"]):
                    self.assertEqual((g["status"][lang], g["compare"]["status"][lang]), (status, status))
                    self.assertEqual(g["platforms"], ["iOS", "Android"])
                    card = page.partition(f'<article class="game" id="{g["id"]}"')[2].split("</article>")[0]
                    self.assertNotIn('class="badge beta"', card)
                    self.assertIn(f'<span class="plat">{platform}</span>', card)
                    mobile_value = mobile[g["name"][lang]].partition(f"<dt>{label}</dt><dd>")[2].split("</dd>")[0]
                    self.assertEqual((cells[i], mobile_value), (platform, platform))

    def test_card_badges_use_the_shared_font_style_in_every_language(self):
        for lang in bs.LANGS:
            page = self.read(bs.path_home(lang).lstrip("/") + "index.html")
            badges = re.findall(r'<span class="badge(?: [^"]+)?"[^>]*>', page)
            self.assertTrue(badges, lang)
            for badge in badges:
                self.assertNotIn("style=", badge, (lang, badge))

    def test_card_details_are_direct_children_in_subgrid_order(self):
        structure = re.compile(
            r'^<article class="game" .*?<header class="game-head">.*?</header>'
            r'<div class="game-intro">.*?</div>'
            r'<details class="game-details">.*?</details>'
            r'<p class="links">.*?</p>'
            r'(?:<div class="game-actions">.*?</div>)?</article>$', re.S)
        for lang in bs.LANGS:
            page = self.read(bs.path_home(lang).lstrip("/") + "index.html")
            cards = re.findall(r'<article class="game".*?</article>', page, re.S)
            self.assertEqual(len(cards), len(GAMES), lang)
            for card in cards:
                gid = re.search(r' id="([^"]+)"', card).group(1)
                self.assertRegex(card, structure, (lang, gid))

    def test_released_game_platform_cell_says_ios_out_not_coming_soon_in_every_language(self):
        """a released game (storeUrl) is out on iOS; its compare platform cell says so, unlike an unreleased game's cell
        (which still reads the plain "iOS and Android, coming soon" wording)."""
        tt, mg = ([g["id"] for g in self.ctx.games].index(x) for x in ("tottertop", "mossgarden"))
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            page = html.unescape(self.read(lang_dir + "index.html"))
            compare = page.partition('id="compare"')[2].split("</section>")[0]
            label = self.ctx.t(lang, "row_platform")
            row = compare.partition(f">{label}</th>")[2].split("</tr>")[0]
            cells = re.findall(r"<td>(.*?)</td>", row)
            mobile = {c.partition("<h3>")[2].split("</h3>")[0]: c for c in compare.split('<article class="cmp-card"')[1:]}
            want = self.ctx.games[tt]["compare"]["platform"][lang]
            with self.subTest(lang=lang):
                mobile_value = mobile[self.ctx.games[tt]["name"][lang]].partition(f"<dt>{label}</dt><dd>")[2].split("</dd>")[0]
                self.assertEqual((cells[tt], mobile_value), (want, want))
                self.assertIn("iOS", want)  # names the iOS platform
                # the released game no longer shares the unreleased "coming soon" platform cell
                self.assertNotEqual(want, self.ctx.games[mg]["compare"]["platform"][lang])

    def test_each_language_lists_all_games_and_only_live_sites_get_a_visit_link(self):
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            h = self.read(lang_dir + "index.html")
            self.assertEqual(re.findall(r'<article class="game" id="([^"]+)"', h), list(GAMES), lang)
            self.assertEqual(h.count('data-placement="card"'), len(LIVE) + len(RELEASED), lang)
            self.assertEqual(h.count('<article class="cmp-card"'), len(GAMES), lang)
            choose = h.partition('<ul class="choose"')[2].partition("</ul>")[0]
            self.assertEqual(re.findall(r'href="#([^"]+)"', choose), list(GAMES), lang)
            for g in self.ctx.games:
                gid = g["id"]
                before, _, card = h.partition('id="%s"' % gid)
                self.assertTrue(before.endswith('<article class="game" '), (lang_dir, gid))
                card = card.split("</article>")[0]
                self.assertIn("<h3>%s</h3>" % g["name"][lang], card, (lang_dir, gid))
                self.assertIn('class="tagline"', card, (lang_dir, gid))
                if g["site"]["live"]:
                    href = expected_game_home(gid, lang)
                    fallback = gid == "petalrampart" and lang not in ("en", "ko")
                    attrs = ' hreflang="en"' if fallback else ""
                    button_class = "btn ghost" if gid in RELEASED else "btn"
                    self.assertIn('<a class="%s" href="%s" rel="noopener" data-game="%s" data-placement="card"%s>' % (button_class, href, gid, attrs),
                                  card, (lang_dir, gid))
                    if fallback:
                        self.assertIn(bs.esc(self.ctx.t(lang, "en_mark")), card, lang)
                else:
                    self.assertNotIn('href=', card, (lang_dir, gid))
                    self.assertIn(bs.esc(g["status"][lang]), card, (lang_dir, gid))

    def test_english_site_mark_is_visible_and_game_name_stays_sr_only(self):
        for lang in bs.LANGS:
            if lang in ("en", "ko"):
                continue
            with self.subTest(lang=lang):
                lang_dir = lang + "/"
                card = self.read(lang_dir + "index.html").partition('id="petalrampart"')[2].split("</article>")[0]
                g = next(g for g in self.ctx.games if g["id"] == "petalrampart")
                raw_mark = self.ctx.t(lang, "en_mark")
                mark = raw_mark if raw_mark.startswith("（") else " " + raw_mark
                split = '<span class="sr-only">: %s</span><span class="site-lang">%s</span>' % (
                    bs.esc(g["name"][lang]), bs.esc(mark))
                self.assertIn(split, card)
                self.assertNotIn('<span class="sr-only">: %s</span>' % bs.esc(g["name"][lang] + mark), card)

    def test_tentrunk_card_uses_versioned_icon_and_localized_terms(self):
        icon = "assets/games/tentrunk.png"
        digest = hashlib.sha256((REPO / icon).read_bytes()).hexdigest()[:8]
        for lang in bs.LANGS:
            lang_path = "/" if lang == "en" else f"/{lang}/"
            h = self.read(lang_path.lstrip("/") + "index.html")
            card = h.partition('id="tentrunk"')[2].split("</article>")[0]
            self.assertIn(f'src="/{icon}?v={digest}"', card, lang)
            self.assertIn(f'href="{GAMES["tentrunk"]}{lang_path}terms/"', card, lang)

    def test_railthump_card_is_live_coming_soon_with_versioned_icon_and_localized_policies(self):
        icon = "assets/games/railthump.png"
        digest = hashlib.sha256((REPO / icon).read_bytes()).hexdigest()[:8]
        src = SOURCE["games"]["railthump"]
        g = {x["id"]: x for x in self.ctx.games}["railthump"]
        self.assertEqual((g["name"]["en"], g["name"]["ko"]), ("Railthump", "쿵쿵 광차"))
        self.assertEqual((g["status"]["en"], g["status"]["ko"]), ("Coming soon", "출시 예정"))
        self.assertEqual(g["tagline"]["en"], "Clack, clack — smash the crates, dodge the rocks.")
        self.assertEqual(g["tagline"]["ko"], "쿵쿵 — 상자를 부수고 바위를 피해요.")
        # no store link and no TestFlight stage on this card (internal builds are not listed)
        for key in ("storeUrl", "testflight", "use_app_status", "app_status"):
            self.assertNotIn(key, src)
        self.assertNotIn("railthump", RELEASED)
        released = {self.ctx.t(lang, "g_released") for lang in bs.LANGS}
        for lang in bs.LANGS:
            with self.subTest(lang=lang):
                path = "" if lang == "en" else f"{lang}/"
                h = self.read(path + "index.html")
                card = h.partition('id="railthump"')[2].split("</article>")[0]
                self.assertTrue(card, lang)
                self.assertIn(f'src="/{icon}?v={digest}"', card)
                self.assertIn('<span class="badge">%s</span>' % bs.esc(self.ctx.t(lang, "g_live")), card)
                self.assertNotIn("TestFlight", card)
                self.assertNotIn("apps.apple.com", card)
                for word in released:
                    self.assertNotIn(word, card)
                self.assertIn(f'href="{expected_game_home("railthump", lang)}"', card)
                for policy in ("privacy", "terms"):
                    sub = "" if lang == "en" else f"{lang}/"
                    self.assertIn(f'href="https://railthump.ipe.rest/{sub}{policy}/"', card)
                if lang not in ("en", "ko"):
                    # machine-translated homes carry the translated card copy, never the English source
                    self.assertNotIn(bs.esc(src["tagline"]["en"]), card)
                    for item in src["pros"] + src["cons"]:
                        self.assertNotIn(bs.esc(item["h"]["en"]), card)
                        self.assertNotIn(bs.esc(item["p"]["en"]), card)
        # copy follows the public site: swipe controls, not the old two-button and heart wording
        blob = json.dumps(src, ensure_ascii=False)
        for word in ("Two buttons", "버튼 두 개", "hearts", "하트"):
            self.assertNotIn(word, blob)
        for row in ("offline", "pricing"):
            self.assertEqual(g["compare"][row]["en"], "Updates to come", row)
        # the public site ships in 12 languages (checked by review), same wording as the other 12-language games
        self.assertEqual(
            {lang: g["compare"]["languages"].get(lang) for lang in bs.LANGS},
            {lang: "12개" if lang == "ko" else "12" for lang in bs.LANGS},
        )

    def test_deepaw_card_is_a_coming_soon_card_without_testflight_wording_with_versioned_icon_and_localized_policies(self):
        icon = "assets/games/deepaw.png"
        digest = hashlib.sha256((REPO / icon).read_bytes()).hexdigest()[:8]
        g = {x["id"]: x for x in self.ctx.games}["deepaw"]
        self.assertEqual((g["name"]["en"], g["name"]["ko"]), ("Deepaw", "꾹꾹 땅굴"))
        self.assertNotIn("storeUrl", SOURCE["games"]["deepaw"])
        self.assertNotIn("deepaw", RELEASED)
        self.assertNotIn("use_app_status", SOURCE["games"]["deepaw"])
        released = {self.ctx.t(lang, "g_released") for lang in bs.LANGS}
        for lang in bs.LANGS:
            with self.subTest(lang=lang):
                path = "" if lang == "en" else f"{lang}/"
                h = self.read(path + "index.html")
                card = h.partition('id="deepaw"')[2].split("</article>")[0]
                self.assertTrue(card, lang)
                self.assertIn(f'src="/{icon}?v={digest}"', card)
                self.assertIn('<span class="badge">%s</span>' % bs.esc(self.ctx.t(lang, "g_live")), card)
                # no internal-build wording on the card: only "no public download or web play yet"
                self.assertNotIn("TestFlight", card)
                self.assertNotIn("apps.apple.com", card)
                for word in released:
                    self.assertNotIn(word, card)
                home = expected_game_home("deepaw", lang)
                self.assertIn(f'href="{home}"', card)
                for policy in ("privacy", "terms"):
                    sub = "" if lang == "en" else ("pt-BR/" if lang == "pt-BR" else f"{lang}/")
                    self.assertIn(f'href="https://deepaw.ipe.rest/{sub}{policy}/"', card)
                if lang not in ("en", "ko"):
                    # machine-translated homes carry the translated card copy, never the English source
                    for field in ("tagline", "pricing"):
                        self.assertNotIn(bs.esc(SOURCE["games"]["deepaw"][field]["en"]), card, field)
                    for item in SOURCE["games"]["deepaw"]["pros"] + SOURCE["games"]["deepaw"]["cons"]:
                        self.assertNotIn(bs.esc(item["h"]["en"]), card)
                        self.assertNotIn(bs.esc(item["p"]["en"]), card)
        # no invented facts: price, length, difficulty and offline stay "to be announced"
        for row in ("length", "difficulty", "offline"):
            self.assertEqual(g["compare"][row]["en"], "Updates to come", row)
        # the public site ships in 12 languages (checked by review), same wording as the other 12-language games
        self.assertEqual(
            {lang: g["compare"]["languages"].get(lang) for lang in bs.LANGS},
            {lang: "12개" if lang == "ko" else "12" for lang in bs.LANGS},
        )
        self.assertEqual(g["cons"][0]["p"]["en"], "There is no public download or web play yet.")
        self.assertEqual(g["cons"][0]["p"]["ko"], "공개 다운로드와 웹 플레이는 아직 없습니다.")
        self.assertEqual(g["pricing"]["en"], "Launch plan to be announced")

    def test_gullseye_copy_no_longer_says_dot_or_pixel_art(self):
        g = {x["id"]: x for x in self.ctx.games}["gullseye"]
        banned = ("pixel", "dot-art", "dot art", "도트", "픽셀", "ドット", "像素", "พิกเซล", "piksel", "píxel")
        for lang in bs.LANGS:
            blob = json.dumps({k: v[lang] if isinstance(v, dict) and lang in v else v for k, v in g.items()}, ensure_ascii=False).lower()
            for word in banned:
                self.assertNotIn(word, blob, (lang, word))
        self.assertIn("watercolor", g["tagline"]["en"])
        self.assertIn("수채", g["tagline"]["ko"])

    def test_compare_lead_does_not_claim_only_stated_facts(self):
        for lang in ("en", "ko"):
            lead = json.loads((REPO / "content" / "i18n" / (bs.SRC_OF.get(lang, lang) + ".json")).read_text(encoding="utf-8"))["compare_lead"]
            self.assertNotIn("already state", lead)
            self.assertNotIn("이미 적힌", lead)
        self.assertIn("current plans", self.read("index.html"))
        self.assertIn("현재 계획", self.read("ko/index.html"))

    def test_css_reading_text_is_at_least_16px(self):
        css = (REPO / "assets" / "play.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        sizes = {}  # selector -> font-size px (plain px declarations only; base rules, not media overrides)
        for sel, body in re.findall(r"(?m)^([^@{}\n][^{}]*)\{([^{}]*)\}", css):
            m = re.search(r"(?:^|;)font-size:(\d+(?:\.\d+)?)px", body)
            if m:
                for one in sel.split(","):
                    sizes[one.strip()] = float(m.group(1))
        short_labels = {".badge", ".updated"}  # may be 14px
        for sel, px in sizes.items():
            if sel in short_labels:
                self.assertGreaterEqual(px, 14, sel)
            else:
                self.assertGreaterEqual(px, 16, sel)
        for sel in (".cols ol", ".cmp", ".cmp-card dl div", ".btn", ".textlink", ".nav", ".price", ".note", ".meta", ".small",
                    ".foot-h", ".langsel", ".foot-brand p", ".cols h4", ".site-footer li a", ".sub", ".crumbs"):
            self.assertIn(sel, sizes, sel)
        for sel in (".badge", ".updated"):
            self.assertLessEqual(sizes[sel], 16)
        self.assertNotRegex(css, r"font-size:\.\d+em")

    def test_og_source_is_not_deployed(self):
        self.assertFalse((REPO / "assets" / "og-source.html").exists())
        self.assertTrue((REPO / "scripts" / "og-source.html").exists())

    def test_no_leftovers_from_the_template_in_scripts(self):
        for f in ("assets/langpick.js", "assets/play.js"):
            t = (REPO / f).read_text(encoding="utf-8")
            self.assertNotIn("cb-lang", t)
            self.assertNotIn("Sunmeld", t)

    def test_no_prices_ratings_emoji_banned_words_anywhere(self):
        texts = [h for _, h in self.all_html()] + [self.read("llms.txt")]
        for t in texts:
            self.assertEqual(bs.text_problems("x", re.sub(r"<script[^>]*>.*?</script>", "", t, flags=re.S)), [])
        self.assertEqual(bs.text_problems("x", "see the Suika game"), ["x: banned word 'Suika'"])
        self.assertTrue(bs.text_problems("x", "only $4.99"))

    def test_json_ld_has_one_video_game_per_game_and_no_offers(self):
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            graph = jsonld(self.read(lang_dir + "index.html"))[0]["@graph"]
            games = [n for n in graph if n["@type"] == "VideoGame"]
            self.assertEqual([n["@id"].split("#")[1] for n in games], list(GAMES), lang)
            self.assertEqual([n.get("url") for n in games],
                             [GAMES[gid] if gid in LIVE else None for gid in GAMES], lang)
            for n in games:
                for bad in ("offers", "aggregateRating", "datePublished", "review"):
                    self.assertNotIn(bad, n)
                self.assertEqual(n["creator"], {"@id": bs.ORG_ID})
            self.assertEqual({n["@type"] for n in graph} - {"VideoGame"}, {"Organization", "WebSite"})

    def test_cache_busting_and_assets_exist(self):
        h = self.read("index.html")
        self.assertIn("/assets/play.css?v=%s" % bs.ASSET_V, h)
        self.assertIn("/assets/play.js?v=%s" % bs.ASSET_V, h)
        for a in ("play.css", "play.js", "favicon.svg", "icon-180.png", "icon-512.png", "og-image.png", "fonts/inter-400.woff2"):
            self.assertTrue((REPO / "assets" / a).is_file(), a)
        self.assertNotIn("fonts.googleapis", h)
        self.assertEqual(h.count("googletagmanager.com/gtag/js"), 1)  # GA4 only (test_ga4.py); no other tag or tracker
        self.assertNotIn("doubleclick", h)

    def test_robots_llms_sitemap(self):
        r = self.read("robots.txt")
        self.assertIn("Sitemap: https://play.ipe.rest/sitemap.xml", r)
        self.assertIn("GPTBot", r)
        l = self.read("llms.txt")
        for g in self.ctx.games:
            if g["site"]["live"]:
                self.assertIn(g["site"]["url"], l)
            else:
                self.assertNotIn(g["site"]["url"], l)
                self.assertIn(g["name"]["en"], l)
        self.assertEqual(self.read("sitemap.xml").count("<url>"), 4 * len(bs.LANGS))  # home + about + privacy + contact

    def test_no_not_released_wording_once_a_game_is_live(self):
        if not any(g["site"]["live"] for g in json.loads((REPO / "content" / "games.json").read_text(encoding="utf-8"))["games"]):
            self.skipTest("no live game")
        for lang in bs.LANGS:
            data = json.loads((REPO / "content" / "i18n" / (bs.SRC_OF.get(lang, lang) + ".json")).read_text(encoding="utf-8"))
            texts = [data[k] for k in ("home_desc", "games_lead", "made_now") if k in data]
            for name in ("about", "contact"):
                texts.append((REPO / "content" / "pages" / bs.SRC_OF.get(lang, lang) / (name + ".md")).read_text(encoding="utf-8"))
            for text in texts:
                for phrase in NOT_RELEASED_PHRASES.get(bs.SRC_OF.get(lang, lang), ()) + NOT_RELEASED_PHRASES["*"]:
                    self.assertNotIn(phrase, text, (lang, phrase))

    # words that would claim a launch or a playable/browser game; the badge and llms.txt may only say a site is open
    CLAIM_WORDS = ("출시", "launched", "released", "out now", "play now", "playable", "플레이", "브라우저", "browser",
                   "リリース", "配信", "遊べ", "上线", "发布", "游玩", "erhältlich", "erschienen", "spielbar", "disponible", "disponível",
                   "jouable", "jugar", "lançado", "jogados", "rilis", "dimainkan", "вышла", "играть", "phát hành", "chơi được", "chơi ngay", "có thể chơi")

    LIVE_BADGE = {"en": "Coming soon", "ko": "출시 예정", "ja": "近日公開", "zh": "即将推出", "es": "Próximamente", "pt": "Em breve",
                  "fr": "Prochainement", "de": "Demnächst", "ru": "Скоро выйдет", "id": "Segera hadir", "vi": "Sắp ra mắt",
                  "zh-Hant": "即將推出", "pt-BR": "Em breve", "th": "เร็ว ๆ นี้", "tr": "Çok yakında"}

    def test_live_badge_says_coming_soon_without_launch_or_play_claim_in_any_language(self):
        for lang in bs.LANGS:
            label = self.ctx.t(lang, "g_live")
            self.assertEqual(label, self.LIVE_BADGE[lang], lang)
            checked = label.replace("출시 예정", "").lower()  # 「출시 예정」 is the one allowed use of 출시
            for word in self.CLAIM_WORDS:
                self.assertNotIn(word.lower(), checked, (lang, label))

    def test_llms_txt_says_only_site_live_not_launched_or_playable(self):
        llms = self.read("llms.txt")
        head = llms.partition("## How ipe makes games")[0].lower()
        # the only release claim allowed is a released game's own App Store note (its storeUrl); the rest never claims launch
        head_wo_store = re.sub(r"https://apps\.apple\.com/\S+", "", head)
        for word in ("launched", "released", "out now", "play now", "playable", "can be played", "in the browser", "browser", "..",
                     "none of the"):
            self.assertNotIn(word, head_wo_store, word)
        self.assertIn("lists %d games and links to %d official game sites" % (len(GAMES), len(LIVE)), head)
        status_lines = [line for line in llms.split("\n") if "Status:" in line]
        self.assertEqual(len(status_lines), len(GAMES))
        for gid, line in zip(GAMES, status_lines):
            if gid in RELEASED:
                label = (SOURCE["games"][gid].get("app_status") or {}).get("en") or self.ctx.t("en", "g_released")
                self.assertIn("Status: %s" % label, line, gid)
                # llms.txt carries the clean store link, never the card's campaign token
                self.assertIn(bs.store_display_url(SOURCE["games"][gid]["storeUrl"]), line, gid)
                self.assertNotIn("ct=", line, gid)
            elif gid in LIVE:
                self.assertIn("Status: Coming soon.", line, gid)
            else:
                self.assertIn("Status: Website in preparation.", line, gid)
            if gid in APP_STATUS_IDS:
                self.assertIn("Status: Coming soon. Platform: iOS · Android.", line)

    def test_home_and_lead_copy_makes_no_play_claim(self):
        for lang in bs.LANGS:
            data = json.loads((REPO / "content" / "i18n" / (bs.SRC_OF.get(lang, lang) + ".json")).read_text(encoding="utf-8"))
            for key in ("home_desc", "games_lead"):
                for word in self.CLAIM_WORDS:
                    self.assertNotIn(word.lower(), data[key].lower(), (lang, key, word))

    def test_i18n_keys_match(self):
        for l in bs.LANGS:  # ko has no AI-translation strings; en carries them as the source of the nine translations
            data = json.loads((REPO / "content" / "i18n" / (bs.SRC_OF.get(l, l) + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(sorted(data), sorted(tuple(bs.KEYS) + (() if l == "ko" else bs.MT_KEYS)), l)

    def test_markdown_and_front_matter(self):
        meta, body = bs.parse_front("---\ntitle: T\ndescription: \"D\"\n---\n## H\n\nA **b** [l](https://x.y) `c`\n\n- one\n- two\n")
        self.assertEqual(meta, {"title": "T", "description": "D"})
        out = bs.markdown(body)
        for frag in ("<h2>H</h2>", "<strong>b</strong>", '<a href="https://x.y" rel="noopener">l</a>', "<code>c</code>", "<li>two</li>"):
            self.assertIn(frag, out)


class Validation(unittest.TestCase):
    def test_released_card_shows_store_button_and_release_badge(self):
        """a game with a storeUrl (released) gets an App Store button next to its site link, in every language."""
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        build(root)
        url = bs.esc(SOURCE["games"]["tottertop"]["storeUrl"])
        for lang in bs.LANGS:
            lang_dir = "" if lang == "en" else lang + "/"
            h = (root / (lang_dir + "index.html")).read_text(encoding="utf-8")
            card = h.partition('id="tottertop"')[2].split("</article>")[0]
            self.assertIn('class="btn store" href="%s" rel="noopener"' % url, card, lang)
            self.assertIn('data-store="appstore"', card, lang)
            self.assertIn('href="https://tottertop.ipe.rest"', card, lang)  # the site link stays too
            self.assertNotIn("Coming soon", card, lang)  # a released card never says coming soon

    def test_store_url_must_be_an_app_store_link(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        d["games"][0]["storeUrl"] = "https://play.google.com/store/apps/details?id=x"
        f.write_text(json.dumps(d), encoding="utf-8")
        _, errs = bs.load_games(root)
        self.assertTrue(any("storeUrl must be an App Store link" in e for e in errs), errs)

    def test_store_url_rejects_trailing_newline_control_and_quote(self):
        """the storeUrl lands in an href, JSON-LD sameAs and llms.txt: it must be an exact, unbroken App Store string."""
        bad = [
            "https://apps.apple.com/app/id6833187967\n",   # trailing newline (the old `$` let this through)
            "https://apps.apple.com/app/id6833187967\r\n",
            "https://apps.apple.com/app/id68\x003183967",  # NUL
            "https://apps.apple.com/app/\u202eid6833187967",  # RLO
            " https://apps.apple.com/app/id6833187967",
            "https://apps.apple.com/app/id6833187967 ",
            'https://apps.apple.com/app/id6833187967"',
            "https://apps.apple.com/app/id6833187967\u200bid",  # zero-width space
            "https://apps.apple.com/app/id6 833187967",
            "https://apps.apple.com/app/id6833187967<script>",
            "https://apps.apple.com/app/id6833187967\u00e9",  # non-ASCII
            "https://apps.apple.com/app/",
            "https://apps.apple.com/app/id6833187967#frag\n>",
        ]
        for i, url in enumerate(bad):
            with self.subTest(url=repr(url)):
                self.assertIsNone(bs.STORE_URL_RE.match(url), url)
        for ok in ("https://apps.apple.com/app/apple-store/id6833187967?ct=hub_card&mt=8",
                   "https://apps.apple.com/app/id6833187967"):
            self.assertIsNotNone(bs.STORE_URL_RE.match(ok), ok)

    def test_store_display_url_strips_campaign_params(self):
        self.assertEqual(bs.store_display_url("https://apps.apple.com/app/apple-store/id6833187967?ct=hub_card&mt=8"),
                         "https://apps.apple.com/app/apple-store/id6833187967")
        self.assertEqual(bs.store_display_url("https://apps.apple.com/app/id6833187967"), "https://apps.apple.com/app/id6833187967")
        self.assertEqual(bs.store_display_url("https://apps.apple.com/app/id6833187967?id=1&ct=c"),
                         "https://apps.apple.com/app/id6833187967?id=1")

    def test_app_status_override_requires_a_boolean(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        data = json.loads(f.read_text(encoding="utf-8"))
        data["games"][0]["use_app_status"] = "false"
        f.write_text(json.dumps(data), encoding="utf-8")
        _, errs = bs.load_games(root)
        self.assertIn("games.json iltonggi: use_app_status must be a boolean", errs)

    def test_source_problems_are_reported(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        en = root / "content" / "i18n" / "en.json"
        d = json.loads(en.read_text(encoding="utf-8"))
        d["hero_h1"] = "Like Suika, but calm"
        del d["nf_p"]
        en.write_text(json.dumps(d), encoding="utf-8")
        _, errs = bs.make_ctx(root)
        blob = "\n".join(errs)
        self.assertIn("banned word", blob)
        self.assertIn("missing nf_p", blob)

    def test_game_link_off_site_is_rejected(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        d["games"][0]["site"]["url"] = "https://example.com/"
        f.write_text(json.dumps(d), encoding="utf-8")
        _, errs = bs.make_ctx(root)
        self.assertTrue(any("url must be" in e for e in errs), errs)

    def test_site_url_must_stay_on_ipe_rest(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        for g in d["games"]:
            if g["id"] == "tottertop":
                g["site"]["url"] = "https://apps.apple.com/app/tottertop"  # no store links
        f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        _, errs = bs.make_ctx(root)
        self.assertTrue(any("site url must be" in e for e in errs), errs)

    def test_site_needs_a_url_and_the_live_flag(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        for g in d["games"]:
            if g["id"] == "mossgarden":
                g["site"] = {"url": "https://mossgarden.ipe.rest"}  # no live flag
        f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        _, errs = bs.make_ctx(root)
        self.assertTrue(any("site must be" in e for e in errs), errs)

if __name__ == "__main__":
    unittest.main()
