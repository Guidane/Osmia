/* A harness's pinout drawn. Each wire is a row: its contact number on the left, its contact number on the right, the
   connector upright beside each column and the connector's face (its pins as they sit: a single row, two rows, a
   D-sub, a circle, a grid) on the far side.

   View: wires in their colours; a twisted set twists all the way between its shield's ellipses (or its tags): a pair
   swaps rows again and again (more wires: in turn the bottom one rises to the top as the others drop a row), a shielded set has an ellipse at each end whose bottom sits on the
   shield wire's row, the shield dashed between them. Clicking where a set's wires run (or its chip) lights up the set:
   its contacts and its pins on both faces.

   Edit: pick a pin on a face on the left, then one on the right (or the other way): a new row joins them. Each row
   shows in the middle the set to put it in (or a new one), its colour, and ✕; its set is drawn as in the view (twisted,
   shielded) as soon as it is picked. Connectors are added on either side, their family changed or taken away.

   A connector with wire leads (a pigtail) has each contact in its lead's colour; a lead neither spliced nor wired is
   ringed. A lead with one wire goes on itself to where that goes (in its colour), unless it is spliced to it (⑂): then,
   as with several wires, a splice, its stretch the lead. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var PITCH = 26, R = 10, ROW = 34, C = 13;

  function el(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }
  function html(tag, attrs, parent) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, value, cls) { var t = el('text', { x: x, y: y, class: cls }, parent); t.textContent = value; return t; }
  function natural(a, b) { return String(a).localeCompare(String(b), undefined, { numeric: true }); }
  function twisted(type) { return /twisted/i.test(type || ''); }
  function shielded(type) { return /shielded/i.test(type || ''); }

  // a connector's face (inventory.faces: as you look at it, from its family), stood upright when it is wider than tall:
  // {w, h, shape, box: [x, y, w, h] its outline, turned, at: [[number, x, y]]}
  // Contact 1 (else the first one) is always in its upper half: a face with it lower down is drawn half a turn round
  // (as the connector turned over), so where each wire goes reads from the top.
  function face(end, flat) {
    var F = end.face, high = F.below || F.h, turned = !flat && F.w > F.h;
    var corners = F.outline || [], f;
    if (!turned) f = { w: F.w, h: F.h, shape: F.shape, box: [0, 0, F.w, high], turned: false, at: F.contacts, outline: corners, sizes: F.sizes || {} };
    else f = { w: F.h, h: F.w, shape: F.shape, box: [F.h - high, 0, high, F.w], turned: true,
               at: F.contacts.map(function (c) { return [c[0], F.h - c[2], c[1]]; }),
               outline: corners.map(function (p) { return [F.h - p[1], p[0]]; }), sizes: F.sizes || {} };
    return upright(f);
  }
  function radius(f, n) { return R * ((f.sizes || {})[n] || 1); }   // a contact bigger or smaller than usual (its face's sizes)
  function upright(f) {
    var main = f.at.filter(function (c) { return c[2] <= f.box[1] + f.box[3]; });   // (not the row of pins it has not, below it)
    var one = main.filter(function (c) { return String(c[0]) === '1'; })[0] ||
              main.slice().sort(function (a, b) { return natural(a[0], b[0]); })[0];
    if (!one || one[2] <= f.box[1] + f.box[3] / 2) return f;
    var bx = f.box[0], by = f.box[1], bw = f.box[2], bh = f.box[3];
    var turn = function (x, y) { return [2 * bx + bw - x, 2 * by + bh - y]; };   // half a turn round the outline's middle
    return { w: f.w, h: f.h, shape: f.shape, box: f.box, turned: f.turned, round: true, sizes: f.sizes,
             at: f.at.map(function (c) {
               if (c[2] > by + bh) return c;   // the extra row below stays below
               var xy = turn(c[1], c[2]);
               return [c[0], xy[0], xy[1]];
             }),
             outline: f.outline.map(function (q) { return turn(q[0], q[1]); }) };
  }
  function outline(parent, f, fx, fy) {   // its outline: its own corners, round, a D-sub (the wide side up, or right when stood up), a box
    var x = fx + f.box[0], y = fy + f.box[1], w = f.box[2], h = f.box[3], k = 14;
    if (f.shape === 'custom' && f.outline.length > 2) {   // corners of its own
      return el('path', { d: 'M' + f.outline.map(function (p) { return (fx + p[0]) + ',' + (fy + p[1]); }).join(' L') + ' Z',
                          class: 'pd-face', 'stroke-linejoin': 'round' }, parent);
    }
    if (f.shape === 'circle') return el('circle', { cx: x + w / 2, cy: y + h / 2, r: Math.min(w, h) / 2, class: 'pd-face' }, parent);
    if (f.shape === 'dsub') {   // turned round: the wide side down (or left)
      var d = f.turned
        ? (f.round ? 'M' + x + ',' + y + ' L' + (x + w) + ',' + (y + k) + ' V' + (y + h - k) + ' L' + x + ',' + (y + h) + ' Z'
                   : 'M' + x + ',' + (y + k) + ' L' + (x + w) + ',' + y + ' V' + (y + h) + ' L' + x + ',' + (y + h - k) + ' Z')
        : (f.round ? 'M' + (x + k) + ',' + y + ' H' + (x + w - k) + ' L' + (x + w) + ',' + (y + h) + ' H' + x + ' Z'
                   : 'M' + x + ',' + y + ' H' + (x + w) + ' L' + (x + w - k) + ',' + (y + h) + ' H' + (x + k) + ' Z');
      return el('path', { d: d, class: 'pd-face', 'stroke-linejoin': 'round' }, parent);
    }
    return el('rect', { x: x, y: y, width: w, height: h, rx: 6, class: 'pd-face' }, parent);
  }


  function sides(data) {   // each end left or right, so that wires go across; one added on a side stays there
    var side = {}, count = { left: 0, right: 0 }, known = {};
    data.ends.forEach(function (e) { known[e.id] = true; });
    function spread(start) {
      var queue = [start];
      while (queue.length) {
        var id = queue.shift();
        data.wires.forEach(function (w) {
          var o = w.from === id ? w.to : w.to === id ? w.from : null;
          if (o === null || side[o] || !known[o]) return;
          side[o] = side[id] === 'left' ? 'right' : 'left';
          count[side[o]] += 1;
          queue.push(o);
        });
      }
    }
    data.ends.forEach(function (e) { if (e.side && !side[e.id]) { side[e.id] = e.side; count[e.side] += 1; } });
    data.ends.forEach(function (e) { if (e.side) spread(e.id); });
    data.ends.forEach(function (e) {
      if (side[e.id]) return;
      side[e.id] = count.left <= count.right ? 'left' : 'right';
      count[side[e.id]] += 1;
      spread(e.id);
    });
    return side;
  }

  function mount(root, data, colours, onData) {
    var svg = root.querySelector('svg'), bar = root.querySelector('.set-chips');
    var state = { data: data, editing: false, changed: false, from: null, picked: null, drain: null };

    function post(fields) {
      var body = new FormData();
      Object.keys(fields).forEach(function (k) { body.append(k, fields[k]); });
      return fetch(root.dataset.url, { method: 'POST', body: body, credentials: 'same-origin', headers: { 'X-CSRFToken': root.dataset.csrf } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (d) { state.data = d; state.changed = true; state.from = null; state.drain = null; render(); if (onData) onData(d); });
    }

    function purposePicker(current, onPick) {   // the signal popup (purposes.js), the same as a device's pins
      Purposes.pick(state.data.purposes || [], current, onPick);
    }

    function barePicker(title, current, onPick) {   // a shielded set on one side: how much is out of the shield there
      var dialog = document.querySelector('dialog.bare-pop');
      if (!dialog) {
        dialog = html('dialog', { class: 'finder bare-pop', 'aria-label': 'Unshielded' }, document.body);
        dialog.innerHTML = '<div class="finder-head"><h3 data-bare-title></h3><input type="text" inputmode="decimal" data-bare-q aria-label="Unshielded (mm)">' +
          '<span>mm</span><button type="button" class="btn small primary" data-bare-use>Use</button><button type="button" class="btn small" data-bare-clear>Clear</button>' +
          '<span class="spacer"></span><button type="button" class="btn small ghost" data-bare-close title="Close">✕</button></div>';
        dialog.querySelector('[data-bare-close]').addEventListener('click', function () { dialog.close(); });
      }
      var q = dialog.querySelector('[data-bare-q]');
      function done(value) { dialog.close(); onPick(value); }
      dialog.querySelector('[data-bare-title]').textContent = title;
      q.value = current || '';
      q.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); done(q.value.trim()); } };
      dialog.querySelector('[data-bare-use]').onclick = function () { done(q.value.trim()); };
      dialog.querySelector('[data-bare-clear]').onclick = function () { done(''); };
      dialog.showModal();
      q.select();
    }

    function closePopup() {   // a single-contact connector's contacts popup, closed
      if (!state.popup) return;
      state.popup.remove();
      document.removeEventListener('mousedown', state.popupAway);
      document.removeEventListener('keydown', state.popupAway);
      state.popup = null;
    }

    function render() {
      closePopup();
      while (svg.firstChild) svg.removeChild(svg.firstChild);
      bar.textContent = '';
      var data = state.data, editing = state.editing;
      ROW = editing ? 30 : 24;   // rows close together (editing: room for the boxes)
      svg.classList.toggle('editing', editing);
      var side = sides(data), faces = {}, widest = { left: 0, right: 0 }, byId = {}, index = {};
      data.ends.forEach(function (e, i) {
        byId[e.id] = e; index[e.id] = i;
        faces[e.id] = face(e);
        faces[e.id].single = !!e.face.single;   // one contact (a bullet terminal): as many as its wires use, one drawn
        widest[side[e.id]] = Math.max(widest[side[e.id]], faces[e.id].w);
      });
      var signal = {};
      data.ends.forEach(function (e) { e.pins.forEach(function (p) { signal[e.id + ':' + p[0]] = p[1]; }); });
      function leadAt(end, pin) {   // a wire lead's colour (a pigtail's contact), else null
        var e = byId[end], leads = e && e.face.leads;
        return leads && pin && leads[pin] ? leads[pin] : null;
      }
      var leadSpliced = {};   // the leads spliced to their one wire: "end:pin"
      (data.splices || []).forEach(function (sx) { if (sx.lead) leadSpliced[sx.end + ':' + String(sx.pin).toLowerCase()] = true; });

      // the rows: each wire with its left end first
      var rows = data.wires.map(function (w) {
        var flip = side[w.from] === 'right' && side[w.to] === 'left', loop = w.from === w.to;
        var from = { end: w.from, pin: w.from_pin }, to = { end: w.to, pin: w.to_pin };
        return { w: w, flip: flip, a: flip ? to : from, b: flip ? from : to, same: side[w.from] === side[w.to], loopback: loop,
                 bare: [flip ? w.to_bare : w.from_bare, flip ? w.from_bare : w.to_bare],   // out of its shield, left and right
                 bareAt: [{ wire: w.id, at: flip ? 'to' : 'from' }, { wire: w.id, at: flip ? 'from' : 'to' }] };
      });
      var sets = {}, setOrder = [];
      rows.forEach(function (r) {
        if (!r.w.set) return;
        var s = sets[r.w.set] = sets[r.w.set] || { name: r.w.set, type: '', rows: [], first: null, group: '' };
        s.rows.push(r);
        if (r.w.type !== 'Shield') s.type = s.type || r.w.type;
        s.group = s.group || r.w.group || '';
        if (s.first === null || natural(r.a.pin, s.first) < 0) s.first = r.a.pin;
      });
      Object.keys(sets).forEach(function (k) { if (!sets[k].type) sets[k].type = 'Shield'; setOrder.push(sets[k]); });
      // the groups: a name tag over sets ("Channel 1"); a wire in no set can be in one on its own
      var groups0 = {}, groupOrder = [];
      rows.forEach(function (r) {
        var name = r.w.set ? sets[r.w.set].group : r.w.group;
        if (!name) return;
        var g = groups0[name] = groups0[name] || { name: name, first: null, rows: [] };
        g.rows.push(r);
        if (g.first === null || natural(r.a.pin, g.first) < 0) g.first = r.a.pin;
      });
      Object.keys(groups0).forEach(function (k) { groupOrder.push(groups0[k]); });
      groupOrder.sort(function (a, b) { return natural(a.first, b.first) || natural(a.name, b.name); });
      var groupRank = {};
      groupOrder.forEach(function (g, i) { groupRank[g.name] = i; });
      setOrder.sort(function (a, b) {   // a group's sets side by side, where its first pin is
        var ka = a.group ? groups0[a.group].first : a.first, kb = b.group ? groups0[b.group].first : b.first;
        return natural(ka, kb) || natural(a.group, b.group) || natural(a.first, b.first);
      });
      var rank = {}, n0 = 0;
      setOrder.forEach(function (s, i) {   // a group's wires in no set come right after its sets
        rank[s.name] = n0++;
        var next = setOrder[i + 1];
        if (s.group && (!next || next.group !== s.group)) rank['group:' + s.group] = n0++;
      });
      groupOrder.forEach(function (g) { if (rank['group:' + g.name] === undefined) rank['group:' + g.name] = n0++; });
      function rankOf(r) { return r.w.set ? rank[r.w.set] : r.w.group ? rank['group:' + r.w.group] : n0; }
      function groupOf(r) { return r.w.set ? sets[r.w.set].group : r.w.group || ''; }

      // grouped by the two ends they join, each group's rows by set (its shield last), then by pin
      var groups = {}, list = [];
      rows.forEach(function (r) {
        var k = r.a.end + '|' + r.b.end;
        if (!groups[k]) list.push(groups[k] = { left: r.a.end, right: r.b.end, rows: [], same: r.same, loop: r.loopback });
        groups[k].rows.push(r);
      });
      list.sort(function (a, b) { return index[a.left] - index[b.left] || index[a.right] - index[b.right]; });
      // editing: the rows stay where they were (a set or group changed does not move them); a new one comes last
      var kept = editing ? state.order : null;
      function keptAt(key) { return kept && kept[key] !== undefined ? kept[key] : Infinity; }
      list.forEach(function (g) {
        g.rows.sort(function (p, q) {
          if (kept) {
            var op = keptAt(p.w.id), oq = keptAt(q.w.id);
            if (op !== oq) return op < oq ? -1 : 1;
            if (op !== Infinity) return 0;
          }
          var kp = rankOf(p), kq = rankOf(q);
          return kp - kq || (p.w.type === 'Shield') - (q.w.type === 'Shield') || natural(p.a.pin, q.a.pin);
        });
      });
      // a contact with several wires on its side (a splice): its connector's splices a block of their own, a row
      // each: the contact, its tags, its diamond (S1, S2, …: how many wires, to which connectors); each of its wires
      // starts at a diamond like it in its own row; all the diamonds on a side in one column
      var spliceAt = {}, spliceNames = 0;
      list.forEach(function (g) {
        if (g.loop) return;
        g.rows.forEach(function (r) {
          [['L', r.a, r.b], ['R', r.b, r.a]].forEach(function (q) {
            if (!q[1].pin) return;
            var key = q[0] + q[1].end + ':' + q[1].pin;
            var sp = spliceAt[key] = spliceAt[key] || { left: q[0] === 'L', at: q[1], rows: [], to: [] };
            sp.rows.push(r);
            if (sp.to.indexOf(q[2].end) === -1) sp.to.push(q[2].end);
          });
        });
      });
      Object.keys(spliceAt).forEach(function (key) {
        var sp = spliceAt[key];
        if (sp.rows.length < 2 && !leadSpliced[sp.at.end + ':' + String(sp.at.pin).toLowerCase()]) { delete spliceAt[key]; return; }
        sp.name = 'S' + (++spliceNames);
        sp.label = sp.rows.length + (sp.rows.length === 1 ? ' wire · ' : ' wires · ') + sp.to.map(function (id) { return byId[id] ? byId[id].designator : '?'; }).join(', ');
      });
      var splicedAt = {};   // the contacts that are splices: "end:pin"
      Object.keys(spliceAt).forEach(function (k) { splicedAt[spliceAt[k].at.end + ':' + spliceAt[k].at.pin] = true; });
      function goesOn(q) { return !!(leadAt(q.end, q.pin) && !splicedAt[q.end + ':' + q.pin]); }   // a lead going on itself
      rows.forEach(function (r) {   // (its wire is the lead: in its colour)
        var q = [r.a, r.b].filter(goesOn)[0];
        if (q) r.w = Object.assign({}, r.w, { colour: leadAt(q.end, q.pin) });
      });
      function spliceOf(r, left) {   // the splice a row's end is in on that side: {s} (else null)
        var at = left ? r.a : r.b, sp = at.pin && spliceAt[(left ? 'L' : 'R') + at.end + ':' + at.pin];
        return sp ? { s: sp } : null;
      }
      var DIA = 34;   // a splice's symbol's half width
      // a splice's own stretch (its contact to its symbol) a row like a wire's: in a set of its own kind (twisted,
      // shielded) and a group; its gauge, colour and purpose its wires'
      var stretch = {};
      (data.splices || []).forEach(function (sx) { stretch[sx.end + ':' + String(sx.pin).toLowerCase()] = sx; });
      Object.keys(spliceAt).forEach(function (k) {
        var sp = spliceAt[k], w0 = sp.rows[0].w, rec = stretch[sp.at.end + ':' + String(sp.at.pin).toLowerCase()] || {};
        var key = rec.set ? 'splice:' + rec.set : '', none = { end: null, pin: '' };
        var purpose = signal[sp.at.end + ':' + sp.at.pin] || (sp.left ? w0.signal : w0.to_signal || w0.signal);
        var atContact = { end: sp.at.end, pin: sp.at.pin, at: 'contact' }, atSplice = { end: sp.at.end, pin: sp.at.pin, at: 'splice' };
        var r = sp.row = { stub: sp, a: sp.left ? sp.at : none, b: sp.left ? none : sp.at, same: false, loopback: false,
                           bare: sp.left ? [rec.bare, rec.splice_bare] : [rec.splice_bare, rec.bare],
                           bareAt: sp.left ? [atContact, atSplice] : [atSplice, atContact],
                           w: { id: 'splice-' + sp.name, set: key, type: rec.type || 'Straight', group: rec.group || '', colour: leadAt(sp.at.end, sp.at.pin) || w0.colour,
                                gauge: w0.gauge, signal: sp.left ? purpose : '', to_signal: '', from: sp.at.end, from_pin: sp.at.pin, to: null, to_pin: '' } };
        if (key) {
          if (!sets[key]) setOrder.push(sets[key] = { name: key, label: rec.set, type: rec.type || 'Straight', rows: [], first: null, group: '' });
          sets[key].rows.push(r);
          sets[key].group = sets[key].group || rec.group || '';
        }
        var gname = key ? sets[key].group : r.w.group;
        if (gname) {
          if (!groups0[gname]) groupOrder.push(groups0[gname] = { name: gname, first: null, rows: [] });
          groups0[gname].rows.push(r);
        }
        rows.push(r);
      });
      var spliceBlocks = {};   // each connector's splices: a block before its first group on that side (by group, set, pin)
      Object.keys(spliceAt).map(function (k) { return spliceAt[k]; })
        .sort(function (p, q) {
          if (kept) {
            var op = keptAt('stub:' + p.at.end + ':' + p.at.pin), oq = keptAt('stub:' + q.at.end + ':' + q.at.pin);
            if (op !== oq) return op < oq ? -1 : 1;
            if (op !== Infinity) return 0;
          }
          return natural(groupOf(p.row) || '~', groupOf(q.row) || '~') || natural(p.row.w.set || '~', q.row.w.set || '~') || natural(p.at.pin, q.at.pin);
        })
        .forEach(function (sp) {
          var key = (sp.left ? 'L' : 'R') + sp.at.end;
          var b = spliceBlocks[key] = spliceBlocks[key] ||
            { left: sp.left ? sp.at.end : undefined, right: sp.left ? undefined : sp.at.end, rows: [], stubs: [], same: false };
          b.stubs.push(sp);
        });
      Object.keys(spliceBlocks).forEach(function (key) {
        var b = spliceBlocks[key], L = key[0] === 'L', end = L ? b.left : b.right;
        var at = list.findIndex(function (g) { return !g.loop && (L ? g.left === end : g.right === end && !g.same); });
        list.splice(at === -1 ? list.length : at, 0, b);
      });
      var seen = {};
      list.forEach(function (g) { seen[g.left] = true; if (!g.same) seen[g.right] = true; });
      var spare = { left: [], right: [] };   // ends no wire joins yet
      data.ends.forEach(function (e) { if (!seen[e.id]) spare[side[e.id]].push(e.id); });
      for (var i = 0; i < Math.max(spare.left.length, spare.right.length); i++) {
        list.push({ left: spare.left[i], right: spare.right[i], rows: [], same: false });
      }

      var x = {};
      x.leftFace = 10; x.leftBar = 10 + widest.left + 30; x.leftNum = x.leftBar + 34;
      x.left = x.leftNum + C;
      // the middle takes all the width there is (and no less than it needs)
      var fixed = x.left + C + 20 + 46 + widest.right + 10, room = (svg.parentNode.clientWidth || 0) - 20;
      state.width = svg.parentNode.clientWidth;
      x.right = x.left + Math.max(editing ? 740 : 420, room - fixed);
      x.rightNum = x.right + C; x.rightBar = x.rightNum + 20; x.rightFace = x.rightBar + 46;
      var width = x.rightFace + widest.right + 12, mid = (x.left + x.right) / 2, TWIST = 25;   // half the twist's width

      var defs = el('defs', {}, svg), clips = 0;
      var under = el('g', {}, svg), wiresG = el('g', {}, svg), crossG = el('g', {}, svg), over = el('g', {}, svg), areas = el('g', {}, svg), tools = el('g', {}, svg);
      var lit = {};
      function remember(key, node) { (lit[key] = lit[key] || []).push(node); }

      var TOOLS = editing ? 34 : 0, HEAD = 4;   // below the face: its tools (editing)
      function drawFace(e, y0) {   // room for it here (drawn in paintFace, in its box)
        var f = faces[e.id], fy = y0 - 10;
        faceBox[e.id] = { top: fy - 8 - HEAD, low: fy + f.h + 8 + TOOLS, y0: y0 };
        return f.h + TOOLS;
      }
      function paintFace(e) {   // in the middle of its box (one with no wires of its own: where its room was kept)
        var left = side[e.id] === 'left', f = faces[e.id], fb = faceBox[e.id], b = fb.frame;
        var x0 = b ? b.x0 : left ? x.leftFace - 6 : x.rightBar, x1 = b ? b.x1 : left ? x.leftBar + 12 : x.rightFace + widest.right + 6;
        var top = b ? b.top : fb.top, low = b ? b.low : fb.low;
        if (!editing) { if (left) x0 = x1 - f.w - 16; else x1 = x0 + f.w + 16; }   // its box close round its face (editing: room
        // for its tools)
        if (b) b.rect.style.display = 'none';   // (drawn here, with its name)
        var fx = (x0 + x1 - f.w) / 2, fy = fb.top + 8 + HEAD;   // (at the top of its box, where its room was kept: not
        // halfway down a long box of a connector whose contacts go on far below)
        // its name on top, in a box of its own reaching over its contacts; that box and its own one outline
        var named = e.designator + (e.what ? ' · ' + e.what : '') + (f.single ? ' x' + e.pins.length : ''), NH = 28;   // (one
        // contact: how many of it)
        var nt = text(over, 0, top - NH / 2 + 4.5, named, 'pd-title'), nw = 0;
        try { nw = nt.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
        nw = Math.max((nw || named.length * 7.2) + 28, x1 - x0 + 60);
        var nx0 = left ? x0 : x1 - nw, nx1 = left ? x0 + nw : x1;
        nt.setAttribute('x', nx0 + 14);   // (from its left)
        var d = left ? 'M' + x0 + ',' + (top - NH) + ' H' + nx1 + ' V' + top + ' H' + x1 + ' V' + low + ' H' + x0 + ' Z'
                     : 'M' + nx0 + ',' + (top - NH) + ' H' + x1 + ' V' + low + ' H' + x0 + ' V' + top + ' H' + nx0 + ' Z';
        under.appendChild(el('path', { d: d, class: 'pd-name-box', 'data-connector': e.designator }));
        outline(under, f, fx, fy);
        if (editing) {   // its family (and gender) changed in the family popup, or taken away with its wires
          var fo = el('foreignObject', { x: x0 + 4, y: fy + f.h + 4, width: Math.max(x1 - x0 - 8, 150), height: 28 }, tools);
          var box = html('div', { class: 'pd-tools pd-end-tools' }, fo);
          var fam = html('button', { type: 'button', class: 'btn small', title: 'Family' }, box);
          fam.textContent = e.used || 'Family…';
          fam.addEventListener('click', function () {
            if (window.FamilyPicker) FamilyPicker.open(e.used, function (value) { post({ action: 'end_set', end: e.id, used: value }); });
          });
          var drop = html('button', { type: 'button', class: 'btn small ghost', title: 'Take ' + e.designator + ' away' }, box);
          drop.textContent = '✕';
          drop.addEventListener('click', function () {
            if (confirm('Take ' + e.designator + ' away, with its wires?')) post({ action: 'end_delete', end: e.id });
          });
        }
        var has = {};
        e.pins.forEach(function (p) { has[p[0]] = true; });
        if (f.single) {   // its one contact drawn once with how many there are ("x5"); picked from a popup
          var p0 = f.at[0], many = e.pins.length, g0 = el('g', { class: 'pd-pin pd-many' + (many ? '' : ' empty'), 'data-end': e.id, 'data-many': many }, over);
          el('title', {}, g0).textContent = e.designator + ': ' + many + ' contact' + (many === 1 ? '' : 's');
          el('circle', { cx: fx + p0[1], cy: fy + p0[2], r: R + 3 }, g0);
          text(g0, fx + p0[1], fy + p0[2] + 4, 'x' + many, 'pd-num');
          e.pins.forEach(function (p) { remember(e.id + ':' + p[0], g0); });
          if (state.from && state.from.end === e.id) g0.classList.add('chosen');
          if (editing || many) g0.addEventListener('click', function (ev) { ev.stopPropagation(); contactsPopup(e, g0); });
          return;
        }
        f.at.forEach(function (p) {
          var g = el('g', { class: 'pd-pin' + (has[p[0]] ? '' : ' empty'), 'data-end': e.id, 'data-pin': p[0] }, over);
          el('title', {}, g).textContent = e.designator + ':' + p[0] + (signal[e.id + ':' + p[0]] ? ' ' + signal[e.id + ':' + p[0]] : '');
          el('circle', { cx: fx + p[1], cy: fy + p[2], r: radius(f, p[0]) }, g);
          text(g, fx + p[1], fy + p[2] + 4, p[0], 'pd-num');
          remember(e.id + ':' + p[0], g);
          if (state.from && state.from.end === e.id && state.from.pin === p[0]) g.classList.add('chosen');
          if (editing) g.addEventListener('click', function () { pick(e.id, p[0], g); });
          else if (has[p[0]]) g.addEventListener('click', function () { show('pin:' + e.id + ':' + p[0]); });   // its wires lit
        });
      }
      function contactsPopup(e, anchor) {   // a single-contact connector's contacts, one under another: picked as a pin
        // (editing: and a new one); viewing: its wires lit
        closePopup();
        var box = html('div', { class: 'pd-contacts', role: 'dialog', 'aria-label': 'Contacts of ' + e.designator }, root);
        function fill() {   // its contacts; one picked but not wired yet (a new one) with them; then ＋ for another one
          box.textContent = '';
          var pins = e.pins.map(function (p) { return p[0]; }), top = 0, mine = state.from && state.from.end === e.id ? state.from.pin : null;
          var choices = pins.map(function (p, i) { return [p, p, e.pins[i][1]]; });
          if (mine !== null && pins.indexOf(mine) === -1) { pins.push(mine); choices.push([mine, mine, 'new: not wired yet']); }
          pins.forEach(function (p) { if (/^\d+$/.test(p)) top = Math.max(top, +p); });
          if (editing) choices.push([String(Math.max(top, pins.length) + 1), '＋', 'A new contact']);
          choices.forEach(function (c) {
            var adds = c[1] === '＋', b = html('button', { type: 'button', class: 'pd-contact-pick' + (adds ? ' new' : '') +
              (c[2] === 'new: not wired yet' ? ' pending' : ''), 'data-pin': c[0], title: e.designator + ':' + c[0] + (c[2] ? ' ' + c[2] : '') }, box);
            b.textContent = c[1];
            if (mine === c[0] && !adds) b.classList.add('chosen');
            b.addEventListener('click', function () {
              if (!editing) { closePopup(); show('pin:' + e.id + ':' + c[0]); return; }
              var across = state.from && side[state.from.end] !== side[e.id];   // (a wire made now: drawn again)
              if (!adds && !across) closePopup();
              pick(e.id, c[0], anchor);
              if (adds && !across && state.popup === box) fill();   // the new one in the list, picked: now its pin across
            });
          });
        }
        fill();
        var a = anchor.getBoundingClientRect(), r0 = root.getBoundingClientRect();
        box.style.left = (a.right - r0.left + 6) + 'px';
        box.style.top = Math.max(0, Math.min(a.top - r0.top - 8, root.clientHeight - box.offsetHeight - 6)) + 'px';   // (all of it inside)
        state.popup = box;
        state.popupAway = function (ev) {
          if (ev.type === 'keydown' ? ev.key === 'Escape' : !box.contains(ev.target)) closePopup();
        };
        document.addEventListener('mousedown', state.popupAway);
        document.addEventListener('keydown', state.popupAway);
      }
      function shieldTo(set, sideOf, end, pin) {   // a shielded set's shield joined to a contact on one side (pin '': not)
        var s = sets[set], own = s.rows.filter(function (r) { return r.w.type === 'Shield'; })[0];
        var inner = s.rows.filter(function (r) { return r.w.type !== 'Shield'; })[0];
        var a = own ? { end: own.a.end, pin: own.a.pin } : { end: inner.a.end, pin: '' };
        var b = own ? { end: own.b.end, pin: own.b.pin } : { end: inner.b.end, pin: '' };
        if (sideOf === 'left') a = { end: end === null ? a.end : end, pin: pin }; else b = { end: end === null ? b.end : end, pin: pin };
        state.drain = null;
        post({ action: 'shield', set: set, a_end: a.end, a_pin: a.pin, b_end: b.end, b_pin: b.pin });
      }
      function pick(end, pin, node) {   // edit: a pin on one side, then one on the other side, joined by a new wire
        if (state.drain) {   // a shield's circle picked first: the shield goes to this contact (one on its side)
          if (side[end] === (state.drain.on || state.drain.side)) shieldTo(state.drain.set, state.drain.side, end, pin);
          return;
        }
        if (state.from && (side[state.from.end] !== side[end] || (state.from.end === end && state.from.pin !== pin && !faces[end].single))) {
          // across, or a loopback (not between a single-contact connector's own contacts: another one picked instead)
          var a = state.from;
          post({ action: 'add', from_end: a.end, from_pin: a.pin, to_end: end, to_pin: pin });
          return;
        }
        var again = state.from && state.from.end === end && state.from.pin === pin;
        svg.querySelectorAll('.chosen').forEach(function (n) { n.classList.remove('chosen'); });
        state.from = again ? null : { end: end, pin: pin };
        if (!again) node.classList.add('chosen');
      }
      function contact(at, left, y, named) {   // a square (a round one is a pin on a connector's face)
        var cx = left ? x.leftNum : x.rightNum, g = el('g', { class: 'pd-contact' }, over);
        el('title', {}, g).textContent = byId[at.end].designator + ':' + at.pin + (signal[at.end + ':' + at.pin] ? ' ' + signal[at.end + ':' + at.pin] : '');
        el('line', { x1: left ? x.leftBar + 12 : x.right, y1: y, x2: left ? x.left : x.rightBar, y2: y, class: 'pd-stub' }, under);
        el('rect', { x: cx - C, y: y - 10, width: 2 * C, height: 20, rx: 3 }, g);
        text(g, cx, y + 4.5, at.pin, 'pd-num');
        if (named) text(g, cx + C + 4, y + 4, byId[at.end].designator, 'pd-sub');
        remember(at.end + ':' + at.pin, g);
        if (state.from && state.from.end === at.end && state.from.pin === at.pin) g.classList.add('chosen');
        if (editing) g.addEventListener('click', function () { pick(at.end, at.pin, g); });
        else g.addEventListener('click', function () { show('pin:' + at.end + ':' + at.pin); });   // its wires lit
        return left ? x.left : x.right;
      }
      function diamond(sp, cx, cy, d) {   // a splice's symbol (a box, "Splice 1", pointed at its wire on side ``d``: a dot
        // there): picked like its contact (its wires lit)
        var at = sp.at, g = el('g', { class: 'pd-splice', 'data-splice': sp.name }, tools);   // (over the sets' areas)
        el('title', {}, g).textContent = sp.name + ' · ' + byId[at.end].designator + ':' + at.pin + ' · ' + sp.label;
        var tip = cx + d * DIA, neck = tip - d * 12, far = cx - d * DIA, h = 10;
        el('polygon', { points: [[tip, cy], [neck, cy - h], [far, cy - h], [far, cy + h], [neck, cy + h]].join(' ') }, g);
        el('circle', { cx: tip, cy: cy, r: 3.5, class: 'pd-splice-dot' }, g);
        text(g, (neck + far) / 2, cy + 4, 'Splice ' + sp.name.slice(1), 'pd-splice-name');
        remember(at.end + ':' + at.pin, g);
        if (state.from && state.from.end === at.end && state.from.pin === at.pin) g.classList.add('chosen');
        if (editing) g.addEventListener('click', function () { pick(at.end, at.pin, g); });
        else g.addEventListener('click', function () { show('pin:' + at.end + ':' + at.pin); });
        return g;
      }
      function place(r, at, left, named) {
        if (at.pin === '') return left ? x.left + EL : x.right - ER;   // a shield not joined on this side: from its ellipse
        var sp = spliceOf(r, left);
        if (!sp) return contact(at, left, r.y, named);
        r.via = r.via || {};
        r.via[left ? 'left' : 'right'] = true;   // not a contact of the connector: no bar of its own
        return column[left ? 'left' : 'right'] + (left ? 1 : -1) * DIA;   // from its diamond
      }

      // the shields' ellipses (and past them the twists) stand clear of the tags by the contacts: gauge, purpose
      function measure(label, cls) {
        var g = el('g', { class: 'pd-tag ' + cls }, svg), t = text(g, 0, -50, label, 'pd-tag-text'), long = 0;
        try { long = t.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
        svg.removeChild(g);
        return Math.max((long || label.length * 6.6) + 10, 24) + 4;
      }
      var reach = { left: 0, right: 0 }, BOX = 76;   // editing: a box's width (and its gap)
      function labelOf(r, left) {   // what a wire carries at that end: the device pin's it plugs into there (as the
        var w = r.w, at = left ? r.a : r.b, theirs = at && at.end !== null && signal[at.end + ':' + at.pin];   // device has it);
        if (theirs) return theirs;   // else its signal at its own end, at the other its to_signal, else what its signal expects
        return (left !== !!r.flip) ? w.signal || '' : w.signal || w.to_signal ? w.to_label || '' : '';   // there (TX: RX)
      }
      function tagsOf(r, left) {   // how far a row's tags (editing: its boxes) reach on that side
        if (editing) return left ? 2 * BOX : !r.loop && !spliceOf(r, false) ? BOX : 0;   // (right: its label at that end)
        var w = r.w, sp = spliceOf(r, left), spliced = sp || spliceOf(r, !left), n = 0, label = labelOf(r, left);
        if (w.gauge && (left || spliced)) n += measure(w.gauge, 'pd-gauge');
        if (label && (left || !sp)) n += measure(label, 'pd-label');
        if (sp && w.length) n += measure(w.length + ' mm', 'pd-length');
        return n;
      }
      rows.forEach(function (r) {   // a loopback's
        if (!r.loopback) return;
        var w = r.w, at = side[w.from] === 'right' ? 'right' : 'left', g = w.gauge ? measure(w.gauge, 'pd-gauge') : 0;
        reach[at] = Math.max(reach[at], editing ? 2 * BOX : Math.max(g + (w.signal ? measure(w.signal, 'pd-label') : 0),
                                                                     g + (w.to_signal ? measure(w.to_signal, 'pd-label') : 0)));
      });
      function stubTags(sp) {   // a splice's own row: its contact's gauge and purpose
        var w = sp.rows[0].w, n = 0, purpose = signal[sp.at.end + ':' + sp.at.pin] || (sp.left ? w.signal : w.to_signal || w.signal);
        if (w.gauge) n += measure(w.gauge, 'pd-gauge');
        if (purpose && sp.left) n += measure(purpose, 'pd-label');
        return n;
      }
      var column = {}, past = {}, stubs = {}, labels = {};   // on each side: where its splices' wires start (from under
      // the splices' own rows' tags or boxes), past them their tags; the splices' own rows' tags, and how many wires to where
      ['left', 'right'].forEach(function (on) {
        var L = on === 'left', plain = 0, after = 0, far;
        var mine = Object.keys(spliceAt).map(function (k) { return spliceAt[k]; }).filter(function (sp) { return sp.left === L; });
        rows.forEach(function (r) {
          if (r.loopback || r.stub) return;
          if (spliceOf(r, L)) after = Math.max(after, tagsOf(r, L)); else plain = Math.max(plain, tagsOf(r, L));
        });
        far = plain;
        if (mine.length) {
          stubs[on] = labels[on] = 0;
          mine.forEach(function (sp) {
            stubs[on] = Math.max(stubs[on], editing ? 2 * BOX : stubTags(sp));   // (editing: its row's gauge and purpose)
            labels[on] = Math.max(labels[on], editing ? 0 : measure(sp.label, 'pd-splice-tag'));
          });
          plain = Math.max(plain, stubs[on]);
          column[on] = 0;   // (where, once all is measured: below)
          past[on] = after;
          far = Math.max(far, plain);   // (the splices themselves at the far end: see below)
        }
        reach[on] = Math.max(reach[on], far);
      });
      var EL = Math.max(70, reach.left + 28), ER = Math.max(70, reach.right + 28);
      var least = EL + ER + (editing ? 20 + 350 + 130 + 10 + (setOrder.some(function (s) { return twisted(s.type); }) ? 200 : 0) : 120);   // the middle wide enough for what is by the contacts
      // viewing: a connector's splices at the far end of its wires (by the connectors they go to), past them their
      // wires' tags and room for a twist between shields; splices on both sides: both in the middle
      var both = column.left !== undefined && column.right !== undefined, shift = both ? DIA + 10 : 0, ON = 170;
      var TOOLW = 6 + 2 * BOX + 10 + 350 + 130 + 10;   // editing: a row's boxes, all of them
      var spun = 0;   // editing: room past a splice's wires' boxes for their set's twist (and shield)
      if (editing) setOrder.forEach(function (st) {
        var inner = st.rows.filter(function (r) { return r.w.type !== 'Shield' && !r.stub; });
        if (!twisted(st.type) || inner.length < 2 || !inner.some(function (r) { return spliceOf(r, true) || spliceOf(r, false); })) return;
        spun = Math.max(spun, 2 * (inner.length > 2 ? inner.length * TWIST * 0.8 : TWIST) + 60 + (shielded(st.type) ? 60 : 0));
      });
      function lead(on) { return 6 + Math.max(stubs[on] || 0, 30) + 10; }   // viewing: from the contacts to its wires' splices
      ['left', 'right'].forEach(function (on) {
        if (column[on] === undefined) return;
        var near = on === 'left' ? EL : ER, beyond = on === 'left' ? ER : EL;
        var room = setOrder.some(function (st) { return st.rows[0] && st.rows[0].stub && shielded(st.type); }) ? 96 : 0;
        setOrder.forEach(function (st) {   // and for a twist of its splices' stretches, past their boxes
          var n = st.rows.length;
          if (!st.rows[0] || !st.rows[0].stub || !twisted(st.type) || n < 2) return;
          room = Math.max(room, (shielded(st.type) ? 96 : 0) + 2 * (n > 2 ? n * TWIST * 0.8 : TWIST) + 76);
        });
        if (editing) {   // its row: its boxes, it at the far end; its wires (rows of their own) from under its boxes
          least = Math.max(least, TOOLW + room + 2 * DIA + 12 + beyond, near + TOOLW + spun + 2 * DIA + 12 + beyond);
          return;
        }   // (viewing: its row's boxes, then
        // it, then its wires' boxes)
        // viewing: its row's tags, its shield and twist, how many wires to where, it at the far end; its wires (rows of
        // their own) from under its row's tags: their tags, shields and twist
        least = Math.max(least, near + ON + labels[on] + 2 * DIA + 12 + beyond, lead(on) + 2 * DIA + past[on] + ON + beyond);
      });
      if (!editing && both) least = Math.max(least, lead('left') + lead('right') + 4 * DIA + past.left + past.right + ON);
      if (x.right - x.left < least) {
        x.right = x.left + least;
        x.rightNum = x.right + C; x.rightBar = x.rightNum + 20; x.rightFace = x.rightBar + 46;
        width = x.rightFace + widest.right + 12; mid = (x.left + x.right) / 2;
      }
      if (column.left !== undefined) column.left = editing ? x.right - ER - TOOLW - spun - DIA : x.left + lead('left') + DIA;
      if (column.right !== undefined) column.right = editing ? x.left + EL + TOOLW + spun + DIA : x.right - lead('right') - DIA;
      // a splice's own row: its symbol at the far end, by the connectors its wires go to
      var stubCol = { left: x.right - ER - DIA, right: x.left + EL + DIA };
      function E(left) { return left ? EL : ER; }
      var bigHalf = TWIST;
      setOrder.forEach(function (s) {
        var n = s.rows.filter(function (r) { return r.w.type !== 'Shield'; }).length;
        if (twisted(s.type) && n > 2) bigHalf = Math.max(bigHalf, n * TWIST * 0.8);
      });

      // loopbacks: the wires of a set (or a wire on its own) go out one under another and come back in the opposite
      // order, the first the outermost: nested, none crossing; a shielded set keeps a row out and back for its shield
      var anyTwist = setOrder.some(function (s) { return twisted(s.type); });
      var LOOP = Math.max(240, Math.max(EL, ER) + (editing ? 490 + (anyTwist ? 200 : 0) : 30 + 2 * bigHalf + 40)), loopShield = {};   // past a row's tools
      function loopUnits(g) {
        var units = [], bySet = {};
        g.rows.forEach(function (r) {
          if (!r.w.set) { units.push([r]); return; }
          if (!bySet[r.w.set]) units.push(bySet[r.w.set] = []);
          bySet[r.w.set].push(r);
        });
        return units;
      }
      function shieldRow(u) {   // a shielded set without its shield wire: a row kept for where it would be
        var s = u[0].w.set && sets[u[0].w.set];
        return !!(s && shielded(s.type)) && !u.some(function (r) { return r.w.type === 'Shield'; });
      }
      function loopRows(g) { return loopUnits(g).reduce(function (n, u) { return n + 2 * u.length + (shieldRow(u) ? 2 : 0); }, 0); }
      function loopPlace(g, y0, L) {
        var i = 0, edge = L ? x.left : x.right, dir = L ? 1 : -1;
        loopUnits(g).forEach(function (u) {
          var keep = shieldRow(u), m = u.length + (keep ? 1 : 0);
          u.forEach(function (r, j) {
            r.loop = { L: L, edge: edge, dir: dir, unit: u, turn: edge + dir * (LOOP + (m - 1 - j) * 20) };
            r.y = y0 + i++ * ROW;
            if (r.a.pin) contact(r.a, L, r.y);
          });
          if (keep) loopShield[u[0].w.set] = { out: y0 + i++ * ROW, back: y0 + i++ * ROW, turn: edge + dir * LOOP };
          u.slice().reverse().forEach(function (r) {
            r.yBack = y0 + i++ * ROW;
            if (r.b.pin) contact(r.b, L, r.yBack);
          });
          u.forEach(function (r) {
            var start = r.a.pin ? edge : edge + dir * E(L);
            r.ax = L ? start : r.loop.turn;
            r.bx = L ? r.loop.turn : start;
          });
        });
      }

      // a face runs alongside the groups of its connector; a group beside another connector starts below it
      if (editing) {   // a connector added on either side: its family (and gender) picked in the family popup
        [['left', x.leftFace], ['right', width - 10 - 150]].forEach(function (s) {
          var fo = el('foreignObject', { x: s[1], y: 6, width: 150, height: 30 }, tools);
          var box = html('div', { class: 'pd-tools' + (s[0] === 'right' ? ' end' : '') }, fo);
          var b = html('button', { type: 'button', class: 'btn small', 'data-add-end': s[0] }, box);
          b.textContent = '＋ Connector';
          b.addEventListener('click', function () {
            if (window.FamilyPicker) FamilyPicker.open('', function (value) { post({ action: 'end_add', side: s[0], used: value }); });
            else post({ action: 'end_add', side: s[0], used: '' });
          });
        });
      }
      var y = editing ? 110 : 70, GAP = editing ? 80 : 56, faced = {}, beside = { left: { id: null, until: 0 }, right: { id: null, until: 0 } };
      // each connector outlined: round its face and down the side of its contacts, as far as its wires go; the same
      // connector again further down (after another one): a bar of its own there
      var bars = { left: null, right: null }, faceBox = {};
      function fit(b) {
        b.rect.setAttribute('x', b.x0); b.rect.setAttribute('width', b.x1 - b.x0);
        b.rect.setAttribute('y', b.top); b.rect.setAttribute('height', b.low - b.top);
      }
      function frame(on, id, top, end) {
        var last = bars[on], L = on === 'left';
        if (last && last.id === id) { last.low = Math.max(last.low, end); fit(last); return; }
        var fb = faceBox[id] && !faceBox[id].used ? faceBox[id] : null;
        if (fb) fb.used = true;
        var x0 = fb ? (L ? x.leftFace - 6 : x.rightBar) : (L ? x.leftBar : x.rightBar);
        var x1 = fb ? (L ? x.leftBar + 12 : x.rightFace + widest.right + 6) : x0 + 12;
        var rect = el('rect', { rx: fb ? 0 : 3, class: fb ? 'pd-bar pd-around' : 'pd-bar', 'data-connector': byId[id].designator });
        under.insertBefore(rect, under.firstChild);   // (under its face)
        var b = bars[on] = { id: id, x0: x0, x1: x1, rect: rect, top: fb ? Math.min(top, fb.top) : top, low: fb ? Math.max(end, fb.low) : end };
        if (fb) fb.frame = b;
        fit(b);
        if (!fb) text(over, x0 + 6, b.top - 6, byId[id].designator, 'pd-bar-label');
      }
      var NAMED = editing ? 0 : 18;   // viewing: room above a group's rows for its name tag
      var SHIELDED = 14;   // room above and below a shielded set: its ellipses, how much is out of the shield
      var APART = editing ? 14 : 0;   // editing: room between one set (or wire on its own) and the next
      var lastOf = {}, looseDone = {};   // each connector's last group: its not connected contacts right under it
      list.forEach(function (g, gi) { lastOf[g.left] = gi; if (!g.same && g.right !== undefined) lastOf[g.right] = gi; });
      function drawLoose(e, top) {   // the device pins it plugs into that no wire goes to: their contacts, each with its
        looseDone[e.id] = true;      // signal, not connected (below its wires); where they end, else null. Editing only:
        if (!editing) return null;   // viewing (and on paper) just the wires
        var loose = (e.loose || []).filter(function (p) { return !splicedAt[e.id + ':' + p[0]]; });
        if (!loose.length || side[e.id] === undefined) return null;
        var on = side[e.id] === 'right' ? 'right' : 'left', L = on === 'left', y0 = top;
        if (beside[on].id !== e.id) y0 = Math.max(y0, beside[on].until + GAP);
        if (!faced[e.id]) { faced[e.id] = true; beside[on] = { id: e.id, until: y0 + drawFace(e, y0) }; }
        loose.forEach(function (p, i) {
          var yy = y0 + i * ROW, at = contact({ end: e.id, pin: p[0] }, L, yy);
          var last = svg.querySelectorAll('.pd-contact');
          if (last.length) last[last.length - 1].classList.add('pd-loose');
          tag(at + (L ? 6 : -6), yy, p[1] || 'N/C', L ? 1 : -1, 'pd-label pd-loose-tag', 'loose-' + e.id + '-' + p[0]);
          if (p[1]) el('title', {}, over.lastChild).textContent = p[1] + ': N/C (not connected)';
        });
        var bottom = (loose.length - 1) * ROW + C;
        frame(on, e.id, y0 - C - 6, y0 + bottom + 6);
        beside[on] = { id: e.id, until: Math.max(beside[on].until, y0 + bottom) };
        return y0 + bottom;
      }
      list.forEach(function (g, gi) {
        var y0 = y, n = g.loop ? loopRows(g) : g.rows.length + (g.stubs ? g.stubs.length : 0), bottom = n ? (n - 1) * ROW + C : 0;
        var at = [], off = 0, was = null, wasShielded = null, wasSet = null;   // each row's place down from the first (more
        function next(r) {   // where a group starts, round a shielded set, editing: between sets)
          var named = groupOf(r), s = r.w.set && sets[r.w.set], mine = s && shielded(s.type) ? r.w.set : null;
          var gap = 0, set = r.w.set || null;
          if (named && named !== was) gap += NAMED;
          if (mine !== wasShielded && (mine || at.length)) gap += SHIELDED;
          if (at.length && (set !== wasSet || !set)) gap = Math.max(gap, APART);
          off += gap;
          was = named;
          wasShielded = mine;
          wasSet = set;
          at.push(at.length * ROW + off);
        }
        if (!g.loop) {
          (g.stubs || []).forEach(function (sp) { next(sp.row); });
          g.rows.forEach(next);
          if (at.length) bottom = at[at.length - 1] + C + (wasShielded ? SHIELDED : 0);
        }
        var here = g.loop ? [[side[g.left], g.left]] :
          [['left', g.left]].concat(g.same ? [] : [['right', g.right]]).filter(function (s) { return s[1] !== undefined; });
        here.forEach(function (s) { if (beside[s[0]].id !== s[1]) y0 = Math.max(y0, beside[s[0]].until + GAP); });
        here.forEach(function (s) {
          if (faced[s[1]]) return;
          faced[s[1]] = true;
          beside[s[0]] = { id: s[1], until: y0 + drawFace(byId[s[1]], y0) };
        });
        here.forEach(function (s) { if (beside[s[0]].id !== s[1]) beside[s[0]] = { id: s[1], until: y0 + bottom }; });
        var own = { left: false, right: false };   // a contact of its own on that side (not only splices from above)
        if (g.loop) {   // out from the connector and back into it
          var L = side[g.left] !== 'right';
          loopPlace(g, y0, L);
          frame(L ? 'left' : 'right', g.left, y0 - C - 6, y0 + (n - 1) * ROW + C + 6);
          y = y0 + bottom + GAP;
          return;
        }
        (g.stubs || []).forEach(function (sp, i) {   // a splice's own row: its contact
          sp.y = sp.row.y = y0 + at[i];
          sp.row.ax = sp.left ? x.left : stubCol.right + DIA;
          sp.row.bx = sp.left ? stubCol.left - DIA : x.right;
          contact(sp.at, sp.left, sp.y);
          own[sp.left ? 'left' : 'right'] = true;
        });
        var first = (g.stubs || []).length;
        g.rows.forEach(function (r, i) {
          r.y = y0 + at[first + i];
          r.ax = place(r, r.a, true);
          r.bx = place(r, r.b, false, g.same);
          if (r.ax === x.left && !(r.via && r.via.left)) own.left = true;
          if (r.bx === x.right && !(r.via && r.via.right)) own.right = true;
        });
        // the connector's bar; one after another of the same connector on that side make one longer bar
        [['left', g.left, own.left]].concat(g.same ? [] : [['right', g.right, own.right]]).forEach(function (b) {
          if (b[2]) frame(b[0], b[1], y0 - C - 6, y0 + bottom + 6);
        });
        y = y0 + bottom + GAP;
        var lowest = null;   // a connector's last group: its not connected contacts right under it, in its box
        [g.left].concat(g.same ? [] : [g.right]).forEach(function (id) {
          if (id === undefined || lastOf[id] !== gi || looseDone[id]) return;
          var low = drawLoose(byId[id], y0 + bottom + ROW);
          if (low !== null) lowest = Math.max(lowest === null ? low : lowest, low);
        });
        if (lowest !== null) y = Math.max(y, lowest + GAP);
      });
      Object.keys(byId).forEach(function (id) {   // a connector without a wire of its own: its not connected contacts
        if (!looseDone[id]) { var low = drawLoose(byId[id], y); if (low !== null) y = low + GAP; }
      });
      y = Math.max(y, beside.left.until + GAP, beside.right.until + GAP);
      Object.keys(faceBox).forEach(function (id) { paintFace(byId[id]); });
      // the rows' order as drawn, kept for editing (a row new since: after the others)
      state.order = {};
      rows.filter(function (r) { return r.y !== undefined; }).sort(function (p, q) { return p.y - q.y; }).forEach(function (r, i) {
        state.order[r.stub ? 'stub:' + r.stub.at.end + ':' + r.stub.at.pin : r.w.id] = i;
      });

      // the tags by a wire's ends: its gauge by the connector (before any shield and twist); a spliced wire's gauge
      // and length on both sides; a splice's first row: past its diamond, how many wires to which connectors
      function tag(at, y, label, dir, cls, id) {   // a tag from ``at`` going ``dir``; where it ends
        var g = el('g', { class: 'pd-tag ' + cls, 'data-tag-of': id }, over), t = text(g, 0, y + 4, label, 'pd-tag-text'), long = 0;
        try { long = t.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
        var w = Math.max((long || label.length * 6.6) + 10, 24), cx = at + dir * w / 2;
        t.setAttribute('x', cx);
        g.insertBefore(el('rect', { x: cx - w / 2, y: y - 8, width: w, height: 16, rx: 4 }), t);
        return at + dir * (w + 4);
      }
      rows.forEach(function (r) {
        r.tagEnd = {};
        if (r.y === undefined) return;
        if (editing) {   // its boxes where what they set shows: gauge, purpose by the contact; set over the twist; then the rest
          var L = r.loop ? r.loop.L : true, dir = L ? 1 : -1, start = L ? r.ax : r.bx, own = start === (L ? x.left : x.right);
          var at = start + dir * 6;
          r.slots = { dir: dir, gauge: at, purpose: at + dir * BOX };
          r.slots.set = own ? (L ? x.left + EL + 20 : x.right - ER - 20) : at + dir * (2 * BOX + 10);
          r.slots.rest = r.slots.set + dir * 350;
          // (from a splice: all its boxes in a line, its set's shield and twist past them)
          r.tagEnd[L ? 'left' : 'right'] = own ? at + dir * 2 * BOX : r.slots.rest + dir * 134;
          return;
        }
        var w = r.w, spliced = !r.loop && (spliceOf(r, true) || spliceOf(r, false));
        [['left', 1, r.ax, x.left], ['right', -1, r.bx, x.right]].forEach(function (s) {
          var sp = !r.loop && spliceOf(r, s[0] === 'left'), dir = s[1], at = s[2] + dir * 6;
          var gauge = w.gauge && (s[0] === 'left' || spliced || r.loop) && (s[2] === s[3] || sp), length = sp && w.length;
          if (gauge) at = tag(at, r.y, w.gauge, dir, 'pd-gauge', w.id);
          if (gauge) r.tagEnd[s[0]] = at;
          if (r.loop) {
            if (w.signal && s[0] === (r.loop.L ? 'left' : 'right')) r.tagEnd[s[0]] = at = tag(at, r.y, w.signal, dir, 'pd-label', w.id);
          } else {   // its signal at both its ends: TX at one, RX at the other (not on a splice's side: its own row says it)
            var label = labelOf(r, s[0] === 'left');
            if (label && (s[0] === 'left' || !sp)) r.tagEnd[s[0]] = at = tag(at, r.y, label, dir, 'pd-label', w.id);
          }
          if (length) r.tagEnd[s[0]] = tag(at, r.y, w.length + ' mm', dir, 'pd-length', w.id);
        });
        if (r.stub) {   // a splice's own row: how many wires to which connectors, just before it
          var toward = r.stub.left ? -1 : 1, end = r.stub.left ? 'right' : 'left';
          tag((r.stub.left ? r.bx : r.ax) + toward * 4, r.y, r.stub.label, toward, 'pd-splice-tag', w.id);
          r.tagEnd[end] = (r.stub.left ? r.bx : r.ax) + toward * (measure(r.stub.label, 'pd-splice-tag') + 4);
        }
        if (r.loop && r.b.pin) {   // a loopback coming back: its gauge, its own purpose (TX going out, RX coming back)
          var back = r.loop.edge + r.loop.dir * 6;
          if (w.gauge) back = tag(back, r.yBack, w.gauge, r.loop.dir, 'pd-gauge', w.id);
          if (w.to_signal) tag(back, r.yBack, w.to_signal, r.loop.dir, 'pd-label', w.id);
        }
      });

      // the wires
      var lines = [];
      function smooth(pts) {   // a line through the points, its corners slightly rounded (a point's third: its own radius)
        function xy(p) { return p[0] + ',' + p[1]; }
        var d = 'M' + xy(pts[0]);
        for (var i = 1; i < pts.length - 1; i++) {
          var a = pts[i - 1], p = pts[i], b = pts[i + 1];
          var la = Math.hypot(p[0] - a[0], p[1] - a[1]), lb = Math.hypot(b[0] - p[0], b[1] - p[1]), k = Math.min(p[2] || 8, la / 2, lb / 2);
          if (!k) { d += ' L' + xy(p); continue; }
          d += ' L' + xy([p[0] + (a[0] - p[0]) * k / la, p[1] + (a[1] - p[1]) * k / la]) + ' Q' + xy(p) + ' ' +
               xy([p[0] + (b[0] - p[0]) * k / lb, p[1] + (b[1] - p[1]) * k / lb]);
        }
        return d + ' L' + xy(pts[pts.length - 1]);
      }
      function twistOf(pair) {   // where a set twists: the whole stretch its wires run side by side (past a shield's
        // ellipses; editing: past the rows' boxes)
        var from = Math.max.apply(null, pair.map(function (r) { return Math.max(r.ax === x.left ? x.left + EL + 30 : r.ax + 14, (r.tagEnd.left || 0) + 10); }));
        var to = Math.min.apply(null, pair.map(function (r) { return Math.min(r.bx === x.right ? x.right - ER - 30 : r.bx - 14, (r.tagEnd.right || Infinity) - 10); }));
        var e = pair[0].w.set && ellipses[pair[0].w.set];   // (past its shield's ellipses, wherever they are)
        if (e && !e.loop) { from = Math.max(from, e[0] + 30); to = Math.min(to, e[1] - 30); }
        pair.forEach(function (r) {
          if (!editing) return;
          if (r.stub) {   // a splice's own stretch: past its row's boxes
            if (r.stub.left) from = Math.max(from, x.left + TOOLW + 14); else to = Math.min(to, x.right - TOOLW - 14);
          } else if (r.slots) from = Math.max(from, r.slots.rest + 144);
        });
        if (to - from < 16 * pair.length) { var m = (from + to) / 2; from = m - 8 * pair.length; to = m + 8 * pair.length; }
        return { from: from, to: to };
      }
      var STEP = 34;   // a twist's length: how far along the wires go from one row to the next
      function twistPoints(ys, i, from, to) {   // one wire's way along a twisted stretch, ``from`` to ``to`` (either way):
        // a pair swaps rows at each step; more wires: at each step the bottom one rises to the top and the others drop a
        // row; whole turns, so each wire ends on its own row
        var n = ys.length, turns = Math.max(1, Math.round(Math.abs(to - from) / (STEP * n))), k = turns * n;
        var step = (to - from) / k, at = i, pts = [[from, ys[i], 0]];
        for (var j = 1; j <= k; j++) {
          at = at === n - 1 ? 0 : at + 1;
          pts.push([from + j * step, ys[at], j === k ? 0 : 99]);   // (rounded through: a wave)
        }
        return pts;
      }
      function colourOf(w) {   // a wire's stroke: its colour, or its base colour with its stripes winding round it
        return (window.WireColours ? WireColours.paint(svg, w.colour) : colours[w.colour]) || '#64748b';
      }
      function wire(r, d, dashed, ups, extra) {   // ``ups``: where it goes up over the wires of its twist ([x0, x1, y0,
        var w = r.w;   // y1]); ``extra``: a class of its own (a twin: a wire of its set drawn faint where it is not)
        function draw(layer, cls, clip) {
          if (extra) cls += ' ' + extra;
          var g = el('g', { class: cls, 'data-wire': w.id, 'clip-path': clip }, layer);
          if (clip) el('path', { d: d, class: 'pd-wire-gap' }, g);   // (a gap round it where it crosses over)
          el('path', { d: d, class: 'pd-wire-edge' + (dashed ? ' dashed' : '') }, g);
          var core = el('path', { d: d, class: 'pd-wire-core' + (dashed ? ' dashed' : '') }, g);
          core.style.stroke = dashed ? '#9ca3af' : colourOf(w);   // (a shield between its ellipses: no colour of its own)
          lines.push({ w: w, g: g });
        }
        draw(wiresG, 'pd-wire');
        if (!ups || !ups.length) return;
        var id = 'pd-cross-' + root.id + '-' + (++clips), cp = el('clipPath', { id: id }, defs);
        ups.forEach(function (u) { el('rect', { x: u[0], y: u[2], width: u[1] - u[0], height: u[3] - u[2] }, cp); });
        draw(crossG, 'pd-wire pd-wire-over', 'url(#' + id + ')');
      }
      function upsOf(pts, ys) {   // a twist's crossings where this wire rises: it goes over the others there
        var top = Math.min.apply(null, ys) - 8, low = Math.max.apply(null, ys) + 8, out = [];
        for (var j = 1; j < pts.length; j++) {
          if (pts[j][1] >= pts[j - 1][1]) continue;
          var a = Math.min(pts[j - 1][0], pts[j][0]), b = Math.max(pts[j - 1][0], pts[j][0]), cut = (b - a) * 0.12;
          out.push([a + cut, b - cut, top, low]);
        }
        return out;
      }
      function runs(list) {   // a set's wires in runs of those side by side (a set split between two connectors: two runs)
        var out = [];
        list.slice().sort(function (p, q) { return p.y - q.y; }).forEach(function (r) {
          var last = out[out.length - 1];
          if (last && r.y - last[last.length - 1].y <= ROW + 1) last.push(r); else out.push([r]);
        });
        return out;
      }
      var ellipses = {};   // a shielded set: where its ellipses sit
      function bareTag(s, list, i, cx, cy, at, x0) {   // over a set, from its contacts (or splice) to its shield's ellipse:
        var value = null;   // how much of its wires is out of the shield on that side, a line with arrows at both ends
        list.forEach(function (r) { if (value === null && r.bare && r.bare[i]) value = r.bare[i]; });
        if (value === null && !editing) return;
        var g = el('g', { class: 'pd-tag pd-bare' + (value === null ? ' muted' : ''), 'data-bare': s.name + ':' + (i ? 'right' : 'left') }, tools);
        var lo = Math.min(x0, cx), hi = Math.max(x0, cx), A = 6;
        el('path', { d: 'M' + lo + ',' + cy + ' H' + hi, class: 'pd-dim' }, g);
        el('path', { d: 'M' + (lo + A) + ',' + (cy - 3.5) + ' L' + lo + ',' + cy + ' L' + (lo + A) + ',' + (cy + 3.5) + ' Z' +
                        ' M' + (hi - A) + ',' + (cy - 3.5) + ' L' + hi + ',' + cy + ' L' + (hi - A) + ',' + (cy + 3.5) + ' Z', class: 'pd-dim-arrow' }, g);
        var mx = (lo + hi) / 2, label = value === null ? 'mm' : value + ' mm', t = text(g, mx, cy + 3.5, label, 'pd-tag-text'), long = 0;
        try { long = t.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
        var w = Math.max((long || label.length * 6) + 10, 26);
        g.insertBefore(el('rect', { x: mx - w / 2, y: cy - 7, width: w, height: 14, rx: 7 }), t);
        if (!editing) return;
        g.addEventListener('click', function () {
          var name = list[0].stub ? (s.label || s.name) : s.name, where = [];
          list.forEach(function (r) { if (r.bareAt) where.push(r.bareAt[i]); });
          barePicker('Set ' + name + ' at ' + at + ', unshielded', value, function (v) { post({ action: 'bare', ends: JSON.stringify(where), bare: v }); });
        });
      }
      function drainCircle(s, cx, cy, sideOf, on, shield) {   // its circle: picked, then a contact on its side joins the shield
        // there (a loopback: going out, coming back); picked again, the shield is not joined there
        var lit = state.drain && state.drain.set === s.name && state.drain.side === sideOf;
        var c = el('circle', { cx: cx, cy: cy, r: 5.5, class: 'pd-drain' + (lit ? ' chosen' : ''), 'data-drain': s.name + ':' + sideOf }, tools);
        el('title', {}, c).textContent = 'Shield of ' + s.name + ': join it to a contact on this side';
        c.addEventListener('click', function () {
          if (lit) {
            var joined = shield && (sideOf === 'left' ? shield.a.pin : shield.b.pin);
            if (joined) shieldTo(s.name, sideOf, null, '');
            else { state.drain = null; render(); }
            return;
          }
          state.drain = { set: s.name, side: sideOf, on: on };
          state.from = null;
          render();
        });
      }
      function loopShieldDraw(s, inner, shield) {   // a loopback set's shield: an ellipse round its wires going out, one
        var lp = inner[0].loop, cx = lp.edge + lp.dir * E(lp.L), kept = loopShield[s.name];   // round them coming back
        var outY = inner.map(function (r) { return r.y; }), backY = inner.map(function (r) { return r.yBack; });
        var outTop = Math.min.apply(null, outY) - 16, outLow = shield ? shield.y : kept.out;
        var backTop = shield ? shield.yBack : kept.back, backLow = Math.max.apply(null, backY) + 16;
        ellipses[s.name] = { loop: true, x: cx };
        [[outTop, outLow, outLow, 'left'], [backTop, backLow, backTop, 'right']].forEach(function (e) {
          var n = el('ellipse', { cx: cx, cy: (e[0] + e[1]) / 2, rx: 18, ry: (e[1] - e[0]) / 2, class: 'pd-shield', 'data-set': s.name }, over);
          el('title', {}, n).textContent = 'Set ' + s.name + ': ' + s.type.toLowerCase();
          if (editing) drainCircle(s, cx, e[2], e[3], lp.L ? 'left' : 'right', shield);
          bareTag(s, inner.concat(shield ? [shield] : []), e[3] === 'left' ? 0 : 1, cx, e[0], byId[inner[0].a.end].designator, lp.edge);   // (going out: its from ends)
        });
        if (!shield) el('path', { d: smooth([[cx, kept.out], [kept.turn, kept.out, 14], [kept.turn, kept.back, 14], [cx, kept.back]]), class: 'pd-shield-line' }, wiresG);
      }
      setOrder.forEach(function (s) {   // editing too: what a set is shows as soon as it is picked
        if (!shielded(s.type)) return;
        var inner = s.rows.filter(function (r) { return r.w.type !== 'Shield'; }), shield = s.rows.filter(function (r) { return r.w.type === 'Shield'; })[0];
        if (!inner.length) return;
        if (inner[0].loop) { loopShieldDraw(s, inner, shield); return; }
        // an ellipse round each run of its wires side by side; the shield (its circles, its line) with the run just above it
        var parts = runs(inner.filter(function (r) { return r.y !== undefined; }));
        if (!parts.length) return;
        var main = parts[0];
        if (shield && shield.y !== undefined) parts.forEach(function (run) { if (run[run.length - 1].y < shield.y) main = run; });
        // on a side where its wires come from splices: the shield from just past them (an open ellipse, dotted)
        var withShield = inner.concat(shield && shield.y !== undefined ? [shield] : []);
        var fromSplice = [withShield.every(function (r) { return r.ax !== x.left; }), withShield.every(function (r) { return r.bx !== x.right; })];
        ellipses[s.name] = [
          fromSplice[0] ? Math.max.apply(null, withShield.map(function (r) { return Math.max(r.tagEnd.left || 0, r.ax); })) + 24 : x.left + EL,
          fromSplice[1] ? Math.min.apply(null, withShield.map(function (r) { return Math.min(r.tagEnd.right || Infinity, r.bx); })) - 24 : x.right - ER];
        if (editing && inner[0].stub) {   // (editing: a splices' set past its boxes, in the room kept for it)
          ellipses[s.name] = inner[0].stub.left ? [x.left + TOOLW + 14, stubCol.left - DIA - 24] : [stubCol.right + DIA + 24, x.right - TOOLW - 14];
        }
        parts.forEach(function (run) {
          var ys = run.map(function (r) { return r.y; }), mine = run === main;
          var top = Math.min.apply(null, ys) - 16, low = mine && shield ? shield.y : Math.max.apply(null, ys) + 16;
          ellipses[s.name].forEach(function (cx, i) {
            var e = el('ellipse', { cx: cx, cy: (top + low) / 2, rx: 18, ry: (low - top) / 2, class: 'pd-shield' + (fromSplice[i] ? ' pd-shield-open' : ''), 'data-set': s.name }, over);
            el('title', {}, e).textContent = 'Set ' + s.name + ': ' + s.type.toLowerCase();
            if (editing && mine) drainCircle(s, cx, low, i === 0 ? 'left' : 'right', i === 0 ? 'left' : 'right', shield);
            var by = i ? inner[0].b : inner[0].a;
            if (mine) bareTag(s, withShield, i, cx, top, fromSplice[i] || !by.end ? 'the splice' : byId[by.end].designator,
                              i ? inner[0].bx : inner[0].ax);
          });
          if (mine && !shield) el('path', { d: 'M' + ellipses[s.name][0] + ',' + low + ' H' + ellipses[s.name][1], class: 'pd-shield-line' }, wiresG);
        });
      });
      function loopWire(r) {   // out, round the turn, back; a twisted set twists going out and coming back
        var lp = r.loop, dir = lp.dir, s = r.w.set && sets[r.w.set], ex = lp.edge + dir * E(lp.L);
        var outX = r.a.pin ? lp.edge : ex, backX = r.b.pin ? lp.edge : ex, turn = lp.turn;
        if (r.w.type === 'Shield' && ellipses[s.name]) {   // the shield: into the ellipses, dashed between them
          wire(r, 'M' + outX + ',' + r.y + ' H' + ex);
          wire(r, smooth([[ex, r.y], [turn, r.y, 14], [turn, r.yBack, 14], [ex, r.yBack]]), true);
          wire(r, 'M' + ex + ',' + r.yBack + ' H' + backX);
          return;
        }
        var out = [[outX, r.y]], back = [];
        var pair = lp.unit.filter(function (o) { return o.w.type !== 'Shield'; });
        if (s && twisted(s.type) && pair.length > 1) {
          // the whole way out and back: past its shield's ellipse (editing: past the boxes) to just before the turns
          var start = lp.edge + dir * (E(lp.L) + 30), end = lp.edge + dir * (LOOP - 24);
          if (editing && r.slots) start = dir > 0 ? Math.max(start, r.slots.rest + 144) : Math.min(start, r.slots.rest - 144);
          var outPair = pair.slice().sort(function (p, q) { return p.y - q.y; });
          var backPair = pair.slice().sort(function (p, q) { return p.yBack - q.yBack; });
          var outYs = outPair.map(function (o) { return o.y; }), backYs = backPair.map(function (o) { return o.yBack; });
          var going = twistPoints(outYs, outPair.indexOf(r), start, end);
          back = twistPoints(backYs, backPair.indexOf(r), end, start);
          out = out.concat(going);
          var ups = upsOf(going, outYs).concat(upsOf(back, backYs));
        }
        wire(r, smooth(out.concat([[turn, r.y, 14], [turn, r.yBack, 14]], back, [[backX, r.yBack]])), false, ups);
      }
      rows.forEach(function (r) {
        if (r.y === undefined) return;
        if (r.loop) { loopWire(r); return; }
        var s = r.w.set && sets[r.w.set], y = r.y;
        if (!s) { wire(r, 'M' + r.ax + ',' + y + ' H' + r.bx); return; }
        if (r.w.type === 'Shield' && ellipses[s.name]) {   // the shield: level into the ellipses' bottoms, dashed between them
          var e = ellipses[s.name];
          wire(r, 'M' + r.ax + ',' + y + ' H' + e[0]);
          wire(r, 'M' + e[0] + ',' + y + ' H' + e[1], true);
          wire(r, 'M' + e[1] + ',' + y + ' H' + r.bx);
          return;
        }
        // twisted with the wires of its set beside it (not with one far off, beside another connector)
        var pair = runs(s.rows.filter(function (o) { return o.w.type !== 'Shield' && o.y !== undefined; }))
          .filter(function (run) { return run.indexOf(r) !== -1; })[0] || [r];
        if (twisted(s.type) && pair.length > 1) {   // see twistPoints (editing too: a splice's own stretch past its boxes)
          var t = twistOf(pair), ys = pair.map(function (o) { return o.y; }), tw = twistPoints(ys, pair.indexOf(r), t.from, t.to);
          wire(r, smooth([[r.ax, y]].concat(tw, [[r.bx, y]])), false, upsOf(tw, ys));
          return;
        }
        // twisted with wires of its set that are elsewhere (beside another connector): a tight twist on its own row,
        // the others faint in their colours, a tag naming them (one twist between the rows would be far too big)
        var away = s.rows.filter(function (o) { return o !== r && o.w.type !== 'Shield' && o.y !== undefined && pair.indexOf(o) === -1; });
        if (twisted(s.type) && away.length) {
          var names = away.map(function (o) {   // each by its end that is not on this row's connectors
            var at = o.a.end !== r.a.end && o.a.end !== r.b.end ? o.a : o.b.end !== r.a.end && o.b.end !== r.b.end ? o.b : o.a;
            return at.end !== null && byId[at.end] ? byId[at.end].designator + ':' + at.pin : '';
          }).filter(Boolean);
          var label = names.length ? 'twisted with ' + names.join(', ') : '', room = label ? measure(label, 'pd-twin-tag') + 10 : 0;
          var n = away.length + 1, SPREAD = 10, tys = [], tt = twistOf([r]);
          for (var k = 0; k < n; k++) tys.push(y - SPREAD / 2 + k * SPREAD / (n - 1));
          if (tt.to - room - tt.from >= 3 * STEP) tt.to -= room; else label = '';   // its tag past it (no room: none)
          var mine = twistPoints(tys, 0, tt.from, tt.to);
          mine[0][1] = y; mine[mine.length - 1][1] = y;   // (it comes in and goes out on its row)
          away.forEach(function (o, k) {
            var pts = twistPoints(tys, k + 1, tt.from, tt.to);
            wire(o, smooth(pts), false, upsOf(pts, tys), 'pd-wire-twin');
          });
          wire(r, smooth([[r.ax, y]].concat(mine, [[r.bx, y]])), false, upsOf(mine, tys));
          if (label) tag(tt.to + 6, y, label, 1, 'pd-twin-tag', r.w.id);
          return;
        }
        wire(r, 'M' + r.ax + ',' + y + ' H' + r.bx);
      });

      Object.keys(spliceAt).forEach(function (k) {   // each splice: its own row (contact, tags, diamond), its wires' diamonds
        var sp = spliceAt[k], on = sp.left ? 'left' : 'right', dir = sp.left ? 1 : -1, col = column[on];
        if (sp.y === undefined) return;
        var w = sp.rows[0].w;   // (its stretch, tags and all, drawn as its row)
        diamond(sp, stubCol[on], sp.y, -dir);   // (pointed at its contact)
        sp.rows.forEach(function (r) { if (r.y !== undefined) diamond(sp, col, r.y, dir); });   // (at the wire going on)
      });

      if (editing) {   // each row: its tools where what they set shows (its set drawn as it is: twisted, shielded)
        var groupList = document.getElementById('pd-groups') || html('datalist', { id: 'pd-groups' }, document.body);
        groupList.replaceChildren();
        groupOrder.forEach(function (g) { html('option', { value: g.name }, groupList); });
        if (!document.getElementById('pd-gauges')) {   // the usual gauges to pick from
          var gauges = html('datalist', { id: 'pd-gauges' }, document.body);
          [10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30].forEach(function (n) { html('option', { value: n + ' AWG' }, gauges); });
        }
        var byNumber = setOrder.slice().sort(function (a, b) { return natural(a.label || a.name, b.label || b.name); });   // the set
        // pickers: 1, 2, … 9, 10, 11
        rows.forEach(function (r) {
          if (r.y === undefined || r.stub) return;   // (a splice's: below)
          var w = r.w, at = r.slots, dir = at.dir;
          function spot(x0, y, width, cls) {   // a box of tools from x0 going the row's way
            var fo = el('foreignObject', { x: dir > 0 ? x0 : x0 - width, y: y - 12, width: width, height: 26 }, tools);
            return html('div', { class: 'pd-tools' + (dir > 0 ? '' : ' end') + (cls ? ' ' + cls : '') }, fo);
          }
          var labelButton = function (parent, value, end) {   // its purpose, picked in the popup
            var b = html('button', { type: 'button', class: 'btn small pd-label-pick' + (value ? '' : ' muted'), 'aria-label': 'Purpose', 'data-wire-signal': w.id + (end ? ':' + end : '') }, parent);
            b.textContent = value || 'Label';
            b.addEventListener('click', function () {
              purposePicker(value, function (v) { post({ action: 'signal', wire: w.id, signal: v, end: end || 'from' }); });
            });
          };
          var gauge = html('input', { type: 'text', 'aria-label': 'Gauge', placeholder: 'AWG', list: 'pd-gauges', class: 'pd-gauge-input', 'data-wire-gauge': w.id }, spot(at.gauge, r.y, BOX - 4));
          gauge.value = w.gauge || '';
          gauge.addEventListener('change', function () { post({ action: 'gauge', wire: w.id, gauge: gauge.value }); });
          var nearLeft = dir > 0, nearFrom = nearLeft !== !!r.flip;   // (the end its tools are at: its own, or the other)
          labelButton(spot(at.purpose, r.y, BOX - 4), nearFrom ? w.signal : w.to_signal, nearFrom ? '' : 'to');
          if (!r.loop && !spliceOf(r, !nearLeft)) {   // at its other end: what it carries there (its mate, as the Signals
            var far = nearLeft ? r.bx - 6 : r.ax + 6, farFo = el('foreignObject', { x: nearLeft ? far - (BOX - 4) : far, y: r.y - 12, width: BOX - 4, height: 26 }, tools);
            var farBox = html('div', { class: 'pd-tools' + (nearLeft ? ' end' : '') }, farFo), farValue = nearFrom ? w.to_signal : w.signal;
            var fb = html('button', { type: 'button', class: 'btn small pd-label-pick' + (farValue ? '' : ' muted'), 'aria-label': 'Purpose at the other end',
                                     'data-wire-signal-far': w.id }, farBox);   // page has it, when it has none of its own)
            fb.textContent = farValue || (nearFrom ? w.to_label : '') || 'Label';
            fb.title = farValue ? '' : 'As the Signals page has it: what ' + (w.signal || 'its signal') + ' expects';
            fb.addEventListener('click', function () {
              purposePicker(farValue, function (v) { post({ action: 'signal', wire: w.id, signal: v, end: nearFrom ? 'to' : 'from' }); });
            });
          }
          if (r.loop) {   // a loopback coming back: its gauge, and a purpose of its own
            var tag0 = r.loop.edge + dir * 6;
            if (w.gauge) {
              var g = el('g', { class: 'pd-tag pd-gauge', 'data-tag-of': w.id }, over), t = text(g, tag0 + dir * (BOX - 4) / 2, r.yBack + 4, w.gauge, 'pd-tag-text');
              g.insertBefore(el('rect', { x: dir > 0 ? tag0 : tag0 - BOX + 4, y: r.yBack - 8, width: BOX - 4, height: 16, rx: 4 }), t);
            }
            labelButton(spot(tag0 + dir * BOX, r.yBack, BOX - 4), w.to_signal, 'to');
          }
          // over the twist: the group its set is in, the set it is in, and how the set's wires go together (or this wire
          // as the set's shield)
          var box = spot(at.set, r.y, 346);
          var pickGroup = html('input', { type: 'text', 'aria-label': 'Group', placeholder: 'Group', list: 'pd-groups', class: 'pd-group-input',
                                          'data-wire-group': w.id }, box);
          pickGroup.value = groupOf(r);
          pickGroup.addEventListener('change', function () { post({ action: 'group', wire: w.id, group: pickGroup.value }); });
          var pickSet = html('select', { 'aria-label': 'Set of ' + byId[r.a.end].designator + ':' + r.a.pin, 'data-wire': w.id }, box);
          var add = function (to, value, label) { var o = html('option', { value: value }, to); o.textContent = label; };
          add(pickSet, '', 'No set');
          byNumber.forEach(function (s) { if (!(s.rows[0] && s.rows[0].stub)) add(pickSet, s.name, s.name); });   // (just its number, in order)
          add(pickSet, 'new:Straight', '＋ New set');
          pickSet.value = w.set || '';
          pickSet.addEventListener('change', function () { post({ action: 'set', wire: w.id, set: pickSet.value }); });
          // how the set's wires go: straight or twisted (or this wire is the set's shield), and on its own whether the set
          // is shielded
          var kindNow = w.set ? sets[w.set].type : 'Straight', isShield = w.type === 'Shield';
          var pickType = html('select', { 'aria-label': 'Set type', 'data-wire-type': w.id, class: 'pd-type' }, box);
          [['Straight', 'Straight'], ['Twisted', 'Twisted'], ['Shield', 'Shield wire']].forEach(function (t) { add(pickType, t[0], t[1]); });
          pickType.value = isShield ? 'Shield' : twisted(kindNow) ? 'Twisted' : 'Straight';
          pickType.disabled = !w.set;
          var shieldBox = html('label', { class: 'pd-shielded' + (w.set ? '' : ' off'), title: 'Shielded' }, box);
          var pickShield = html('input', { type: 'checkbox', 'aria-label': 'Shielded', 'data-wire-shielded': w.id }, shieldBox);
          shieldBox.appendChild(document.createTextNode('Shielded'));
          pickShield.checked = shielded(kindNow);
          pickShield.disabled = !w.set || isShield;
          function kindPicked() {
            if (pickType.value === 'Shield') return 'Shield';
            var tw = pickType.value === 'Twisted';
            return pickShield.checked ? (tw ? 'Shielded twisted' : 'Shielded') : (tw ? 'Twisted' : 'Straight');
          }
          pickType.addEventListener('change', function () { post({ action: 'set_type', wire: w.id, type: kindPicked() }); });
          pickShield.addEventListener('change', function () { post({ action: 'set_type', wire: w.id, type: kindPicked() }); });
          var lead = [r.a, r.b].filter(goesOn)[0];   // a lead going on itself (not spliced)
          var rest = spot(at.rest, r.y, lead ? 166 : 130);
          var pickColour = WireColours.button(w.colour || '', function (v) { post({ action: 'colour', wire: w.id, colour: v }); },
                                              'Colour of ' + byId[r.a.end].designator + ':' + r.a.pin, rest);
          pickColour.classList.add('pd-colour');
          pickColour.setAttribute('data-wire-colour', w.id);
          if (lead) {   // the wire is the lead itself: its colour; or spliced to it (a wire of its own, a splice)
            pickColour.disabled = true;
            pickColour.title = 'The lead itself (' + byId[lead.end].designator + ':' + lead.pin + '): its colour';
            var splice = html('button', { type: 'button', class: 'btn small', 'data-lead-splice': lead.end + ':' + lead.pin,
                                          title: 'Splice a wire of its own to the lead ' + byId[lead.end].designator + ':' + lead.pin }, rest);
            splice.textContent = '⑂';
            splice.addEventListener('click', function () { post({ action: 'lead_splice', end: lead.end, pin: lead.pin, on: '1' }); });
          }
          var gone = html('button', { type: 'button', class: 'btn small', 'aria-label': 'Take the wire away' }, rest);
          gone.textContent = '✕';
          gone.addEventListener('click', function () { post({ action: 'delete', wire: w.id }); });
        });
        Object.keys(spliceAt).forEach(function (k) {   // a splice's own row: its gauge, purpose, colour (all its wires), or
          var sp = spliceAt[k], dir = sp.left ? 1 : -1, edge = sp.left ? x.left : x.right, w = sp.rows[0].w;   // all taken away
          if (sp.y === undefined) return;
          var ids = sp.rows.map(function (r) { return r.w.id; }).join(','), contactKey = sp.at.end + ':' + sp.at.pin;
          function spot(x0, y, width) {
            var fo = el('foreignObject', { x: dir > 0 ? x0 : x0 - width, y: y - 12, width: width, height: 26 }, tools);
            return html('div', { class: 'pd-tools' + (dir > 0 ? '' : ' end') }, fo);
          }
          var gauge = html('input', { type: 'text', 'aria-label': 'Gauge', placeholder: 'AWG', list: 'pd-gauges', class: 'pd-gauge-input', 'data-splice-gauge': sp.name },
                           spot(edge + dir * 6, sp.y, BOX - 4));
          gauge.value = w.gauge || '';
          gauge.addEventListener('change', function () { post({ action: 'gauge', wire: ids, gauge: gauge.value }); });
          var purpose = signal[contactKey] || (sp.left ? w.signal : w.to_signal || w.signal);
          var lb = html('button', { type: 'button', class: 'btn small pd-label-pick' + (purpose ? '' : ' muted'), 'aria-label': 'Purpose' },
                        spot(edge + dir * (6 + BOX), sp.y, BOX - 4));
          lb.textContent = purpose || 'Label';
          lb.addEventListener('click', function () {
            purposePicker(purpose, function (v) { post({ action: 'signal', wire: ids, signal: v, contact: contactKey }); });
          });
          // past its symbol: its group, its set (splices' sets), how that set's stretches go together; its colour, ✕
          var sw = sp.row.w, mine = sw.set ? sets[sw.set] : null, where = { end: sp.at.end, pin: sp.at.pin };
          var box = spot(edge + dir * (6 + 2 * BOX + 10), sp.y, 346), add = function (to, value, label) {   // (before it)
            var o = html('option', { value: value }, to); o.textContent = label;
          };
          var pickGroup = html('input', { type: 'text', 'aria-label': 'Group', placeholder: 'Group', list: 'pd-groups', class: 'pd-group-input' }, box);
          pickGroup.value = groupOf(sp.row);
          pickGroup.addEventListener('change', function () { post(Object.assign({ action: 'splice_group', group: pickGroup.value }, where)); });
          var pickSet = html('select', { 'aria-label': 'Set of ' + sp.name.replace('S', 'Splice '), 'data-splice-set': sp.name }, box);
          add(pickSet, '', 'No set');
          byNumber.forEach(function (st) { if (st.rows[0] && st.rows[0].stub) add(pickSet, st.label, st.label); });
          add(pickSet, 'new:', '＋ New set');
          pickSet.value = mine ? mine.label : '';
          pickSet.addEventListener('change', function () { post(Object.assign({ action: 'splice_set', set: pickSet.value }, where)); });
          var pickType = html('select', { 'aria-label': 'Set type', class: 'pd-type' }, box);
          [['Straight', 'Straight'], ['Twisted', 'Twisted']].forEach(function (t) { add(pickType, t[0], t[1]); });
          pickType.value = mine && twisted(mine.type) ? 'Twisted' : 'Straight';
          pickType.disabled = !mine;
          var shieldBox = html('label', { class: 'pd-shielded' + (mine ? '' : ' off'), title: 'Shielded' }, box);
          var pickShield = html('input', { type: 'checkbox', 'aria-label': 'Shielded' }, shieldBox);
          shieldBox.appendChild(document.createTextNode('Shielded'));
          pickShield.checked = !!mine && shielded(mine.type);
          pickShield.disabled = !mine;
          function stretchKind() {
            var tw = pickType.value === 'Twisted';
            return pickShield.checked ? (tw ? 'Shielded twisted' : 'Shielded') : (tw ? 'Twisted' : 'Straight');
          }
          pickType.addEventListener('change', function () { post(Object.assign({ action: 'splice_type', type: stretchKind() }, where)); });
          pickShield.addEventListener('change', function () { post(Object.assign({ action: 'splice_type', type: stretchKind() }, where)); });
          var unsplice = sp.rows.length === 1;   // a lead spliced to its one wire: unspliced, the lead goes on itself
          var rest = spot(edge + dir * (6 + 2 * BOX + 10 + 350), sp.y, unsplice ? 166 : 130);
          var pickColour = WireColours.button(sp.rows[0].w.colour || '', function (v) { post({ action: 'colour', wire: ids, colour: v }); },
                                              'Colour of the wires of ' + sp.name.replace('S', 'Splice '), rest);   // (its wires': the
          pickColour.classList.add('pd-colour');   // stretch is the lead's)
          if (unsplice) {
            var lone = html('button', { type: 'button', class: 'btn small on', 'data-lead-unsplice': contactKey,
                                        title: 'Not spliced: the lead itself goes on to where its wire goes' }, rest);
            lone.textContent = '⑂';
            lone.addEventListener('click', function () { post({ action: 'lead_splice', end: sp.at.end, pin: sp.at.pin, on: '0' }); });
          }
          var gone = html('button', { type: 'button', class: 'btn small', 'aria-label': 'Take the splice\'s wires away' }, rest);
          gone.textContent = '✕';
          gone.addEventListener('click', function () {
            if (confirm('Take the ' + sp.rows.length + ' wires of ' + sp.name.replace('S', 'Splice ') + ' away?')) post({ action: 'delete', wire: ids });
          });
        });
      } else {   // a group: its rows outlined, its name on top (it is picked there); where each set's wires run: picks the set
        groupOrder.forEach(function (g) {
          var ys = [];
          g.rows.forEach(function (r) { if (r.y !== undefined) ys.push(r.y); if (r.yBack !== undefined) ys.push(r.yBack); });
          ys.sort(function (a, b) { return a - b; });
          var parts = [];
          ys.forEach(function (v) { var last = parts[parts.length - 1]; if (last && v - last[last.length - 1] <= ROW + SHIELDED + 1) last.push(v); else parts.push([v]); });
          parts.forEach(function (part) {
            var top = part[0] - ROW / 2 - NAMED + 6, low = part[part.length - 1] + ROW / 2 - 3;   // (its name over the room kept)
            el('rect', { x: x.left + 6, y: top, width: x.right - x.left - 12, height: low - top, rx: 10, class: 'pd-group', 'data-set': 'group:' + g.name }, under);
            var len = (data.groups || {})[g.name] || {};
            var tagG = el('g', { class: 'pd-tag pd-group-tag', 'data-set': 'group:' + g.name }, tools);   // over the areas: its click is its own
            var name = g.name + (len.length ? ' · ' + len.length + ' mm' : '') + (len.bundled ? ' · bundled ' + len.bundled + ' mm' : '');
            var t = text(tagG, mid, top + 4.5, name, 'pd-tag-text'), long = 0;
            try { long = t.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
            var w = Math.max((long || name.length * 7.4) + 16, 34);
            tagG.insertBefore(el('rect', { x: mid - w / 2, y: top - 9, width: w, height: 18, rx: 9 }), t);
            el('title', {}, tagG).textContent = name;
            tagG.addEventListener('click', function () { show('group:' + g.name); });
          });
        });
        setOrder.forEach(function (s) {
          var ys = [];
          s.rows.forEach(function (r) { if (r.y !== undefined) ys.push(r.y); if (r.yBack !== undefined) ys.push(r.yBack); });
          if (!ys.length) return;
          var top = Math.min.apply(null, ys) - ROW / 2, low = Math.max.apply(null, ys) + ROW / 2;
          var area = el('rect', { x: x.left + 2, y: top, width: x.right - x.left - 4, height: low - top, rx: 8, class: 'pd-area', 'data-set': s.name }, areas);
          el('title', {}, area).textContent = (s.group ? s.group + ' · set ' : 'Set ') + (s.label || s.name) + ' · ' + s.type.toLowerCase();
          area.addEventListener('click', function () { show(s.name); });
        });
        rows.forEach(function (r) {   // a wire in no set: picked on its own
          if (r.w.set || r.y === undefined || r.stub) return;   // (a splice's stretch: picked by its contact)
          var key = 'wire:' + r.w.id;
          var area = el('rect', { x: x.left + 2, y: r.y - ROW / 2, width: x.right - x.left - 4, height: (r.yBack || r.y) - r.y + ROW, rx: 8, class: 'pd-area', 'data-set': key }, areas);
          el('title', {}, area).textContent = byId[r.a.end].designator + ':' + r.a.pin + ' → ' + byId[r.b.end].designator + ':' + r.b.pin +
            (r.w.signal ? ' · ' + r.w.signal : '');
          area.addEventListener('click', function () { show(key); });
        });
      }

      // the contacts, by the wires and on the faces, in the colour of their wire (a splice: its first wire's)
      var tinted = {};
      rows.forEach(function (r) {
        if (!r.w.colour) return;
        var c = colourOf(r.w), text = WireColours.light(r.w.colour) ? '#1f2937' : '#fff';
        [[r.w.from, r.w.from_pin], [r.w.to, r.w.to_pin]].forEach(function (p) {
          var key = p[0] + ':' + p[1];
          if (!p[1] || tinted[key]) return;
          tinted[key] = true;
          (lit[key] || []).forEach(function (n) {
            if (n.classList.contains('pd-splice') || n.classList.contains('pd-many')) return;   // (several colours)
            n.classList.add('wired');
            n.style.setProperty('--wire', c);
            n.style.setProperty('--wire-text', text);
            n.classList.toggle('striped', WireColours.parts(r.w.colour).length > 1);
          });
        });
      });

      data.ends.forEach(function (e) {   // a pigtail's contacts: each in its lead's colour; one neither spliced nor wired ringed
        Object.keys(e.face.leads || {}).forEach(function (pin) {
          var lc = e.face.leads[pin], c = WireColours.paint(svg, lc), key = e.id + ':' + pin;
          (lit[key] || []).forEach(function (n) {
            if (n.classList.contains('pd-many')) return;
            n.classList.add('wired', 'lead');
            n.classList.remove('empty');   // (a lead is there, wired or not)
            n.classList.toggle('loose', !Object.prototype.hasOwnProperty.call(signal, key));
            if (c) { n.style.setProperty('--wire', c); n.style.setProperty('--wire-text', WireColours.light(lc) ? '#1f2937' : '#fff'); }
            n.classList.toggle('striped', WireColours.parts(lc).length > 1);
            var t = n.querySelector('title');
            if (t && t.textContent.indexOf(' lead') === -1) {
              t.textContent += ' · ' + e.face.leads[pin] + ' lead' + (Object.prototype.hasOwnProperty.call(signal, key) ? '' : ': neither spliced nor wired');
            }
          });
        });
      });

      var tall = Math.max(y - 50, 120);
      svg.setAttribute('viewBox', '0 0 ' + width + ' ' + tall);
      var box0 = getComputedStyle(svg.parentNode), room0 = (svg.parentNode.clientWidth - parseFloat(box0.paddingLeft || 0)
                                                            - parseFloat(box0.paddingRight || 0)) || width;
      var k = width > room0 ? room0 / width : 1;   // never wider than the page: drawn smaller
      svg.style.width = (width * k) + 'px';
      svg.style.height = (tall * k) + 'px';

      function show(set) {   // light up one set (or none)
        state.picked = state.picked === set ? null : set;
        bar.querySelectorAll('[data-set]').forEach(function (b) { b.classList.toggle('on', b.dataset.set === state.picked); });
        svg.classList.toggle('picking', state.picked !== null);
        svg.querySelectorAll('.lit').forEach(function (n) { n.classList.remove('lit'); });
        if (state.picked === null) { told([]); return; }
        var group = state.picked.indexOf('group:') === 0 ? state.picked.slice(6) : null;
        var pin = null;   // a contact picked: the wires on it
        if (state.picked.indexOf('pin:') === 0) {
          var rest = state.picked.slice(4), cut = rest.indexOf(':');
          pin = { end: rest.slice(0, cut), pin: rest.slice(cut + 1) };
        }
        var onPin = function (w) {
          return (String(w.from) === pin.end && w.from_pin === pin.pin) || (String(w.to) === pin.end && w.to_pin === pin.pin);
        };
        var inGroup = function (key) { return group !== null && (key === state.picked || (sets[key] && sets[key].group === group)); };
        svg.querySelectorAll('[data-set]').forEach(function (n) { if (n.dataset.set === state.picked || inGroup(n.dataset.set)) n.classList.add('lit'); });
        var atWire = {}, atStub = {};   // the contacts of the wires lit, of the splices' own rows lit
        lines.forEach(function (d) {
          var mine = pin !== null ? onPin(d.w) : group !== null ? (d.w.set ? sets[d.w.set].group : d.w.group) === group
            : (d.w.set || 'wire:' + d.w.id) === state.picked;
          if (!mine) return;
          d.g.classList.add('lit');
          [[d.w.from, d.w.from_pin], [d.w.to, d.w.to_pin]].forEach(function (p) {
            (lit[p[0] + ':' + p[1]] || []).forEach(function (n) { n.classList.add('lit'); });
            if (p[1]) (String(d.w.id).indexOf('splice-') === 0 ? atStub : atWire)[p[0] + ':' + p[1]] = true;
          });
        });
        // a splice a wire lit is in: all of it lit, its own row and every wire of it (one wire, cut at the splice)
        var touched = {};
        Object.keys(atWire).concat(Object.keys(atStub)).forEach(function (k) { if (splicedAt[k]) touched[k] = true; });
        lines.forEach(function (d) {
          if (d.g.classList.contains('lit')) return;
          var stub = String(d.w.id).indexOf('splice-') === 0;
          var keys = stub ? [d.w.from + ':' + d.w.from_pin] : [d.w.from + ':' + d.w.from_pin, d.w.to + ':' + d.w.to_pin];
          if (!keys.some(function (k) { return touched[k]; })) return;
          d.g.classList.add('lit');
          keys.forEach(function (k) { (lit[k] || []).forEach(function (n) { n.classList.add('lit'); }); });
        });
        var seen = {}, picked = [];   // the wires lit (each once; not a splice's own row): told, for their details
        lines.forEach(function (d) {
          if (!d.g.classList.contains('lit') || String(d.w.id).indexOf('splice-') === 0 || seen[d.w.id]) return;
          seen[d.w.id] = true;
          picked.push(data.wires.find(function (w) { return w.id === d.w.id; }) || d.w);
        });
        var splices = Object.keys(spliceAt).map(function (k) { return spliceAt[k]; })   // and the splices they are in
          .filter(function (sp) { return touched[sp.at.end + ':' + sp.at.pin]; })
          .map(function (sp) { return { name: sp.name, end: sp.at.end, pin: sp.at.pin, w: sp.row.w, count: sp.rows.length }; });
        told(picked, splices);
      }
      function told(wires, splices) {   // what is picked, to whoever shows its details (the harness page's Wire card)
        root.dispatchEvent(new CustomEvent('pinout-picked', { bubbles: true, detail: {
          wires: wires, splices: splices || [], data: data, spliced: Object.keys(splicedAt), leadAt: leadAt } }));
      }
      (function () {   // what is wrong: its wires and connectors outlined red, what is wrong said on them
        var bad = data.problems || {};
        Object.keys(bad.wires || {}).forEach(function (id) {
          svg.querySelectorAll('.pd-wire[data-wire="' + id + '"]').forEach(function (g) {
            g.classList.add('pd-bad');
            el('title', {}, g).textContent = bad.wires[id].join('\n');
          });
        });
        Object.keys(bad.ends || {}).forEach(function (id) {
          var e = data.ends.find(function (x) { return String(x.id) === id; });
          if (!e) return;
          svg.querySelectorAll('.pd-name-box[data-connector="' + e.designator + '"]').forEach(function (box) {
            box.classList.add('pd-bad');
            el('title', {}, box).textContent = bad.ends[id].join('\n');
          });
        });
      })();
      var picked = state.picked;
      state.picked = null;
      svg.classList.remove('picking');
      if (picked !== null && (sets[picked] || groups0[String(picked).slice(6)]) && !editing) show(picked);
      else told([]);

      html('span', { class: 'spacer' }, bar);
      var modes = html('span', { class: 'segmented' }, bar);
      var mode = editing ? 'edit' : 'view';
      [['View', 'view'], ['Edit', 'edit']].forEach(function (m) {
        var b = html('button', { type: 'button', class: 'btn small' + (mode === m[1] ? ' on' : ''), 'data-mode': m[1] }, modes);
        b.textContent = m[0];
        b.addEventListener('click', function () {
          if (mode === m[1]) return;
          if (m[1] === 'view' && state.changed) { window.location.reload(); return; }   // the tables below show the changes too
          state.editing = m[1] === 'edit';
          state.from = null;
          render();
        });
      });
    }
    render();
    var later;
    window.addEventListener('resize', function () {   // the width there is changed: drawn again to fill it
      clearTimeout(later);
      later = setTimeout(function () { if (svg.parentNode.clientWidth !== state.width) render(); }, 150);
    });
    return { update: function (d) { state.data = d; render(); } };   // (changed elsewhere: the Bundle tab)
  }

  // One connector's face on its own (a device's connector, a family's): as you look at it, each pin with its signal on
  // hover; ``onPin(number, on)`` when the pointer comes onto or leaves one.
  function drawFace(svg, end, onPin) {
    var f = face(end, true), pad = 4;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute('viewBox', '0 0 ' + (f.w + 2 * pad) + ' ' + (f.h + 2 * pad));
    svg.setAttribute('width', f.w + 2 * pad);
    svg.setAttribute('height', f.h + 2 * pad);
    function at(x, y) { return [x + pad, y + pad]; }
    outline(svg, f, pad, pad);
    var signal = {};
    end.pins.forEach(function (p) { signal[p[0]] = p[1]; });
    f.at.forEach(function (p) {
      var xy = at(p[1], p[2]), g = el('g', { class: 'pd-pin' + (p[0] in signal ? '' : ' empty'), 'data-pin': p[0] }, svg);
      el('title', {}, g).textContent = p[0] + (signal[p[0]] ? ' ' + signal[p[0]] : '');
      el('circle', { cx: xy[0], cy: xy[1], r: radius(f, p[0]) }, g);
      text(g, xy[0], xy[1] + 4, p[0], 'pd-num');
      if (onPin) {
        g.addEventListener('mouseenter', function () { onPin(p[0], true); });
        g.addEventListener('mouseleave', function () { onPin(p[0], false); });
      }
    });
  }

  // The lengths: each connector on its side, its branch (its length) to the bundle, the bundle across (its length);
  // two connectors: one line between them, the length. ``onSet(end id or null, mm)``: a length clicked to change (editing).
  function drawLengths(svg, data, onSet) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var ends = data.ends || [], bundle = data.bundle || {}, sides = { left: [], right: [] };
    ends.forEach(function (e, i) { sides[e.side === 'right' || (!e.side && i > 0) ? 'right' : 'left'].push(e); });
    if (ends.length < 2) { svg.style.display = 'none'; return; }
    svg.style.display = '';
    var W = Math.max(svg.parentNode.clientWidth - 20, 420), ROWH = 26, rows = Math.max(sides.left.length, sides.right.length);
    var H = rows * ROWH + 26, mid = H / 2 + 4, two = ends.length === 2, BOXW = 70;
    var xa = two ? BOXW + 20 : W * 0.32, xb = two ? W - BOXW - 20 : W * 0.68;
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    svg.setAttribute('height', H);
    function label(x, y, value, what, end) {
      var g = el('g', { class: 'len-tag' + (value ? '' : ' empty'), 'data-length': end === null ? 'bundle' : end }, svg);
      var t = text(g, x, y + 4, (what ? what + ' ' : '') + (value ? value + ' mm' : '— mm'), 'len-text'), w = 0;
      try { w = t.getComputedTextLength(); } catch (err) { /* not drawn yet */ }
      w = (w || 60) + 12;
      g.insertBefore(el('rect', { x: x - w / 2, y: y - 9, width: w, height: 18, rx: 9 }), t);
      el('title', {}, g).textContent = (end === null ? (two ? 'The length between the two' : 'The bundle: how long its wires run together')
                                       : 'This connector\'s branch: from the bundle to it') + (onSet ? ' (Edit: click to change)' : '');
      g.addEventListener('click', function () {
        if (!onSet || !document.querySelector('.pinout-drawing.editing')) return;   // (editing only)
        var v = window.prompt((end === null ? (two ? 'Length between them' : 'Bundle length') : 'Branch length') + ' (mm)', value || '');
        if (v !== null) onSet(end, v.trim());
      });
    }
    ['left', 'right'].forEach(function (on) {
      var L = on === 'left', list = sides[on], top = mid - (list.length - 1) * ROWH / 2;
      list.forEach(function (e, i) {
        var y = top + i * ROWH, bx = L ? 6 : W - 6 - BOXW;
        el('rect', { x: bx, y: y - 10, width: BOXW, height: 20, rx: 4, class: 'len-box' }, svg);
        text(svg, bx + BOXW / 2, y + 4, e.designator, 'len-name');
        if (two) return;
        var x0 = L ? bx + BOXW : bx, x1 = L ? xa : xb;
        el('path', { d: 'M' + x0 + ',' + y + ' C' + (x0 + x1) / 2 + ',' + y + ' ' + (x0 + x1) / 2 + ',' + mid + ' ' + x1 + ',' + mid, class: 'len-branch' }, svg);
        label((x0 + x1) / 2, y, e.reach, '', e.id);
      });
    });
    el('line', { x1: xa, y1: mid, x2: xb, y2: mid, class: two ? 'len-branch' : 'len-bundle' }, svg);
    label((xa + xb) / 2, mid, bundle.trunk, two ? '' : 'bundle', null);
  }

  window.Pinout = { mount: mount, face: drawFace, lengths: drawLengths };
})();
