/* Wire colours (harnesses.models.wire_colour): a base colour, maybe with one or two stripes winding round it ("white/red",
   "white/blue/red"). Shown as a swatch (css: the stripes slanting across), in a drawing (paint: a striped pattern in the
   SVG's own defs, so the stripes wind round the wire whichever way it runs), and picked in a popup of three columns:
   the base colour, a stripe, a second stripe. */
window.WireColours = (function () {
  'use strict';
  // (each far enough from the others to tell apart in a thin stripe: red deep, orange towards yellow, brown dark)
  var HEX = { black: '#1f2937', brown: '#7c3f12', red: '#d91c1c', orange: '#ff9a1f', yellow: '#fde047', green: '#16a34a',
              blue: '#2563eb', violet: '#8b5cf6', grey: '#9ca3af', white: '#f3f4f6', pink: '#f9a8d4', turquoise: '#2dd4bf' };
  var CODE = { black: 'BK', brown: 'BN', red: 'RD', orange: 'OG', yellow: 'YE', green: 'GN', blue: 'BU', violet: 'VT', grey: 'GY',
               white: 'WH', pink: 'PK', turquoise: 'TQ' };   // (IEC 60757: on wires and in drawings)
  var EDGE = 'rgba(17, 24, 39, .55)';   // a thin dark edge round each stripe
  var BASE = Object.keys(HEX), SVG = 'http://www.w3.org/2000/svg';

  function parts(colour) { return String(colour || '').split('/').filter(function (p) { return HEX[p]; }); }
  function hex(colour) { var p = parts(colour); return p.length ? HEX[p[0]] : ''; }   // its base colour
  function light(colour) {   // dark text on it
    var n = parseInt((hex(colour) || '#000000').slice(1), 16);
    return 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 150;
  }
  function short(colour) { return parts(colour).map(function (p) { return CODE[p]; }).join('/'); }   // "GN/BN/OG"
  function css(colour) {   // a background: the base colour, its stripes slanting across (each edged dark, to tell apart)
    var p = parts(colour);
    if (!p.length) return 'transparent';
    if (p.length === 1) return HEX[p[0]];
    var b = HEX[p[0]], s1 = HEX[p[1]], s2 = p[2] ? HEX[p[2]] : s1, e = EDGE;
    return 'repeating-linear-gradient(-55deg, ' + b + ' 0 7px, ' + e + ' 7px 8px, ' + s1 + ' 8px 13px, ' + e + ' 13px 14px, ' +
           b + ' 14px 21px, ' + e + ' 21px 22px, ' + s2 + ' 22px 27px, ' + e + ' 27px 28px)';
  }
  function paint(svg, colour) {   // a fill or stroke in ``svg``: the colour, or its stripes (a pattern kept in its defs)
    var p = parts(colour);
    if (p.length < 2) return p.length ? HEX[p[0]] : '';
    var id = 'wc-' + p.join('-');
    if (!svg.querySelector('#' + id)) {
      var defs = svg.querySelector('defs.wire-colours');
      if (!defs) { defs = document.createElementNS(SVG, 'defs'); defs.setAttribute('class', 'wire-colours'); svg.insertBefore(defs, svg.firstChild); }
      var two = p.length === 3, w = two ? 24 : 12;   // (a stripe 5 wide, every 12, edged dark)
      var pat = document.createElementNS(SVG, 'pattern');
      [['id', id], ['patternUnits', 'userSpaceOnUse'], ['width', w], ['height', 10], ['patternTransform', 'rotate(35)']]
        .forEach(function (a) { pat.setAttribute(a[0], a[1]); });
      var add = function (x, width, fill) {
        var r = document.createElementNS(SVG, 'rect');
        [['x', x], ['y', 0], ['width', width], ['height', 10], ['fill', fill]].forEach(function (a) { r.setAttribute(a[0], a[1]); });
        pat.appendChild(r);
      };
      add(0, w, HEX[p[0]]);
      (two ? [[6, p[1]], [18, p[2]]] : [[6, p[1]]]).forEach(function (st) {
        add(st[0] - 0.8, 6.6, EDGE);
        add(st[0], 5, HEX[st[1]]);
      });
      defs.appendChild(pat);
    }
    return 'url(#' + id + ')';
  }

  function dress(node, colour) {   // ``node`` in the colour itself (its word on it, dark or light to read)
    if (!parts(colour).length) return node;
    node.classList.add('wc-dressed');
    node.style.background = css(colour);
    node.style.color = light(colour) ? '#1f2937' : '#fff';
    return node;
  }

  function swatch(colour, cls) {   // a small round swatch (HTML)
    var s = document.createElement('span');
    s.className = 'wc-swatch' + (cls ? ' ' + cls : '') + (parts(colour).length ? '' : ' none');
    s.style.background = css(colour);
    return s;
  }

  var dialog = null;
  function pick(current, onPick, title) {   // the popup: base, stripe, second stripe; Use, No colour, Cancel
    if (!dialog) {
      dialog = document.createElement('dialog');
      dialog.className = 'wc-picker';
      dialog.innerHTML = '<div class="wc-head"><b data-wc-title></b><span class="wc-now" data-wc-now></span></div>' +
        '<div class="wc-columns"><div><h4>Base</h4><div data-wc-col="0"></div></div><div><h4>Stripe</h4><div data-wc-col="1"></div></div>' +
        '<div><h4>2nd stripe</h4><div data-wc-col="2"></div></div></div>' +
        '<div class="wc-actions"><button type="button" class="btn small ghost" data-wc-clear>No colour</button><span class="spacer"></span>' +
        '<button type="button" class="btn small" data-wc-cancel>Cancel</button> <button type="button" class="btn small primary" data-wc-use>Use</button></div>';
      document.body.appendChild(dialog);
      dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });   // (outside it)
    }
    var chosen = parts(current).concat([null, null, null]).slice(0, 3);
    if (!chosen[0]) chosen = ['black', null, null];
    dialog.querySelector('[data-wc-title]').textContent = title || 'Colour';
    function show() {
      var now = dialog.querySelector('[data-wc-now]'), name = chosen.filter(Boolean).join('/');
      var word = document.createElement('span');
      word.className = 'wc-word';
      word.textContent = name;
      now.replaceChildren(dress(word, name));
      [0, 1, 2].forEach(function (col) {
        var box = dialog.querySelector('[data-wc-col="' + col + '"]');
        box.replaceChildren();
        (col ? [null] : []).concat(BASE).forEach(function (c) {
          var taken = c && chosen.indexOf(c) !== -1 && chosen[col] !== c;   // (a colour once)
          var b = document.createElement('button');
          b.type = 'button';
          b.className = 'wc-choice' + (chosen[col] === c ? ' on' : '');
          b.disabled = taken || (col === 2 && !chosen[1]);
          b.setAttribute('data-wc', (c || 'none'));
          b.appendChild(document.createTextNode(c || 'none'));
          if (c) dress(b, c);
          b.addEventListener('click', function () {
            chosen[col] = c;
            if (col === 1 && !c) chosen[2] = null;
            show();
          });
          box.appendChild(b);
        });
      });
    }
    show();
    function done(value) { dialog.close(); onPick(value); }
    dialog.querySelector('[data-wc-use]').onclick = function () { done(chosen.filter(Boolean).join('/')); };
    dialog.querySelector('[data-wc-clear]').onclick = function () { done(''); };
    dialog.querySelector('[data-wc-cancel]').onclick = function () { dialog.close(); };
    dialog.showModal();
  }

  function button(current, onPick, title, parent) {   // a button showing the colour, the popup when clicked
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'btn small wc-button';
    b.setAttribute('aria-label', title || 'Colour');
    b.textContent = current && current.length > 12 ? short(current) : current || 'colour';   // (too long: GN/BN/OG)
    b.title = current || '';
    if (!current) b.classList.add('muted');
    else dress(b, current);
    b.addEventListener('click', function () { pick(current, onPick, title); });
    if (parent) parent.appendChild(b);
    return b;
  }

  function tint(root) {   // each swatch on the page (.wire-colour[data-colour]) in its colour, stripes and all
    (root || document).querySelectorAll('.wire-colour[data-colour]').forEach(function (s) { s.style.background = css(s.dataset.colour); });
  }
  document.addEventListener('DOMContentLoaded', function () { tint(); });
  document.addEventListener('brief', function () { tint(); });   // (the details of a row picked, drawn again)

  return { HEX: HEX, BASE: BASE, short: short, tint: tint, dress: dress, parts: parts, hex: hex, light: light, css: css, paint: paint, swatch: swatch, pick: pick, button: button };
})();
