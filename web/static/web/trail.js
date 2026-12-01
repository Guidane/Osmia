/* The way here (this tab's pages, in sessionStorage) and the page's "← …" link at its top going back along it: to the
   page you came from, named so ("← CTRL-100 · Rack controller"), not always to the list. An editing screen (one that
   names the page it belongs to: osmia-leave-to) is not kept on the way; going back drops the page left. */
(function () {
  'use strict';
  var KEY = 'osmia-trail', MOST = 30;
  var here = location.pathname + location.search + location.hash;
  var title = document.title.replace(/ · Osmia$/, '');
  var editing = (document.querySelector('meta[name="osmia-leave-to"]') || {}).content;
  var trail = [];
  try { trail = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) { trail = []; }
  function same(a, b) { return a.split('#')[0] === b.split('#')[0]; }   // (another tab of one page: the same page)

  if (!editing) {
    var at = -1;
    for (var i = trail.length - 1; i >= 0; i--) { if (same(trail[i].url, here)) { at = i; break; } }
    if (at >= 0) trail = trail.slice(0, at);   // been here before: back to it (what came after it dropped)
    trail.push({ url: here, title: title });
    trail = trail.slice(-MOST);
    try { sessionStorage.setItem(KEY, JSON.stringify(trail)); } catch (e) { /* private window */ }
  }

  var before = trail.length > 1 ? trail[trail.length - 2] : null;
  if (editing || !before) return;
  var back = Array.prototype.slice.call(document.querySelectorAll('.content a')).filter(function (a) {
    return /^\s*←/.test(a.textContent);
  })[0];
  if (!back) return;
  back.href = before.url;
  back.textContent = '← ' + before.title;
  back.title = 'Back to ' + before.title;
  back.setAttribute('data-trail-back', '');
})();
