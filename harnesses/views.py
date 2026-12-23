"""Harnesses: the list, a harness's page (ends, pinout, items, parts list, what is wrong, versions, the harnesses
built: records with an asset tag, each with a checklist), editing its ends, pinout and items as tables."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from devices.models import SET_TYPES as PIN_SET_TYPES, Connector, pin_order
from inventory import stock
from inventory.faces import drawn, face_of
from inventory.models import Location, ItemDefinition, DefinitionGroup, choices_of_definitions, definition_or_family
from setups.models import Setup
from records.service import next_tag
from web import csvfile, rows, versions
from web.shortcuts import edit_page, errors
from web.templatetags.osmia import qty

from . import purposes
from web.forms import initial_for

from .models import (BASE_COLOURS, COLOURS, SET_TYPES, Harness, HarnessEnd, HarnessItem, HarnessMark, HarnessSplice, HarnessVersion,
                     Wire, lead_colours, parts_of, take_signal_colour, wire_colour)


class HarnessForm(forms.ModelForm):
    class Meta:
        model = Harness
        fields = ['setup', 'name', 'description', 'status', 'notes']
        widgets = {'description': forms.Textarea(attrs={'rows': 2}), 'notes': forms.Textarea(attrs={'rows': 3})}



@login_required
def harness_list(request):
    """The harnesses, like the item definitions: the projects and their setups as a tree on the left, the harnesses of the
    one picked in the middle (found by number or name, by status), the details of the harness picked on the right."""
    from django.db.models import Count, Q

    from work.models import Project as Work
    found = Harness.objects.select_related('setup').annotate(n_wires=Count('wires', distinct=True), n_ends=Count('ends', distinct=True))
    q = request.GET.get('q', '').strip()
    if q:
        found = found.filter(Q(number__icontains=q) | Q(name__icontains=q) | Q(description__icontains=q))
    status = request.GET.get('status', '')
    if status in Harness.Status.values:
        found = found.filter(status=status)
    alone = request.GET.get('setup') == 'none'   # those in no setup
    setup = None if alone else Setup.objects.filter(pk=request.GET.get('setup') or 0).first()
    work = Work.objects.filter(pk=request.GET.get('work') or 0).first() if not (setup or alone) else None
    if alone:
        found = found.filter(setup__isnull=True)
    elif setup:
        found = found.filter(setup=setup)
    elif work:
        found = found.filter(setup__in_project=work)
    counts = dict(Harness.objects.values('setup').annotate(n=Count('pk')).values_list('setup', 'n'))
    setups = list(Setup.objects.select_related('in_project').order_by('name'))
    tree = []   # (kind, thing, depth, count): a project, then its setups; setups in no project after
    for w in Work.objects.filter(setups__isnull=False).distinct().order_by('code', 'name'):
        mine = [d for d in setups if d.in_project_id == w.pk]
        tree.append(('work', w, 0, sum(counts.get(d.pk, 0) for d in mine)))
        tree += [('setup', d, 1, counts.get(d.pk, 0)) for d in mine]
    tree += [('setup', d, 0, counts.get(d.pk, 0)) for d in setups if d.in_project_id is None]
    picked = Harness.objects.filter(pk=request.GET.get('harness') or 0).first()
    found = list(found)
    from setups.contents import problems_of, rows as placed
    said = {}   # each harness: what is wrong with it (its own, and its setup's), its row outlined red
    for one in {h.setup for h in found if h.setup_id}:
        by_key = {k: r['harness_id'] for k, r in placed(one).items() if r['kind'] == 'harness'}
        for key, _, message in problems_of(one):
            said.setdefault(by_key.get(key), []).append(message)
    for h in found:
        h.said = said.get(h.pk, []) + [text for _, text in h.problems()]
    return render(request, 'harnesses/list.html', {
        'setups': setups, 'harnesses': found, 'setup': setup, 'work': work, 'tree': tree, 'q': q, 'status': status,
        'statuses': Harness.Status.choices, 'every': Harness.objects.count(), 'picked': picked,
        'alone': alone, 'n_alone': counts.get(None, 0),
        'brief': _brief(picked) if picked else None})


def _signal_groups():
    """The signal groups as the Signals page lists them, a group's groups under it: [(group, depth, its signals)]."""
    from .models import Signal, SignalGroup
    groups = list(SignalGroup.objects.all())
    signals = {}
    for sig in Signal.objects.select_related('expects'):
        signals.setdefault(sig.group_id, []).append(sig)
    expected_by = {}
    for sig in Signal.objects.exclude(expects=None).select_related('expects'):
        expected_by.setdefault(sig.expects_id, []).append(sig.name)
    for mine in signals.values():
        for sig in mine:
            sig.expected_by_names = expected_by.get(sig.pk, [])
    below = {}
    for g in groups:
        below.setdefault(g.parent_id, []).append(g)
    out = []

    def walk(group, depth):
        out.append((group, depth, signals.get(group.pk, [])))
        for c in below.get(group.pk, []):
            walk(c, depth + 1)
    for g in below.get(None, []):
        walk(g, 0)
    return out


def save_signals(data):
    """The Signals page's list as sent ({"groups": [{key, name, parent}], "signals": [{name, group, expects, colour}]}) put
    in place of what there is. All or nothing: ValidationError saying all that is wrong (a signal twice, one expecting a
    signal there isn't, a colour that isn't one, a group with no name)."""
    from .models import Signal, SignalGroup, signal_key
    if not isinstance(data, dict) or not isinstance(data.get('groups'), list) or not isinstance(data.get('signals'), list):
        raise ValidationError('The signals could not be read.')
    wrong, groups, keys = [], [], set()
    for g in data['groups']:
        name = ' '.join(str((g or {}).get('name') or '').split())[:60]
        key = str((g or {}).get('key') or '')
        if not name:
            wrong.append('A group needs a name.')
        if not key or key in keys:
            wrong.append('The groups could not be read.')
        keys.add(key)
        groups.append((key, name, str(g.get('parent') or '')))
    for key, name, parent in groups:
        if parent and parent not in keys:
            wrong.append(f'{name}: the group it is under is not there.')
    signals, seen = [], {}
    for sig in data['signals']:
        name = ' '.join(str((sig or {}).get('name') or '').split())[:100]
        if not name:
            continue
        key = signal_key(name)
        if key in seen:
            wrong.append(f'{name} is there twice.')
        seen[key] = name
        group = str(sig.get('group') or '')
        if group not in keys:
            wrong.append(f'{name}: its group is not there.')
        colour_text = str(sig.get('colour') or '').strip()
        colour = wire_colour(colour_text)
        if colour_text and not colour:
            wrong.append(f'{name}: "{colour_text}" is not a colour.')
        signals.append((name, group, ' '.join(str(sig.get('expects') or '').split()), colour))
    for name, _, expects, _ in signals:
        if expects and signal_key(expects) not in seen:
            wrong.append(f'{name} expects {expects}, a signal that is not in the list.')
    if wrong:
        raise ValidationError(list(dict.fromkeys(wrong)))
    with transaction.atomic():
        Signal.objects.all().delete()
        SignalGroup.objects.all().delete()
        made = {}
        pending = list(groups)
        while pending:   # (a group after the one it is under)
            left = []
            for position, (key, name, parent) in enumerate(pending):
                if parent and parent not in made:
                    left.append((key, name, parent))
                    continue
                made[key] = SignalGroup.objects.create(name=name, parent=made.get(parent), position=len(made))
            if len(left) == len(pending):
                raise ValidationError('A group is under itself.')
            pending = left
        by_key = {}
        for position, (name, group, _, colour) in enumerate(signals):
            by_key[signal_key(name)] = Signal.objects.create(name=name, group=made[group], position=position, colour=colour)
        for name, _, expects, _ in signals:
            if expects:
                one, other = by_key[signal_key(name)], by_key[signal_key(expects)]
                if other != one:
                    one.expects = other
                    one.save(update_fields=['expects'])
    return len(signals)


@login_required
def signals(request):
    """The Signals page (Design › Signals): the signals wires and device pins carry, in groups (the signal popup's tree),
    each with what it expects at a wire's other end (TX: RX; said one way, the other way follows) and the colour a wire
    given it takes. The one place they are changed."""
    import json
    from .models import Signal
    if request.method == 'POST':
        try:
            count = save_signals(json.loads(request.POST.get('data') or ''))
            messages.success(request, f'The signals are saved ({count}).')
        except ValueError:
            messages.error(request, 'The signals could not be read: nothing was changed.')
        except ValidationError as exc:
            messages.error(request, 'Nothing was changed: ' + ' '.join(exc.messages))
        return redirect('harnesses:signals')
    return render(request, 'harnesses/signals.html', {'groups': _signal_groups(), 'names': Signal.objects.values_list('name', flat=True)})


def _brief(harness):
    """What the details beside the harness list show of ``harness``."""
    wires = harness.ordered_wires()
    return {'harness': harness, 'ends': harness.ends.select_related('definition', 'family', 'branch'),
            'wires': wires, 'definitions': harness.parts_list(), 'problems': [text for _, text in harness.all_problems()]}


@login_required
def harness_brief(request, pk):
    """The details of a harness beside the harness list (fetched when one is picked)."""
    return render(request, 'harnesses/_brief.html', _brief(get_object_or_404(Harness.objects.select_related('setup'), pk=pk)))


@login_required
def harness_form(request, pk=None):
    item = get_object_or_404(Harness, pk=pk) if pk else None
    return edit_page(request, HarnessForm(request.POST or None, instance=item, initial=initial_for(item, setup=request.GET.get('setup'))),
                     'harness')


def _sheets(harness):
    wires = harness.ordered_wires()
    return [('Pinout', ['From', 'Pin', 'To', 'Pin', 'Signal', 'Group', 'Set', 'Set type', 'Colour', 'Gauge', 'Length (mm)', 'Wire item definition'],
             [(w.from_end.designator, w.from_pin, w.to_end.designator, w.to_pin, w.signal, w.wire_group, w.wire_set, w.set_type, w.colour,
               w.gauge, w.length, w.used_name) for w in wires]),
            ('Groups', ['Group', 'Total length (mm)', 'Bundled together (mm)'],
             [(g.name, g.length, g.bundled) for g in _groups(harness, wires)]),
            ('Connectors', ['Connector', 'Item definition'],
             [(e.designator, e.used_name) for e in harness.ends.select_related('definition', 'family')]),
            ('Parts list', ['Item definition', 'Description', 'Quantity', 'Unit'],
             [(p.number, p.description, q, p.unit) for p, q in harness.parts_list()])]


@login_required
def harness(request, pk):
    item = get_object_or_404(Harness.objects.select_related('setup'), pk=pk)
    if request.GET.get('export'):
        return csvfile.download(f'{item.number} {item.name}', _sheets(item))
    if request.GET.get('json'):   # as a file to take in again (here, or into another Osmia)
        from .transfer import export_harness
        response = JsonResponse(export_harness(item), json_dumps_params={'indent': 1, 'ensure_ascii': False})
        response['Content-Disposition'] = f'attachment; filename="{item.number} {_safe(item.name)}.json"'
        return response
    wires = item.ordered_wires()
    found = item.all_problems()
    if request.GET.get('pdf'):   # on paper: the browser's print makes the PDF
        return render(request, 'harnesses/print.html', {
            'sheets': [paper_sheet(item)], 'title': f'{item.number} {item.name}' + (f' v{item.version}' if item.version else ''),
            'back': item.get_absolute_url(), 'back_name': item.number})
    from inventory import picker
    return render(request, 'harnesses/harness.html', {'drawing': _drawing(item, wires), 'family_picker': picker.dialog(),
        'harness': item, 'wire_rows': _wire_rows(wires), 'bom': _bom(item), 'wire_count': len(wires),
        'problems': [text for _, text in found], 'bad_wires': {thing.pk for thing, _ in found if isinstance(thing, Wire)},
        'versions': item.versions.select_related('created_by'), 'changed': versions.changed(item),
        'units': item.records.all(), 'locations': Location.ordered(), 'next_serial': next_tag(item.number),
        'definition_numbers': choices_of_definitions()})


def _contact(end, pin, signal=''):
    """A wire's end in words: "P1 pin 3 (+24 V)"; with no pin: "P1, not connected"."""
    if not pin:
        return f'{end.designator}, not connected'
    return f'{end.designator} pin {pin}' + (f' ({signal})' if signal else '')


def _wire_rows(wires):
    """Each wire with what it connects in words, and what else is on the same contacts (a splice)."""
    on = {}
    for w in wires:
        for end, pin in ((w.from_end, w.from_pin), (w.to_end, w.to_pin)):
            if pin:
                on.setdefault((end.pk, pin.lower()), []).append(w)
    out = []
    for n, w in enumerate(wires, 1):
        also = []
        for end, pin in ((w.from_end, w.from_pin), (w.to_end, w.to_pin)):
            others = [o for o in on.get((end.pk, pin.lower()), []) if o is not w] if pin else []
            for o in others:
                far = (o.to_end, o.to_pin) if (o.from_end_id, o.from_pin.lower()) == (end.pk, pin.lower()) else (o.from_end, o.from_pin)
                also.append(f'{end.designator} pin {pin} also goes to {_contact(*far)}')
        out.append({'n': n, 'w': w, 'from': _contact(w.from_end, w.from_pin, w.signal),
                    'to': _contact(w.to_end, w.to_pin, w.to_signal or w.signal), 'also': also})
    return out


def device_signals(harness):
    """The signals of the device pins ``harness``'s ends plug into (in a setup's diagram): {end id: {pin: signal}}."""
    from devices.models import Connector
    plugged = {}
    for placement in harness.placements.all():
        for end_id, value in (placement.ends or {}).items():
            if isinstance(value, (list, tuple)) and len(value) > 1 and value[1]:
                plugged.setdefault(int(end_id), value[1])
    pins = {c.pk: {p.number.lower(): p.signal for p in c.pins.all()} for c in Connector.objects.filter(pk__in=set(plugged.values())).prefetch_related('pins')}
    return {end: pins.get(c, {}) for end, c in plugged.items()}


def paper_sheet(item):
    """One harness on paper (``print.html``): its drawing, wire list, bill of materials, what is wrong with it."""
    wires = item.ordered_wires()
    found = item.all_problems()
    return {'harness': item, 'drawing': _drawing(item, wires), 'wire_rows': _wire_rows(wires), 'bom': _bom(item),
            'wire_count': len(wires), 'problems': [text for _, text in found], 'changed': versions.changed(item),
            'bad_wires': {thing.pk for thing, _ in found if isinstance(thing, Wire)}, 'data_id': f'pinout-data-{item.pk}'}


def setup_bom(harnesses):
    """The bill of materials of ``harnesses`` together (one of each): [(item definition or family, quantity, harness
    numbers)], and what has no item definition yet ([(harness number, what)])."""
    total, used, missing = {}, {}, []
    for h in harnesses:
        bom = _bom(h)
        for row in bom['rows']:
            total[row['what']] = total.get(row['what'], 0) + row['quantity']
            used.setdefault(row['what'], []).append(h.number)
        missing += [(h.number, m) for m in bom['missing']]
    rows = sorted(total.items(), key=lambda kv: str(getattr(kv[0], 'number', kv[0])).lower())
    return [(d, q, used[d]) for d, q in rows], missing


def _bom(harness):
    """The bill of materials: each item definition (or family) it takes, how many, and what for; and what has none yet."""
    data = harness.snapshot()
    wanted = [(e['definition'], e['designator']) for e in data['ends'] if e.get('definition')]
    wanted += [(w['definition'], 'Wire') for w in data['wires'] if w.get('definition')]
    wanted += [(i['definition'], i['note'] or 'Other item') for i in data['items']]
    kinds = dict(HarnessMark.Kind.choices)
    wanted += [(m['definition'], kinds.get(m['kind'], m['kind'])) for m in (data.get('bundle') or {}).get('marks', []) if m.get('definition')]
    found = {n.lower(): definition_or_family(n) for n in {n for n, _ in wanted}}
    uses = {}
    for number, use in wanted:
        d = found.get(number.lower())
        if d is not None:
            uses.setdefault(d, {})
            uses[d][use] = uses[d].get(use, 0) + 1
    rows = []
    for d, quantity in harness.parts_list():
        used = uses.get(d, {})
        rows.append({'what': d, 'quantity': quantity, 'for': ', '.join(u if k == 1 else f'{u} ×{k}' for u, k in used.items())})
    missing = [e['designator'] for e in data['ends'] if not e.get('definition')]
    bare = sum(1 for w in data['wires'] if not w.get('definition'))
    if bare:
        missing.append(f'{bare} wire{"" if bare == 1 else "s"}')
    missing += sorted({number for number, _ in wanted if found.get(number.lower()) is None})
    return {'rows': rows, 'missing': missing}


def _splices(wires, harness=None):
    """The contacts with several wires (splices), and the wire leads spliced to their one wire, as "P1:1", in the order
    of the wires."""
    leads = {f'{s.end.designator}:{s.pin}'.lower() for s in harness.splices.filter(lead=True).select_related('end')} if harness else set()
    seen = {}
    for w in wires:
        for end, pin in ((w.from_end, w.from_pin), (w.to_end, w.to_pin)):
            if pin:
                key = f'{end.designator}:{pin}'
                seen[key] = seen.get(key, 0) + 1
    return [k for k, n in seen.items() if n > 1 or k.lower() in leads]


def _sides(harness):
    """Each end's side as drawn ({end id: 'left' | 'right'}): the one it was added on; else the first left, the rest right."""
    out = {}
    for i, end in enumerate(harness.ends.order_by('position', 'pk')):
        out[end.pk] = end.side or ('left' if i == 0 else 'right')
    return out


def _path(a, b):
    """How long a wire between ends ``a`` and ``b`` is along the bundle: down a's branch, along the trunk, up b's (None
    when either has no place on the trunk, or it is a loopback)."""
    if a.pk == b.pk or a.along is None or b.along is None:
        return None
    return (a.reach or 0) + abs(a.along - b.along) + (b.reach or 0)


def _mm(text, who, what):
    """A length in mm typed in (None when empty)."""
    try:
        return _number(str(text or '').strip(), 0, what)
    except ValidationError as exc:
        raise ValidationError(exc.messages[0].replace('Row 0', who))


def _marks_on_line(item, a, b, post):
    """A mark put on the bundle between connectors ``a`` and ``b``, ``from`` (and ``to``) mm from ``a``: on a's branch,
    the trunk or b's branch, as far along as that is (a stretch over more than one of them: a piece on each)."""
    kinds = dict(HarnessMark.Kind.choices)
    kind = post.get('kind', '')
    if kind not in kinds:
        raise ValidationError('What is it?')
    length = _path(a, b)
    if length is None:
        raise ValidationError(f'Give {a.designator} and {b.designator} their places along the trunk first.')
    start = _mm(post.get('from'), 'It', 'place')
    if start is None:
        raise ValidationError('How far along is it?')
    stretch = kind in HarnessMark.STRETCHES
    end = _mm(post.get('to'), 'It', 'end') if stretch else None
    if stretch and (end is None or end <= start):
        raise ValidationError(f'A {kinds[kind].lower()} goes from one place to a further one.')
    if max(start, end or start) > length:
        raise ValidationError(f'{a.designator} to {b.designator} is {qty(length)} mm long.')
    ra, rb, span = a.reach or 0, b.reach or 0, abs(b.along - a.along)
    sign = 1 if b.along >= a.along else -1

    def at(d):   # (on, place) of the point ``d`` mm from a
        if d < ra:
            return a, d
        if d <= ra + span:
            return None, a.along + sign * (d - ra)
        return b, length - d
    if stretch:   # cut where the line goes from one part to the next
        cuts = sorted({start, end} | {c for c in (ra, ra + span) if start < c < end})
        pieces = []
        for lo, hi in zip(cuts, cuts[1:]):
            on, p0 = at(lo + (hi - lo) / 2)   # (the piece's part: by its middle)
            q0, q1 = (lo, hi)
            if on is a:
                pieces.append((on, q0, q1))
            elif on is b:
                pieces.append((on, length - q1, length - q0))
            else:
                t0, t1 = a.along + sign * (q0 - ra), a.along + sign * (q1 - ra)
                pieces.append((None, min(t0, t1), max(t0, t1)))
    else:
        on, place = at(start)
        pieces = [(on, place, None)]
    text = ' '.join(post.get('text', '').split())[:100]
    if kind == 'splice' and text.lower() not in {x.lower() for x in _splices(item.ordered_wires(), item)}:
        raise ValidationError('Which splice?')
    if kind == 'strip' and pieces[0][0] is None:
        raise ValidationError('A shield is stripped back on a connector\'s branch, from the connector.')
    found = _definition(post.get('definition', '').strip(), 1) if kind in ('tie', 'sleeve', 'shrink') else None
    for on, p0, p1 in pieces:
        mark = HarnessMark(harness=item, kind=kind, on=on, start=p0, end=p1, text=text,
                           wire_set=post.get('set', '')[:20] if kind == 'strip' else '')
        mark.used = found
        mark.save()


def _safe(name):
    """``name`` as part of a file's name."""
    return ''.join(c for c in name if c not in '\\/:*?"<>|').strip()[:80]


@login_required
@require_POST
def harness_import(request):
    """A harness made from a file (``transfer.FORMAT``: from ⬇ JSON, by hand, by another program), in the setup
    picked (or none)."""
    import json

    from .transfer import import_harness
    setup = Setup.objects.filter(pk=request.POST.get('setup') or 0).first()
    sent = request.FILES.get('file')
    try:
        if sent is None:
            raise ValidationError('Pick a harness file.')
        try:
            data = json.loads(sent.read().decode('utf-8-sig'))
        except (ValueError, UnicodeDecodeError):
            raise ValidationError('That is not a harness file (JSON).')
        harness, notes = import_harness(data, setup)
    except ValidationError as exc:
        errors(request, exc)
        return redirect(reverse('harnesses:list') + (f'?setup={setup.pk}' if setup else ''))
    messages.success(request, f'{harness.number} {harness.name} is made from {sent.name}.')
    for note in notes:
        messages.warning(request, note)
    return redirect(harness)


@login_required
def harness_format(request):
    """What a harness file holds (to give to whoever, or whatever, makes one), with this Osmia's families."""
    from .transfer import describe
    response = HttpResponse(describe(), content_type='text/markdown; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="osmia harness format.md"'
    return response


def _groups(harness, wires):
    """The groups its wires are in (natural order), each with its lengths: [HarnessGroup, saved or not]."""
    from .models import HarnessGroup
    kept = {g.name: g for g in harness.groups.all()}
    names = sorted({w.wire_group for w in wires if w.wire_group}, key=pin_order)
    return [kept.get(n) or HarnessGroup(harness=harness, name=n) for n in names]


@login_required
@require_POST
def group_lengths(request, pk):
    """Each group's total length and how much of it runs bundled together with the other sets (from the form of the
    harness's Groups); a group no wire is in any more goes."""
    from .models import HarnessGroup
    item = get_object_or_404(Harness, pk=pk)
    groups = _groups(item, item.ordered_wires())
    try:
        with transaction.atomic():
            for i, g in enumerate(groups):
                g.length = _number(request.POST.get(f'length_{i}', '').strip(), i + 1, 'total length')
                g.bundled = _number(request.POST.get(f'bundled_{i}', '').strip(), i + 1, 'bundled length')
                if g.length is not None and g.bundled is not None and g.bundled > g.length:
                    raise ValidationError(f'{g.name}: it can\'t run bundled for longer than it is.')
                g.save()
            item.groups.exclude(name__in=[g.name for g in groups]).delete()
        messages.success(request, 'The lengths of the groups are saved.')
    except ValidationError as exc:
        errors(request, exc)
    return redirect(item.get_absolute_url() + '#groups')


def _picked_as(found):
    """What the family popup shows as picked for an end: its family or gender (an item definition: the gender or family it is in)."""
    if found is None:
        return ''
    if isinstance(found, ItemDefinition):
        return (found.branch or found.family or found).number
    return found.number


def _drawing(harness, wires):
    """What the pinout drawing draws: each end (the pins its wires use, in the layout of its item definition or family) and the
    wires between their contact numbers. (What it plugs into is its setup's to say.)"""
    from devices.models import Connector, pin_order
    ends = harness.ends.select_related('definition__family', 'family', 'branch__family')
    plugged = {}   # each end: the device connector it plugs into (in a setup's diagram), if any
    for placement in harness.placements.all():
        for end_id, value in (placement.ends or {}).items():
            if isinstance(value, (list, tuple)) and len(value) > 1 and value[1]:
                plugged.setdefault(str(end_id), value[1])
    devices = {c.pk: c for c in Connector.objects.filter(pk__in=set(plugged.values())).prefetch_related('pins')}
    out = []
    for end in ends:
        pins = {}
        for w in wires:
            for at, pin in ((w.from_end_id, w.from_pin), (w.to_end_id, w.to_pin)):
                if at == end.pk and pin:   # (a shield joined on one side only has no pin on the other)
                    pins.setdefault(pin, '')
        numbers = sorted(pins, key=pin_order)
        device = devices.get(plugged.get(str(end.pk)))   # the device connector's pins no wire goes to: drawn, not connected
        if device:   # each contact's signal: the device pin's it plugs into (its label at that end, as the device has it)
            theirs = {p.number.lower(): p.signal for p in device.pins.all()}
            pins = {n: theirs.get(n.lower(), '') for n in pins}
        wired = {n.lower() for n in numbers}
        loose = [[p.number, p.signal] for p in device.ordered_pins() if p.number.lower() not in wired] if device else []
        face = face_of(end.used)
        if face is not None and len(face['contacts']) == 1:   # a single contact (a bullet terminal): as many as its wires
            face = dict(face, single=True)                     # use, drawn as one ("x5"), picked from a popup
        else:
            face = drawn(end.used, numbers + [n for n, _ in loose])
        out.append({'id': end.pk, 'designator': end.designator, 'what': end.used_name, 'along': qty(end.along), 'reach': qty(end.reach),
                    'side': end.side, 'used': _picked_as(end.used), 'face': face, 'pins': [[n, pins[n]] for n in numbers],
                    'loose': loose})
    lengths = {g.name: {'length': qty(g.length), 'bundled': qty(g.bundled), 'breakout': g.breakout} for g in harness.groups.all()}
    bundle = {'trunk': qty(harness.trunk), 'kinds': HarnessMark.Kind.choices, 'splices': _splices(wires, harness),   # the Bundle tab: what is along it
              'marks': [{'id': m.pk, 'kind': m.kind, 'label': m.get_kind_display(), 'on': m.on_id, 'start': qty(m.start), 'end': qty(m.end),
                         'text': m.text, 'set': m.wire_set, 'what': m.used_name} for m in harness.marks.select_related('definition', 'family', 'branch')]}
    splices = [{'end': s.end_id, 'pin': s.pin, 'set': s.wire_set, 'type': s.set_type, 'group': s.wire_group,
                'bare': qty(s.bare), 'splice_bare': qty(s.splice_bare), 'lead': s.lead} for s in harness.splices.all()]
    bad = {'wires': {}, 'ends': {}, 'harness': []}   # what is wrong, each by the wire or connector it is about (outlined red)
    for thing, message in harness.all_problems():
        where = bad['wires'] if isinstance(thing, Wire) else bad['ends'] if isinstance(thing, HarnessEnd) else None
        if where is None:
            bad['harness'].append(message)
        else:
            where.setdefault(str(thing.pk), []).append(message)
    from .models import far_label, mates
    known = mates()
    return {'colours': COLOURS, 'base_colours': BASE_COLOURS, 'set_types': PIN_SET_TYPES, 'purposes': purposes.tree(), 'ends': out, 'groups': lengths, 'bundle': bundle,
            'problems': bad,
            'splices': splices, 'wires': [{'id': w.pk, 'from': w.from_end_id, 'from_pin': w.from_pin, 'to': w.to_end_id, 'to_pin': w.to_pin, 'signal': w.signal,
                                    'to_signal': w.to_signal, 'to_label': far_label(w, known), 'group': w.wire_group, 'set': w.wire_set, 'type': w.set_type, 'colour': w.colour, 'gauge': w.gauge, 'length': qty(w.length),
                                    'from_bare': qty(w.from_bare), 'to_bare': qty(w.to_bare), 'what': w.used_name} for w in wires]}


@login_required
@require_POST
def pinout_draw(request, pk):
    """The pinout edited in its drawing: a wire added between two pins (its signal and set from the device's pin), a
    wire put in a set (an existing one, a new one, or as a shielded set's shield), a set's type changed (all its
    wires; or a wire made its shield), a set put in a group (a name tag over sets: "Channel 1"; a wire in no set on its
    own), coloured, labelled, its gauge given, or taken away; connectors added on a side, changed, taken away.
    Answers with the drawing as it is now."""
    item = get_object_or_404(Harness, pk=pk)
    post, action = request.POST, request.POST.get('action')
    if action in ('end_add', 'end_set', 'end_delete'):   # a connector added on a side, its family changed, taken away
        from inventory.picker import with_gender
        found = definition_or_family(with_gender(post.get('used'))) if post.get('used') else None
        if action != 'end_delete' and post.get('used') and found is None:
            return JsonResponse({'error': f'There is no family "{post.get("used")}".'}, status=400)
        if action == 'end_add':
            taken, n = {d.upper() for d in item.ends.values_list('designator', flat=True)}, 1
            while f'P{n}' in taken:
                n += 1
            end = HarnessEnd(harness=item, designator=f'P{n}', side=post.get('side') if post.get('side') in ('left', 'right') else '',
                             position=(item.ends.aggregate(n=Max('position'))['n'] or 0) + 1)
            end.used = found
            end.save()
        else:
            end = get_object_or_404(HarnessEnd, pk=post.get('end') or 0, harness=item)
            if action == 'end_delete':
                end.delete()   # with its wires
            else:
                end.used = found
                end.save()
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'shield':   # a shielded set's shield wire joined to a contact on each side ('' on a side: not there)
        name = post.get('set', '').strip()[:20]
        a = item.ends.filter(pk=post.get('a_end') or 0).first()
        b = item.ends.filter(pk=post.get('b_end') or 0).first()
        if not (name and a and b and item.wires.filter(wire_set=name).exists()):
            return JsonResponse({'error': "A set's shield goes from one of its ends to the other."}, status=400)
        a_pin, b_pin = post.get('a_pin', '').strip()[:20], post.get('b_pin', '').strip()[:20]
        shield = item.wires.filter(wire_set=name, set_type='Shield').first()
        if not (a_pin or b_pin):
            if shield:
                shield.delete()
        else:
            group = item.wires.filter(wire_set=name).exclude(set_type='Shield').values_list('wire_group', flat=True).first() or ''
            shield = shield or Wire(harness=item, wire_set=name, set_type='Shield', signal='Shield', colour='grey', wire_group=group)
            shield.from_end, shield.from_pin, shield.to_end, shield.to_pin = a, a_pin, b, b_pin
            shield.save()
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'lead_splice':   # a connector's wire lead spliced to its one wire, or not (then the lead goes on itself)
        end = get_object_or_404(HarnessEnd, pk=post.get('end') or 0, harness=item)
        pin = post.get('pin', '').strip()[:20]
        if pin.lower() not in {n.lower() for n in (lead_colours(end) or {})}:
            return JsonResponse({'error': 'Only a wire lead is spliced so.'}, status=400)
        sp = item.splices.filter(end=end, pin__iexact=pin).first()
        if post.get('on') == '1':
            sp = sp or HarnessSplice(harness=item, end=end, pin=pin)
            sp.lead = True
            sp.save()
        elif sp:
            sp.lead = False
            sp.save(update_fields=['lead'])
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action in ('splice_set', 'splice_group', 'splice_type'):   # a splice's own stretch: its set (its own sets), group, twist
        end = get_object_or_404(HarnessEnd, pk=post.get('end') or 0, harness=item)
        pin = post.get('pin', '').strip()[:20]
        if not pin:
            return JsonResponse({'error': 'Which splice?'}, status=400)
        sp, _ = HarnessSplice.objects.get_or_create(harness=item, end=end, pin=pin)
        value = post.get(action[7:], '').strip()
        if action == 'splice_set':
            if value.startswith('new:'):
                taken, n = set(item.splices.values_list('wire_set', flat=True)), 1
                while f'S{n}' in taken:
                    n += 1
                sp.wire_set, sp.set_type = f'S{n}', 'Straight'
            elif value and value != sp.wire_set:
                mate = item.splices.filter(wire_set=value).exclude(pk=sp.pk).first()
                sp.wire_set = value[:20]
                if mate:
                    sp.set_type, sp.wire_group = mate.set_type, mate.wire_group
            elif not value:
                sp.wire_set, sp.set_type = '', 'Straight'
            sp.save()
        elif action == 'splice_group':
            value = ' '.join(value.split())[:40]
            if sp.wire_set:
                item.splices.filter(wire_set=sp.wire_set).update(wire_group=value)
            else:
                HarnessSplice.objects.filter(pk=sp.pk).update(wire_group=value)
        else:
            if not sp.wire_set or value not in PIN_SET_TYPES:
                return JsonResponse({'error': 'A splice in a set, and a set type.'}, status=400)
            item.splices.filter(wire_set=sp.wire_set).update(set_type=value)
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'bare':   # a shielded set on one side: how much of its wires is out of the shield there (each wire's end
        # there; a splice's own stretch: at its contact or at the splice)
        import json
        try:
            spots = json.loads(post.get('ends') or '[]')
            value = _mm(post.get('bare'), 'The shield', 'unshielded length')
        except (ValueError, ValidationError) as exc:
            return JsonResponse({'error': ' '.join(getattr(exc, 'messages', ['Which wires?']))}, status=400)
        if not isinstance(spots, list) or not spots:
            return JsonResponse({'error': 'Which wires?'}, status=400)
        with transaction.atomic():
            for spot in spots:
                if not isinstance(spot, dict):
                    continue
                if spot.get('wire'):
                    wire = get_object_or_404(Wire, pk=spot['wire'], harness=item)
                    field = 'to_bare' if spot.get('at') == 'to' else 'from_bare'
                    setattr(wire, field, value)
                    wire.save(update_fields=[field])
                elif spot.get('end') and spot.get('pin'):
                    end = get_object_or_404(HarnessEnd, pk=spot['end'], harness=item)
                    sp, _ = HarnessSplice.objects.get_or_create(harness=item, end=end, pin=str(spot['pin'])[:20])
                    field = 'splice_bare' if spot.get('at') == 'splice' else 'bare'
                    setattr(sp, field, value)
                    sp.save(update_fields=[field])
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'length':   # the lengths drawing: the bundle's length, or a connector's (its branch to the bundle); the
        try:                 # connectors break out at its ends (left at 0, right at its length); each wire's length from them
            with transaction.atomic():
                value = _mm(post.get('mm'), 'The length', 'length')
                if post.get('end'):
                    end = get_object_or_404(HarnessEnd, pk=post.get('end'), harness=item)
                    end.reach = value
                    end.save(update_fields=['reach'])
                else:
                    item.trunk = value
                    item.save(update_fields=['trunk'])
                sides = _sides(item)
                for end in item.ends.all():
                    end.along = (item.trunk or 0) if sides.get(end.pk) == 'right' else 0
                    end.save(update_fields=['along'])
                for w in item.ordered_wires():
                    length = _path(w.from_end, w.to_end)
                    if length is not None and w.length != length:
                        Wire.objects.filter(pk=w.pk).update(length=length)
        except ValidationError as exc:
            return JsonResponse({'error': ' '.join(exc.messages)}, status=400)
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action in ('trunk', 'end_place'):   # the Bundle tab: the trunk's length; where a connector breaks out, its branch
        try:
            with transaction.atomic():
                if action == 'trunk':
                    item.trunk = _mm(post.get('trunk'), 'The trunk', 'length')
                    item.save(update_fields=['trunk'])
                    late = [e.designator for e in item.ends.all() if e.along is not None and item.trunk is not None and e.along > item.trunk]
                    if late:
                        raise ValidationError(f'{", ".join(late)} break{"s" if len(late) == 1 else ""} out further along than that.')
                else:
                    end = get_object_or_404(HarnessEnd, pk=post.get('end') or 0, harness=item)
                    end.along = _mm(post.get('along'), end.designator, 'breakout')
                    end.reach = _mm(post.get('reach'), end.designator, 'branch length')
                    if end.along is not None and item.trunk is not None and end.along > item.trunk:
                        raise ValidationError(f'{end.designator}: the trunk is {qty(item.trunk)} mm long.')
                    end.save(update_fields=['along', 'reach'])
        except ValidationError as exc:
            return JsonResponse({'error': ' '.join(exc.messages)}, status=400)
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'lengths':   # each wire's length from the bundle: down its connectors' branches and along the trunk
        done = 0
        for w in item.ordered_wires():
            length = _path(w.from_end, w.to_end)
            if length is not None and w.length != length:
                Wire.objects.filter(pk=w.pk).update(length=length)
                done += 1
        return JsonResponse({**_drawing(item, item.ordered_wires()),
                             'said': f'{done} wire{"" if done == 1 else "s"} given {"its" if done == 1 else "their"} length.'})
    if action in ('mark_add', 'mark_set', 'mark_delete'):   # the bundle mode: put along the bundle between two connectors
        try:
            with transaction.atomic():
                if action != 'mark_add':
                    get_object_or_404(HarnessMark, pk=post.get('mark') or 0, harness=item).delete()
                if action != 'mark_delete':
                    a = get_object_or_404(HarnessEnd, pk=post.get('a_end') or 0, harness=item)
                    b = get_object_or_404(HarnessEnd, pk=post.get('b_end') or 0, harness=item)
                    _marks_on_line(item, a, b, post)
        except ValidationError as exc:
            return JsonResponse({'error': ' '.join(exc.messages)}, status=400)
        return JsonResponse(_drawing(item, item.ordered_wires()))
    if action == 'add':
        a = item.ends.filter(pk=post.get('from_end') or 0).first()
        b = item.ends.filter(pk=post.get('to_end') or 0).first()
        from_pin, to_pin = post.get('from_pin', '').strip()[:20], post.get('to_pin', '').strip()[:20]
        if not (a and b and from_pin and to_pin):
            return JsonResponse({'error': "A wire goes from a connector's pin to a connector's pin."}, status=400)
        if a == b and from_pin.lower() == to_pin.lower():
            return JsonResponse({'error': 'A loopback goes to another pin.'}, status=400)
        lead = (lead_colours(a) or {}).get(from_pin) or (lead_colours(b) or {}).get(to_pin) or ''   # from a wire lead: its colour
        wire = Wire(harness=item, from_end=a, from_pin=from_pin, to_end=b, to_pin=to_pin, colour=wire_colour(lead))
        device = device_signals(item)   # plugged into devices: its signals theirs (TX at one end, what meets it at the other)
        sa, sb = device.get(a.pk, {}).get(from_pin.lower(), ''), device.get(b.pk, {}).get(to_pin.lower(), '')
        if sa or sb:
            from setups.contents import signal_pair
            for field, value in signal_pair(sa, sb).items():
                setattr(wire, field, value)
            take_signal_colour(wire)
        wire.save()
    else:   # one wire; or (its gauge, colour, purpose, taken away) all a splice's wires, from its own row
        ids = [n for n in str(post.get('wire') or '').split(',') if n.strip().isdigit()]
        wires = list(item.wires.filter(pk__in=ids))
        if not wires or (len(wires) > 1 and action not in ('delete', 'colour', 'signal', 'gauge')):
            return JsonResponse({'error': 'Which wire?'}, status=400)
        contact = str(post.get('contact') or '').lower()   # a splice's: the end of each of its wires there ("end id:pin")
        for wire in wires:
            end = post.get('end')
            if contact:
                end = 'from' if f'{wire.from_end_id}:{wire.from_pin.lower()}' == contact else 'to'
            if action == 'delete':
                wire.delete()
            elif action == 'colour':
                wire.colour = wire_colour(post.get('colour'))
                wire.save()
            elif action == 'signal':   # what it is for: PWR, GND, TX+, …; a loopback's other end its own (TX: RX)
                value = ' '.join(post.get('signal', '').split())[:100]
                if end == 'to':
                    wire.to_signal = value
                else:
                    if wire.from_end_id == wire.to_end_id and wire.to_signal in ('', purposes.mate(wire.signal)):
                        wire.to_signal = purposes.mate(value)
                    old, wire.signal = wire.signal, value
                    take_signal_colour(wire, old)
                wire.save()
            elif action == 'gauge':   # a bare number is taken as AWG
                value = ' '.join(post.get('gauge', '').split())
                wire.gauge = (f'{value} AWG' if value.isdigit() else value)[:20]
                wire.save()
            elif action == 'set':
                value = post.get('set', '').strip()
                if value.startswith('new:'):
                    taken, n = set(item.wires.values_list('wire_set', flat=True)), 1
                    while str(n) in taken:
                        n += 1
                    kind = value[4:]
                    wire.wire_set, wire.set_type = str(n), kind if kind in PIN_SET_TYPES else 'Straight'
                elif value.startswith('shield:'):
                    wire.wire_set, wire.set_type = value[7:][:20], 'Shield'
                elif wire.wire_set == value:
                    pass
                elif value:
                    mate = item.wires.filter(wire_set=value).exclude(pk=wire.pk).exclude(set_type='Shield').first()
                    wire.wire_set, wire.set_type = value[:20], mate.set_type if mate else 'Straight'
                    if mate:   # into the set's group too
                        wire.wire_group = mate.wire_group
                else:
                    wire.wire_set, wire.set_type = '', 'Straight'
                wire.save()
            elif action == 'group':   # a name tag over sets: the wire's whole set goes into it (a wire in no set: just it)
                value = ' '.join(post.get('group', '').split())[:40]
                if wire.wire_set:
                    item.wires.filter(wire_set=wire.wire_set).update(wire_group=value)
                else:
                    Wire.objects.filter(pk=wire.pk).update(wire_group=value)
            elif action == 'set_type':   # the whole set goes together so now; or this wire is the set's shield
                kind = post.get('type', '')
                if not wire.wire_set or kind not in SET_TYPES:
                    return JsonResponse({'error': 'A wire in a set, and a set type.'}, status=400)
                if kind == 'Shield':
                    wire.set_type = 'Shield'
                    wire.save()
                else:
                    Wire.objects.filter(pk=wire.pk).update(set_type=kind)
                    item.wires.filter(wire_set=wire.wire_set).exclude(set_type='Shield').update(set_type=kind)
            else:
                return JsonResponse({'error': 'Nothing to do.'}, status=400)
    return JsonResponse(_drawing(item, item.ordered_wires()))


# -- Editing as tables -------------------------------------------------------------------------------

def _definition(number, row):
    """The item definition (or family) a row names."""
    if not number:
        return None
    definition = definition_or_family(number)
    if definition is None:
        raise ValidationError(f'Row {row}: there is no item definition or family "{number}".')
    return definition


def _number(text, row, what):
    if not text:
        return None
    try:
        value = Decimal(text.replace(',', '.'))
    except InvalidOperation:
        raise ValidationError(f'Row {row}: the {what} "{text}" is not a number.')
    if not value.is_finite() or value < 0:
        raise ValidationError(f'Row {row}: the {what} can\'t be below zero.')
    return value


def _edit(request, harness, title, columns, records, values, apply):
    """A page editing ``records`` of ``harness`` as a table: ``apply(row, record or None, values)`` saves one row."""
    if request.method == 'POST':
        try:
            with transaction.atomic():
                for row, record_id, gone, cells in rows.read(request.POST, columns):
                    record = next((r for r in records if r.pk == record_id), None) if record_id else None
                    if record_id and record is None:
                        continue
                    if gone:
                        record.delete()
                    else:
                        apply(row, record, cells)
        except ValidationError as exc:
            errors(request, exc)
            return redirect(request.path)
        messages.success(request, f'{title} of {harness.number} is saved.')
        return redirect(harness)
    return render(request, 'harnesses/edit.html', {
        'harness': harness, 'title': title, 'columns': columns, 'rows': rows.rows(records, values, blank=5),
        'definition_numbers': choices_of_definitions(),
        'wire_colours': COLOURS + sorted({c for c in harness.wires.values_list('colour', flat=True) if c and c not in COLOURS})})


@login_required
def ends(request, pk):
    item = get_object_or_404(Harness, pk=pk)
    columns = [rows.Column('designator', 'Connector', width='80px'), rows.Column('definition', 'Connector item definition or family', datalist='definitions', width='220px')]
    records = list(item.ends.select_related('definition', 'family'))

    def apply(row, end, cells):
        if not cells['designator']:
            raise ValidationError(f'Row {row}: give the connector a name, e.g. P1.')
        clash = item.ends.filter(designator__iexact=cells['designator']).exclude(pk=getattr(end, 'pk', None))
        if clash.exists():
            raise ValidationError(f'Row {row}: there is already a connector {cells["designator"]}.')
        end = end or HarnessEnd(harness=item, position=item.ends.count())
        end.designator, end.used = cells['designator'][:30], _definition(cells['definition'], row)
        end.save()
    return _edit(request, item, 'The connectors', columns, records,
                 lambda e: {'designator': e.designator, 'definition': e.used_name}, apply)


@login_required
def pinout(request, pk):
    item = get_object_or_404(Harness, pk=pk)
    end_list = list(item.ends.all())
    if not end_list:
        messages.error(request, 'Give the harness its ends first.')
        return redirect('harnesses:ends', pk)
    choices = [(e.pk, e.designator) for e in end_list]
    columns = [rows.Column('from_end', 'From', 'select', choices), rows.Column('from_pin', 'Pin', width='60px'),
               rows.Column('to_end', 'To', 'select', choices), rows.Column('to_pin', 'Pin', width='60px'),
               rows.Column('signal', 'Signal', width='120px'), rows.Column('wire_group', 'Group', width='100px'),
               rows.Column('wire_set', 'Set', width='60px'),
               rows.Column('set_type', 'Set type', 'select', [(t, t) for t in SET_TYPES]),
               rows.Column('colour', 'Colour', datalist='wire-colours', width='110px'), rows.Column('gauge', 'Gauge', width='80px'),
               rows.Column('length', 'Length (mm)', 'number', width='80px'), rows.Column('definition', 'Wire item definition or family', datalist='definitions', width='160px')]
    ends_by_id = {e.pk: e for e in end_list}
    records = item.ordered_wires()

    def apply(row, wire, cells):
        a, b = ends_by_id.get(int(cells['from_end'] or 0)), ends_by_id.get(int(cells['to_end'] or 0))
        if a is None or b is None or not cells['from_pin'] or not cells['to_pin']:
            raise ValidationError(f'Row {row}: a wire goes from a connector\'s pin to a connector\'s pin.')
        signal, wire_set = cells['signal'], cells['wire_set']
        set_type = cells['set_type'] if cells['set_type'] in SET_TYPES else 'Straight'
        wire = wire or Wire(harness=item)
        wire.from_end, wire.from_pin, wire.to_end, wire.to_pin = a, cells['from_pin'][:20], b, cells['to_pin'][:20]
        wire.signal, wire.wire_set, wire.gauge, wire.set_type = signal[:100], wire_set[:20], cells['gauge'][:20], set_type
        wire.wire_group = ' '.join(cells['wire_group'].split())[:40]
        wire.colour = wire_colour(cells['colour'])
        if cells['colour'] and not wire.colour:
            raise ValidationError(f'Row {row}: "{cells["colour"]}" is not a colour: a base colour ({", ".join(BASE_COLOURS)}), '
                                  'maybe with one or two stripes: white/red, white/blue/red.')
        if not wire.colour:   # none given: its signal's (Signal colours)
            take_signal_colour(wire)
        wire.length, wire.used = _number(cells['length'], row, 'length'), _definition(cells['definition'], row)
        wire.save()
    return _edit(request, item, 'The pinout', columns, records, lambda w: {
        'from_end': w.from_end_id, 'from_pin': w.from_pin, 'to_end': w.to_end_id, 'to_pin': w.to_pin, 'signal': w.signal,
        'wire_group': w.wire_group, 'wire_set': w.wire_set, 'set_type': w.set_type, 'colour': w.colour, 'gauge': w.gauge,
        'length': f'{w.length.normalize():f}' if w.length is not None else '', 'definition': w.used_name}, apply)


@login_required
def items(request, pk):
    item = get_object_or_404(Harness, pk=pk)
    columns = [rows.Column('definition', 'Item definition or family', datalist='definitions', width='180px'), rows.Column('quantity', 'Quantity', 'number', width='90px'),
               rows.Column('note', 'Note', width='240px')]

    def apply(row, line, cells):
        quantity = _number(cells['quantity'], row, 'quantity')
        definition = _definition(cells['definition'], row)
        if definition is None or not quantity:
            raise ValidationError(f'Row {row}: give the item definition and how many.')
        line = line or HarnessItem(harness=item)
        line.used, line.quantity, line.note = definition, quantity, cells['note'][:200]
        line.save()
    return _edit(request, item, 'The other items', columns, list(item.items.select_related('definition', 'family')),
                 lambda i: {'definition': i.used_name, 'quantity': f'{i.quantity.normalize():f}', 'note': i.note}, apply)


# -- Versions ------------------------------------------------------------------------------------------

@login_required
@require_POST
def save_version(request, pk):
    item = get_object_or_404(Harness, pk=pk)
    try:
        version = versions.save(item, request.user, request.POST.get('note', ''))
        messages.success(request, f'{item.number} is saved as v{version.number}.')
    except ValidationError as exc:
        errors(request, exc)
    return redirect(item)


@login_required
def version(request, pk, number):
    item = get_object_or_404(Harness, pk=pk)
    saved = get_object_or_404(HarnessVersion, harness=item, number=number)
    return render(request, 'harnesses/version.html', {'harness': item, 'version': saved, 'data': saved.data, 'definitions': parts_of(saved.data)})


@login_required
@require_POST
def restore(request, pk, number):
    item = get_object_or_404(Harness, pk=pk)
    versions.restore(item, get_object_or_404(HarnessVersion, harness=item, number=number))
    messages.success(request, f'{item.number} is as it was in v{number}: save a version to keep it.')
    return redirect(item)


# -- Harnesses built: each a record with an asset tag -------------------------------------------------------------------

@transaction.atomic
def build(harness, number, version, user, take_from=None):
    """A harness built: a record of it with its asset tag (``number``), of the version it is built to (else as it is
    now), being built, with a checklist of its wires; what it is made of taken out of ``take_from`` when given."""
    from records.models import Record, RecordCheck
    from records.service import event
    number = (number or '').strip()
    if not number:
        raise ValidationError('Give it an asset tag.')
    if Record.objects.filter(tag__iexact=number).exists():
        raise ValidationError(f'There is already an asset {number}.')
    data = version.data if version else harness.snapshot()
    if not data.get('wires'):
        raise ValidationError(f'{harness.number} has no pinout yet.')
    asset = Record.objects.create(tag=number[:100], harness=harness, version=version.number if version else None,
                                  status=Record.Status.BUILDING, built_by=user, built_on=date.today())
    RecordCheck.objects.bulk_create(RecordCheck(
        record=asset, position=i, wire=f'{w["from"]}:{w["from_pin"]} → {w["to"]}:{w["to_pin"]}', between=f'{w["from"]} → {w["to"]}',
        signal=w.get('signal', ''), colour=w.get('colour', ''), wire_set=w.get('set', '')) for i, w in enumerate(data['wires']))
    if take_from is not None:
        for definition, quantity in parts_of(data):
            take = stock.use_any if isinstance(definition, DefinitionGroup) else stock.use
            take(definition, quantity, take_from, user, note=f'built into {asset.tag}')
    event(asset, 'built', user, f'{harness.number}' + (f' v{version.number}' if version else ''))
    return asset


@login_required
@require_POST
def unit_add(request, pk):
    item = get_object_or_404(Harness, pk=pk)
    version_pk = request.POST.get('version')
    chosen = item.versions.filter(pk=version_pk).first() if version_pk else None
    where = Location.objects.filter(pk=request.POST.get('take_from') or 0).first()
    try:
        asset = build(item, request.POST.get('serial'), chosen, request.user, where)
    except ValidationError as exc:
        errors(request, exc)
        return redirect(item)
    return redirect(asset)
