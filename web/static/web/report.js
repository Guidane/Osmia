/* The header's 💬: a popup to send a bug, something for the administrators, or an improvement. The person writes only
   what happened (or what they would like); the page comes with it by itself: its address and title, the tab or section
   open (#…), the screen and window size, what is picked on it, and what last went wrong on the page. */
(function () {
  'use strict';
  var box = document.querySelector('[data-report]'), open = document.querySelector('[data-report-open]');
  if (!box || !open) return;
  var form = box.querySelector('[data-report-form]'), text = box.querySelector('[data-report-text]');
  var said = box.querySelector('[data-report-said]'), send = box.querySelector('[data-report-send]');
  var HINTS = { bug: 'What happened, and what you did just before it.', notice: 'What the administrators should know.',
                idea: 'What you would like, and what it would help with.' };

  function page() { return location.pathname + location.search + location.hash; }
  function about() {   // what the page is showing now
    var on = [];
    document.querySelectorAll('.browser-tree a.on, .tabs a.on, tr.on, tr.picked').forEach(function (e) {
      var t = (e.textContent || '').replace(/\s+/g, ' ').trim();
      if (t && on.indexOf(t) < 0) on.push(t.slice(0, 80));
    });
    var head = document.querySelector('.page-head h1, main h1, h1');
    return { heading: head ? head.textContent.replace(/\s+/g, ' ').trim().slice(0, 200) : '',
             screen: screen.width + '×' + screen.height, window: innerWidth + '×' + innerHeight,
             theme: document.documentElement.dataset.theme || '', picked: on.slice(0, 6),
             errors: (window.OSMIA_ERRORS || []).slice(), at: new Date().toString() };
  }
  function kind() { return (form.querySelector('[name=kind]:checked') || {}).value || 'bug'; }

  open.addEventListener('click', function () {
    box.querySelector('[data-report-page]').textContent = document.title.replace(/ · Osmia$/, '') + ', ' + page();
    said.hidden = true;
    send.disabled = false;
    box.showModal();
    text.focus();
  });
  box.querySelectorAll('[data-report-close]').forEach(function (b) { b.addEventListener('click', function () { box.close(); }); });
  box.addEventListener('click', function (e) { if (e.target === box) box.close(); });   // (outside the form)
  form.querySelectorAll('[name=kind]').forEach(function (r) {
    r.addEventListener('change', function () { text.placeholder = HINTS[kind()]; });
  });
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!text.value.trim()) { text.focus(); return; }
    var body = new FormData();
    body.append('kind', kind());
    body.append('text', text.value);
    body.append('page', page());
    body.append('title', document.title.replace(/ · Osmia$/, ''));
    body.append('about', JSON.stringify(about()));
    send.disabled = true;
    fetch(form.action, { method: 'POST', body: body, headers: { 'X-CSRFToken': window.OSMIA_CSRF, 'X-Requested-With': 'fetch' } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (r) {
        said.hidden = false;
        if (!r.ok) { said.className = 'small report-said bad'; said.textContent = r.d.error || 'It could not be sent.'; send.disabled = false; return; }
        said.className = 'small report-said ok';
        said.textContent = 'Sent, thank you. The administrators have it.';
        text.value = '';
        setTimeout(function () { box.close(); }, 1200);
      })
      .catch(function () { said.hidden = false; said.className = 'small report-said bad'; said.textContent = 'It could not be sent: try again.'; send.disabled = false; });
  });
})();
