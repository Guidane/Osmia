"""What a setup holds (``rows``): its devices and the harnesses between them; changing it (``place``, ``take_away``,
``copy``, ``connect``, ``plug``); what is wrong with it (``problems``) and what building it needs (``needs``)."""
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Placement, Setup

FIELDS = ('kind', 'device_id', 'label', 'x', 'y', 'w', 'h', 'harness_id', 'ends', 'handles')


def spot(value):
    """Where a placed harness's end plugs in, from its placement's ``ends``: (device key, connector id); (None, None)
    when it is not plugged in. (Older rows: just the device key.)"""
    if isinstance(value, (list, tuple)):
        return (value[0], value[1]) if len(value) > 1 else (value[0], None)
    return (value or None, None)


def family_of(thing):
    """The family a harness end or a device connector is of (its item definition's, its branch's, its own), or None."""
    if thing is None:
        return None
    if thing.family_id:
        return thing.family_id
    if thing.branch_id:
        return thing.branch.family_id
    return thing.definition.family_id if thing.definition_id else None


def _row(placement):
    return {'key': placement.key, **{f: getattr(placement, f) for f in FIELDS}}


def rows(setup):
    """{key: {kind, device_id, label, x, y, harness_id, ends, handles, key}} of ``setup``, in the order they came in."""
    if setup is None:
        return {}
    return {p.key: _row(p) for p in Placement.objects.filter(setup=setup)}


@transaction.atomic
def place(setup, key=None, **fields):
    """Set what ``key`` is in ``setup`` (a new key: something added): the fields given, the rest as it is now."""
    current = rows(setup).get(key) if key else None
    if key and current is None:
        raise ValidationError('That is not in this setup.')
    values = {f: v for f, v in (current or {}).items() if f in FIELDS}
    values.update(fields)
    values.setdefault('ends', {})
    values.setdefault('handles', {})
    key = key or uuid.uuid4().hex[:12]
    Placement.objects.update_or_create(setup=setup, key=key, defaults=values)
    return key


@transaction.atomic
def take_away(setup, key):
    """``key`` is no longer in ``setup``. Harnesses plugged into a device taken away come out of it."""
    now = rows(setup)
    if key not in now:
        raise ValidationError('That is not in this setup.')
    Placement.objects.filter(setup=setup, key=key).delete()
    if now[key]['kind'] == 'device':
        for row in now.values():
            if row['kind'] == 'harness' and any(spot(v)[0] == key for v in row['ends'].values()):
                place(setup, row['key'], ends={e: v for e, v in row['ends'].items() if spot(v)[0] != key})


@transaction.atomic
def copy(setup, name, user=None):
    """A new setup in the same project with everything ``setup`` has now (the harnesses are the same ones, placed in
    both)."""
    new = Setup.objects.create(name=name, description=setup.description, in_project=setup.in_project,
                               department=setup.department, owner=user or setup.owner)
    for key, row in rows(setup).items():
        Placement.objects.create(setup=new, key=key, **{f: row[f] for f in FIELDS})
    return new


@transaction.atomic
def signal_pair(sa, sb):
    """A wire between device pins carrying ``sa`` and ``sb``: its signal (at ``sa``'s end) and, when ``sb`` isn't what
    that signal expects there (the Signals page's: TX: RX, PWR: PWR), its own signal at the other end."""
    from harnesses.models import mate_of, signal_key
    signal = sa or (mate_of(sb) if sb else '')
    there = sb if sb and signal_key(sb) != signal_key(mate_of(signal)) else ''
    return {'signal': signal, 'to_signal': there}


def wire_signals(pa, pb):
    """``signal_pair`` of the device pins ``pa`` and ``pb``."""
    return signal_pair(pa.signal, pb.signal)


def occupant(setup, key, connector_id, now=None):
    """What already plugs into the device ``key``'s connector in ``setup``: (its harness's key, the harness, its end), or
    None."""
    from harnesses.models import Harness, HarnessEnd
    now = now if now is not None else rows(setup)
    for row_key, row in now.items():
        if row['kind'] != 'harness':
            continue
        for end_id, value in row['ends'].items():
            if spot(value) == (key, connector_id):
                end = HarnessEnd.objects.filter(pk=end_id, harness_id=row['harness_id']).first()
                if end is not None:
                    return row_key, Harness.objects.get(pk=row['harness_id']), end
    return None


def _free_designator(harness):
    taken = {d.lower() for d in harness.ends.values_list('designator', flat=True)}
    n = 1
    while f'p{n}' in taken:
        n += 1
    return f'P{n}'


def merge(setup, into, other):
    """``other`` (a harness of ``setup``) made part of ``into``: its connectors (renamed where the name is taken), wires,
    splices, groups, bundle marks and other items moved over, its sets kept apart; plugged in where it was; ``other``
    itself archived, empty. Not one that has been built (its records name it)."""
    from harnesses.models import HarnessGroup, HarnessItem, HarnessMark, HarnessSplice, Wire
    if other.records.exists():
        raise ValidationError(f'{other.number} has been built: it can\'t be made part of {into.number}.')
    now = rows(setup)
    mine = next(k for k, r in now.items() if r['kind'] == 'harness' and r['harness_id'] == into.pk)
    theirs = next(k for k, r in now.items() if r['kind'] == 'harness' and r['harness_id'] == other.pk)
    taken_sets = set(into.wires.exclude(wire_set='').values_list('wire_set', flat=True)) | \
        set(into.splices.exclude(wire_set='').values_list('wire_set', flat=True))
    renamed = {}

    def set_name(name):   # one of its sets: a name of its own in ``into`` (two harnesses' set 1 are not one set)
        if not name:
            return name
        if name not in renamed:
            new, n = name, 1
            while new in taken_sets:
                n += 1
                new = f'{name}-{n}'[:20]
            taken_sets.add(new)
            renamed[name] = new
        return renamed[name]
    position = into.ends.count()
    for end in other.ends.order_by('position', 'pk'):
        if into.ends.filter(designator__iexact=end.designator).exists():
            end.designator = _free_designator(into)
        end.harness, end.position = into, position
        position += 1
        end.save()
    for wire in Wire.objects.filter(harness=other):
        wire.harness, wire.wire_set = into, set_name(wire.wire_set)
        wire.save()
    for splice in HarnessSplice.objects.filter(harness=other):
        splice.harness, splice.wire_set = into, set_name(splice.wire_set)
        splice.save()
    for group in HarnessGroup.objects.filter(harness=other):
        if into.groups.filter(name=group.name).exists():
            group.delete()   # (the group of that name ``into`` has already: its wires go into it)
        else:
            group.harness = into
            group.save()
    HarnessItem.objects.filter(harness=other).update(harness=into)
    HarnessMark.objects.filter(harness=other).update(harness=into)
    plugged = dict(now[mine]['ends'])
    plugged.update(now[theirs]['ends'])
    place(setup, mine, ends=plugged)
    Placement.objects.filter(setup=setup, key=theirs).delete()
    from web.archive import archive
    archive(other, title=f'{other} (made part of {into.number})')
    return into


@transaction.atomic
def combine(setup, ends, pairs, definitions=(None, None)):
    """A harness drawn from or to a connector a harness plugs into already: that harness grows (a connector of its own
    plugged in at the other end; two harnesses there: one, the second made part of the first), and the wires ``pairs``
    are added between the two. None when neither connector has a harness: a new one is made (``connect``)."""
    from harnesses.models import HarnessEnd, Wire, take_signal_colour
    from inventory.models import mating
    now = rows(setup)
    if ends[0] == ends[1]:
        raise ValidationError('Pick two different connectors.')
    for key, connector in ends:
        if key not in now or now[key]['device_id'] != connector.device_id:
            raise ValidationError('That connector is not in this setup.')
    found = [occupant(setup, key, connector.pk, now) for key, connector in ends]
    if not any(found):
        return None
    harness = (found[0] or found[1])[1]
    if found[0] and found[1] and found[0][1].pk != found[1][1].pk:
        merge(setup, found[0][1], found[1][1])
        found[1] = (found[0][0], harness, HarnessEnd.objects.get(pk=found[1][2].pk))
    key_of = next(k for k, r in rows(setup).items() if r['kind'] == 'harness' and r['harness_id'] == harness.pk)
    made = []
    for (key, connector), there, definition in zip(ends, found, definitions):
        if there:
            made.append(there[2])
            continue
        end = HarnessEnd(harness=harness, designator=_free_designator(harness), position=harness.ends.count())
        end.used = definition or mating(connector.used)
        end.save()
        plugged = dict(rows(setup)[key_of]['ends'])
        plugged[str(end.pk)] = [key, connector.pk]
        place(setup, key_of, ends=plugged)
        made.append(end)
    pins = [{p.number: p for p in c.pins.all()} for _, c in ends]
    for a, b in pairs:
        pa, pb = pins[0].get(a), pins[1].get(b)
        if pa is None or pb is None:
            raise ValidationError(f'There is no pin {a if pa is None else b} on that connector.')
        same = Wire.objects.filter(harness=harness, from_end=made[0], from_pin__iexact=a, to_end=made[1], to_pin__iexact=b).exists() or \
            Wire.objects.filter(harness=harness, from_end=made[1], from_pin__iexact=b, to_end=made[0], to_pin__iexact=a).exists()
        if same:
            continue
        in_set = pa if pa.wire_set else pb
        wire = Wire(harness=harness, from_end=made[0], from_pin=a, to_end=made[1], to_pin=b, **wire_signals(pa, pb),
                    wire_set=in_set.wire_set, set_type=in_set.set_type, wire_group=pa.wire_group or pb.wire_group)
        take_signal_colour(wire)   # its signal's colour (the Signals page's), but a lead's own
        wire.save()
    return harness


def connect(setup, ends, name, pairs, definitions=(None, None)):
    """A new harness between two connectors in ``setup``, placed and plugged in: ``ends`` [(device key, connector)]
    its P1 and P2 (``item definitions``: what each is made of, an item definition or a family; none: the other gender
    of the device connector's family), ``pairs`` [(pin of the first, pin of the
    second)] its wires, with the signals and sets of the pins."""
    from harnesses.models import Harness, HarnessEnd, Wire, take_signal_colour
    now = rows(setup)
    if ends[0] == ends[1]:
        raise ValidationError('Pick two different connectors.')
    for key, connector in ends:
        if key not in now or now[key]['device_id'] != connector.device_id:
            raise ValidationError('That connector is not in this setup.')
    harness = Harness.objects.create(setup=setup, name=name.strip()[:200] or 'Harness')
    made = []
    from inventory.models import mating
    for i, ((_, connector), definition) in enumerate(zip(ends, definitions)):
        end = HarnessEnd(harness=harness, designator=f'P{i + 1}', position=i)
        end.used = definition or mating(connector.used)   # none given: what mates with the device's (its other gender)
        end.save()
        made.append(end)
    pins = [{p.number: p for p in c.pins.all()} for _, c in ends]
    for a, b in pairs:
        pa, pb = pins[0].get(a), pins[1].get(b)
        if pa is None or pb is None:
            raise ValidationError(f'There is no pin {a if pa is None else b} on that connector.')
        in_set = pa if pa.wire_set else pb
        wire = Wire(harness=harness, from_end=made[0], from_pin=a, to_end=made[1], to_pin=b, **wire_signals(pa, pb),
                    wire_set=in_set.wire_set, set_type=in_set.set_type, wire_group=pa.wire_group or pb.wire_group)
        take_signal_colour(wire)   # its signal's colour (the Signals page's), but a lead's own
        wire.save()
    place(setup, kind='harness', harness_id=harness.pk,
          ends={str(end.pk): [key, connector.pk] for end, (key, connector) in zip(made, ends)})
    between = {ends[0][0], ends[1][0]}
    for wanted in setup.harness_requests.filter(status='open'):   # what someone asked for between these two: made
        if {wanted.a, wanted.b} == between:
            close_request(wanted, wanted.Status.DONE, harness=harness)
    return harness


def sockets(setup, now=None):
    """The device connectors of ``setup`` a harness end can plug into: [(value "key:connector id", label, device key,
    connector)], by device then connector."""
    from devices.models import Connector
    now = now if now is not None else rows(setup)
    placed = [(k, r) for k, r in now.items() if r['kind'] == 'device' and r['device_id']]
    connectors = {}
    for c in Connector.objects.filter(device_id__in={r['device_id'] for _, r in placed}).select_related('device', 'definition', 'branch'):
        connectors.setdefault(c.device_id, []).append(c)
    out = []
    for key, row in placed:
        for c in connectors.get(row['device_id'], []):
            out.append((f'{key}:{c.pk}', f'{row["label"] or c.device.number} {c.designator}{" · " + c.name if c.name else ""}', key, c))
    return out


def plug(setup, harness, wanted=None):
    """How ``harness``'s ends plug in: {end id: [device key, connector id]}. ``wanted`` ({end id: "key:connector id"})
    where given; else, for each end, the one free connector of the setup of the end's family (when there is just
    one)."""
    now = rows(setup)
    choices = sockets(setup, now)
    by_value = {value: (key, c) for value, _, key, c in choices}
    out = {}
    if wanted:
        for end_id, value in wanted.items():
            if value in by_value:
                key, c = by_value[value]
                out[str(end_id)] = [key, c.pk]
        return out
    taken = {spot(v) for r in now.values() if r['kind'] == 'harness' for v in r['ends'].values()}
    for end in harness.ends.select_related('definition', 'branch'):
        mine = family_of(end)
        fits = [(key, c) for _, _, key, c in choices if mine and family_of(c) == mine and (key, c.pk) not in taken]
        if len(fits) == 1:
            out[str(end.pk)] = [fits[0][0], fits[0][1].pk]
            taken.add((fits[0][0], fits[0][1].pk))
    return out


def problems(setup, now=None):
    """What is wrong with ``setup``: [(key, message)]: a harness end not plugged in, two in one connector, a wire on a
    pin the device connector hasn't, a wire whose signal is not the pin's."""
    return [(key, message) for key, _, message in problems_of(setup, now)]


def problems_of(setup, now=None):
    """``problems``, each with what of the harness it is about: [(key, harness end or wire, message)]."""
    from devices.models import Connector
    from harnesses.models import HarnessEnd, Wire, far_label, mates, signal_key
    now = now if now is not None else rows(setup)
    found, taken = [], {}
    known = mates()
    for key, row in now.items():
        if row['kind'] != 'harness':
            continue
        ends = {e.pk: e for e in HarnessEnd.objects.filter(harness_id=row['harness_id']).select_related('harness')}
        plugged = {}
        for end in ends.values():
            where, connector_id = spot(row['ends'].get(str(end.pk)))
            label = f'{end.harness.number} {end.designator}'
            if where is None or where not in now:
                found.append((key, end, f'{label} is not plugged in.'))
                continue
            target = now[where]
            connector = Connector.objects.filter(pk=connector_id or 0, device_id=target['device_id']).select_related('device').first()
            if connector is None:
                found.append((key, end, f'{label} is plugged into {target["label"] or "a device"}, but not into one of its connectors.'))
                continue
            plugged[end.pk] = connector
            spot_at = (where, connector.pk)
            if spot_at in taken:
                found.append((key, end, f'{label} and {taken[spot_at]} both plug into {target["label"] or connector.device.number} {connector.designator}.'))
            taken[spot_at] = label
        for wire in Wire.objects.filter(harness_id=row['harness_id']):   # each wire's pins: there, and carrying what they do
            for end_id, pin in ((wire.from_end_id, wire.from_pin), (wire.to_end_id, wire.to_pin)):
                connector = plugged.get(end_id)
                if connector is None or not pin:   # no pin: a shield not joined on that side
                    continue
                device_pin = connector.pins.filter(number__iexact=pin).first()
                if device_pin is None:
                    found.append((key, wire, f'{connector} has no pin {pin} ({ends[end_id].harness.number} {wire}).'))
                else:   # at its own end its signal, at the other what that expects (TX: RX, PWR: PWR) or its own there
                    carries = wire.signal if end_id == wire.from_end_id and pin == wire.from_pin else far_label(wire, known)
                    if carries and device_pin.signal and signal_key(carries) != signal_key(device_pin.signal):
                        found.append((key, wire, f'{ends[end_id].harness.number} {wire}: the wire carries "{carries}" there, '
                                           f'{connector}:{pin} is "{device_pin.signal}".'))
    return found


def needs(setup):
    """What building ``setup`` once takes: (devices [(device, count)], harnesses [(harness, count)],
    item definitions [(item definition, needed, on hand, on order)])."""
    from devices.models import Device
    from harnesses.models import Harness
    from orders.service import on_order
    device_count, harness_count = {}, {}
    for row in rows(setup).values():
        if row['kind'] == 'device' and row['device_id']:
            device_count[row['device_id']] = device_count.get(row['device_id'], 0) + 1
        elif row['kind'] == 'harness' and row['harness_id']:
            harness_count[row['harness_id']] = harness_count.get(row['harness_id'], 0) + 1
    devices = [(d, device_count[d.pk]) for d in Device.objects.filter(pk__in=device_count).select_related('definition', 'family')]
    harnesses = [(h, harness_count[h.pk]) for h in Harness.objects.filter(pk__in=harness_count)]
    definitions = {}
    for device, n in devices:
        if device.used is not None:
            definitions[device.used] = definitions.get(device.used, Decimal(0)) + n
    for harness, n in harnesses:
        for definition, quantity in harness.parts_list():
            definitions[definition] = definitions.get(definition, Decimal(0)) + quantity * n
    return devices, harnesses, [(definition, quantity, definition.on_hand, on_order(definition))
                                for definition, quantity in sorted(definitions.items(), key=lambda pq: pq[0].number)]


# -- Asking for a harness between two devices ----------------------------------------------------------------------

def ask_harness(setup, a, b, text, ask, user):
    """``user`` asks for a harness between the devices ``a`` and ``b`` of ``setup``; who is asked (else the
    administrators) hears of it."""
    from django.contrib.auth import get_user_model
    from web.notify import notify
    from .models import HarnessRequest
    now = rows(setup)
    if not text.strip():
        raise ValidationError('Say what is needed.')
    if any(now.get(k, {}).get('kind') != 'device' for k in (a, b)):
        raise ValidationError('Pick two devices of this setup.')
    wanted = HarnessRequest.objects.create(setup=setup, a=a, b=b, request=text.strip(), ask=ask, created_by=user)
    people = [ask] if ask else list(get_user_model().objects.filter(is_superuser=True, is_active=True))
    people = [p for p in people if p != user] or people
    notify(people, f'{user or "Someone"} asks for a harness between {label_of(now, a)} and {label_of(now, b)}: {wanted.request[:200]}',
           wanted.get_absolute_url())
    return wanted


def close_request(wanted, status, user=None, harness=None):
    """A harness request made (with ``harness``) or cancelled; who asked hears."""
    from django.utils import timezone
    from web.notify import notify
    if wanted.status != wanted.Status.OPEN:
        raise ValidationError('That request is closed already.')
    wanted.status, wanted.harness, wanted.closed_at = status, harness, timezone.now()
    wanted.save(update_fields=['status', 'harness', 'closed_at'])
    if wanted.created_by and wanted.created_by != user:
        what = f'{harness} is made' if harness else (f'{user} made it' if status == wanted.Status.DONE else f'{user or "Someone"} won\'t make it')
        notify([wanted.created_by], f'The harness you asked for: {what}.', wanted.get_absolute_url())


def label_of(now, key):
    from devices.models import Device
    row = now.get(key) or {}
    device = Device.objects.filter(pk=row.get('device_id')).first()
    return row.get('label') or (device.number if device else '?')
