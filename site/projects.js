/* STEMEd+ Funded Projects: search and filter the awards in projects.json. */
(function () {
  'use strict';
  var PAGE = 40, state = { d: null, shown: PAGE, topics: {} };
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function el(id) { return document.getElementById(id); }
  function node(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function ext(a) { a.target = '_blank'; a.rel = 'noopener noreferrer'; a.appendChild(node('span', 'vh', ' (opens in a new tab)')); return a; }
  function link(href, text, cls) { var a = node('a', cls, text); a.href = href; return ext(a); }
  function fill(sel, values, labels) { values.forEach(function (v, i) { var o = node('option', '', labels ? labels[i] : v); o.value = v; sel.appendChild(o); }); }
  function pretty(iso) { if (!iso) return ''; var p = iso.split('-'); return p.length < 3 ? iso : MONTHS[+p[1] - 1] + ' ' + (+p[2]) + ', ' + p[0]; }
  function money(n) { return n == null ? '' : '$' + Math.round(n).toLocaleString('en-US'); }
  function uniq(a) { return a.filter(function (x, i) { return x && a.indexOf(x) === i; }); }
  // "ED" also covers "ED (IES)"; every other agency matches exactly.
  function sameAgency(a, want) { return a === want || a.indexOf(want + ' (') === 0; }

  function matches(i) {
    var q = el('q').value.trim().toLowerCase(), ag = el('agency').value, pr = el('program').value, dsc = el('discipline').value,
        tp = el('topic').value, st = el('status').value, sa = el('state').value, yr = el('year').value, tr = el('training').value;
    if (ag && !sameAgency(i.agency, ag)) return false;
    if (pr && i.program_id !== pr) return false;
    if (dsc && i.disciplines.indexOf(dsc) === -1) return false;
    if (tp && i.topics.indexOf(tp) === -1) return false;
    if (st && i.status !== st) return false;
    if (sa && i.state !== sa) return false;
    if (yr && (i.start || '').slice(0, 4) !== yr) return false;
    if (tr && (tr === 'yes') !== i.training) return false;
    if (q && [i.title, i.summary, i.institution, i.pis.join(' '), i.program, i.agency, i.state, i.disciplines.join(' ')].join(' ').toLowerCase().indexOf(q) === -1) return false;
    return true;
  }

  function card(i) {
    var li = document.createElement('li');
    li.appendChild(link(i.url, i.title || i.id, 't'));
    li.appendChild(node('div', 'meta', uniq([i.institution, i.state]).join(', ')));
    var dl = node('dl', 'facts');
    function fact(term, val, cls) { if (!val) return; dl.appendChild(node('dt', '', term)); dl.appendChild(node('dd', cls, val)); }
    fact('Program', i.agency + ' · ' + i.program);
    fact(i.pis.length > 1 ? 'Investigators' : 'Investigator', i.pis.join(', '));
    fact('Dates', uniq([pretty(i.start), pretty(i.end)]).join(' to '));
    fact('Amount', money(i.amount), 'amt');
    fact('Award', i.id.replace(/^(nsf|nih|usa):/, ''));
    li.appendChild(dl);
    var tags = node('div', 'tags');
    tags.appendChild(node('span', 'tag ag', i.agency));
    tags.appendChild(node('span', 'tag ' + (i.status === 'Active' ? 'act' : 'end'), i.status));
    if (i.training) tags.appendChild(node('span', 'tag k', 'Training and student support'));
    i.disciplines.forEach(function (x) { tags.appendChild(node('span', 'tag', x)); });
    i.topics.forEach(function (x) { if (state.topics[x]) tags.appendChild(node('span', 'tag k', state.topics[x])); });
    li.appendChild(tags);
    if (i.summary) { var sm = node('p', 'sum one', i.summary); sm.title = i.summary; li.appendChild(sm); }
    var acts = node('div', 'acts');
    acts.appendChild(link(i.url, 'See the official award record'));
    li.appendChild(acts);
    return li;
  }

  function sorted(items) {
    var s = el('sort').value;
    if (s === 'amount') return items.slice().sort(function (a, b) { return (b.amount || 0) - (a.amount || 0); });
    if (s === 'title') return items.slice().sort(function (a, b) { return a.title.localeCompare(b.title); });
    return items;   // already newest first
  }
  function chips() {
    Array.prototype.forEach.call(document.querySelectorAll('.role'), function (b) {
      var set = JSON.parse(b.dataset.set);
      b.setAttribute('aria-pressed', Object.keys(set).every(function (k) { return el(k).value === set[k]; }) ? 'true' : 'false');
    });
  }
  function render() {
    chips();
    var items = sorted(state.d.items.filter(matches)), list = el('list');
    list.innerHTML = '';
    var total = items.reduce(function (s, i) { return s + (i.amount || 0); }, 0);
    el('count').textContent = items.length.toLocaleString('en-US') + (items.length === 1 ? ' project' : ' projects') + (total ? ', ' + money(total) + ' in all' : '');
    if (!items.length) { list.appendChild(node('li', 'empty', 'Nothing matches. Try clearing a filter.')); el('more').hidden = true; return; }
    items.slice(0, state.shown).forEach(function (i) { list.appendChild(card(i)); });
    el('more').hidden = items.length <= state.shown;
  }

  var IDS = ['q', 'agency', 'program', 'discipline', 'topic', 'status', 'state', 'year', 'training', 'sort'];
  function defaultValue(e) {
    if (e.tagName !== 'SELECT') return '';
    for (var k = 0; k < e.options.length; k++) if (e.options[k].defaultSelected) return e.options[k].value;
    return e.options[0].value;
  }
  function viewHash() {
    return IDS.map(function (id) { var e = el(id); return e.value !== defaultValue(e) ? id + '=' + encodeURIComponent(e.value) : null; }).filter(Boolean).join('&');
  }
  function readHash() {
    location.hash.replace(/^#/, '').split('&').forEach(function (p) {
      var kv = p.split('='); if (IDS.indexOf(kv[0]) !== -1 && kv.length === 2) el(kv[0]).value = decodeURIComponent(kv[1]);
    });
  }
  function changed() { state.shown = PAGE; var h = viewHash(); history.replaceState(null, '', h ? '#' + h : location.pathname + location.search); render(); }

  function init(d) {
    state.d = d;
    var site = d.site;
    d.topics.forEach(function (t) { state.topics[t.id] = t.label; });
    el('tagline').textContent = site.tagline;
    var agencies = uniq(d.programs.map(function (p) { return p.agency.replace(/ \(IES\)$/, ''); }));
    fill(el('agency'), agencies, agencies.map(function (a) { return a === 'ED' ? 'Education (ED and IES)' : a; }));
    var progs = d.programs.filter(function (p) { return p.count; });
    fill(el('program'), progs.map(function (p) { return p.id; }), progs.map(function (p) { return p.agency + ': ' + p.name; }));
    fill(el('discipline'), d.disciplines);
    fill(el('topic'), d.topics.map(function (t) { return t.id; }), d.topics.map(function (t) { return t.label; }));
    fill(el('state'), uniq(d.items.map(function (i) { return i.state; })).sort());
    fill(el('year'), uniq(d.items.map(function (i) { return (i.start || '').slice(0, 4); })).sort().reverse());
    readHash();
    Array.prototype.forEach.call(document.querySelectorAll('.role'), function (b) {
      b.addEventListener('click', function () { var set = JSON.parse(b.dataset.set); Object.keys(set).forEach(function (k) { el(k).value = set[k]; }); el('program').value = ''; changed(); });
    });
    el('repo').href = site.repo_url; ext(el('repo'));
    el('morehead').href = site.commons_home; ext(el('morehead'));
    site.related.forEach(function (r) { var li = document.createElement('li'); li.appendChild(link(r.url, r.name)); li.appendChild(document.createTextNode(': ' + r.about)); el('related').appendChild(li); });
    el('curcount').textContent = d.items.length.toLocaleString('en-US');
    el('since').textContent = pretty(d.since);
    d.programs.forEach(function (p) {
      el('programs').appendChild(node('li', '', p.agency + ': ' + p.name + ' (' + p.count.toLocaleString('en-US') + ')'));
    });
    if (d.review.length) {
      el('reviewbox').hidden = false; el('reviewsum').textContent = 'For maintainers: ' + d.review.length + ' note(s)';
      d.review.forEach(function (r) { el('reviewlist').appendChild(node('li', '', r)); });
    }
    var un = Object.keys(d.unmatched_nsf_programs || {});
    if (un.length) {
      el('reviewbox').hidden = false;
      el('unmatched').textContent = 'NSF program names caught only by a catch-all (candidates for a program of their own): ' +
        un.map(function (k) { return k + ' (' + d.unmatched_nsf_programs[k] + ')'; }).join('; ');
    }
    el('updated').textContent = 'Updated ' + pretty(d.generated.slice(0, 10)) + '.';
    IDS.forEach(function (id) { el(id).addEventListener('input', changed); });
    el('more').addEventListener('click', function () { state.shown += PAGE; render(); });
    el('share').addEventListener('click', function () { navigator.clipboard && navigator.clipboard.writeText(location.href); el('share').textContent = 'Link copied'; });
    render();
    if (location.hash === '#add' || location.hash === '#included') el(location.hash.slice(1)).scrollIntoView();
  }

  fetch('projects.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }).then(init).catch(function () {
    el('list').appendChild(node('li', 'empty', 'The awards could not be loaded. Please try again later.'));
  });
})();
