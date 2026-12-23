"""The website's own pages: the first run, Home and notifications."""
from django.contrib import messages
from django.contrib.auth import get_user_model, login, password_validation
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import Notification


def setup(request):
    """The first run: make the administrator account."""
    User = get_user_model()
    if User.objects.filter(is_superuser=True).exists():
        return redirect('web:home')
    errors, values = [], {}
    if request.method == 'POST':
        values = request.POST
        username = values.get('username', '').strip()
        p1, p2 = values.get('password1', ''), values.get('password2', '')
        if not username:
            errors.append('Choose a user name.')
        if p1 != p2:
            errors.append('The two passwords are not the same.')
        candidate = User(username=username, email=values.get('email', '').strip(),
                         first_name=values.get('first_name', '').strip(), last_name=values.get('last_name', '').strip())
        if not errors:
            try:
                password_validation.validate_password(p1, candidate)
            except ValidationError as exc:
                errors.extend(exc.messages)
        if not errors:
            candidate.is_superuser = candidate.is_staff = True
            candidate.set_password(p1)
            candidate.save()
            from . import middleware
            middleware._ready = True
            login(request, candidate, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, 'Osmia is ready.')
            return redirect('web:home')
    return render(request, 'web/setup.html', {'errors': errors, 'values': values})


REPORTS = [   # what Home can show: (key, title, on Home as it comes)
    ('glance', 'At a glance', True), ('harness_requests', 'Harnesses asked for', True), ('waiting', 'Still to come', True),
    ('to_order', 'Below their minimum', True), ('assets_due', 'Due for calibration', True), ('received', 'Arrived lately', True),
    ('my_assets', 'What I have out', False), ('projects', 'Active projects', False), ('drafts', 'Drafts and requests', False),
    ('building', 'Being built', False), ('budgets', 'Budgets overspent', False),
    ('design_problems', 'Harnesses to look at', False), ('recent_harnesses', 'Harnesses lately', False),
]


def home_reports_of(user):
    """The reports on ``user``'s Home, in their order: their own pick, else those it comes with."""
    known = {key for key, _, _ in REPORTS}
    if user.home_reports is None:
        return [key for key, _, shown in REPORTS if shown]
    return [key for key in user.home_reports if key in known]


@login_required
def home(request):
    """What needs attention, in reports each person picks for themselves (Edit: a ✕ on each, ＋ Add report): item definitions to
    order, orders still to come (late ones first), budgets overspent, what arrived lately, …"""
    mine = home_reports_of(request.user)
    titles = {key: title for key, title, _ in REPORTS}
    return render(request, 'web/home.html', {
        'reports': [(key, titles[key], f'web/home/{key}.html') for key in mine],
        'addable': [(key, title) for key, title, _ in REPORTS if key not in mine],
        'editing': bool(request.GET.get('edit')), **report_data(request, mine)})


def _harnesses_to_look_at():
    """The harnesses with something wrong (their own, or their setup's with them): [(harness, what is wrong)]."""
    from harnesses.models import Harness
    from setups.contents import problems_of, rows
    said = {}
    for setup in {h.setup for h in Harness.objects.select_related('setup') if h.setup_id}:
        by_key = {k: r['harness_id'] for k, r in rows(setup).items() if r['kind'] == 'harness'}
        for key, _, message in problems_of(setup):
            said.setdefault(by_key.get(key), []).append(message)
    out = []
    for h in Harness.objects.exclude(status=Harness.Status.OBSOLETE).order_by('number'):
        mine = said.get(h.pk, []) + [text for _, text in h.problems()]
        if mine:
            out.append((h, mine))
    return out


def report_data(request, keys):
    """What the reports ``keys`` show (Home's, or a group's page's)."""
    from setups.models import HarnessRequest
    from datetime import date

    from orders.models import Order
    from records.models import Record
    from orders.service import needs_ordering
    from work.models import Project
    waiting = sorted(Order.objects.filter(status__in=Order.OPEN).select_related('vendor'),
                     key=lambda o: (not o.overdue, o.expected_on or date.max))
    from budgets.money import totals
    from records.service import due
    over = [t.budget for t in totals().values() if t.over and t.budget.active]
    mine = keys
    from harnesses.models import Harness
    return {
        'to_look_at': _harnesses_to_look_at() if 'design_problems' in mine else [],
        'lately': Harness.objects.select_related('setup').order_by('-updated_at')[:8] if 'recent_harnesses' in mine else [],
        'assets_due': due(),
        'over_budget': over,
        'to_order': needs_ordering(), 'waiting': waiting, 'late': sum(1 for o in waiting if o.overdue),
        'drafts': Order.objects.filter(status=Order.Status.DRAFT, kind=Order.Kind.ORDER).count(),
        'requests': Order.objects.filter(status=Order.Status.DRAFT, kind=Order.Kind.REQUEST).count(),
        'harness_requests': HarnessRequest.objects.filter(status='open').select_related('setup', 'created_by', 'ask'),
        'received': Order.objects.filter(status=Order.Status.RECEIVED).select_related('vendor').order_by('-received_on', '-pk')[:8],
        'my_assets': Record.objects.filter(holder=request.user).select_related('location', 'definition', 'harness', 'device') if 'my_assets' in mine else [],
        'active_projects': Project.objects.filter(status=Project.Status.ACTIVE, parent=None).select_related('owner') if 'projects' in mine else [],
        'draft_orders': Order.objects.filter(status=Order.Status.DRAFT).select_related('vendor', 'created_by')[:20] if 'drafts' in mine else [],
        'building': Record.objects.filter(status=Record.Status.BUILDING).select_related('built_by', 'harness') if 'building' in mine else []}


@login_required
@require_POST
def home_reports(request):
    """A report put on one's Home (at the end), taken off it, or Home put back as it comes."""
    user, action, key = request.user, request.POST.get('action'), request.POST.get('key', '')
    mine = home_reports_of(user)
    if action == 'reset':
        user.home_reports = None
    elif key in {k for k, _, _ in REPORTS}:
        user.home_reports = [k for k in mine if k != key] + ([key] if action == 'add' else [])
    user.save(update_fields=['home_reports'])
    return redirect(reverse('web:home') + '?edit=1')


@login_required
def demo_data(request):
    """Administrators switch the demo data on and off."""
    from django.core.exceptions import ValidationError
    from django.http import Http404

    from . import demo
    from .models import DemoRecord
    if not request.user.is_superuser:
        raise Http404
    if request.method == 'POST':
        try:
            if request.POST.get('action') == 'on':
                demo.switch_on(request.user)
                messages.success(request, 'The demo data is on.')
            else:
                kept = demo.switch_off()
                messages.success(request, 'The demo data is off: everything it made is gone.')
                if kept:
                    messages.warning(request, f'Kept, because real data uses them now: {", ".join(kept)}.')
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
        return redirect('web:demo')
    return render(request, 'web/demo.html', {'on': demo.is_on(), 'rows': DemoRecord.objects.count()})


@login_required
def export_data(request):
    """Administrators pick what of Osmia's data to export: one Osmia data file (JSON) the Import page takes in again
    (here, or in another Osmia). Uploaded files and pictures are not in it."""
    import json
    from datetime import datetime

    from django.http import Http404, HttpResponse

    from .export import SECTIONS, data_file
    if not request.user.is_superuser:
        raise Http404
    if request.method == 'POST':
        picked = [s for s, _, _ in SECTIONS if request.POST.get(s)]
        if not picked:
            messages.error(request, 'Pick what to export.')
            return redirect('web:export')
        text = json.dumps(data_file(picked), indent=1, ensure_ascii=False)
        response = HttpResponse(text, content_type='application/json; charset=utf-8')
        name = picked[0].replace('_', '-') if len(picked) == 1 else 'data'
        response['Content-Disposition'] = f'attachment; filename="osmia-{name}-{datetime.now():%Y-%m-%d-%H%M}.json"'
        return response
    return render(request, 'web/export.html', {'sections': SECTIONS})


@login_required
def transfer(request):
    """Administrators export all the data to a file, or replace it all with an export (from another Osmia)."""
    from datetime import datetime

    from django.contrib.auth import logout
    from django.core.exceptions import ValidationError
    from django.http import FileResponse, Http404

    from . import backup
    if not request.user.is_superuser:
        raise Http404
    if request.method == 'POST' and request.POST.get('action') == 'export':
        import tempfile
        out = tempfile.TemporaryFile()
        backup.export_to(out)
        out.seek(0)
        return FileResponse(out, as_attachment=True, filename=f'osmia-{datetime.now():%Y-%m-%d-%H%M}.zip')
    if request.method == 'POST':
        upload = request.FILES.get('file')
        if upload is None or not request.POST.get('sure'):
            messages.error(request, 'Pick the export, and tick that all the data here is to be replaced.')
            return redirect('web:transfer')
        try:
            manifest = backup.import_from(upload)
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
            return redirect('web:transfer')
        logout(request)   # who is logged in, and how, is the export's now
        messages.success(request, f'The data exported on {manifest["made"]} is in. Log in with an account of that data.')
        return redirect('accounts:login')
    return render(request, 'web/transfer.html')


@login_required
def update_osmia(request):
    """Administrators install a newer Osmia from its code (.zip): see web.update."""
    from django.core.exceptions import ValidationError
    from django.http import Http404

    from osmia.version import VERSION

    from . import update
    if not request.user.is_superuser:
        raise Http404
    if request.method == 'POST':
        upload = request.FILES.get('file')
        if upload is None:
            messages.error(request, "Pick the .zip with Osmia's code.")
            return redirect('web:update')
        try:
            release, again = update.update(upload)
        except ValidationError as exc:
            for message in exc.messages:
                messages.error(request, message)
            return redirect('web:update')
        return render(request, 'web/updated.html', {'release': release, 'again': again, 'was': VERSION})
    return render(request, 'web/update.html', {'version': VERSION})


@login_required
def notifications(request):
    if request.method == 'POST':
        Notification.objects.filter(user=request.user, read=False).update(read=True)
        return redirect('web:notifications')
    return render(request, 'web/notifications.html', {'items': Notification.objects.filter(user=request.user)[:200]})


@login_required
def notification_open(request, pk):
    note = get_object_or_404(Notification, pk=pk, user=request.user)
    note.read = True
    note.save(update_fields=['read'])
    return redirect(note.url or 'web:notifications')


@login_required
@require_POST
def notes(request, kind, pk):
    """The notes of a thing (``web.things``) changed in place, from its Notes card."""
    from .things import thing
    obj = thing(kind, pk)
    if not hasattr(obj, 'notes'):
        raise Http404
    obj.notes = request.POST.get('notes', '').strip()
    obj.save(update_fields=['notes'])
    back = request.POST.get('next', '')
    return redirect(back if back.startswith('/') and not back.startswith('//') else obj.get_absolute_url())


@login_required
def brief(request, kind, pk):
    """The details of a thing beside its list (fetched when a row is picked): see ``web.briefs``."""
    from . import briefs
    return render(request, 'web/_brief.html', {'brief': briefs.of(kind, briefs.find(kind, pk))})


@login_required
def import_any(request):
    """Any file Osmia takes in, from wherever (an AI made with ``web.ai``'s instructions, another program, by hand):
    an Osmia data file, a device or harness file, a file of connector families (JSON), or item definitions or budgets
    (CSV, Excel). What it is, Osmia sees for itself."""
    from django.core.exceptions import ValidationError

    from .shortcuts import errors
    if request.method == 'POST':
        sent = request.FILES.get('file')
        try:
            done, then = _taken_in(sent, request.user)
        except ValidationError as exc:
            errors(request, exc)
            return redirect('web:import')
        for message in done[:-1]:
            messages.info(request, message)
        messages.success(request, done[-1])
        return redirect(then or 'web:import')
    return render(request, 'web/import.html')


def _taken_in(sent, user):
    """``sent`` taken in, whatever kind of file it is: ([what was done, the last the main thing], where to go next)."""
    import json

    from django.core.exceptions import ValidationError

    from . import datafile, sheets
    if sent is None:
        raise ValidationError('Pick a file.')
    head = sent.read(2)
    sent.seek(0)
    name = sent.name.lower()
    if head == b'PK' or name.endswith(('.csv', '.zip', '.xlsx', '.tsv', '.txt')):   # a sheet: item definitions or budgets
        from budgets.imports import import_budgets
        from inventory.imports import import_definitions
        rows = sheets.read(sent, 'Item definitions')
        sent.seek(0)
        columns = set(rows[0][1]) if rows else set()
        if 'item number' in columns:
            made, changed, notes = import_definitions(sent)
            return notes + [f'{sent.name}: {made} item definitions made, {changed} changed.'], 'inventory:definitions'
        if 'name' in columns:
            made, changed = import_budgets(sent)
            return [f'{sent.name}: {made} budgets made, {changed} changed.'], 'budgets:list'
        raise ValidationError(f'{sent.name} has neither an "Item number" column (item definitions) nor a "Name" column (budgets).')
    try:
        data = json.loads(sent.read().decode('utf-8-sig'))
    except (ValueError, UnicodeDecodeError):
        raise ValidationError(f'{sent.name} is not a file Osmia takes in (an Osmia data file, a device or harness file, CSV or Excel).')
    kind = data.get('kind') if isinstance(data, dict) else None
    if kind == 'osmia device':
        from devices.transfer import import_device
        item, notes = import_device(data)
        return notes + [f'{item} is made from {sent.name}.'], item.get_absolute_url()
    if kind == 'osmia harness' or (kind is None and isinstance(data, dict) and 'wires' in data):
        from harnesses.transfer import import_harness
        item, notes = import_harness(data, None)
        return notes + [f'{item} is made from {sent.name}.'], item.get_absolute_url()
    if kind == 'osmia connector families':
        from inventory.faces import import_families
        made, _, kept = import_families(data)
        return [f'{sent.name}: {made} connector families made, {kept} there already.'], 'inventory:families'
    done, notes = datafile.import_data(datafile.read(_again(sent, data)), user)
    said = ', '.join(f'{section.replace("_", " ")} {made} made, {changed} changed' for section, (made, changed) in done.items())
    return notes + [f'{sent.name}: {said}.'], None


def _again(sent, data):
    """``sent`` as a file to read again (its data read already)."""
    import json
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile(sent.name, json.dumps(data).encode('utf-8'))


@login_required
def ai_instructions(request):
    """The instructions for an AI (``web.ai``), with what this Osmia has, as a Markdown file."""
    from django.http import HttpResponse

    from . import ai
    response = HttpResponse(ai.describe(), content_type='text/markdown; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="osmia-ai-instructions.md"'
    return response


LISTS = {'project': 'work:list', 'setup': 'setups:list', 'harness': 'harnesses:list', 'device': 'devices:list',
         'definition': 'inventory:definitions', 'family': 'inventory:families', 'order': 'orders:list', 'vendor': 'inventory:vendors',
         'budget': 'budgets:list', 'record': 'records:stock', 'stock': 'records:stock', 'location': 'inventory:locations', 'page': 'web:docs'}   # where to go after


@login_required
@require_POST
def archive_thing(request, kind, pk):
    """A thing (``web.things``) archived, with all that belongs to it (``web.archive``): then the list it was in."""
    from .archive import archived_or_said
    from .things import thing
    back = request.POST.get('next', '')   # (from a list: that list again)
    back = back if back.startswith('/') and not back.startswith('//') else None
    title = None
    if kind == 'stock':   # an item definition's stock (its records in a location), as one
        from records.models import Record
        definition = thing('definition', pk)
        obj, title = list(Record.objects.filter(definition=definition, quantity__gt=0).exclude(location=None)), f'Stock of {definition}'
        home = definition.get_absolute_url()
    else:
        obj = thing(kind, pk)
        home = obj.get_absolute_url()
    if not archived_or_said(request, obj, title):
        return redirect(back or home)
    messages.success(request, f'{title or obj} is archived. It is in the Archive (your name → Archive), to restore.')
    return redirect(back or LISTS.get(kind, 'web:archive'))


@login_required
@require_POST
def forget_effect(request, pk):
    """What an archiving took from a thing, not said on it any more (nor drawn faded): back to its page."""
    from .models import ArchivedEffect
    from .things import thing
    effect = get_object_or_404(ArchivedEffect, pk=pk)
    effect.delete()
    try:
        return redirect(thing(effect.kind, effect.object_id).get_absolute_url())
    except Http404:
        return redirect('web:archive')


@login_required
def archived(request):
    """What is archived, newest first: each restored (anyone), or deleted for good (administrators only)."""
    from .archive import delete_for_good, restore
    from .models import Archived
    from .shortcuts import errors
    if request.method == 'POST':
        entry = get_object_or_404(Archived, pk=request.POST.get('entry') or 0)
        if request.POST.get('action') == 'delete':
            if not request.user.is_superuser:
                raise Http404
            delete_for_good(entry)
            messages.success(request, f'{entry} is deleted for good.')
            return redirect('web:archive')
        try:
            back = restore(entry)
        except ValidationError as exc:
            errors(request, exc)
            return redirect('web:archive')
        messages.success(request, f'{entry} is restored.')
        url = getattr(back, 'get_absolute_url', None)
        return redirect(url() if url else 'web:archive')
    return render(request, 'web/archive.html', {'entries': Archived.objects.select_related('archived_by')[:500]})


@login_required
@require_POST
def report(request):
    """The header's 💬 popup sent (by fetch): a bug, something for the administrators, or an improvement, with the page
    it came from. Every administrator hears of it."""
    import json

    from django.http import JsonResponse

    from .models import Report
    from .notify import notify
    text = request.POST.get('text', '').strip()
    if not text:
        return JsonResponse({'error': 'Write what happened, or what you would like.'}, status=400)
    kind = request.POST.get('kind', '')
    try:
        about = json.loads(request.POST.get('about') or '{}')
    except ValueError:
        about = {}
    about = about if isinstance(about, dict) else {}
    about['agent'] = request.META.get('HTTP_USER_AGENT', '')[:300]
    page = request.POST.get('page', '')[:500]
    item = Report.objects.create(kind=kind if kind in Report.Kind.values else Report.Kind.BUG, text=text[:5000], page=page,
                                 title=request.POST.get('title', '').strip()[:300], about=about, created_by=request.user)
    who = request.user.get_full_name() or request.user.username
    admins = get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(pk=request.user.pk)
    notify(admins, f'{item.icon} {item.get_kind_display()} from {who}{" on " + item.title if item.title else ""}: {text[:200]}',
           reverse('web:reports') + f'#report-{item.pk}')
    return JsonResponse({'ok': True, 'id': item.pk})


@login_required
def reports(request):
    """What has been sent with 💬 (administrators): open first; each marked done (with a word back to its sender)."""
    from .models import Report
    from .notify import notify
    if not request.user.is_superuser:
        raise Http404
    if request.method == 'POST':
        item = get_object_or_404(Report, pk=request.POST.get('id'))
        if request.POST.get('action') == 'reopen':
            item.done, item.done_by = False, None
            item.save(update_fields=['done', 'done_by'])
            messages.success(request, f'{item} is open again.')
        else:
            item.done, item.done_by, item.answer = True, request.user, request.POST.get('answer', '').strip()
            item.save(update_fields=['done', 'done_by', 'answer'])
            if item.created_by_id and item.created_by_id != request.user.pk:
                notify([item.created_by], f'{item.icon} Your {item.get_kind_display().lower()} report is done'
                       + (f': {item.answer[:200]}' if item.answer else f' ({item.text[:80]})'), item.page)
            messages.success(request, f'{item} is done.')
        return redirect(reverse('web:reports') + ('?all=1' if request.GET.get('all') else ''))
    shown = Report.objects.select_related('created_by', 'done_by')
    if not request.GET.get('all'):
        shown = shown.filter(done=False)
    kind = request.GET.get('kind', '')
    if kind in Report.Kind.values:
        shown = shown.filter(kind=kind)
    return render(request, 'web/reports.html', {'reports': shown[:300], 'kinds': Report.Kind.choices, 'kind': kind,
                                                'all': bool(request.GET.get('all')),
                                                'open_count': Report.objects.filter(done=False).count()})


@login_required
def group(request, key):
    """A group of apps (Work, Stock, Design, Equipment): its page, the group's apps as tiles in its colour."""
    from .groups import find
    found = find(key, counts=True)
    if found is None:
        raise Http404
    titles = {k: title for k, title, _ in REPORTS}
    return render(request, 'web/group.html', {
        'group': found, 'reports': [(k, titles[k], f'web/home/{k}.html') for k in found['reports']],
        **report_data(request, found['reports'])})
