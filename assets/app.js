/* AI OS Dashboard: vanilla JS. All text goes in via textContent, never innerHTML. */
(function () {
  'use strict';

  var TZ = 'Europe/Dublin';
  var SECTIONS = ['markets', 'weather', 'ufo', 'football', 'ai_news', 'status'];
  var STALE_H = { bitcoin: 2, weather: 2, oil: 2, arsenal: 6, betis: 6, ai_news: 6, ufo: 24 };
  var CARD_OF = { bitcoin: 'markets', oil: 'markets', weather: 'weather', ufo: 'ufo',
                  arsenal: 'arsenal', betis: 'betis', ai_news: 'ai_news' };
  var LIVE = {
    coingecko: 'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=eur,usd&include_24hr_change=true&include_last_updated_at=true',
    kraken: 'https://api.kraken.com/0/public/Ticker?pair=XBTEUR,XBTUSD',
    meteo: 'https://api.open-meteo.com/v1/forecast?latitude=53.35&longitude=-6.26&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=Europe%2FDublin&forecast_days=4'
  };
  var MOBILE_N = 8;
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var state = { data: {}, liveBtc: null, liveWx: null, ufoFilter: '30', map: null, markers: {}, mapWanted: false, tiles: null, cluster: null, pinBounds: null, hotNode: null };

  /* ---------- helpers ---------- */
  function $(id) { return document.getElementById(id); }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (attrs[k] === null || attrs[k] === undefined || attrs[k] === false) return;
      if (k === 'class') e.className = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function store(key, val) {
    try { if (val === undefined) return localStorage.getItem(key); localStorage.setItem(key, val); return true; }
    catch (e) { return val === undefined ? null : false; }
  }
  function isNum(x) { return typeof x === 'number' && isFinite(x); }
  function safeUrl(u) { return typeof u === 'string' && /^https?:\/\//i.test(u) ? u : null; }
  function extLink(href, text, cls) {
    var a = el('a', { href: href, target: '_blank', rel: 'noopener noreferrer', class: cls }, text);
    a.appendChild(el('span', { class: 'sr-only' }, ' (opens in new tab)'));
    return a;
  }

  var fmtHM = new Intl.DateTimeFormat('en-IE', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  var fmtDM = new Intl.DateTimeFormat('en-IE', { timeZone: TZ, day: 'numeric', month: 'short' });
  var fmtAbs = new Intl.DateTimeFormat('en-IE', { timeZone: TZ, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  var fmtYMD = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' });
  var fmtUTCDate = new Intl.DateTimeFormat('en-IE', { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' });
  var fmtUTCDM = new Intl.DateTimeFormat('en-IE', { timeZone: 'UTC', day: 'numeric', month: 'short' });
  var fmtWeekday = new Intl.DateTimeFormat('en-IE', { timeZone: 'UTC', weekday: 'short' });
  var rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
  var nf0 = function (cur) { return new Intl.NumberFormat('en-IE', { style: 'currency', currency: cur, currencyDisplay: 'narrowSymbol', maximumFractionDigits: 0, minimumFractionDigits: 0 }); };
  var EUR0 = nf0('EUR'), USD0 = nf0('USD');
  var USD2 = new Intl.NumberFormat('en-IE', { style: 'currency', currency: 'USD', currencyDisplay: 'narrowSymbol', minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var NUM1 = new Intl.NumberFormat('en-IE', { maximumFractionDigits: 1 });

  function parseDate(s) { var d = s ? new Date(s) : null; return d && !isNaN(d) ? d : null; }
  function rel(d) {
    var s = (Date.now() - d.getTime()) / 1000;
    if (s < 60) return 'just now';
    if (s < 3600) return Math.floor(s / 60) + ' min ago';
    if (s < 86400) return Math.floor(s / 3600) + ' h ago';
    if (s < 7 * 86400) return rtf.format(-Math.floor(s / 86400), 'day');
    return fmtDM.format(d);
  }
  function timeEl(iso) {
    var d = parseDate(iso);
    if (!d) return el('span', null, 'date unknown');
    var t = el('time', { datetime: iso, title: fmtAbs.format(d), 'data-rel': iso }, rel(d));
    return t;
  }
  function refreshRelTimes() {
    document.querySelectorAll('[data-rel]').forEach(function (t) {
      var d = parseDate(t.getAttribute('data-rel')); if (d) t.textContent = rel(d);
    });
  }
  function pct(v) {
    if (!isNum(v)) return { text: '', cls: 'flat' };
    var up = v > 0, down = v < 0;
    return { text: (up ? '▲ +' : down ? '▼ −' : '') + Math.abs(v).toFixed(2) + '%', cls: up ? 'up' : down ? 'down' : 'flat' };
  }
  function dublinYMD(d) { return fmtYMD.format(d); }
  function ymdDays(a, b) { // days between two YYYY-MM-DD strings (a - b)
    return Math.round((Date.parse(a + 'T00:00:00Z') - Date.parse(b + 'T00:00:00Z')) / 86400000);
  }

  function fetchJSON(url, opts, timeoutMs) {
    var ctrl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, timeoutMs || 10000);
    var o = Object.assign({}, opts || {}); if (ctrl) o.signal = ctrl.signal;
    return fetch(url, o).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).finally(function () { clearTimeout(timer); });
  }

  function errorState(bodyId) {
    var b = $(bodyId); if (!b) return;
    clear(b).appendChild(el('p', { class: 'error-state' }, "Couldn't load this section."));
  }
  function guard(name, bodyId, fn) {
    try { fn(); } catch (e) { console.error('render ' + name + ' failed', e); if (bodyId) errorState(bodyId); }
  }

  /* ---------- clock + theme ---------- */
  var fmtLong = new Intl.DateTimeFormat('en-IE', { timeZone: TZ, weekday: 'long', day: 'numeric', month: 'long' });
  function tickClock() {
    var now = new Date();
    $('clock-hm').textContent = fmtHM.format(now);
    $('clock-date').textContent = fmtLong.format(now).replace(',', '');
    $('clock').setAttribute('datetime', now.toISOString());
    paintSky();
  }
  function paintSky() {
    var w = wxView();
    if (window.SKY) window.SKY.paint(new Date(), w && w.current ? w.current.code : null);
  }

  var THEMES = ['auto', 'dark', 'light'];
  function applyTheme(t) {
    if (t === 'dark' || t === 'light') document.documentElement.setAttribute('data-theme', t);
    else document.documentElement.removeAttribute('data-theme');
    var btn = $('theme-toggle');
    btn.textContent = 'Theme: ' + t.charAt(0).toUpperCase() + t.slice(1);
    btn.setAttribute('aria-label', 'Theme: ' + t + '. Activate to change.');
    restyleMarkers();
  }
  function initTheme() {
    var t = store('aiosd.theme'); if (THEMES.indexOf(t) < 0) t = 'auto';
    applyTheme(t);
    $('theme-toggle').addEventListener('click', function () {
      var cur = store('aiosd.theme'); if (THEMES.indexOf(cur) < 0) cur = document.documentElement.getAttribute('data-theme') || 'auto';
      var next = THEMES[(THEMES.indexOf(cur) + 1) % THEMES.length];
      store('aiosd.theme', next); applyTheme(next);
    });
    if (window.matchMedia) {
      var mq = window.matchMedia('(prefers-color-scheme: light)');
      if (mq.addEventListener) mq.addEventListener('change', restyleMarkers);
    }
  }

  /* ---------- markets ---------- */
  function btcView() {
    var j = state.data.markets && state.data.markets.bitcoin;
    var live = state.liveBtc;
    if (live && (!j || !parseDate(j.as_of) || live.at >= parseDate(j.as_of))) return live.data;
    return j;
  }
  function renderMarkets() {
    var body = $('markets-body');
    var m = state.data.markets;
    var btc = btcView();
    if (!m && !btc) { errorState('markets-body'); return; }
    clear(body);
    var statusSec = (state.data.status && state.data.status.sections) || {};

    // Bitcoin
    var bc = el('div', { class: 'tick' });
    bc.appendChild(el('div', { class: 'tick-label' }, 'Bitcoin'));
    if (btc && btc.eur && btc.usd) {
      [['eur', 'EUR', EUR0], ['usd', 'USD', USD0]].forEach(function (c) {
        var q = btc[c[0]];
        var line = el('div', { class: 'tick-line ' + c[0] });
        line.appendChild(el('span', { class: 'tick-price' }, isNum(q.price) ? c[2].format(q.price) : '–'));
        var p = pct(q.change_pct);
        var basis = q.change_basis === 'since_00_utc' ? 'since 00:00 UTC' : 'in 24 h';
        if (p.text) line.appendChild(el('span', { class: 'chg ' + p.cls }, p.text + ' ' + basis));
        bc.appendChild(line);
      });
      var when = parseDate(btc.as_of);
      var foot = btc.live ? 'Live at ' + fmtHM.format(when || new Date())
        : (btc.source === 'kraken' ? 'Kraken' : 'CoinGecko') + (when ? ' at ' + fmtHM.format(when) : '');
      var f = el('div', { class: 'foot' }, foot);
      if (!btc.live && statusSec.bitcoin && statusSec.bitcoin.error) f.title = statusSec.bitcoin.error;
      bc.appendChild(f);
    } else bc.appendChild(el('p', { class: 'error-state' }, "Couldn't load Bitcoin."));
    body.appendChild(bc);

    // Oil
    var oil = m && m.oil;
    [['brent', 'Brent crude'], ['wti', 'WTI crude']].forEach(function (b) {
      var o = oil && oil[b[0]];
      var box = el('div', { class: 'tick', title: 'Front-month futures, USD per barrel' });
      box.appendChild(el('div', { class: 'tick-label' }, b[1]));
      if (!o || !isNum(o.price)) { box.appendChild(el('p', { class: 'error-state' }, "Couldn't load.")); body.appendChild(box); return; }
      var line = el('div', { class: 'tick-line' });
      line.appendChild(el('span', { class: 'tick-price' }, USD2.format(o.price)));
      var when = parseDate(o.as_of);
      if (o.source === 'fred') {
        box.title = 'Daily spot price, USD per barrel (FRED)';
        line.appendChild(el('span', { class: 'foot' }, 'FRED daily price for ' + (when ? fmtUTCDM.format(when) : 'an unknown date')));
        box.appendChild(line);
      } else {
        var p = pct(o.change_pct);
        if (p.text) line.appendChild(el('span', { class: 'chg ' + p.cls }, p.text));
        box.appendChild(line);
        box.appendChild(el('div', { class: 'foot' }, 'Per barrel' + (when ? ', ' + fmtDM.format(when) + ' at ' + fmtHM.format(when) : '')));
      }
      body.appendChild(box);
    });
  }

  /* ---------- weather ---------- */
  function wxView() {
    var j = state.data.weather, live = state.liveWx;
    if (live && (!j || live.at >= (parseDate(j.generated_at) || 0))) return live.data;
    return j;
  }
  function renderWeather() {
    var w = wxView();
    if (!w || !w.current || !Array.isArray(w.daily)) { errorState('weather-body'); return; }
    var body = clear($('weather-body'));
    var c = w.current, info = window.WMO(c.code);
    var now = el('div', { class: 'wx-now' });
    now.appendChild(el('span', { class: 'wx-temp' }, Math.round(c.temp_c) + '°'));
    var txt = el('span', { class: 'wx-text' });
    txt.appendChild(el('strong', null, info.text));
    txt.appendChild(el('span', null, 'Feels like ' + Math.round(c.feels_c) + '°, wind ' + Math.round(c.wind_kmh) + ' km/h'));
    now.appendChild(txt);
    body.appendChild(now);
    paintSky();
    var ul = el('ul', { class: 'wx-days', 'aria-label': 'Next four days' });
    var today = dublinYMD(new Date());
    w.daily.slice(0, 4).forEach(function (d) {
      var i = window.WMO(d.code);
      var dd = new Date(d.date + 'T12:00:00Z');
      var label = d.date === today ? 'Today' : fmtWeekday.format(dd);
      var li = el('li', { class: 'wx-day', title: i.text });
      li.appendChild(el('span', { class: 'd' }, label));
      li.appendChild(el('span', { class: 'glyph', 'aria-hidden': 'true' }, i.glyph));
      li.appendChild(el('span', { class: 'sr-only' }, i.text + ', '));
      var t = el('span', { class: 't' }, Math.round(d.max_c) + '°');
      t.appendChild(el('span', { class: 'lo' }, ' ' + Math.round(d.min_c) + '°'));
      li.appendChild(t);
      var rain = el('span', { class: 'rain' }, isNum(d.precip_prob) ? d.precip_prob + '% rain' : '');
      li.appendChild(rain);
      ul.appendChild(li);
    });
    clear($('weather-days')).appendChild(ul);
  }

  /* ---------- headlines ---------- */
  function renderHeadlines(bodyId, items, desktopMax) {
    var body = clear($(bodyId));
    if (!Array.isArray(items) || !items.length) { body.appendChild(el('p', { class: 'error-state' }, 'No headlines right now.')); return; }
    var ul = el('ul', { class: 'headlines list', id: bodyId + '-list' });
    var shown = items.slice(0, desktopMax);
    shown.forEach(function (it, idx) {
      var url = safeUrl(it.url); if (!url || !it.title) return;
      var li = el('li', { lang: it.lang && it.lang !== 'en' ? it.lang : null, class: idx >= MOBILE_N ? 'extra' : null });
      li.appendChild(extLink(url, it.title));
      var meta = el('div', { class: 'meta' });
      if (it.lang === 'es') meta.appendChild(el('span', { class: 'lang-chip', lang: 'en', 'aria-label': 'Spanish' }, 'ES'));
      meta.appendChild(el('span', { class: 'src' }, it.source || ''));
      meta.appendChild(timeEl(it.published));
      li.appendChild(meta);
      ul.appendChild(li);
    });
    body.appendChild(ul);
    if (shown.length > MOBILE_N) body.appendChild(showMoreBtn(ul.id));
  }
  function showMoreBtn(listId) {
    var b = el('button', { type: 'button', class: 'btn show-more', 'aria-controls': listId, 'aria-expanded': 'false' }, 'Show more');
    return b;
  }
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest && ev.target.closest('.show-more');
    if (!b) return;
    var list = $(b.getAttribute('aria-controls') || b.getAttribute('data-target'));
    if (!list) return;
    var open = list.classList.toggle('expanded');
    b.textContent = open ? 'Show less' : 'Show more';
    b.setAttribute('aria-expanded', String(open));
  });

  function renderFootball() {
    var f = state.data.football;
    var teams = f && f.teams;
    ['arsenal', 'betis'].forEach(function (k) {
      guard(k, k + '-body', function () {
        if (!teams || !teams[k]) { errorState(k + '-body'); return; }
        renderHeadlines(k + '-body', teams[k].items, 12);
      });
    });
  }
  function renderAI() {
    var a = state.data.ai_news;
    if (!a || !Array.isArray(a.items)) { errorState('ai_news-body'); return; }
    renderHeadlines('ai_news-body', a.items, 15);
  }

  /* ---------- UFO ---------- */
  // Standard OSM tiles (no key). Dark mode darkens them with a CSS filter on the tile
  // pane only (see .map-dark in style.css). A keyed dark provider (Stadia, MapTiler)
  // could replace this later; CARTO basemaps now require an API key.
  var TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var TILE_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
  var VIEWS = {
    world: [[-50, -165], [70, 175]],
    europe: [[35, -11], [61, 32]],
    na: [[15, -127], [56, -62]]
  };
  function ufoDate(s) { // filter date as Dublin YYYY-MM-DD
    if (s.sighting_date && /^\d{4}-\d\d-\d\d$/.test(s.sighting_date)) return s.sighting_date;
    var d = parseDate(s.published); return d ? dublinYMD(d) : null;
  }
  function ageDays(s) { var d = ufoDate(s); return d ? ymdDays(dublinYMD(new Date()), d) : null; }
  function isSighting(s) { return s.kind !== 'other'; } // items without "kind" (older data) count as sightings
  function visibleItems() {
    var u = state.data.ufo; if (!u || !Array.isArray(u.sightings)) return null;
    var lim = state.ufoFilter === 'all' ? Infinity : Number(state.ufoFilter);
    return u.sightings.filter(function (s) {
      if (!s || !s.id || !s.title) return false;
      if (lim === Infinity) return true;
      var age = ageDays(s); if (age === null) return false;
      return age >= 0 ? age <= lim : true;
    });
  }
  function visibleSightings() { var v = visibleItems(); return v && v.filter(isSighting); }
  function placeText(s) {
    var p = s.place; if (!p) return '';
    return [p.city, p.region, p.country].filter(Boolean).join(', ') || p.text || '';
  }
  function seenText(s) {
    if (s.sighting_date) return fmtUTCDate.format(new Date(s.sighting_date + 'T00:00:00Z'));
    var d = parseDate(s.published); return d ? fmtUTCDate.format(d) + ' (posted)' : 'date unknown';
  }
  function mapped(s) { return isNum(s.lat) && isNum(s.lon); }
  function approx(s) { return s.geo_precision === 'region' || s.geo_precision === 'country'; }
  function ageClass(s) { var a = ageDays(s); return a === null ? 'old' : a <= 7 ? 'fresh' : a <= 30 ? 'recent' : 'old'; }

  function renderUfo() {
    var list = clear($('ufo-list'));
    var all = visibleItems();
    document.querySelectorAll('#ufo .chip[data-filter]').forEach(function (c) { c.setAttribute('aria-pressed', String(c.getAttribute('data-filter') === state.ufoFilter)); });
    var moreBtn = document.querySelector('#ufo .show-more');
    var other = $('ufo-other');
    if (!all) {
      list.appendChild(el('li', { class: 'error-state' }, "Couldn't load this section."));
      $('ufo-count').textContent = ''; moreBtn.hidden = true; other.hidden = true; return;
    }
    var items = all.filter(isSighting), others = all.filter(function (s) { return !isSighting(s); });
    var nMapped = items.filter(mapped).length, nApprox = items.filter(function (s) { return mapped(s) && approx(s); }).length;
    $('ufo-count').textContent = items.length + (items.length === 1 ? ' sighting' : ' sightings') + ', ' + nMapped + ' on the map' + (nApprox ? ' (' + nApprox + ' approximate)' : '');
    if (!items.length) list.appendChild(el('li', { class: 'muted' }, 'No sightings in this period.'));
    items.forEach(function (s, idx) {
      var li = el('li', { 'data-id': s.id, class: (idx >= MOBILE_N ? 'extra ' : '') + 'age-' + ageClass(s) });
      var where = mapped(s) ? (placeText(s) || 'mapped') + (approx(s) ? ' (approx.)' : '') : 'No location';
      var meta = el('span', { class: 'm' });
      meta.appendChild(el('span', { class: 'where' + (mapped(s) ? '' : ' none') }, where));
      meta.appendChild(el('span', null, seenText(s)));
      if (mapped(s)) {
        var b = el('button', { type: 'button', class: 'ufo-item', 'data-id': s.id });
        b.appendChild(el('span', { class: 't' }, s.title));
        b.appendChild(meta);
        b.addEventListener('click', function () { focusSighting(s.id); });
        ['mouseenter', 'focus'].forEach(function (ev) { b.addEventListener(ev, function () { hotPin(s.id, true); }); });
        ['mouseleave', 'blur'].forEach(function (ev) { b.addEventListener(ev, function () { hotPin(s.id, false); }); });
        li.appendChild(b);
      } else {
        li.appendChild(el('span', { class: 't' }, s.title));
        li.appendChild(meta);
      }
      var url = safeUrl(s.url); if (url) li.appendChild(extLink(url, 'Read post', 'post'));
      list.appendChild(li);
    });
    moreBtn.hidden = items.length <= MOBILE_N;
    moreBtn.setAttribute('aria-controls', 'ufo-list');
    renderOther(others);
    renderSaucer();
    if (state.map) drawPins(items);
  }
  function renderSaucer() { // header link: how many sightings in the last 7 days, whatever the filter says
    var u = state.data.ufo, n = !u || !Array.isArray(u.sightings) ? 0 : u.sightings.filter(function (s) {
      var a = s && s.title ? ageDays(s) : null; return a !== null && a <= 7 && isSighting(s);
    }).length;
    $('saucer-text').textContent = n ? n + (n === 1 ? ' sighting' : ' sightings') + ' this week' : 'No sightings this week';
    $('saucer').hidden = !u;
  }
  function renderOther(others) {
    var box = $('ufo-other');
    box.hidden = !others.length;
    $('ufo-other-n').textContent = String(others.length);
    var ul = clear($('ufo-other-list'));
    others.forEach(function (s) {
      var li = el('li');
      var url = safeUrl(s.url);
      li.appendChild(url ? extLink(url, s.title) : el('span', null, s.title));
      li.appendChild(el('span', { class: 'meta' }, seenText(s)));
      ul.appendChild(li);
    });
  }

  function isDark() {
    var t = document.documentElement.getAttribute('data-theme');
    if (t === 'dark' || t === 'light') return t === 'dark';
    return !(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
  }
  function restyleMarkers() { // theme changed: swap the basemap (pins and clusters follow CSS variables)
    if (!state.map) return;
    var dark = isDark();
    $('ufo-map').classList.toggle('map-dark', dark);
    $('ufo-map').classList.toggle('map-light', !dark);
  }
  function pinIcon(s) {
    var L = window.L;
    return L.divIcon({
      className: 'ufo-pin age-' + ageClass(s) + (approx(s) ? ' approx' : ''),
      html: '<span class="ufo-pin-dot"></span>',
      iconSize: [22, 22], iconAnchor: [11, 11], popupAnchor: [0, -10]
    });
  }
  function clusterIcon(cluster) {
    var L = window.L, n = cluster.getChildCount();
    var fresh = cluster.getAllChildMarkers().some(function (m) { return m.options.ufoFresh; });
    var size = n < 5 ? 34 : n < 15 ? 42 : 50;
    return L.divIcon({
      className: 'ufo-cluster' + (fresh ? ' has-fresh' : ''),
      html: '<span>' + Number(n) + '</span>',
      iconSize: [size, size]
    });
  }
  function popupNode(s) {
    var d = el('div', { class: 'ufo-pop' });
    d.appendChild(el('strong', { class: 'ufo-pop-t' }, s.title));
    d.appendChild(el('div', { class: 'ufo-pop-m' }, (s.sighting_date ? 'Seen ' : 'Posted ') + seenText(s).replace(' (posted)', '')));
    var pl = el('div', { class: 'ufo-pop-m' }, placeText(s));
    if (approx(s)) pl.appendChild(el('span', { class: 'approx-tag' }, 'approximate location'));
    d.appendChild(pl);
    if (s.summary) d.appendChild(el('p', { class: 'ufo-pop-s' }, s.summary.length > 180 ? s.summary.slice(0, 179).trim() + '…' : s.summary));
    var url = safeUrl(s.url); if (url) d.appendChild(extLink(url, 'Read post', 'ufo-pop-a'));
    return d;
  }
  function fitPins(latlngs) {
    var map = state.map;
    if (latlngs.length > 1) map.fitBounds(latlngs, { padding: [40, 40], maxZoom: 5 });
    else if (latlngs.length === 1) map.setView(latlngs[0], 5);
    else map.fitBounds(VIEWS.world);
  }
  function drawPins(items) {
    var L = window.L, map = state.map;
    state.cluster.clearLayers();
    state.markers = {};
    var latlngs = [], mks = [];
    items.filter(mapped).forEach(function (s) {
      var fresh = ageClass(s) === 'fresh';
      var mk = L.marker([s.lat, s.lon], { icon: pinIcon(s), ufoFresh: fresh, keyboard: true, title: s.title, riseOnHover: true,
                                          zIndexOffset: fresh ? 500 : 0 });
      mk.bindPopup(popupNode(s), { maxWidth: 300, minWidth: 220, className: 'ufo-popup' });
      mk.on('click', function () { highlight(s.id); });
      mk.on('popupopen', function () { highlight(s.id); });
      state.markers[s.id] = mk;
      mks.push(mk);
      latlngs.push([s.lat, s.lon]);
    });
    state.cluster.addLayers(mks);
    state.pinBounds = latlngs;
    fitPins(latlngs);
  }
  function hotPin(id, on) {
    var mk = state.markers[id]; if (!mk || !state.cluster) return;
    var shown = state.cluster.getVisibleParent(mk);
    var node = shown && shown.getElement && shown.getElement();
    if (state.hotNode && state.hotNode !== node) state.hotNode.classList.remove('is-hot');
    if (node) node.classList.toggle('is-hot', on);
    state.hotNode = on ? node : null;
  }
  function highlight(id) {
    var list = $('ufo-list');
    list.querySelectorAll('li[aria-current]').forEach(function (li) { li.removeAttribute('aria-current'); });
    var li = list.querySelector('li[data-id="' + id + '"]');
    if (!li) return;
    li.setAttribute('aria-current', 'true');
    if (li.classList.contains('extra')) list.classList.add('expanded');
    if (list.scrollHeight > list.clientHeight) {
      var top = li.offsetTop, bottom = top + li.offsetHeight;
      if (top < list.scrollTop || bottom > list.scrollTop + list.clientHeight) list.scrollTop = top - 8;
    }
  }
  function focusSighting(id) {
    var mk = state.markers[id];
    var s = (state.data.ufo.sightings || []).filter(function (x) { return x.id === id; })[0];
    if (!state.map || !mk || !s) return;
    hotPin(id, false);
    var map = state.map, ll = mk.getLatLng();
    var z = s.geo_precision === 'country' ? 4 : s.geo_precision === 'region' ? 6 : 9;
    var open = function () { state.cluster.zoomToShowLayer(mk, function () { mk.openPopup(); }); };
    map.closePopup();
    if (reduceMotion) { map.setView(ll, z, { animate: false }); open(); }
    else { map.once('moveend', open); map.flyTo(ll, z, { duration: 0.8 }); }
    highlight(id);
    if (window.matchMedia('(max-width: 999px)').matches) $('ufo-map').scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' });
  }
  function setView(name) {
    if (!state.map) return;
    var opts = { padding: [10, 10], animate: !reduceMotion };
    if (name === 'fit') fitPins(state.pinBounds || []);
    else if (VIEWS[name]) state.map.fitBounds(VIEWS[name], opts);
  }
  function initMap() {
    if (state.map || !state.mapWanted) return;
    var box = $('ufo-map');
    if (!window.L) { clear(box).appendChild(el('p', { class: 'map-msg' }, 'Map unavailable. The list still works.')); return; }
    var L = window.L;
    state.map = L.map(box, { scrollWheelZoom: false, dragging: !L.Browser.mobile, tap: true, worldCopyJump: true,
                             minZoom: 1, fadeAnimation: !reduceMotion, zoomAnimation: !reduceMotion,
                             markerZoomAnimation: !reduceMotion }).fitBounds(VIEWS.world);
    state.tiles = L.tileLayer(TILE_URL, { maxZoom: 19, attribution: TILE_ATTR }).addTo(state.map);
    box.classList.toggle('map-dark', isDark());
    box.classList.toggle('map-light', !isDark());
    if (L.markerClusterGroup) {
      state.cluster = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45, spiderfyOnMaxZoom: true,
                                             animate: !reduceMotion, iconCreateFunction: clusterIcon, spiderLegPolylineOptions: { weight: 1.5, color: '#7d8b99', opacity: 0.6 } });
    } else {
      state.cluster = L.featureGroup(); // plugin failed to load: plain pins, same API subset
      state.cluster.addLayers = function (ls) { ls.forEach(function (l) { state.cluster.addLayer(l); }); };
      state.cluster.getVisibleParent = function (m) { return m; };
      state.cluster.zoomToShowLayer = function (m, cb) { cb(); };
    }
    state.cluster.addTo(state.map);
    var items = visibleSightings(); if (items) drawPins(items);
  }
  function lazyMap() {
    var box = $('ufo-map');
    var go = function () { state.mapWanted = true; initMap(); };
    if (!('IntersectionObserver' in window)) { go(); return; }
    var io = new IntersectionObserver(function (es) { if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); go(); } }, { rootMargin: '300px' });
    io.observe(box);
  }
  function initUfoFilter() {
    var f = store('aiosd.ufoFilter'); if (['7', '30', 'all'].indexOf(f) >= 0) state.ufoFilter = f;
    document.querySelectorAll('#ufo .chip[data-filter]').forEach(function (c) {
      c.addEventListener('click', function () {
        state.ufoFilter = c.getAttribute('data-filter'); store('aiosd.ufoFilter', state.ufoFilter);
        guard('ufo', null, renderUfo);
      });
    });
    document.querySelectorAll('#ufo [data-view]').forEach(function (b) {
      b.addEventListener('click', function () { setView(b.getAttribute('data-view')); });
    });
  }

  /* ---------- status ---------- */
  function renderStatus() {
    document.querySelectorAll('.badge-slot').forEach(clear);
    var st = state.data.status;
    var upd = $('data-updated'), warn = $('updater-warn');
    clear(upd); warn.hidden = true;
    if (!st || !st.sections) { upd.textContent = 'Status unknown'; return; }
    var now = Date.now(), newest = null, stale = [];
    Object.keys(st.sections).forEach(function (k) {
      var s = st.sections[k] || {}, last = parseDate(s.last_success_at);
      if (s.ok && last && (!newest || last > newest)) newest = last;
      var liveOk = (k === 'bitcoin' && state.liveBtc) || (k === 'weather' && state.liveWx);
      var old = !last || (now - last.getTime()) > (STALE_H[k] || 6) * 3600000;
      if (!liveOk && (s.ok === false || old)) stale.push({ key: k, s: s, last: last });
    });
    if (newest) {
      upd.appendChild(document.createTextNode('Updated '));
      upd.appendChild(timeEl(newest.toISOString()));
    } else upd.textContent = 'Update time unknown';
    var cards = {};
    stale.forEach(function (x) { var c = CARD_OF[x.key]; if (c) (cards[c] = cards[c] || []).push(x); });
    Object.keys(cards).forEach(function (c) {
      var slot = document.querySelector('#' + c + ' .badge-slot'); if (!slot) return;
      var xs = cards[c], last = xs.map(function (x) { return x.last; }).filter(Boolean).sort(function (a, b) { return a - b; })[0];
      var b = el('span', { class: 'badge-stale', tabindex: '0' }, last ? 'Last updated ' + rel(last) : 'Never updated');
      b.title = xs.map(function (x) { return x.key + ': ' + (x.s.error || 'no update for a while'); }).join('\n');
      slot.appendChild(b);
    });
    var n = Object.keys(cards).length;
    if (n) {
      upd.appendChild(document.createTextNode(', '));
      upd.appendChild(el('a', { href: '#' + Object.keys(cards)[0] }, n + (n === 1 ? ' section out of date' : ' sections out of date')));
    }
    var lr = parseDate(st.last_run_at);
    if (lr && now - lr.getTime() > 2 * 3600000) { warn.textContent = "Updater hasn't run since " + fmtHM.format(lr) + ' (' + fmtDM.format(lr) + ')'; warn.hidden = false; }
    var run = safeUrl(st.run_url), rl = clear($('run-link'));
    if (run) rl.appendChild(el('a', { href: run }, 'Last update run'));
  }

  /* ---------- loading ---------- */
  function loadAll() {
    var t = Math.floor(Date.now() / 60000);
    return Promise.allSettled(SECTIONS.map(function (n) {
      return fetchJSON('data/' + n + '.json?t=' + t, { cache: 'no-store' }, 10000);
    })).then(function (res) {
      res.forEach(function (r, i) {
        var n = SECTIONS[i];
        if (r.status === 'fulfilled' && r.value && typeof r.value === 'object') state.data[n] = r.value;
        else { console.warn('could not load ' + n, r.reason); if (!state.data[n]) state.data[n] = null; }
      });
      renderAll();
    });
  }
  function renderAll() {
    guard('markets', 'markets-body', renderMarkets);
    guard('weather', 'weather-body', renderWeather);
    guard('ufo', null, renderUfo);
    guard('football', null, renderFootball);
    guard('ai_news', 'ai_news-body', renderAI);
    guard('status', null, renderStatus);
  }

  /* ---------- live refresh (progressive enhancement) ---------- */
  function liveBTC() {
    return fetchJSON(LIVE.coingecko, { cache: 'no-store' }, 8000).then(function (j) {
      var b = j && j.bitcoin;
      if (!b || !isNum(b.eur) || !isNum(b.usd) || b.eur <= 0 || b.usd <= 0) throw new Error('bad shape');
      return { live: true, source: 'coingecko', as_of: new Date((isNum(b.last_updated_at) ? b.last_updated_at * 1000 : Date.now())).toISOString(),
        eur: { price: b.eur, change_pct: isNum(b.eur_24h_change) ? b.eur_24h_change : null, change_basis: '24h' },
        usd: { price: b.usd, change_pct: isNum(b.usd_24h_change) ? b.usd_24h_change : null, change_basis: '24h' } };
    }).catch(function () {
      return fetchJSON(LIVE.kraken, { cache: 'no-store' }, 8000).then(function (j) {
        var r = j && j.result; if (!r) throw new Error('bad shape');
        var out = { live: true, source: 'kraken', as_of: new Date().toISOString() };
        [['eur', 'EUR'], ['usd', 'USD']].forEach(function (c) {
          var k = Object.keys(r).filter(function (x) { return x.slice(-3) === c[1]; })[0];
          var last = k && parseFloat(r[k].c[0]), open = k && parseFloat(r[k].o);
          if (!isNum(last) || last <= 0 || !isNum(open)) throw new Error('bad shape');
          out[c[0]] = { price: last, change_pct: open ? (last - open) / open * 100 : null, change_basis: 'since_00_utc' };
        });
        return out;
      });
    }).then(function (data) {
      state.liveBtc = { data: data, at: new Date() };
      guard('markets', 'markets-body', renderMarkets); guard('status', null, renderStatus);
    }).catch(function () { /* keep JSON values silently */ });
  }
  function liveWeather() {
    return fetchJSON(LIVE.meteo, { cache: 'no-store' }, 8000).then(function (j) {
      var c = j && j.current, d = j && j.daily;
      if (!c || !d || !Array.isArray(d.time) || d.time.length < 4) throw new Error('bad shape');
      var cur = { temp_c: c.temperature_2m, feels_c: c.apparent_temperature, code: c.weather_code, wind_kmh: c.wind_speed_10m, precip_mm: c.precipitation };
      if (![cur.temp_c, cur.feels_c, cur.code, cur.wind_kmh].every(isNum)) throw new Error('bad shape');
      var daily = d.time.slice(0, 4).map(function (date, i) {
        return { date: date, code: d.weather_code[i], max_c: d.temperature_2m_max[i], min_c: d.temperature_2m_min[i], precip_prob: d.precipitation_probability_max[i] };
      });
      if (!daily.every(function (x) { return isNum(x.max_c) && isNum(x.min_c) && isNum(x.code); })) throw new Error('bad shape');
      state.liveWx = { data: { live: true, current: cur, daily: daily }, at: Date.now() };
      guard('weather', 'weather-body', renderWeather); guard('status', null, renderStatus);
    }).catch(function () { /* keep JSON values silently */ });
  }
  function scheduler() {
    var jobs = [
      { fn: liveBTC, every: 5 * 60000, last: 0 },
      { fn: liveWeather, every: 15 * 60000, last: 0 },
      { fn: loadAll, every: 10 * 60000, last: Date.now() }
    ];
    function run() {
      if (document.hidden) return;
      var now = Date.now();
      jobs.forEach(function (j) { if (now - j.last >= j.every) { j.last = now; j.fn(); } });
    }
    run();
    setInterval(run, 30000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) { tickClock(); refreshRelTimes(); run(); } });
  }

  /* ---------- to-do ---------- */
  var TODO_KEY = 'aiosd.todos.v1';
  var todos = [], storageOk = true, lastDeleted = null, toastTimer = null;
  function loadTodos() {
    try {
      var raw = localStorage.getItem(TODO_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      todos = Array.isArray(arr) ? arr.filter(function (t) { return t && typeof t.text === 'string' && t.id; }) : [];
      storageOk = true;
    } catch (e) { storageOk = false; }
  }
  function saveTodos() {
    try { localStorage.setItem(TODO_KEY, JSON.stringify(todos)); storageOk = true; } catch (e) { storageOk = false; }
    $('todo-storage').hidden = storageOk;
  }
  function renderTodos() {
    var ul = clear($('todo-list'));
    todos.forEach(function (t) {
      var li = el('li', { class: t.done ? 'done' : null });
      var cbId = 'cb-' + t.id;
      var lab = el('label', { for: cbId });
      var cb = el('input', { type: 'checkbox', id: cbId });
      cb.checked = !!t.done;
      cb.addEventListener('change', function () { t.done = cb.checked; saveTodos(); renderTodos(); var n = $('cb-' + t.id); if (n) n.focus(); });
      lab.appendChild(cb);
      lab.appendChild(el('span', null, t.text));
      li.appendChild(lab);
      var del = el('button', { type: 'button', class: 'btn', 'aria-label': 'Delete: ' + t.text }, 'Delete');
      del.addEventListener('click', function () { deleteTodo(t.id); });
      li.appendChild(del);
      ul.appendChild(li);
    });
    var n = todos.filter(function (t) { return t.done; }).length;
    var clr = $('todo-clear');
    clr.hidden = n === 0; clr.textContent = 'Clear completed (' + n + ')';
    $('todo-storage').hidden = storageOk;
  }
  function showToast(msg, undo) {
    var t = clear($('todo-toast'));
    t.appendChild(el('span', null, msg));
    if (undo) {
      var b = el('button', { type: 'button', class: 'btn-link' }, 'Undo');
      b.addEventListener('click', function () { undo(); clear(t); $('todo-input').focus(); });
      t.appendChild(b);
    }
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { clear(t); lastDeleted = null; }, 5000);
  }
  function deleteTodo(id) {
    var idx = todos.findIndex(function (t) { return t.id === id; });
    if (idx < 0) return;
    lastDeleted = { items: [{ item: todos[idx], idx: idx }] };
    todos.splice(idx, 1); saveTodos(); renderTodos();
    showToast('Deleted', restoreDeleted);
    $('todo-input').focus();
  }
  function restoreDeleted() {
    if (!lastDeleted) return;
    lastDeleted.items.sort(function (a, b) { return a.idx - b.idx; }).forEach(function (x) { todos.splice(Math.min(x.idx, todos.length), 0, x.item); });
    lastDeleted = null; saveTodos(); renderTodos();
  }
  function initTodos() {
    loadTodos();
    if (storageOk) { try { localStorage.setItem('aiosd.probe', '1'); localStorage.removeItem('aiosd.probe'); } catch (e) { storageOk = false; } }
    renderTodos();
    $('todo-form').addEventListener('submit', function (ev) {
      ev.preventDefault();
      var inp = $('todo-input'), text = inp.value.replace(/\s+/g, ' ').trim().slice(0, 200);
      if (text) {
        todos.push({ id: 't_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), text: text, done: false, created_at: new Date().toISOString() });
        saveTodos(); renderTodos();
      }
      inp.value = ''; inp.focus();
    });
    $('todo-clear').addEventListener('click', function () {
      var items = [];
      todos.forEach(function (t, i) { if (t.done) items.push({ item: t, idx: i }); });
      if (!items.length) return;
      todos = todos.filter(function (t) { return !t.done; });
      lastDeleted = { items: items }; saveTodos(); renderTodos();
      showToast('Cleared ' + items.length + ' completed', restoreDeleted);
      $('todo-input').focus();
    });
    window.addEventListener('storage', function (e) { if (e.key === TODO_KEY) { loadTodos(); renderTodos(); } });
  }

  /* ---------- init ---------- */
  function init() {
    initTheme();
    tickClock();
    setInterval(tickClock, 30000);
    setInterval(refreshRelTimes, 60000);
    initUfoFilter();
    initTodos();
    lazyMap();
    loadAll().then(function () { initMap(); scheduler(); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
