"""Category filter chips on the home catalog: source validation, markup, the run-time {n} template, and play.js behaviour."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import helpers
from helpers import REPO, bs, build, make_site

# a chip per category plus "all"; the counts come straight from the data
WANT_CATEGORIES = ("all",) + tuple(bs.CATEGORY_IDS)
CHIP_RE = re.compile(
    r'<button type="button" data-filter="(?P<id>[a-z]+)" aria-pressed="(?P<pressed>true|false)" aria-controls="game-list">'
    r'(?P<label>.*?) <span class="filter-count" aria-hidden="true">(?P<count>\d+)</span></button>')


class FilterSource(unittest.TestCase):
    """content/games.json: every game carries a category from the allowed set."""

    def test_every_game_has_a_valid_category(self):
        games = json.loads((REPO / "content" / "games.json").read_text(encoding="utf-8"))
        raw = games["games"] if isinstance(games, dict) and "games" in games else games
        self.assertEqual([g["id"] for g in raw], list(bs.GAME_IDS))
        for g in raw:
            self.assertIn(g.get("category"), bs.CATEGORY_IDS, g.get("id"))

    def test_a_bad_category_is_reported(self):
        root = make_site()
        self.addCleanup(shutil.rmtree, root, True)
        f = root / "content" / "games.json"
        data = json.loads(f.read_text(encoding="utf-8"))
        games = data["games"] if isinstance(data, dict) and "games" in data else data
        games[0]["category"] = "shooter"
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        _, errs = bs.make_ctx(root)
        self.assertTrue(any("category must be one of" in e for e in errs), errs)


class FilterMarkup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = make_site()
        cls.ctx = build(cls.root)
        cls.games = cls.ctx.games

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, True)

    def chip_block(self, lang):
        rel = "index.html" if lang == "en" else "%s/index.html" % lang
        h = (Path(self.root) / rel).read_text(encoding="utf-8")
        grp = re.search(r'<div class="filters" data-filters role="group" aria-label="([^"]+)" hidden>(.*?)</div>', h, re.S)
        self.assertIsNotNone(grp, rel)
        return grp.group(1), grp.group(2), h

    def test_chips_render_once_per_category_with_counts_and_labels(self):
        for lang in self.ctx.langs:
            aria, body, _ = self.chip_block(lang)
            self.assertEqual(aria, self.ctx.t(lang, "filter_aria"), lang)
            chips = list(CHIP_RE.finditer(body))
            self.assertEqual([c.group("id") for c in chips], [c.replace("all", "all") for c in WANT_CATEGORIES], lang)
            for c in chips:
                cid = c.group("id")
                want = len(self.games) if cid == "all" else sum(g["category"] == cid for g in self.games)
                self.assertEqual(int(c.group("count")), want, "%s %s" % (lang, cid))
                label = self.ctx.t(lang, "filter_all" if cid == "all" else "filter_" + cid)
                self.assertEqual(c.group("label"), bs.esc(label), "%s %s" % (lang, cid))

    def test_exactly_one_chip_is_pressed_and_it_is_all(self):
        for lang in self.ctx.langs:
            _, body, _ = self.chip_block(lang)
            chips = list(CHIP_RE.finditer(body))
            pressed = [c.group("id") for c in chips if c.group("pressed") == "true"]
            self.assertEqual(pressed, ["all"], lang)


class FilterTemplate(unittest.TestCase):
    """The home page hands play.js the raw "{n}" template: the count changes with the filter, so the build must not
    pre-fill it. This is the assertion that catches the whole-catalog-only '20 games shown' regression."""

    @classmethod
    def setUpClass(cls):
        cls.root = make_site()
        cls.ctx = build(cls.root)
        cls.games = cls.ctx.games

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, True)

    def home(self, lang):
        rel = "index.html" if lang == "en" else "%s/index.html" % lang
        return (Path(self.root) / rel).read_text(encoding="utf-8")

    def test_data_template_keeps_the_raw_n_placeholder_in_every_language(self):
        for lang in self.ctx.langs:
            h = self.home(lang)
            node = re.search(r'<p class="filter-results" data-filter-results data-template="([^"]*)"[^>]*>([^<]*)</p>', h)
            self.assertIsNotNone(node, lang)
            self.assertIn("{n}", node.group(1), lang)
            # the visible text (first paint, before JS) shows the whole catalog, not the placeholder
            self.assertNotIn("{n}", node.group(2), lang)
            self.assertEqual(node.group(2), bs.esc(self.ctx.t(lang, "filter_results").replace("{n}", str(len(self.games)))), lang)

    def test_other_n_keys_are_still_substituted(self):
        """Only the template key keeps its {n}; any other key that names the total is pre-filled as before."""
        for lang in self.ctx.langs:
            for key in bs.KEYS:
                if key in bs.TEMPLATE_KEYS or "{n}" not in self.ctx.i18n[lang][key]:
                    continue
                self.assertNotIn("{n}", self.ctx.t(lang, key), "%s %s" % (lang, key))


@unittest.skipUnless(shutil.which("node"), "node required")
class FilterBehaviour(unittest.TestCase):
    """Run the real play.js filter block against a small DOM stub: the chips must hide the cards that do not match and
    keep each other's aria-pressed in step, and arrow keys must move focus without changing the filter."""

    @classmethod
    def setUpClass(cls):
        cls.js = (REPO / "assets" / "play.js").read_text(encoding="utf-8")
        # only the filter block (the second IIFE): the theme block above is covered by test_theme.py
        i = cls.js.index("var filters=document.querySelector")
        cls.filter_js = "(function(){" + cls.js[i:]

    def _run(self, cats, category_ids=("all", "strategy", "puzzle", "arcade", "casual")):
        prog = r"""
function env(cats,ids){
  const focus={at:null};
  const cards=cats.map((c,i)=>({c,i,hidden:false,a:{'data-category':c},getAttribute(k){return this.a[k]},set hidden(v){this._h=v},get hidden(){return this._h}}));
  function makeButton(id){
    const a={'data-filter':id,'aria-pressed':id==='all'?'true':'false'};
    const btn={a,getAttribute:k=>a[k],setAttribute:(k,v)=>{a[k]=v},focus(){focus.at=btn},fn:null};
    btn.addEventListener=(e,f)=>{if(e==='click')btn.fn=f};
    return btn;
  }
  const buttons=ids.map(makeButton);
  const filters={querySelectorAll:sel=>sel.indexOf('button')>=0?buttons:cards,addEventListener:(e,f)=>{filterHandlers[e]=f},hidden:true};
  const result={text:'',getAttribute:k=>k==='data-template'?'{n} games shown':null,set textContent(v){this.text=v},get textContent(){return this.text},hidden:true};
  const list={querySelectorAll:()=>cards,contains:()=>false,id:'game-list'};
  return {buttons,cards,filters,result,list,focus,
    document:{querySelector:s=>s.indexOf('data-filters')>=0?filters:s.indexOf('data-filter-results')>=0?result:null,
      getElementById:id=>id==='game-list'?list:null,addEventListener(){}}};
}
const filterHandlers={};
const E=env(%s,%s);
new Function('document','filterHandlers',%s)(E.document,filterHandlers);
const out={};
out.onePressed=E.buttons.map(b=>b.a['aria-pressed']);
out.resultsAfterLoad=E.result.text;
// click "strategy"
E.buttons[1].fn.call(E.buttons[1]);
out.hiddenStrategy=E.cards.map(c=>c.hidden);
out.resultsStrategy=E.result.text;
out.pressedStrategy=E.buttons.map(b=>b.a['aria-pressed']);
// click "all" again
E.buttons[0].fn.call(E.buttons[0]);
out.hiddenAll=E.cards.map(c=>c.hidden);
out.resultsAll=E.result.text;
// arrow-right on the focused "all" chip: must only move focus, not change the filter
E.focus.at=null;
filterHandlers.keydown({key:'ArrowRight',target:E.buttons[0],preventDefault(){}});
out.focusMoved=E.focus.at===E.buttons[1];
out.hiddenAfterArrow=E.cards.map(c=>c.hidden);
out.resultsAfterArrow=E.result.text;
console.log(JSON.stringify(out));
""" % (json.dumps(list(cats)), json.dumps(list(category_ids)), json.dumps(self.filter_js))
        res = subprocess.run(["node", "-e", prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def test_filtering_hides_non_matching_cards_and_updates_the_count(self):
        o = self._run(["strategy", "puzzle", "strategy"])
        self.assertEqual(o["onePressed"], ["true", "false", "false", "false", "false"])
        # first paint: update('all') ran -> every card shown, count is the catalog size
        self.assertEqual(o["hiddenAll"], [False, False, False])
        self.assertEqual(o["resultsAll"], "3 games shown")
        self.assertEqual(o["hiddenStrategy"], [False, True, False])
        self.assertEqual(o["resultsStrategy"], "2 games shown")
        self.assertEqual(o["pressedStrategy"], ["false", "true", "false", "false", "false"])

    def test_arrow_keys_move_focus_without_changing_the_filter(self):
        o = self._run(["strategy", "puzzle", "strategy"])
        self.assertTrue(o["focusMoved"])
        self.assertEqual(o["hiddenAfterArrow"], [False, False, False])
        self.assertEqual(o["resultsAfterArrow"], "3 games shown")


if __name__ == "__main__":
    unittest.main()
