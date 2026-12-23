/* A setup drawn: each device a box with its name; each of its connectors a square, with its name, on
   the box's outline (drag it along the outline to move it, saved with the device; click it for its pinout; drag it away
   onto another square to make a harness between the two, its wires matched by signal, else by pin number); each harness
   a pill joined to the squares of the connectors its ends plug into, each line with a handle (grey: it finds its own
   way; click or drag it to pin it there, blue; click a blue one to let it go). Drag a box to move it (saved in the
   setup), its lines going with it; click a box or a harness to find it in the lists below. Zoom with the buttons or Ctrl + the
   wheel; drag the background to move around. What was archived out of the setup (ghost: true) is drawn faded where it
   was, and can't be moved or picked. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var SIDES = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] };

  function el(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, value, cls) { var t = el('text', { x: x, y: y, class: cls }, parent); t.textContent = value; return t; }

  function least(d) {   // the smallest a box can be: room for the squares on its sides
    var n = { top: 0, right: 0, bottom: 0, left: 0 };
    (d.connectors || []).forEach(function (c) { n[c.side || c.auto || 'right'] += 1; });
    return { w: Math.max(90, 30 + 56 * Math.max(n.top, n.bottom)), h: Math.max(48, 24 + 38 * Math.max(n.left, n.right)) };
  }
  function size(d) {   // its box: as sized by hand (never smaller than its squares need), else as they need
    var m = least(d);
    if (d.w || d.h) return { w: Math.max(m.w, d.w || 0), h: Math.max(m.h, d.h || 0) };
    return { w: Math.max(170, m.w), h: Math.max(70, m.h) };
  }

  function spot(d, c) {   // where a connector's square sits: {x, y, nx, ny} (ny, nx: outwards)
    var s = size(d), side = c.side || c.auto || 'right', along = c.along;
    if (!c.side) {   // not placed by hand: spread along the side facing what it is plugged into
      var loose = d.connectors.filter(function (o) { return !o.side && (o.auto || 'right') === side; });
      along = (loose.indexOf(c) + 1) / (loose.length + 1);
    }
    var n = SIDES[side];
    var x = side === 'left' ? d.x : side === 'right' ? d.x + s.w : d.x + s.w * along;
    var y = side === 'top' ? d.y : side === 'bottom' ? d.y + s.h : d.y + s.h * along;
    return { x: x, y: y, nx: n[0], ny: n[1] };
  }

  function onOutline(d, p) {   // the side and place on a box's outline nearest to p
    var s = size(d), best = null;
    [['top', d.x, d.y, d.x + s.w, d.y], ['bottom', d.x, d.y + s.h, d.x + s.w, d.y + s.h],
     ['left', d.x, d.y, d.x, d.y + s.h], ['right', d.x + s.w, d.y, d.x + s.w, d.y + s.h]].forEach(function (e) {
      var horizontal = e[2] === e[4], length = horizontal ? s.w : s.h;   // (top and bottom run across: their y the same)
      var along = Math.min(Math.max(((horizontal ? p.x - e[1] : p.y - e[2]) / length), 0.08), 0.92);
      var x = horizontal ? e[1] + along * length : e[1], y = horizontal ? e[2] : e[2] + along * length;
      var far = Math.hypot(p.x - x, p.y - y);
      if (!best || far < best.far) best = { side: e[0], along: Math.round(along * 1000) / 1000, far: far };
    });
    return best;
  }

  function outside(d, p) {   // how far p is from a box (0 inside it)
    var s = size(d);
    return Math.hypot(Math.max(d.x - p.x, 0, p.x - d.x - s.w), Math.max(d.y - p.y, 0, p.y - d.y - s.h));
  }

  function curve(points, n) {   // a smooth line through points, leaving the first along n
    var p = [{ x: points[0].x - n.x * 80, y: points[0].y - n.y * 80 }].concat(points);
    var last = points[points.length - 1], before = points[points.length - 2];
    p.push({ x: 2 * last.x - before.x, y: 2 * last.y - before.y });
    var d = 'M' + p[1].x + ',' + p[1].y;
    for (var i = 1; i < p.length - 2; i++) {
      d += ' C' + (p[i].x + (p[i + 1].x - p[i - 1].x) / 6) + ',' + (p[i].y + (p[i + 1].y - p[i - 1].y) / 6) + ' ' +
           (p[i + 1].x - (p[i + 2].x - p[i].x) / 6) + ',' + (p[i + 1].y - (p[i + 2].y - p[i].y) / 6) + ' ' + p[i + 1].x + ',' + p[i + 1].y;
    }
    return d;
  }

  function draw(svg, data, opts) {
    if (!svg) return;
    var byKey = {};
    data.devices.forEach(function (d) { byKey[d.key] = d; });
    var view = null, zoomed = false;   // the part of the drawing shown; zoomed: chosen by hand, so it stays
    var handleAt = {};                 // harness key + end: where its handle is drawn now
    var editing = false;               // View (only looked at, clicked for details) or Edit (moved, linked)
    var shown = null;                  // 'har-' / 'dev-' + key: what the card beside the drawing shows

    function port(end) {   // where an end's line meets its device: its connector's square, else the right side
      var d = byKey[end.device];
      if (!d) return null;
      var c = d.connectors.find(function (o) { return o.id === end.connector; });
      var at = c ? spot(d, c) : { x: d.x + size(d).w, y: d.y + size(d).h / 2, nx: 1, ny: 0 };
      return { d: d, c: c, end: end, x: at.x, y: at.y, n: { x: at.nx, y: at.ny } };
    }

    function facing() {   // a connector not placed by hand: on the side of its box facing what its harness goes to
      data.devices.forEach(function (d) { d.connectors.forEach(function (c) { c.auto = null; }); });
      data.harnesses.forEach(function (h) {
        var ends = h.ends.map(function (e) { return { e: e, d: byKey[e.device] }; }).filter(function (x) { return x.d; });
        ends.forEach(function (x) {
          var c = x.d.connectors.find(function (o) { return o.id === x.e.connector; });
          var others = ends.filter(function (o) { return o.d !== x.d; });
          if (!c || c.side || !others.length) return;
          var s = size(x.d), cx = x.d.x + s.w / 2, cy = x.d.y + s.h / 2;
          var dx = others.reduce(function (t, o) { return t + o.d.x + size(o.d).w / 2; }, 0) / others.length - cx;
          var dy = others.reduce(function (t, o) { return t + o.d.y + size(o.d).h / 2; }, 0) / others.length - cy;
          // left or right unless what it goes to is well above or below (boxes are wide, harnesses mostly run across)
          c.auto = Math.abs(dx) >= Math.abs(dy) / 2 ? (dx > 0 ? 'right' : 'left') : (dy > 0 ? 'bottom' : 'top');
        });
      });
    }

    var lines, boxes, squares, pills;
    function render() {
      svg.innerHTML = '';
      lines = el('g', {}, svg); boxes = el('g', {}, svg); squares = el('g', {}, svg); pills = el('g', {}, svg);
      data.devices.forEach(function (d) {
        var g = el('g', { class: 'device' + (d.ghost ? ' ghost' : ''), 'data-key': d.key, transform: 'translate(' + d.x + ',' + d.y + ')' }, boxes);
        el('title', {}, g).textContent = d.ghost ? d.said : d.number + ' · ' + d.name;
        d.box = el('rect', { rx: 8, class: 'box' }, g);
        d.bar = el('rect', { height: 6, rx: 3, fill: d.colour }, g);
        d.name_ = text(g, 0, 0, d.label, 'label');
        if (!d.ghost) {   // its corner: dragged to size the box (Edit); a double click: as its connectors need
          d.grip = el('path', { class: 'grip', 'data-grip': d.key }, g);
          el('title', {}, d.grip).textContent = 'Drag to size it; double-click: as its connectors need';
        }
      });
      harnesses();
      if (!zoomed) fit(); else show();
    }

    function harnesses() {   // what moves with a device: its box's size, the lines, squares, handles and pills
      lines.innerHTML = ''; squares.innerHTML = ''; pills.innerHTML = '';
      data.devices.forEach(function (d) {
        var s = size(d);
        d.box.setAttribute('width', s.w); d.box.setAttribute('height', s.h); d.bar.setAttribute('width', s.w);
        d.name_.setAttribute('x', s.w / 2); d.name_.setAttribute('y', s.h / 2 + 5);
        if (d.grip) d.grip.setAttribute('d', 'M' + (s.w - 14) + ',' + (s.h - 3) + ' L' + (s.w - 3) + ',' + (s.h - 14) +
                                         ' M' + (s.w - 8) + ',' + (s.h - 3) + ' L' + (s.w - 3) + ',' + (s.h - 8) + ' M' + (s.w - 16) + ',' + (s.h - 16) +
                                         ' h16 v16 h-16 z');
      });
      facing();
      var used = {};   // device key + connector: the class of the harness plugged into it
      data.harnesses.forEach(function (h) {
        var ports = h.ends.map(port).filter(Boolean);
        var c = { x: 60, y: 20 };
        if (ports.length) {
          var reach = ports.length > 1 ? 70 : 110;
          c = { x: ports.reduce(function (s, p) { return s + p.x + p.n.x * reach; }, 0) / ports.length,
                y: ports.reduce(function (s, p) { return s + p.y + p.n.y * reach; }, 0) / ports.length };
        }
        var cls = 'harness' + (h.bad ? ' bad' : '') + (h.ghost ? ' ghost' : '') + (shown === 'har-' + h.key ? ' lit' : '');
        ports.forEach(function (p) {
          var pinned = h.handles[p.end.id];
          var at = pinned ? { x: pinned[0], y: pinned[1] } : { x: (p.x + p.n.x * 40 + c.x) / 2, y: (p.y + p.n.y * 40 + c.y) / 2 };
          handleAt[h.key + ':' + p.end.id] = at;
          el('path', { d: curve([{ x: p.x, y: p.y }, at, c], p.n), class: 'wire ' + cls }, lines);
          if (h.ghost) { if (!p.c) el('circle', { cx: p.x, cy: p.y, r: 4, class: 'port ' + cls }, lines); return; }   // (no handles)
          var dot = el('circle', { cx: at.x, cy: at.y, r: 5, class: 'handle' + (pinned ? ' pinned' : ''), 'data-harness': h.key, 'data-end': p.end.id }, pills);
          el('title', {}, dot).textContent = pinned ? 'Pinned: click to let it go, drag to move it' : 'Click or drag to pin the line here';
          if (p.c) used[p.d.key + ':' + p.c.id] = cls;
          else el('circle', { cx: p.x, cy: p.y, r: 4, class: 'port ' + cls }, lines);
        });
        var label = (h.bad ? '⚠ ' : '') + h.number, w = 16 + label.length * 7.5;
        var pill = el('g', { class: 'pill ' + cls, 'data-harness': h.ghost ? null : h.key }, pills);
        el('title', {}, pill).textContent = h.ghost ? h.said : h.number + ' ' + h.name + (h.bad ? '\n⚠ ' + (h.said || []).join('\n⚠ ') : '');
        el('rect', { x: c.x - w / 2, y: c.y - 11, width: w, height: 22, rx: 11 }, pill);
        text(pill, c.x, c.y + 4, label, 'pill-label');
      });
      (data.requests || []).forEach(function (r) {   // asked for, not made yet
        var a = byKey[r.a], b = byKey[r.b];
        if (!a || !b) return;
        var sa = size(a), sb = size(b);
        var ax = a.x + sa.w / 2, ay = a.y + sa.h / 2, bx = b.x + sb.w / 2, by = b.y + sb.h / 2;
        el('path', { d: 'M' + ax + ',' + ay + ' L' + bx + ',' + by, class: 'requested' }, lines);
        var mark = el('g', { class: 'pill requested-pill' + (shown === 'req-' + r.id ? ' lit' : ''), 'data-request': r.id }, pills);
        el('title', {}, mark).textContent = 'Asked for: ' + r.text;
        el('rect', { x: (ax + bx) / 2 - 34, y: (ay + by) / 2 - 10, width: 68, height: 20, rx: 10 }, mark);
        text(mark, (ax + bx) / 2, (ay + by) / 2 + 4, 'requested', 'pill-label');
      });
      data.devices.forEach(function (d) {
        d.connectors.forEach(function (c) {
          var at = spot(d, c), w = 30, on = used[d.key + ':' + c.id];   // (a square; a long name squeezed into it)
          var sq = el('g', { class: 'sq' + (on ? ' on ' + on : '') + (d.ghost ? ' ghost' : ''), 'data-device': d.key, 'data-connector': c.id }, squares);
          if (d.ghost) { el('title', {}, sq).textContent = c.designator + ' · ' + d.said; }
          else el('title', {}, sq).textContent = c.designator + (c.name ? ' ' + c.name : '') + ': ' + c.pins.length + ' pin' + (c.pins.length === 1 ? '' : 's');
          el('rect', { x: at.x - w / 2, y: at.y - w / 2, width: w, height: w, rx: 3 }, sq);
          var label = text(sq, at.x, at.y + 4, c.designator, 'sq-label');
          if (c.designator.length > 4) { label.setAttribute('textLength', w - 4); label.setAttribute('lengthAdjust', 'spacingAndGlyphs'); }
        });
      });
    }

    function match(a, b, usedA, usedB, forced) {   // the wires between two connectors: [pin of a, pin of b, signal, set] by
      // signal, else by number; ``usedA``/``usedB``: the contacts a harness plugged in there uses already ({pin: true}): not
      // again; ``forced``: a group of a's to the group of b's picked for it ({input: 'channel 2'}), its pins first
      var taken = {}, out = [];
      var key = function (s) { return String(s || '').replace(/[\s_]+/g, '').toUpperCase(); };   // (as harnesses.models.signal_key)
      var name = function (p) { return key(p[1]); };
      var known = data.mates || {}, swaps = Object.keys(known).filter(function (k) { return key(known[k]) !== k; })
        .sort(function (x, y) { return y.length - x.length; });
      var mate = function (raw) {   // what a pin's signal expects at the other end, as a key (as harnesses.models.mate_name):
        var n = key(raw), up = String(raw || '').toUpperCase();   // the Signals page's (TX: RX), else a known one in it swapped
        if (known[n]) return key(known[n]);                       // (TX1: RX1, UART1_TX: UART1_RX, Sensor TX: Sensor RX)
        for (var i = 0; i < swaps.length; i++) {
          var at = new RegExp('(^|[^A-Z])' + swaps[i].replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![A-Z])').exec(up);
          if (at) { var s = at.index + at[1].length; return key(up.slice(0, s) + known[swaps[i]] + up.slice(s + swaps[i].length)); }
        }
        return n;
      };
      var nc = function (p) { return /^(N\/?C|N\.C\.|NOTCONNECTED)$/.test(name(p)); };   // assigned nothing: never matched
      var free = function (pins, used) { return pins.filter(function (p) { return !nc(p) && !(used || {})[p[0].toLowerCase()]; }); };
      forced = forced || {};
      var picked = function (p) { return (p[5] || '') in forced && !!p[5]; };
      var mine = free(a.pins, usedA), theirs = free(b.pins, usedB), groupOf = {};
      mine = mine.filter(picked).concat(mine.filter(function (p) { return !picked(p); }));   // (the picked ones first)
      var grouped = b.pins.some(function (p) { return p[5]; });
      var bare = !a.pins.concat(b.pins).some(function (p) { return name(p); });   // pins whose signals were never given: by number
      mine.forEach(function (pa) {   // each pin to a free one whose signal it expects; a group of pins kept to one group there
        var left = theirs.filter(function (pb) { return !taken[pb[0]]; });
        var fits = name(pa) ? left.filter(function (p) { return name(p) === mate(pa[1]); }) : [];
        var g = pa[5] || '', wanted = groupOf[g];
        if (g && !forced[g] && grouped) return;   // a group's pins: only to the group the user picked for it (none: no
                                                  // wires); by signal when there are no groups there to pick
        if (g && g in forced) {   // only into the group picked for it
          wanted = forced[g];
          var into = function (p) { return (p[5] || '') === wanted; };
          fits = fits.filter(into); left = left.filter(into);
        }
        var pb = (wanted !== undefined && fits.find(function (p) { return (p[5] || '') === wanted; })) || fits[0];
        if (!pb && bare) pb = left.find(function (p) { return p[0] === pa[0]; });   // (no signals anywhere: by number)
        if (!pb) return;
        if (g && wanted === undefined) groupOf[g] = pb[5] || '';
        taken[pb[0]] = true;
        var set = pa[2] ? pa : pb;
        out.push([pa[0], pb[0], pa[1] || '', pb[1] || '', set[2] ? set[2] + ' · ' + set[3].toLowerCase() : '',
                  pa[5] || '', pb[5] || '']);   // (pins, signals, set, groups)
      });
      var first = {};   // a group's wires together (where its first one is), so its name is said once
      out.forEach(function (w, i) { if (!(w[5] in first)) first[w[5]] = i; });
      return out.map(function (w, i) { return [first[w[5]], i, w]; })
        .sort(function (x, y) { return x[0] - y[0] || x[1] - y[1]; }).map(function (x) { return x[2]; });
    }

    function plugged(d, c) {   // the harness (and its end) plugged into a device's connector already, if one is
      var out = null;
      data.harnesses.forEach(function (h) {
        if (h.ghost) return;
        h.ends.forEach(function (e) { if (e.device === d.key && e.connector === c.id) out = { h: h, end: e }; });
      });
      return out;
    }
    function connect(a, b) {   // the popup making a harness between the connectors a and b; one with a harness already:
      // that harness grows (a connector of its own at the other one; both with one: the two made one)
      var box = opts.connect;
      if (!box) return;
      var form = box.querySelector('form');
      var pa = plugged(a.d, a.c), pb = plugged(b.d, b.c), grows = pa || pb;
      form.elements.a.value = a.d.key; form.elements.a_connector.value = a.c.id;
      form.elements.b.value = b.d.key; form.elements.b_connector.value = b.c.id;
      form.elements.name.value = (a.d.label + ' ' + a.c.designator + ' – ' + b.d.label + ' ' + b.c.designator).slice(0, 200);
      form.elements.name.hidden = !!grows;
      form.elements.name.required = !grows;
      var said = box.querySelector('[data-grows]');
      said.hidden = !grows;
      if (grows) {
        said.textContent = pa && pb && pa.h.key !== pb.h.key
          ? pa.h.number + ' and ' + pb.h.number + ' become one harness (' + pa.h.number + '), with these wires between them'
          : pa && pb ? 'Wires added to ' + pa.h.number
          : 'Added to ' + grows.h.number + ': a connector of its own at ' + (pa ? b : a).d.label + ' ' + (pa ? b : a).c.designator;
      }
      box.querySelector('h3').textContent = grows ? 'Add to ' + grows.h.number : 'New harness';
      function side(p, label, x) {   // its connector there: the harness's own already, or a new one
        box.querySelector('[data-' + label + ']').textContent = (p ? p.h.number + ' ' + p.end.designator : (label === 'a' ? 'P1' : 'P2')) + ' · ' + x.d.label + ' ' + x.c.designator;
        var input = form.elements[label + '_definition'];
        input.value = p ? '' : x.c.mate || '';   // what mates with it (its other gender)
        input.disabled = !!p;
        input.placeholder = p ? 'its connector already' : 'Item definition or family';
      }
      side(pa, 'a', a);
      side(pb, 'b', b);
      var usedOf = function (p) { var u = {}; (p ? p.end.used || [] : []).forEach(function (n) { u[String(n).toLowerCase()] = true; }); return u; };
      var body = box.querySelector('tbody'), forced = {};   // (forced: the group there the user picked for each group here)
      var targets = [];   // the other side's groups, in its pin order: what a group here can be sent to
      b.c.pins.forEach(function (p) { if (p[5] && targets.indexOf(p[5]) < 0) targets.push(p[5]); });
      function picker(cell, g) {   // under a group's name here: which group there it goes to (---: none, at first)
        cell.dataset.group = g;
        if (!g || !targets.length) return;
        var pick = document.createElement('select');
        pick.className = 'group-pick'; pick.setAttribute('data-group-pick', g); pick.setAttribute('aria-label', g + ' to');
        pick.title = 'Which group of ' + b.d.label + ' ' + b.c.designator + ' ' + g + ' goes to';
        var now = forced[g] || '';
        [['', '---']].concat(targets.map(function (t) { return [t, '→ ' + t]; })).forEach(function (o) {
          var opt = document.createElement('option'); opt.value = o[0]; opt.textContent = o[1]; pick.appendChild(opt);
        });
        pick.value = now;
        pick.addEventListener('change', function () {
          if (pick.value) forced[g] = pick.value; else delete forced[g];
          draw();
        });
        cell.appendChild(document.createElement('br'));
        cell.appendChild(pick);
      }
      function draw() {   // the wires (again when a group is sent elsewhere)
      var wires = match(a.c, b.c, usedOf(pa), usedOf(pb), forced);
      body.replaceChildren();
      var span = function (at, k) {   // how many wires from ``at`` on share its group on that side (k: 5 P1, 6 P2)
        var n = 1;
        while (at + n < wires.length && wires[at + n][k] === wires[at][k]) n++;
        return n;
      };
      function group(tr, w, at, k) {   // a side's group name, one cell over the wires that share it
        if (at > 0 && wires[at - 1][k] === w[k]) return;   // (under the one above)
        var c = document.createElement('td'), n = span(at, k);
        c.textContent = w[k]; c.className = 'pin-group small ' + (k === 5 ? 'group-a' : 'group-b');
        if (n > 1) c.rowSpan = n;
        if (k === 5) picker(c, w[k]);
        tr.appendChild(c);
      }
      wires.forEach(function (w, at) {
        var tr = document.createElement('tr'), td = document.createElement('td'), tick = document.createElement('input');
        tick.type = 'checkbox'; tick.name = 'wire'; tick.checked = true; tick.value = JSON.stringify([w[0], w[1]]);
        tick.setAttribute('aria-label', 'Wire ' + w[0] + ' to ' + w[1]);
        td.appendChild(tick); tr.appendChild(td);
        group(tr, w, at, 5);
        [[w[2], 'pin-signal'], [w[0], 'num pin-a'], [w[1], 'pin-b'], [w[3], 'pin-signal']].forEach(function (x) {   // P1's signal, its pin, P2's pin, its signal
          var c = document.createElement('td'); c.textContent = x[0]; c.className = x[1]; tr.appendChild(c);
        });
        group(tr, w, at, 6);
        var set = document.createElement('td'); set.textContent = w[4]; set.className = 'small'; tr.appendChild(set);
        body.appendChild(tr);
      });
      var used = [{}, {}];   // the pins no wire goes to (their signal meets none on the other side): said, not connected
      wires.forEach(function (w) { used[0][w[0]] = true; used[1][w[1]] = true; });
      function ranges(numbers) {   // 10, 11, 12, 14 → "10–12, 14"
        var out = [], run = null;
        numbers.forEach(function (n) {
          var k = /^\d+$/.test(n) ? +n : null;
          if (run && k !== null && run.k !== null && k === run.k + 1) { run.k = k; run.last = n; return; }
          if (run) out.push(run.first === run.last ? run.first : run.first + '–' + run.last);
          run = { k: k, first: n, last: n };
        });
        if (run) out.push(run.first === run.last ? run.first : run.first + '–' + run.last);
        return out.join(', ');
      }
      var above = null;   // the group cell of the loose row above (on the same side): one name over the pins in it
      function row(cells, cls, mark, g) {   // g: where that side's group is in cells
        var tr = document.createElement('tr');
        tr.className = cls;
        if (mark) tr.setAttribute(mark[0], mark[1]);
        tr.appendChild(document.createElement('td'));
        cells.forEach(function (value, i) {
          if (i === g && value && above && above.g === g && above.td.dataset.group === value) { above.td.rowSpan += 1; return; }
          var c = document.createElement('td'); c.textContent = value; c.className = 'small muted' + (i === 2 ? ' num' : ''); tr.appendChild(c);
          if (i === g) {
            c.dataset.group = value;
            above = value ? { g: g, td: c } : null;
            if (value) c.classList.add('pin-group', g ? 'group-b' : 'group-a');
            if (value && !g) picker(c, value);
          }
        });
        body.appendChild(tr);
      }
      [[a, 0, pa], [b, 1, pb]].forEach(function (x) {   // what no wire goes to: a pin with a signal, said (it found no
        var already = usedOf(x[2]), blank = [];         // partner); those with none, in one line
        x[0].c.pins.forEach(function (p) {
          if (used[x[1]][p[0]] || already[String(p[0]).toLowerCase()]) return;
          if (!p[1]) { blank.push(p[0]); return; }
          row(x[1] ? ['', '', '', p[0], p[1], p[5] || '', 'N/C'] : [p[5] || '', p[1], p[0], '', '', '', 'N/C'], 'loose-pin', ['data-loose-pin', (x[1] ? 'b:' : 'a:') + p[0]], x[1] ? 5 : 0);
        });
        above = null;
        if (blank.length) row(x[1] ? ['', '', '', ranges(blank), '', '', 'no signal: N/C'] : ['', '', ranges(blank), '', '', '', 'no signal: N/C'], 'loose-pin loose-blank',
                              ['data-loose-blank', x[1] ? 'b' : 'a']);
      });
      box.querySelector('[data-none]').hidden = wires.length > 0;
      box.querySelector('[data-all-wires]').checked = true;
      }
      draw();
      box.showModal();
      if (!grows) form.elements.name.select();
    }

    function pinout(d, c) {   // the connector's pins in the popup
      var box = opts.pinout;
      if (!box) return;
      box.querySelector('[data-title]').textContent = d.label + ' · ' + c.designator + (c.name ? ' ' + c.name : '') + (c.definition ? ' · ' + c.definition : '');
      box.querySelector('[data-edit]').href = c.pins_url;
      var body = box.querySelector('tbody');
      body.replaceChildren();
      c.pins.forEach(function (p) {
        var tr = document.createElement('tr');
        p.slice(0, 5).forEach(function (value, i) {
          var td = document.createElement('td'); td.textContent = value; if (i > 1) td.className = 'small'; tr.appendChild(td);
        });
        body.appendChild(tr);
      });
      box.querySelector('[data-none]').hidden = c.pins.length > 0;
      box.showModal();
    }

    function fit() {   // everything in view, the drawing as tall as it needs (within limits)
      var xs = [0], ys = [0], xe = [400], ye = [200];
      data.devices.forEach(function (d) { var s = size(d); xs.push(d.x); ys.push(d.y); xe.push(d.x + s.w); ye.push(d.y + s.h); });
      Object.keys(handleAt).forEach(function (k) { xs.push(handleAt[k].x); ys.push(handleAt[k].y); xe.push(handleAt[k].x); ye.push(handleAt[k].y); });
      var x0 = Math.min.apply(null, xs) - 140, y0 = Math.min.apply(null, ys) - 60;
      var x1 = Math.max.apply(null, xe) + 140, y1 = Math.max.apply(null, ye) + 60;
      svg.style.height = Math.min(Math.max((y1 - y0) * Math.min(1, svg.clientWidth / (x1 - x0 || 1)), 260), 720) + 'px';
      view = { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
      zoomed = false;
      show();
    }

    function show() { svg.setAttribute('viewBox', [view.x, view.y, view.w, view.h].join(' ')); }

    function zoom(factor, at) {   // factor < 1 comes closer; around ``at`` (drawing units), else the middle
      var w = view.w * factor;
      if (w < 150 || w > 20000) return;
      at = at || { x: view.x + view.w / 2, y: view.y + view.h / 2 };
      view = { x: at.x - (at.x - view.x) * factor, y: at.y - (at.y - view.y) * factor, w: w, h: view.h * factor };
      zoomed = true;
      show();
    }

    function point(ev) {
      var p = svg.createSVGPoint();
      p.x = ev.clientX; p.y = ev.clientY;
      return p.matrixTransform(svg.getScreenCTM().inverse());
    }

    function send(fields) {
      fetch(opts.url, { method: 'POST', body: new URLSearchParams(fields),
                        headers: { 'X-CSRFToken': opts.csrf } });
    }

    var drag = null, pan = null, grab = null, pull = null, resize = null, lastGrip = null;

    function square(sq) {
      var d = byKey[sq.getAttribute('data-device')], id = +sq.getAttribute('data-connector');
      return { d: d, c: d.connectors.find(function (c) { return c.id === id; }) };
    }
    function harness(key) { return data.harnesses.find(function (h) { return h.key === key; }); }

    svg.addEventListener('pointerdown', function (ev) {
      var t = ev.target, g = t.closest('.device'), pill = t.closest('.pill'), sq = t.closest('.sq'), dot = t.closest('.handle');
      var grip = editing && t.closest('.grip');
      if (grip) {   // a device's corner: its box sized
        var sized = byKey[grip.getAttribute('data-grip')], s0 = size(sized);
        resize = { d: sized, at: point(ev), w: s0.w, h: s0.h, moved: false };
        svg.setPointerCapture(ev.pointerId);
        return;
      }
      if (t.closest('.ghost')) {   // archived: only to look at; the background still moves the view
        pan = { at: point(ev) };
        svg.classList.add('panning');
      } else if (dot && !editing) {   // (in View: the background's)
        pan = { at: point(ev) };
        svg.classList.add('panning');
      } else if (dot) {   // a harness line's handle
        var h = harness(dot.getAttribute('data-harness'));
        pull = { h: h, end: dot.getAttribute('data-end'), was: !!h.handles[dot.getAttribute('data-end')], moved: false };
      } else if (pill) {
        pick(pill.dataset.request ? 'req-' + pill.dataset.request : 'har-' + pill.getAttribute('data-harness'));
        return;
      } else if (sq) {   // along the outline: moved; away from it: a harness to another square; a click: its pinout
        var from = square(sq);
        grab = { from: from, start: point(ev), side: from.c.side, along: from.c.along, mode: null, at: spot(from.d, from.c), view: !editing };
      } else if (g) {
        var dev = byKey[g.getAttribute('data-key')], p = point(ev);
        drag = { d: dev, dx: p.x - dev.x, dy: p.y - dev.y, moved: false, g: g };
      } else {   // the background: move the view
        pan = { at: point(ev) };
        svg.classList.add('panning');
      }
      svg.setPointerCapture(ev.pointerId);
    });
    svg.addEventListener('pointermove', function (ev) {
      var p;
      if (resize) {
        p = point(ev);
        var m = least(resize.d);
        resize.d.w = Math.max(m.w, Math.round((resize.w + p.x - resize.at.x) / 10) * 10);
        resize.d.h = Math.max(m.h, Math.round((resize.h + p.y - resize.at.y) / 10) * 10);
        resize.moved = true;
        harnesses();
        return;
      }
      if (pull) {
        p = point(ev);
        pull.h.handles[pull.end] = [Math.round(p.x), Math.round(p.y)];
        pull.moved = true;
        harnesses();
        return;
      }
      if (grab) {
        if (grab.view) return;   // (in View a square is only clicked, for its pinout)
        p = point(ev);
        if (!grab.mode && Math.hypot(p.x - grab.start.x, p.y - grab.start.y) < 5) return;
        if (grab.mode !== 'link' && outside(grab.from.d, p) > 30) {   // pulled away: a harness, the square back where it was
          grab.mode = 'link';
          grab.from.c.side = grab.side; grab.from.c.along = grab.along;
          harnesses();
        }
        if (grab.mode === 'link') {
          grab.line = grab.line || el('path', { class: 'linking' }, svg);
          grab.line.setAttribute('d', 'M' + grab.at.x + ',' + grab.at.y + ' L' + p.x + ',' + p.y);
        } else {
          grab.mode = 'slide';
          var place = onOutline(grab.from.d, p);
          grab.from.c.side = place.side; grab.from.c.along = place.along;
          harnesses();
        }
        return;
      }
      if (pan) {
        var now = point(ev);
        view.x -= now.x - pan.at.x; view.y -= now.y - pan.at.y;
        zoomed = true;
        show();
        return;
      }
      if (!drag || !editing) return;
      p = point(ev);
      var x = Math.round((p.x - drag.dx) / 10) * 10, y = Math.round((p.y - drag.dy) / 10) * 10;
      if (x === drag.d.x && y === drag.d.y) return;
      drag.d.x = x; drag.d.y = y;
      drag.moved = true;
      drag.g.setAttribute('transform', 'translate(' + x + ',' + y + ')');
      harnesses();
    });
    svg.addEventListener('pointerup', function (ev) {
      if (resize) {
        var r = resize, now = Date.now();
        resize = null;
        if (r.moved) { send({ action: 'resize', key: r.d.key, w: r.d.w, h: r.d.h }); return; }
        if (lastGrip && lastGrip.d === r.d && now - lastGrip.at < 450) {   // clicked twice: as its connectors need
          lastGrip = null;
          r.d.w = r.d.h = 0;
          harnesses();
          send({ action: 'resize', key: r.d.key, w: 0, h: 0 });
          return;
        }
        lastGrip = { d: r.d, at: now };
        return;
      }
      if (pull) {
        var h = pull.h, end = pull.end;
        if (!pull.moved && pull.was) delete h.handles[end];   // a click on a pinned one: let go
        else if (!pull.moved) { var at = handleAt[h.key + ':' + end]; h.handles[end] = [Math.round(at.x), Math.round(at.y)]; }
        pull = null;
        harnesses();
        var pinned = h.handles[end];
        send(pinned ? { action: 'handle', key: h.key, end: end, x: pinned[0], y: pinned[1] } : { action: 'handle', key: h.key, end: end });
        return;
      }
      if (grab) {
        var from = grab.from, mode = grab.mode;
        if (grab.line) grab.line.remove();
        grab = null;
        if (!mode) { pinout(from.d, from.c); return; }
        if (mode === 'slide') { send({ action: 'place_connector', connector: from.c.id, side: from.c.side, along: from.c.along }); return; }
        var hit = document.elementFromPoint(ev.clientX, ev.clientY), to = hit && hit.closest('.sq');
        if (to) {
          to = square(to);
          if (to.d !== from.d || to.c !== from.c) connect(from, to);
        }
        return;
      }
      if (pan) { pan = null; svg.classList.remove('panning'); return; }
      if (!drag) return;
      var d = drag.d, moved = drag.moved;
      drag = null;
      if (!moved) { pick('dev-' + d.key); return; }
      if (!zoomed) fit();
      send({ action: 'move', key: d.key, x: d.x, y: d.y });
    });
    svg.addEventListener('wheel', function (ev) {
      if (!ev.ctrlKey) return;   // the wheel alone scrolls the page
      ev.preventDefault();
      zoom(ev.deltaY > 0 ? 1.15 : 1 / 1.15, point(ev));
    }, { passive: false });
    [opts.pinout, opts.connect].forEach(function (box) {
      if (box) box.querySelector('[data-close]').addEventListener('click', function () { box.close(); });
    });
    if (opts.connect) opts.connect.querySelector('[data-all-wires]').addEventListener('change', function (ev) {
      opts.connect.querySelectorAll('[name=wire]').forEach(function (t) { t.checked = ev.target.checked; });
    });
    function mode(edit) {   // View | Edit, as on a harness's pinout; kept while the page is made again (a harness made, a device added)
      editing = edit;
      if (card) card.classList.toggle('editing', edit);   // (its ✕: taken out, in Edit only)
      if (opts.modes) opts.modes.querySelectorAll('[data-mode]').forEach(function (o) { o.classList.toggle('on', o.dataset.mode === (edit ? 'edit' : 'view')); });
      svg.classList.toggle('editing', editing);
      try { sessionStorage.setItem(opts.modeKey || 'osmia-diagram-mode', edit ? 'edit' : 'view'); } catch (e) { /* private window */ }
    }
    if (opts.modes) opts.modes.querySelectorAll('[data-mode]').forEach(function (b) {
      b.addEventListener('click', function () { mode(b.dataset.mode === 'edit'); });
    });
    try { if (sessionStorage.getItem(opts.modeKey || 'osmia-diagram-mode') === 'edit') mode(true); } catch (e) { /* private window */ }
    if (opts.adder && opts.addOpen) {   // ＋ Device: one of the Devices page's, put where there is room (right of the others)
      var adder = opts.adder, find = adder.querySelector('[data-device-q]');
      opts.addOpen.addEventListener('click', function () {
        var right = 40, top = 40;
        data.devices.forEach(function (d, i) { var s = size(d); right = Math.max(right, d.x + s.w + 80); if (!i) top = d.y; });
        adder.querySelector('[name=x]').value = data.devices.length ? right : 40;
        adder.querySelector('[name=y]').value = data.devices.length ? top : 40;
        find.value = '';
        adder.querySelectorAll('[data-pick-device]').forEach(function (r) { r.hidden = false; });
        mode(true);
        adder.showModal();
        find.focus();
      });
      find.addEventListener('input', function () {
        var q = find.value.trim().toLowerCase();
        adder.querySelectorAll('[data-pick-device]').forEach(function (r) { r.hidden = q && r.dataset.find.indexOf(q) === -1; });
      });
      adder.querySelector('[data-close]').addEventListener('click', function () { adder.close(); });
      adder.querySelectorAll('[data-pick-device]').forEach(function (r) {
        function go() { adder.querySelector('[name=device]').value = r.dataset.pickDevice; adder.querySelector('form').submit(); }
        r.addEventListener('click', go);
        r.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go(); } });
      });
    }
    (opts.zoom || []).forEach(function (b) {
      b.addEventListener('click', function () {
        if (b.dataset.zoom === 'fit') fit(); else zoom(b.dataset.zoom === 'in' ? 1 / 1.25 : 1.25);
      });
    });

    var card = opts.card, asked = 0;
    function lit(id) {   // the harness or device shown in the card, picked out in the drawing
      shown = id;
      svg.querySelectorAll('.device').forEach(function (g) { g.classList.toggle('lit', 'dev-' + g.getAttribute('data-key') === id); });
      harnesses();
    }
    function closeCard() {
      asked += 1;
      card.hidden = true;
      card.querySelector('[data-diagram-pick-body]').innerHTML = '';
      card.dataset.showing = '';
      lit(null);
      window.dispatchEvent(new Event('resize'));
    }
    if (card) card.querySelector('[data-close]').addEventListener('click', closeCard);
    var acts = card && card.querySelector('[data-pick-actions]');
    if (card) card.classList.toggle('editing', editing);   // (Edit kept from before: its ✕ shown)
    function actions(id) {   // the card's ✕ (Edit): the device or harness picked taken out of the setup; a harness archived
      if (!acts) return;
      acts.hidden = !id;
      if (!id) return;
      var key = id.slice(4), h = id.indexOf('har-') === 0 ? harness(key) : null, d = h ? null : byKey[key];
      acts.querySelector('[name=key]').value = key;
      var name = h ? h.number : d ? d.label : '';
      acts.querySelector('[data-take-out]').dataset.confirm = h
        ? 'Take ' + name + ' out of this setup? (The harness itself stays, unplugged.)'
        : 'Take ' + name + ' out of this setup? Harnesses plugged into it are unplugged there.';
      var arch = acts.querySelector('[data-archive-harness]');
      arch.hidden = !h;
      if (h) {
        arch.setAttribute('formaction', opts.archiveUrl.replace('/0/', '/' + h.id + '/'));
        arch.dataset.confirm = 'Archive ' + name + ' (with its wires)? It is kept in the Archive, to restore.';
      }
    }
    document.addEventListener('keydown', function (e) {   // Delete (Edit): the device or harness picked taken out
      if (!editing || !card || card.hidden || !acts || acts.hidden || (e.key !== 'Delete' && e.key !== 'Backspace')) return;
      if (e.target.closest && e.target.closest('input, textarea, select, [contenteditable]')) return;
      e.preventDefault();
      var b = acts.querySelector('[data-take-out]');
      if (confirm(b.dataset.confirm)) {
        b.removeAttribute('data-confirm');
        b.click();
      }
    });
    function pick(id) {
      var row = document.getElementById(id);
      if (!row) return;
      if (card && row.dataset.briefUrl && /^(har|dev)-/.test(id)) {   // its details in the card beside the drawing
        if (card.dataset.showing === id) { closeCard(); return; }   // clicked again: closed
        var mine = ++asked, was = card.hidden;
        card.dataset.showing = id;
        lit(id);
        actions(id);
        fetch(row.dataset.briefUrl, { headers: { 'X-Requested-With': 'fetch' } }).then(function (r) { return r.text(); }).then(function (html) {
          if (mine !== asked) return;
          card.querySelector('[data-diagram-pick-body]').innerHTML = html;
          card.hidden = false;
          document.dispatchEvent(new CustomEvent('brief', { detail: card }));
          if (was) window.dispatchEvent(new Event('resize'));
        });
        return;
      }
      if (card && /^req-/.test(id)) {   // a request: its row's details (and its Done / Cancel) in the card, no brief to fetch
        if (card.dataset.showing === id) { closeCard(); return; }
        actions(null);
        var hidden = card.hidden, brief = document.createElement('div'), head = document.createElement('div'), h = document.createElement('h3');
        asked += 1;
        card.dataset.showing = id;
        lit(id);
        brief.className = 'brief request-brief';
        head.className = 'brief-head';
        h.textContent = 'Harness request';
        head.appendChild(h);
        brief.appendChild(head);
        row.querySelectorAll('td').forEach(function (td) {
          var part = document.createElement('div');
          part.innerHTML = td.innerHTML;
          brief.appendChild(part);
        });
        card.querySelector('[data-diagram-pick-body]').replaceChildren(brief);
        card.hidden = false;
        if (hidden) window.dispatchEvent(new Event('resize'));
        return;
      }
      var panel = row.closest('[data-panel]'), link = panel && document.querySelector('a[data-section="' + panel.dataset.panel + '"]');
      if (panel && panel.hidden && link) link.click();   // its list in the tree's panel, its details on the right
      document.querySelectorAll('tr.placed.picked').forEach(function (r) { r.classList.remove('picked'); });
      row.classList.add('picked');
      if (row.dataset.briefUrl) row.click();
      row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }

    render();
    window.addEventListener('resize', function () { if (!zoomed) fit(); });
  }

  window.Diagram = { draw: draw };
})();
