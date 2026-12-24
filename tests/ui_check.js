// UI gate: no horizontal overflow at 375 / 320 / 740 / 768 / 1280 px, no console errors, text >= 16px (.badge/.updated >= 14px),
// cross-card action sizes, aligned detail/link/action rows, uniform badge fonts, secondary-button border contrast >= 3:1,
// no empty action space in one column, English-site marks visible, single-line en/ko badges at 320px,
// touch targets >= 44x44 on the home and journal pages at 375px, screenshots, in all three themes (light, dark, noir).
// Theme checks: data-theme + aria-pressed match the saved choice, the 3 switch buttons are 44x44, the page background is the theme's --bg,
// a click switches theme and persists it, and the device setting is followed when nothing is saved (also with JS off, where the switch is hidden).
// Languages: home + about/privacy/contact of all 11 languages (decision 0087); the language menu (<details>) opens inside the viewport
// at every width with 44px items, closes on Escape and on a click outside.
// Focus: the keyboard focus ring of the selected and an unselected cell of the theme switch and of the language select is >= 3:1 against its own background
// (all 3 themes); in forced-colors mode the selected cell and the focus ring are both visible and differ.
//   NODE_PATH=<dir containing playwright> node tests/ui_check.js [outDir]
// PLAY_ROOT=<dir> serves another repo-shaped folder (e.g. python3 tests/demo_site.py DIR: the site with test-only journal posts).
// Serves the repo root on a random local port (static, like GitHub Pages: /dir/ -> /dir/index.html).
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const ROOT = process.env.PLAY_ROOT ? path.resolve(process.env.PLAY_ROOT) : path.join(__dirname, '..');
const OUT = process.argv[2] || path.join(require('os').tmpdir(), 'play-ui');
const WIDTHS = [[375, 812], [320, 568], [740, 900], [768, 1024], [1280, 800]];
const PUBLIC_GAMES = new Set(JSON.parse(fs.readFileSync(path.join(ROOT, 'content/games.json'), 'utf8')).games.filter(g => g.site.live).map(g => g.id));
const TYPES = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.xml': 'application/xml', '.txt': 'text/plain' };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  let f = path.join(ROOT, p);
  if (!f.startsWith(ROOT)) { res.writeHead(403); return res.end(); }
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, 'index.html');
  if (!fs.existsSync(f)) { res.writeHead(404); return res.end('404'); }
  res.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
});
// theme -> [device colour scheme, page background]. noir is checked with a *light* device to prove a saved choice beats the device setting.
const THEMES = { light: ['light', 'rgb(251, 252, 254)'], dark: ['dark', 'rgb(12, 17, 24)'], noir: ['light', 'rgb(10, 8, 16)'] };
const NEXT = { light: 'noir', dark: 'light', noir: 'dark' };
// journal list for both languages + the first post found on disk (en and ko)
function journalPages() {
  const out = ['/journal/', '/ko/journal/'];
  for (const pre of ['', '/ko']) {
    const dir = path.join(ROOT, pre, 'journal');
    if (!fs.existsSync(dir)) continue;
    const post = fs.readdirSync(dir).filter(n => fs.existsSync(path.join(dir, n, 'index.html'))).sort()[0];
    if (post) out.push(`${pre}/journal/${post}/`);
  }
  return out;
}
// every language directory that has a built home page (en is the root)
const LANGS = ['ko', 'ja', 'zh-Hant', 'es', 'pt-BR', 'id', 'vi', 'fr', 'de', 'th', 'tr'].filter(l => fs.existsSync(path.join(ROOT, l, 'index.html')));
function pagesToCheck() {
  const base = ['/', '/about/', '/privacy/', '/contact/'];
  const out = [...base, '/404.html', ...journalPages()];
  for (const l of LANGS) for (const b of base) out.push('/' + l + b);
  return out;
}
const isHome = p => p === '/' || LANGS.some(l => p === '/' + l + '/');
const isTouchPage = p => isHome(p) || p.includes('/journal/');
const SHOT = new Set(['/', '/about/', '/privacy/', '/contact/', '/ko/', '/ko/about/', '/ja/', '/zh-Hant/', '/de/', '/th/', '/tr/', '/pt-BR/about/', '/vi/', ...journalPages()]);
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const b = await chromium.launch();
  const bad = [];
  let n = 0;
  for (const scheme of Object.keys(THEMES)) for (const [w, h] of WIDTHS) {
    const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, colorScheme: THEMES[scheme][0] });
    await ctx.addInitScript(t => { try { localStorage.setItem('play-theme', t); } catch (e) {} }, scheme);
    for (const pth of pagesToCheck()) {
      const page = await ctx.newPage();
      const errs = [];
      page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
      page.on('pageerror', e => errs.push(String(e)));
      page.on('requestfailed', r => { errs.push('request failed: ' + r.url()); });
      const resp = await page.goto(origin + pth, { waitUntil: 'load' });
      if (resp.status() !== 200) bad.push(`${scheme} ${w}px ${pth}: HTTP ${resp.status()}`);
      const m = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth,
        wide: [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > window.innerWidth + 1 && !e.closest('.cmp-wide') && getComputedStyle(e).position !== 'fixed')
          .slice(0, 3).map(e => e.tagName + '.' + e.className) }));
      const clipped = await page.evaluate(() => [...document.querySelectorAll('body *')].filter(e => { const c = getComputedStyle(e); return (c.overflowX !== 'visible' && !e.closest('.cmp-wide, .sr-only') && e.tagName !== 'PRE' && e.scrollWidth > e.clientWidth + 1) || (c.textOverflow === 'ellipsis'); }).slice(0, 3).map(e => e.tagName + '.' + e.className));
      // theme: applied before first paint, buttons reflect it, switch is 44x44, page background is the theme's --bg
      const th = await page.evaluate(() => ({ attr: document.documentElement.getAttribute('data-theme'), bg: getComputedStyle(document.body).backgroundColor,
        meta: [...document.querySelectorAll('meta[name=theme-color]')].map(m => m.content),
        pressed: [...document.querySelectorAll('.themesw button')].map(x => x.getAttribute('data-theme-set') + ':' + x.getAttribute('aria-pressed')),
        sizes: [...document.querySelectorAll('.themesw button')].map(x => { const r = x.getBoundingClientRect(); return Math.round(r.width) + 'x' + Math.round(r.height); }) }));
      if (th.attr !== scheme) bad.push(`${scheme} ${w}px ${pth}: data-theme is ${th.attr}`);
      if (th.bg !== THEMES[scheme][1]) bad.push(`${scheme} ${w}px ${pth}: body background ${th.bg}, expected ${THEMES[scheme][1]}`);
      if (th.pressed.join() !== ['light', 'dark', 'noir'].map(x => x + ':' + (x === scheme)).join()) bad.push(`${scheme} ${w}px ${pth}: aria-pressed ${th.pressed.join()}`);
      if (th.sizes.some(x => x !== '44x44')) bad.push(`${scheme} ${w}px ${pth}: theme buttons ${th.sizes.join()}`);
      if (new Set(th.meta).size !== 1 || th.meta.length !== 2) bad.push(`${scheme} ${w}px ${pth}: theme-color metas ${th.meta.join()}`);
      // readable text >= 16px (short labels .badge / .updated >= 14px)
      const small = await page.evaluate(() => {
        const out = [], seen = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (let n = w.nextNode(); n; n = w.nextNode()) {
          if (!n.nodeValue.trim()) continue;
          const el = n.parentElement;
          if (!el || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(el.tagName) || el.closest('svg')) continue;
          const r = el.getBoundingClientRect(), c = getComputedStyle(el);
          if (c.display === 'none' || c.visibility === 'hidden' || r.width <= 1 || r.height <= 1 || r.right <= 0) continue;
          const min = el.closest('.badge, .updated') ? 14 : 16;
          const fs = parseFloat(c.fontSize);
          if (fs < min && !seen.has(el)) { seen.add(el); out.push(`${el.tagName}.${el.className} ${fs}px "${n.nodeValue.trim().slice(0, 24)}"`); }
        }
        return out.slice(0, 5);
      });
      for (const e of small) bad.push(`${scheme} ${w}px ${pth}: text smaller than the 16px floor: ${e}`);
      // Public cards must expose real actions. Wide rows share link/button tops; one-column cards have no reserved row below their last button.
      if (isHome(pth)) {
        const cards = await page.evaluate(() => [...document.querySelectorAll('.game')].map(card => {
          const actions = card.querySelector(':scope > .game-actions');
          const links = card.querySelector(':scope > .links');
          const detailBox = card.querySelector(':scope > .game-details');
          const details = detailBox && detailBox.querySelector(':scope > summary');
          const rect = e => { const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height }; };
          const cardRect = card.getBoundingClientRect(), style = getComputedStyle(card);
          const badges = [...card.querySelectorAll('.game-head .badge')].map(b => {
            const walker = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);
            let lines = 0, node;
            while ((node = walker.nextNode())) {
              if (!node.nodeValue.trim()) continue;
              const range = document.createRange(); range.selectNodeContents(node);
              lines += [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0).length;
            }
            return { text: b.textContent.trim(), lines, fontSize: parseFloat(getComputedStyle(b).fontSize) };
          });
          return { id: card.id, cardTop: cardRect.top, contentBottom: cardRect.bottom - parseFloat(style.paddingBottom) - parseFloat(style.borderBottomWidth), badges,
            link: links ? rect(links) : null,
            detail: details ? rect(details) : null,
            group: actions ? rect(actions) : null,
            buttons: actions ? [...actions.querySelectorAll(':scope > .btn')].map(rect) : [],
            marks: [...card.querySelectorAll('.site-lang')].map(e => ({ text: e.textContent.trim(), ...rect(e) })) };
        }));
        const rows = [];
        let actionSize = null, badgeSize = null;
        for (const card of cards) {
          if (!card.detail)
            bad.push(`${scheme} ${w}px ${pth} #${card.id}: card has no direct-child details summary`);
          else if (card.detail.width <= 0 || card.detail.height <= 0)
            bad.push(`${scheme} ${w}px ${pth} #${card.id}: details summary has zero size ${card.detail.width}x${card.detail.height}`);
          if (PUBLIC_GAMES.has(card.id) && (!card.group || !card.buttons.length))
            bad.push(`${scheme} ${w}px ${pth} #${card.id}: public card has no action group/button`);
          if (PUBLIC_GAMES.has(card.id) && !card.link)
            bad.push(`${scheme} ${w}px ${pth} #${card.id}: public card has no link row`);
          if (pth !== '/' && pth !== '/ko/' && card.id === 'petalrampart' && !card.marks.some(m => m.text && m.height > 0 && m.right > m.left))
            bad.push(`${scheme} ${w}px ${pth} #${card.id}: English-site mark is not visible`);
          if (card.buttons.length) {
            const first = card.buttons[0], last = card.buttons[card.buttons.length - 1];
            for (const b of card.buttons.slice(1)) {
              for (const key of ['left', 'right', 'height']) if (Math.abs(b[key] - first[key]) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: action ${key} ${b[key]} != ${first[key]}`);
            }
            for (const b of card.buttons) {
              if (!actionSize) actionSize = { width: b.width, height: b.height, id: card.id };
              else for (const key of ['width', 'height']) if (Math.abs(b[key] - actionSize[key]) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: action ${key} ${b[key]} != #${actionSize.id} ${actionSize[key]}`);
            }
            if (w < 706 && PUBLIC_GAMES.has(card.id)) {
              if (Math.abs(card.group.bottom - last.bottom) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: empty action space ${card.group.bottom - last.bottom}px below the last button`);
              if (Math.abs(card.contentBottom - last.bottom) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: card content ends ${card.contentBottom - last.bottom}px below the last button`);
            }
          }
          for (const badge of card.badges) {
            if (!badgeSize) badgeSize = { fontSize: badge.fontSize, id: card.id };
            else if (Math.abs(badge.fontSize - badgeSize.fontSize) > 0.01)
              bad.push(`${scheme} ${w}px ${pth} #${card.id}: badge font ${badge.fontSize}px != #${badgeSize.id} ${badgeSize.fontSize}px`);
            if (w === 320 && (pth === '/' || pth === '/ko/') && badge.lines !== 1)
              bad.push(`${scheme} ${w}px ${pth} #${card.id}: badge wraps to ${badge.lines} lines: ${badge.text}`);
          }
          if (w >= 706) {
            let row = rows.find(r => Math.abs(r.cardTop - card.cardTop) <= 0.5);
            if (!row) { row = { cardTop: card.cardTop, detailTop: null, linkTop: null, buttonTop: null, id: card.id }; rows.push(row); }
            if (card.detail) {
              if (row.detailTop === null) row.detailTop = card.detail.top;
              else if (Math.abs(row.detailTop - card.detail.top) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: details top ${card.detail.top} != #${row.id} ${row.detailTop}`);
            }
            if (card.link) {
              if (row.linkTop === null) row.linkTop = card.link.top;
              else if (Math.abs(row.linkTop - card.link.top) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: link top ${card.link.top} != #${row.id} ${row.linkTop}`);
            }
            if (card.buttons.length) {
              const buttonTop = card.buttons[0].top;
              if (row.buttonTop === null) row.buttonTop = buttonTop;
              else if (Math.abs(row.buttonTop - buttonTop) > 0.5)
                bad.push(`${scheme} ${w}px ${pth} #${card.id}: button top ${buttonTop} != #${row.id} ${row.buttonTop}`);
            }
          }
        }
        if (pth === '/') {
          const ghost = await page.evaluate(() => {
            const button = document.querySelector('#tottertop > .game-actions > .btn.ghost');
            if (!button) return null;
            const canvas = document.createElement('canvas'); canvas.width = canvas.height = 1;
            const context = canvas.getContext('2d', { willReadFrequently: true });
            const pixel = color => { context.clearRect(0, 0, 1, 1); context.fillStyle = color; context.fillRect(0, 0, 1, 1); return [...context.getImageData(0, 0, 1, 1).data]; };
            const luminance = rgba => { const c = rgba.slice(0, 3).map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
            const contrast = (a, b) => { const x = luminance(a), y = luminance(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
            const card = getComputedStyle(button.closest('.game')), root = getComputedStyle(document.documentElement);
            const border = pixel(getComputedStyle(button).borderTopColor), cardBg = pixel(card.backgroundColor);
            const surfaces = [pixel(root.getPropertyValue('--bg')), pixel(root.getPropertyValue('--tint'))];
            if (cardBg[3]) surfaces.push(cardBg);
            return { ratio: Math.min(...surfaces.map(s => contrast(border, s))), border: border.slice(0, 3).join(','), surfaces: surfaces.map(s => s.slice(0, 3).join(',')) };
          });
          if (!ghost) bad.push(`${scheme} ${w}px ${pth}: released game has no secondary site button`);
          else if (ghost.ratio < 3) bad.push(`${scheme} ${w}px ${pth} #tottertop: secondary button border contrast ${ghost.ratio.toFixed(2)}:1 (border ${ghost.border}; surfaces ${ghost.surfaces.join(' / ')})`);
        }
      }
      // touch targets >= 44x44 on the home and journal pages at phone width
      if (w === 375 && isTouchPage(pth)) {
        const tiny = await page.evaluate(() => [...document.querySelectorAll('a[href], button')].map(e => {
          const r = e.getBoundingClientRect(), c = getComputedStyle(e);
          if (c.display === 'none' || c.visibility === 'hidden' || r.width <= 1 || r.height <= 1 || r.right <= 0) return null;
          if (e.closest('details:not([open]) > :not(summary)')) return null; // inside the closed language menu: not shown
          if (e.closest('.prose p, .prose li, .prose blockquote, .mtnote p')) return null; // links inside running text (WCAG 2.5.8 inline exception)
          return (r.width < 43.9 || r.height < 43.9) ? `${e.tagName}.${e.className} ${Math.round(r.width)}x${Math.round(r.height)} "${(e.textContent || '').trim().slice(0, 20)}"` : null;
        }).filter(Boolean));
        for (const e of tiny) bad.push(`${scheme} ${w}px ${pth}: touch target under 44x44: ${e}`);
      }
      // header language select: visible, inside the viewport, 44px tall, header not overflowing, current language selected (every page)
      {
        const ls = await page.evaluate(() => { const s = document.querySelector('#lang-select'), hd = document.querySelector('header');
          const r = s.getBoundingClientRect(), cs = getComputedStyle(s);
          return { shown: cs.display !== 'none' && r.width > 0, l: r.left, r: r.right, h: r.height, iw: window.innerWidth,
            val: s.options[s.selectedIndex].getAttribute('data-lang'), cur: document.documentElement.lang, hdrOver: hd.scrollWidth > hd.clientWidth + 1, footSel: !!document.querySelector('footer select') }; });
        if (!ls.shown) bad.push(`${scheme} ${w}px ${pth}: header language select not shown`);
        if (ls.l < 0 || ls.r > ls.iw) bad.push(`${scheme} ${w}px ${pth}: header language select outside the viewport (${Math.round(ls.l)}..${Math.round(ls.r)} of ${ls.iw})`);
        if (ls.h < 43.9) bad.push(`${scheme} ${w}px ${pth}: header language select ${Math.round(ls.h)}px tall`);
        if (ls.hdrOver) bad.push(`${scheme} ${w}px ${pth}: header overflows horizontally`);
        if (ls.footSel) bad.push(`${scheme} ${w}px ${pth}: footer has a select`);
        if (ls.val !== ls.cur) bad.push(`${scheme} ${w}px ${pth}: select shows ${ls.val}, page is ${ls.cur}`);
        const fit = await page.evaluate(() => { const s = document.querySelector('#lang-select'), cs = getComputedStyle(s), cv = document.createElement('canvas').getContext('2d');
          cv.font = cs.fontSize + ' ' + cs.fontFamily;
          return { need: Math.ceil(cv.measureText(s.options[s.selectedIndex].text).width), have: Math.floor(s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 16) }; });
        if (fit.need > fit.have) bad.push(`${scheme} ${w}px ${pth}: language name ${fit.need}px does not fit in ${fit.have}px`);
        if (SHOT.has(pth) && (w === 320 || w === 1280)) await page.screenshot({ path: path.join(OUT, `${scheme}-${w}-${pth.replace(/\//g, '_')}-langsel.png`), clip: { x: 0, y: 0, width: w, height: 90 } });
      }
      if (clipped.length) bad.push(`${scheme} ${w}px ${pth}: clipped content (${clipped.join(', ')})`);
      if (m.sw > m.iw) bad.push(`${scheme} ${w}px ${pth}: horizontal overflow scrollWidth ${m.sw} > ${m.iw} (${m.wide.join(', ')})`);
      for (const e of errs) bad.push(`${scheme} ${w}px ${pth}: console: ${e}`);
      n++;
      if (SHOT.has(pth)) await page.screenshot({ path: path.join(OUT, `${scheme}-${w}-${pth.replace(/\//g, '_') || '_'}.png`), fullPage: true });
      await page.close();
    }
    await ctx.close();
  }
  // card structure behaviour: expanded details, filtered rows, one-column spacing and a test-forced no-subgrid stylesheet
  {
    const auditCards = async (page, label, aligned, oneColumn = false) => {
      const result = await page.evaluate(({ aligned, oneColumn }) => {
        const errors = [], rows = [];
        const cards = [...document.querySelectorAll('.game')].filter(card => !card.hidden);
        for (const card of cards) {
          const detailBox = card.querySelector(':scope > .game-details');
          const summary = detailBox && detailBox.querySelector(':scope > summary');
          const intro = card.querySelector(':scope > .game-intro');
          if (!detailBox || !summary || !intro) {
            errors.push(`#${card.id}: direct-child intro/details is missing`);
            continue;
          }
          const cardRect = card.getBoundingClientRect(), detailRect = summary.getBoundingClientRect();
          const introRect = intro.getBoundingClientRect(), gap = parseFloat(getComputedStyle(card).rowGap);
          const detailGap = detailBox.getBoundingClientRect().top - introRect.bottom;
          if (Math.abs(detailGap - gap) > 0.5)
            errors.push(`#${card.id}: intro/details gap ${detailGap} != ${gap}`);
          const links = card.querySelector(':scope > .links'), button = card.querySelector(':scope > .game-actions > .btn');
          if (aligned) rows.push({ id: card.id, top: cardRect.top, detail: detailRect.top,
            link: links ? links.getBoundingClientRect().top : null,
            button: button ? button.getBoundingClientRect().top : null });
          if (oneColumn) {
            const style = getComputedStyle(card);
            const bottoms = [...card.children].filter(e => getComputedStyle(e).display !== 'none')
              .map(e => e.getBoundingClientRect().bottom);
            const contentBottom = cardRect.bottom - parseFloat(style.paddingBottom) - parseFloat(style.borderBottomWidth);
            if (Math.abs(contentBottom - Math.max(...bottoms)) > 0.5)
              errors.push(`#${card.id}: one-column content ends ${contentBottom - Math.max(...bottoms)}px below its last child`);
          }
        }
        if (aligned) {
          const groups = [];
          for (const row of rows) {
            let group = groups.find(g => Math.abs(g.top - row.top) <= 0.5);
            if (!group) { group = { top: row.top, cards: [] }; groups.push(group); }
            group.cards.push(row);
          }
          for (const group of groups) for (const key of ['detail', 'link', 'button']) {
            const base = group.cards.find(card => card[key] !== null);
            if (!base) continue;
            for (const card of group.cards) if (card[key] !== null && Math.abs(card[key] - base[key]) > 0.5)
              errors.push(`#${card.id}: ${key} top ${card[key]} != #${base.id} ${base[key]}`);
          }
        }
        return { count: cards.length, errors, sw: document.documentElement.scrollWidth, iw: window.innerWidth };
      }, { aligned, oneColumn });
      if (!result.count) bad.push(`${label}: no visible cards`);
      if (result.sw > result.iw) bad.push(`${label}: horizontal overflow ${result.sw} > ${result.iw}`);
      for (const error of result.errors) bad.push(`${label}: ${error}`);
    };
    const ctx = await b.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(origin + '/de/', { waitUntil: 'load' });
    await page.evaluate(() => { for (const d of document.querySelectorAll('.game-details')) d.open = true; });
    if (!await page.evaluate(() => [...document.querySelectorAll('.game-details')].every(d => d.open && d.querySelector('.cols').getBoundingClientRect().height > 0)))
      bad.push('expanded 1280px: some details content is not visible');
    await auditCards(page, 'expanded 1280px /de/', true);
    for (const category of ['strategy', 'puzzle', 'arcade', 'casual']) {
      await page.click(`[data-filter="${category}"]`);
      const filtered = await page.evaluate(category => {
        const cards = [...document.querySelectorAll('.game')];
        return cards.some(card => !card.hidden) && cards.every(card => card.hidden === (card.dataset.category !== category)) &&
          document.querySelector(`[data-filter="${category}"]`).getAttribute('aria-pressed') === 'true';
      }, category);
      if (!filtered) bad.push(`filtered ${category}: wrong visibility or pressed state`);
      await auditCards(page, `filtered+expanded ${category} 1280px /de/`, true);
    }
    await page.click('[data-filter="all"]');
    if (!await page.evaluate(() => [...document.querySelectorAll('.game')].every(card => !card.hidden) &&
      document.querySelector('[data-filter="all"]').getAttribute('aria-pressed') === 'true'))
      bad.push('filter all: not all cards are visible or the all button is not pressed');
    await page.setViewportSize({ width: 375, height: 812 });
    await auditCards(page, 'expanded 375px /de/', false, true);
    if (!await page.evaluate(() => [...document.querySelectorAll('.game > .links:empty')].every(e => getComputedStyle(e).display === 'none')))
      bad.push('expanded 375px /de/: an empty links row takes space');
    await ctx.close();
    n++;
    const fc = await b.newContext({ viewport: { width: 1280, height: 800 } });
    let fallbackRewritten = false;
    await fc.route('**/assets/play.css*', async route => {
      const response = await route.fetch(), body = await response.text();
      const fallbackBody = body.replace('@supports (grid-template-rows:subgrid)', '@supports not (grid-template-rows:subgrid)');
      fallbackRewritten = fallbackRewritten || fallbackBody !== body;
      await route.fulfill({ response, body: fallbackBody });
    });
    const fp = await fc.newPage();
    await fp.goto(origin + '/de/', { waitUntil: 'load' });
    if (!fallbackRewritten) bad.push('no-subgrid fallback: test stylesheet was not rewritten');
    await fp.evaluate(() => { for (const d of document.querySelectorAll('.game-details')) d.open = true; });
    if (await fp.locator('.game').first().evaluate(e => getComputedStyle(e).display) !== 'flex')
      bad.push('no-subgrid fallback: card is not flex');
    await auditCards(fp, 'no-subgrid expanded 1280px /de/', false);
    await fp.setViewportSize({ width: 700, height: 900 });
    await auditCards(fp, 'no-subgrid expanded 700px /de/', false, true);
    await fc.close();
    n++;
  }
  // behaviour: click switches + persists + survives reload and a language switch; no saved choice follows the device (also with JS off)
  {
    let k = 0;
    for (const [dev, want] of [['dark', 'dark'], ['light', 'light']]) {
      const ctx = await b.newContext({ viewport: { width: 375, height: 812 }, colorScheme: dev });
      const page = await ctx.newPage();
      await page.goto(origin + '/', { waitUntil: 'load' });
      const a = await page.evaluate(() => document.documentElement.getAttribute('data-theme'));
      if (a !== want) bad.push(`no saved theme, device ${dev}: data-theme ${a}, expected ${want}`);
      for (const t of ['noir', 'dark', 'light', 'noir']) {
        await page.click(`.themesw [data-theme-set=${t}]`);
        const r = await page.evaluate(() => ({ a: document.documentElement.getAttribute('data-theme'), s: localStorage.getItem('play-theme'),
          p: [...document.querySelectorAll('.themesw button[aria-pressed=true]')].map(x => x.getAttribute('data-theme-set')), m: document.querySelector('meta[name=theme-color]').content }));
        if (r.a !== t || r.s !== t || r.p.join() !== t) bad.push(`click ${t}: ${JSON.stringify(r)}`);
        k++;
      }
      await page.reload({ waitUntil: 'load' });
      if (await page.evaluate(() => document.documentElement.getAttribute('data-theme')) !== 'noir') bad.push('reload lost the chosen theme');
      await Promise.all([page.waitForNavigation({ waitUntil: 'load' }), page.selectOption('#lang-select', '/ko/')]);
      if (await page.evaluate(() => document.documentElement.getAttribute('data-theme')) !== 'noir') bad.push('language switch lost the chosen theme');
      await ctx.close();
      const nj = await b.newContext({ viewport: { width: 375, height: 812 }, colorScheme: dev, javaScriptEnabled: false });
      const np = await nj.newPage();
      await np.goto(origin + '/', { waitUntil: 'load' });
      const bg = await np.evaluate(() => getComputedStyle(document.body).backgroundColor);
      const shown = await np.evaluate(() => getComputedStyle(document.querySelector('.themesw')).display);
      await nj.close();
      const wantBg = THEMES[want][1]; // JS off: no data-theme, the device setting alone decides
      if (bg !== wantBg) bad.push(`JS off, device ${dev}: body background ${bg}, expected ${wantBg}`);
      if (shown !== 'none') bad.push(`JS off, device ${dev}: theme switch should be hidden, display is ${shown}`);
      k++;
    }
    // focus ring contrast on the switches, per theme (keyboard focus), and forced-colors
    const lum = c => { const [r, g, bl] = c.match(/[\d.]+/g).slice(0, 3).map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * r + 0.7152 * g + 0.0722 * bl; };
    const ratio = (a, c) => { const x = lum(a), y = lum(c); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const focusInfo = async (page, sel) => { await page.keyboard.press('Tab'); await page.focus(sel);
      return page.evaluate(sel => { const e = document.querySelector(sel), c = getComputedStyle(e); return { fg: c.color, bg: c.backgroundColor, oc: c.outlineColor, ow: c.outlineWidth, os: c.outlineStyle, sel: e.matches(':focus-visible') }; }, sel); };
    for (const theme of Object.keys(THEMES)) {
      const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: THEMES[theme][0] });
      await ctx.addInitScript(t => { try { localStorage.setItem('play-theme', t); } catch (e) {} }, theme);
      const page = await ctx.newPage();
      await page.goto(origin + '/', { waitUntil: 'load' });
      const other = theme === 'light' ? 'dark' : 'light';
      { const f = await focusInfo(page, '#lang-select');  // the language select sits on the page background
        if (f.os === 'none' || f.ow === '0px' || ratio(f.oc, THEMES[theme][1]) < 3) bad.push(`${theme}: language select focus ring ${f.os} ${f.ow} ${f.oc}`); k++; }
      for (const [name, sel] of [[`selected theme cell`, `.themesw [data-theme-set=${theme}]`], [`unselected theme cell`, `.themesw [data-theme-set=${other}]`]]) {
        const f = await focusInfo(page, sel);
        const under = /unselected/.test(name) ? THEMES[theme][1] : f.bg;  // the ring sits on the cell's own background when that is filled
        if (f.os === 'none' || f.ow === '0px') bad.push(`${theme}: ${name} has no focus ring`);
        else if (ratio(f.oc, under) < 3) bad.push(`${theme}: ${name} focus ring ${f.oc} on ${under} is ${ratio(f.oc, under).toFixed(2)}:1 (< 3)`);
        k++;
      }
      await ctx.close();
    }
    {
      const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: 'light', forcedColors: 'active' });
      await ctx.addInitScript(() => { try { localStorage.setItem('play-theme', 'noir'); } catch (e) {} });
      const page = await ctx.newPage();
      await page.goto(origin + '/', { waitUntil: 'load' });
      const sel = await page.evaluate(() => ({ s: getComputedStyle(document.querySelector('.themesw [aria-pressed=true]')).backgroundColor, u: getComputedStyle(document.querySelector('.themesw [aria-pressed=false]')).backgroundColor }));
      if (sel.s === sel.u) bad.push(`forced-colors: selected theme cell looks like an unselected one (${sel.s})`);
      const f = await focusInfo(page, '.themesw [aria-pressed=true]');
      if (f.ow !== '3px' || f.oc === f.bg) bad.push(`forced-colors: focus ring on the selected cell ${f.ow} ${f.oc} on ${f.bg}`);
      await ctx.close();
      k++;
    }
    n += k;
  }
  await b.close(); server.close();
  console.log(`ui_check: ${n} page views, screenshots in ${OUT}`);
  if (bad.length) { console.error('ui_check FAILED:\n  ' + bad.join('\n  ')); process.exit(1); }
  console.log('ui_check: OK — no overflow/clipping, public actions present, cross-card action sizes and detail/link/button rows aligned, badges uniform, secondary-button border >= 3:1, no one-column action gap, English-site marks visible, en/ko badges on one line at 320px, 5 widths × 3 themes, theme switch works, no console errors');
})();
