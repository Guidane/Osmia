/* The signal (purpose) popup: what a wire or a pin carries (PWR, GND, TX+, CAN_H, …), picked from the tree of signals
   (harnesses.purposes: Power, Ground, Communication › CAN, …), found by typing; or anything typed, used as it is.
   Purposes.pick(tree, current, onPick): the harness drawing's and a device connector's pins use the same. */
(function () {
  'use strict';
  function html(tag, attrs, parent) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }

  function pick(nodes, current, onPick) {
    var dialog = document.querySelector('dialog.purpose-finder');
    if (!dialog) {
      dialog = html('dialog', { class: 'finder purpose-finder', 'aria-label': 'Signal' }, document.body);
      dialog.innerHTML = '<div class="finder-head"><h3>Signal</h3><input type="search" data-purpose-q aria-label="Signal" autocomplete="off">' +
        '<button type="button" class="btn small primary" data-purpose-use>Use</button><button type="button" class="btn small" data-purpose-clear>Clear</button>' +
        '<span class="spacer"></span><button type="button" class="btn small ghost" data-purpose-close title="Close">✕</button></div>' +
        '<div class="finder-body"><nav class="finder-tree" data-purpose-tree aria-label="Kinds"></nav><div class="purpose-list" data-purpose-list></div></div>';
      dialog.querySelector('[data-purpose-close]').addEventListener('click', function () { dialog.close(); });
    }
    var q = dialog.querySelector('[data-purpose-q]'), nav = dialog.querySelector('[data-purpose-tree]'), list = dialog.querySelector('[data-purpose-list]');
    var node = null;
    nodes = nodes || [];
    function done(value) { dialog.close(); onPick(value); }
    function show() {
      var find = q.value.trim().toLowerCase();
      list.innerHTML = '';
      var groups = node ? node.groups : [].concat.apply([], nodes.filter(function (n) { return n.depth === 0; }).map(function (n) { return n.groups; }));
      groups.forEach(function (g) {
        var items = g[1].filter(function (v) { return !find || v.toLowerCase().indexOf(find) !== -1; });
        if (!items.length) return;
        var h = html('h5', {}, list);
        h.textContent = g[0];
        var row = html('div', { class: 'purpose-items' }, list);
        items.forEach(function (v) {
          var b = html('button', { type: 'button', class: 'btn small' + (v === current ? ' primary' : ''), 'data-purpose': v }, row);
          b.textContent = v;
          b.addEventListener('click', function () { done(v); });
        });
      });
      nav.querySelectorAll('button').forEach(function (b, i) { b.classList.toggle('on', i === 0 ? !node : nodes[i - 1] === node); });
    }
    nav.innerHTML = '';
    [{ name: 'All', depth: -1 }].concat(nodes).forEach(function (n, i) {
      var b = html('button', { type: 'button' }, nav);
      b.textContent = n.name;
      b.style.paddingLeft = (1.5 + n.depth) + 'em';
      b.addEventListener('click', function () { node = i === 0 ? null : n; show(); });
    });
    q.oninput = show;
    q.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); done(q.value.trim()); } };
    dialog.querySelector('[data-purpose-use]').onclick = function () { done(q.value.trim()); };
    dialog.querySelector('[data-purpose-clear]').onclick = function () { done(''); };
    q.value = '';
    show();
    q.value = current || '';
    dialog.showModal();
    q.select();
  }

  window.Purposes = { pick: pick };
})();
