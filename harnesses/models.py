"""Harnesses: each belongs to a setup. Its ends (each a connector, plugged into a device's connector), its pinout
(wires from an end's pin to another end's pin), extra items (contacts, ties, sleeving), saved as versions. Each one
built is an asset (``assets``) with a checklist of its wires, placed and verified."""
from collections import OrderedDict
from decimal import Decimal

from django.db import models, transaction
from django.urls import reverse

from devices.models import SET_TYPES as PIN_SET_TYPES, Connector, pin_order
from inventory.models import ItemDefinition, DefinitionOrFamily, definition_or_family
from web.models import Version

SET_TYPES = PIN_SET_TYPES + ['Shield']   # a shield's drain wire too
# a wire's (or a lead's) colour: one of the base colours, or a base colour with one or two stripes round it ("white/red",
# "white/blue/red"; the earth's "green/yellow")
BASE_COLOURS = ['black', 'brown', 'red', 'orange', 'yellow', 'green', 'blue', 'violet', 'grey', 'white', 'pink', 'turquoise']
COLOURS = BASE_COLOURS + ['green/yellow']   # (the ones to pick from at once)


def wire_colour(text):
    """``text`` as a wire colour ("white/red": base colour, then its stripes, at most two): '' when it isn't one."""
    parts = [p.strip().lower() for p in str(text or '').split('/')]
    parts = ['grey' if p == 'gray' else 'violet' if p == 'purple' else p for p in parts]
    if not parts or len(parts) > 3 or any(p not in BASE_COLOURS for p in parts) or len(set(parts)) < len(parts):
        return ''
    return '/'.join(parts)


class Harness(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        RELEASED = 'released', 'Released'
        OBSOLETE = 'obsolete', 'Obsolete'

    setup = models.ForeignKey('setups.Setup', on_delete=models.SET_NULL, related_name='harnesses', verbose_name='setup',
                              null=True, blank=True)   # (a harness on its own, in no setup, too: its setup archived, it stays)
    number = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.DRAFT)
    notes = models.TextField(blank=True)
    trunk = models.DecimalField('trunk length (mm)', max_digits=9, decimal_places=1, null=True, blank=True)   # the bundle
    version = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['number']
        verbose_name_plural = 'harnesses'

    def __str__(self):
        return f'{self.number} {self.name}'

    def get_absolute_url(self):
        return reverse('harnesses:harness', args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.number:
            with transaction.atomic():
                last = Harness.objects.select_for_update().order_by('-pk').values_list('pk', flat=True).first() or 0
                self.number = f'H-{last + 1:04d}'
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)

    def ordered_wires(self):
        return sorted(self.wires.select_related('from_end', 'to_end', 'definition', 'family'),
                      key=lambda w: (w.from_end.designator, w.to_end.designator, pin_order(w.from_pin)))

    def parts_list(self):
        """What it is made of now: [(item definition, quantity)]."""
        return parts_of(self.snapshot())

    def problems(self):
        """What is wrong with its pinout: [(wire or end or None, message)]. (What it plugs into, and whether the
        devices' pins fit, is its setup's to say: ``setups.contents.problems``.)"""
        found, joined = [], {}
        for wire in self.ordered_wires():   # a pin with several wires is a splice; the same two pins joined twice isn't
            pair = frozenset(((wire.from_end_id, wire.from_pin.lower()), (wire.to_end_id, wire.to_pin.lower())))
            joined.setdefault(pair, []).append(wire)
        for wires in joined.values():
            if len(wires) > 1:
                found.append((wires[1], f'{wires[0]} is there {len(wires)} times.'))
        used = {(e, p.lower()) for pair in joined for e, p in pair}
        for end in self.ends.select_related('definition__family', 'family', 'branch__family'):   # every wire lead used
            loose = [f'{n} ({c})' for n, c in (lead_colours(end) or {}).items() if (end.pk, n.lower()) not in used]
            if loose:
                many = len(loose) > 1
                found.append((end, f'{end.designator}: lead{"s" if many else ""} {", ".join(loose)} {"are" if many else "is"} neither '
                                   'spliced nor connected to another connector.'))
        return found

    def all_problems(self):
        """Its own ``problems`` and those its setup finds with how it is plugged in (not plugged in, two in one
        connector): [(wire or end or None, message)]. Which device pin is wrong for a wire is not said here (the setup's
        diagram marks its harness)."""
        found = self.problems()
        if self.setup_id:
            from setups.contents import problems_of
            from setups.models import Placement
            mine = set(Placement.objects.filter(setup_id=self.setup_id, harness=self).values_list('key', flat=True))
            found += [(thing, message) for key, thing, message in problems_of(self.setup) if key in mine and not isinstance(thing, Wire)]
        return found

    def leads(self):
        """Its ends' wire leads: {end id: {contact: colour}} (the ends that have them)."""
        return {e.pk: found for e in self.ends.select_related('definition__family', 'family', 'branch__family')
                if (found := lead_colours(e)) is not None}

    def snapshot(self):
        splices = [s for s in self.splices.select_related('end') if s.wire_set or s.wire_group or s.bare is not None or s.splice_bare is not None or s.lead]
        return {'name': self.name, 'description': self.description, 'notes': self.notes,
                'ends': [{'designator': e.designator, 'definition': e.used_name} for e in self.ends.select_related('definition', 'family')],
                'wires': [{'from': w.from_end.designator, 'from_pin': w.from_pin, 'to': w.to_end.designator, 'to_pin': w.to_pin,
                           'signal': w.signal, 'to_signal': w.to_signal, 'set': w.wire_set, 'set_type': w.set_type, 'colour': w.colour, 'gauge': w.gauge,
                           'length': str(w.length) if w.length is not None else None, 'definition': w.used_name,
                           **({'group': w.wire_group} if w.wire_group else {}),   # (only when there is one: older versions have none)
                           **({'from_bare': str(w.from_bare)} if w.from_bare is not None else {}),
                           **({'to_bare': str(w.to_bare)} if w.to_bare is not None else {})}
                          for w in self.ordered_wires()],
                'items': [{'definition': i.used_name, 'quantity': str(i.quantity), 'note': i.note}
                          for i in self.items.select_related('definition', 'family')],
                **({'groups': [{'name': g.name, 'length': str(g.length) if g.length is not None else None,
                                'bundled': str(g.bundled) if g.bundled is not None else None} for g in self.groups.all()]}
                   if self.groups.exists() else {}),   # (only when there are: older versions have none)
                **({'bundle': self.bundle()} if self.has_bundle() else {}),
                **({'splices': [{'at': s.end.designator, 'pin': s.pin, 'set': s.wire_set, 'set_type': s.set_type, 'group': s.wire_group,
                                 **({'bare': str(s.bare)} if s.bare is not None else {}),
                                 **({'splice_bare': str(s.splice_bare)} if s.splice_bare is not None else {}),
                                 **({'lead': True} if s.lead else {})}
                                for s in splices]}
                   if splices else {})}   # (only when there are: older versions have none)

    def has_bundle(self):
        return (self.trunk is not None or self.marks.exists()
                or self.ends.filter(models.Q(along__isnull=False) | models.Q(reach__isnull=False)).exists())

    def bundle(self):
        """Its bundle as data: the trunk's length, where each connector breaks out of it and how long its branch is, and
        what is put along it (ties, sleeves, shrink, where shields are stripped, splices, labels)."""
        def num(v):
            return str(v) if v is not None else None
        return {'trunk': num(self.trunk),
                'ends': {e.designator: [num(e.along), num(e.reach)] for e in self.ends.all() if e.along is not None or e.reach is not None},
                'marks': [{'kind': m.kind, 'on': m.on.designator if m.on else '', 'start': num(m.start), 'end': num(m.end),
                           'definition': m.used_name, 'text': m.text, 'set': m.wire_set}
                          for m in self.marks.select_related('on', 'definition', 'family')]}

    def restore(self, data):
        self.name, self.description, self.notes = data.get('name', ''), data.get('description', ''), data.get('notes', '')
        self.save()
        self.wires.all().delete()
        self.items.all().delete()
        wanted = {e['designator']: e for e in data.get('ends', [])}
        self.ends.exclude(designator__in=wanted).delete()
        ends = {}
        for position, (designator, e) in enumerate(wanted.items()):
            ends[designator], _ = HarnessEnd.objects.update_or_create(harness=self, designator=designator, defaults={'position': position})
            ends[designator].used = definition_or_family(e.get('definition'))
            ends[designator].save()
        for w in data.get('wires', []):
            wire = Wire(harness=self, from_end=ends[w['from']], from_pin=w['from_pin'], to_end=ends[w['to']], to_pin=w['to_pin'],
                        signal=w.get('signal', ''), to_signal=w.get('to_signal', ''), wire_set=w.get('set', ''), set_type=w.get('set_type', 'Straight'),
                        wire_group=w.get('group', ''), colour=w.get('colour', ''), gauge=w.get('gauge', ''), length=Decimal(w['length']) if w.get('length') else None,
                        from_bare=Decimal(w['from_bare']) if w.get('from_bare') else None, to_bare=Decimal(w['to_bare']) if w.get('to_bare') else None)
            wire.used = definition_or_family(w.get('definition'))
            wire.save()
        bundle = data.get('bundle') or {}
        self.trunk = Decimal(bundle['trunk']) if bundle.get('trunk') else None
        self.save(update_fields=['trunk'])
        for designator, end in ends.items():
            along, reach = (bundle.get('ends') or {}).get(designator) or [None, None]
            end.along, end.reach = Decimal(along) if along else None, Decimal(reach) if reach else None
            end.save(update_fields=['along', 'reach'])
        self.marks.all().delete()
        for m in bundle.get('marks', []):
            mark = HarnessMark(harness=self, kind=m['kind'], on=ends.get(m.get('on') or ''), start=Decimal(m['start']),
                               end=Decimal(m['end']) if m.get('end') else None, text=m.get('text', ''), wire_set=m.get('set', ''))
            mark.used = definition_or_family(m.get('definition'))
            mark.save()
        self.splices.all().delete()
        for s in data.get('splices', []):
            if ends.get(s.get('at')):
                HarnessSplice.objects.create(harness=self, end=ends[s['at']], pin=s['pin'], wire_set=s.get('set', ''),
                                             set_type=s.get('set_type') or 'Straight', wire_group=s.get('group', ''),
                                             bare=Decimal(s['bare']) if s.get('bare') else None,
                                             splice_bare=Decimal(s['splice_bare']) if s.get('splice_bare') else None, lead=bool(s.get('lead')))
        self.groups.all().delete()
        for g in data.get('groups', []):
            HarnessGroup.objects.create(harness=self, name=g['name'], length=Decimal(g['length']) if g.get('length') else None,
                                        bundled=Decimal(g['bundled']) if g.get('bundled') else None)
        for i in data.get('items', []):
            found = definition_or_family(i['definition'])
            if found:
                line = HarnessItem(harness=self, quantity=Decimal(i['quantity']), note=i.get('note', ''))
                line.used = found
                line.save()


def lead_colours(end):
    """The wire leads of a harness end's connector (a pigtail): {contact: colour}; None when it has contacts."""
    from inventory.faces import face_of, leads_of
    return leads_of(face_of(end.used))


def lead_wires(data):
    """The wires of ``data`` (a snapshot) that are a connector's lead itself, not wires of their own: from a lead that
    is not spliced (one wire on it, not spliced to it) to wherever it goes. Their indexes."""
    from inventory.faces import face_of, leads_of
    leads = {e['designator']: leads_of(face_of(definition_or_family(e['definition']))) or {} for e in data.get('ends', []) if e.get('definition')}
    count = {}
    for w in data.get('wires', []):
        for end, pin in ((w.get('from'), w.get('from_pin')), (w.get('to'), w.get('to_pin'))):
            count[(end, str(pin).lower())] = count.get((end, str(pin).lower()), 0) + 1
    spliced = {(s['at'], str(s['pin']).lower()) for s in data.get('splices', []) if s.get('lead')}
    lower = {d: {str(n).lower() for n in found} for d, found in leads.items()}
    out = set()
    for i, w in enumerate(data.get('wires', [])):
        for end, pin in ((w.get('from'), w.get('from_pin')), (w.get('to'), w.get('to_pin'))):
            key = (end, str(pin).lower())
            if key[1] in lower.get(end, ()) and count[key] == 1 and key not in spliced:
                out.add(i)
    return out


def parts_of(data):
    """What a harness as in ``data`` (a snapshot) is made of: [(item definition or family, quantity)], its ends' connectors, its
    wire (in metres when the wire's item definition is counted in metres) and its other items. A connector of a single
    contact (a bullet terminal) is one for each contact its wires use."""
    from inventory.faces import face_of
    used = {}   # each end's contacts
    for w in data.get('wires', []):
        for end, pin in ((w.get('from'), w.get('from_pin')), (w.get('to'), w.get('to_pin'))):
            if end and pin:
                used.setdefault(end, set()).add(str(pin).lower())

    def many(e):
        face = face_of(definition_or_family(e['definition']))
        return Decimal(max(len(used.get(e['designator'], ())), 1)) if face is not None and len(face['contacts']) == 1 else Decimal(1)
    wanted = [(e['definition'], many(e), None) for e in data.get('ends', []) if e.get('definition')]
    leads = lead_wires(data)   # (a connector's lead going on itself: no wire of its own)
    wanted += [(w['definition'], None, Decimal(w['length'] or 0)) for i, w in enumerate(data.get('wires', [])) if w.get('definition') and i not in leads]
    wanted += [(i['definition'], Decimal(i['quantity']), None) for i in data.get('items', [])]
    for m in (data.get('bundle') or {}).get('marks', []):   # ties one each; a sleeve or shrink its length
        if m.get('definition'):
            stretch = Decimal(m['end']) - Decimal(m['start']) if m.get('end') else None
            wanted.append((m['definition'], None if stretch is not None else Decimal(1), abs(stretch) if stretch is not None else None))
    definitions = {n.lower(): definition_or_family(n) for n in {n for n, _, _ in wanted}}
    need = OrderedDict()
    for number, quantity, length in wanted:
        definition = definitions.get(number.lower())
        if definition is None:
            continue
        if quantity is None:   # a wire (or a sleeve: its length)
            quantity = length / 1000 if definition.unit == ItemDefinition.Unit.M else Decimal(1)
        need[definition] = need.get(definition, Decimal(0)) + quantity
    return list(need.items())


class HarnessEnd(DefinitionOrFamily):
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='ends')
    designator = models.CharField(max_length=30)
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.SET_NULL, related_name='harness_ends')
    position = models.PositiveIntegerField(default=0)
    side = models.CharField(max_length=5, blank=True, choices=[('left', 'Left'), ('right', 'Right')])   # in the drawing: where it was added
    along = models.DecimalField('breaks out at (mm)', max_digits=9, decimal_places=1, null=True, blank=True)   # along the trunk
    reach = models.DecimalField('branch (mm)', max_digits=9, decimal_places=1, null=True, blank=True)   # from there to it

    class Meta:
        ordering = ['position', 'designator']
        constraints = [models.UniqueConstraint(fields=['harness', 'designator'], name='unique_end_designator')]

    def __str__(self):
        return self.designator


class Wire(DefinitionOrFamily):
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='wires')
    from_end = models.ForeignKey(HarnessEnd, on_delete=models.CASCADE, related_name='wires_from')
    from_pin = models.CharField(max_length=20)
    to_end = models.ForeignKey(HarnessEnd, on_delete=models.CASCADE, related_name='wires_to')
    to_pin = models.CharField(max_length=20)
    signal = models.CharField(max_length=100, blank=True)
    to_signal = models.CharField('signal at its other end', max_length=100, blank=True)   # a loopback's (TX: RX)
    wire_group = models.CharField('group', max_length=40, blank=True)   # a name tag over sets: "Channel 1"
    wire_set = models.CharField('set', max_length=20, blank=True)
    set_type = models.CharField(max_length=20, default='Straight', choices=[(t, t) for t in SET_TYPES])
    colour = models.CharField(max_length=40, blank=True)   # (see wire_colour: "white/red")
    gauge = models.CharField(max_length=20, blank=True)
    length = models.DecimalField('length (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    # in a shielded set: how much of it, at each end, is out of the shield (to its contact; a spliced end: to the splice)
    from_bare = models.DecimalField('unshielded at its from end (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    to_bare = models.DecimalField('unshielded at its to end (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.SET_NULL, related_name='harness_wires')

    class Meta:
        ordering = ['pk']

    def __str__(self):
        return f'{self.from_end.designator}:{self.from_pin} → {self.to_end.designator}:{self.to_pin}'


class HarnessItem(DefinitionOrFamily):
    """Something else it is made of: contacts, ties, sleeving, labels."""
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='items')
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.PROTECT, related_name='harness_items')
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['pk']


class HarnessSplice(models.Model):
    """A splice's own stretch, from its contact (a contact with several wires) to where they part: the set it is in
    (its own sets, apart from the wires' after the splice), how that set's stretches go together, its group."""
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='splices')
    end = models.ForeignKey(HarnessEnd, on_delete=models.CASCADE, related_name='splices')
    pin = models.CharField(max_length=20)
    wire_set = models.CharField('set', max_length=20, blank=True)
    set_type = models.CharField(max_length=20, default='Straight', choices=[(t, t) for t in PIN_SET_TYPES])
    wire_group = models.CharField('group', max_length=40, blank=True)
    # in a shielded set: how much of it is out of the shield at its contact, and at the splice
    bare = models.DecimalField('unshielded at its contact (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    splice_bare = models.DecimalField('unshielded at the splice (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    lead = models.BooleanField('spliced to its lead', default=False)   # a connector's wire lead spliced to one wire (several:
    # a splice anyway); its stretch is the lead

    class Meta:
        constraints = [models.UniqueConstraint(fields=['end', 'pin'], name='unique_splice_contact')]

    def __str__(self):
        return f'{self.end}:{self.pin}'


class HarnessGroup(models.Model):
    """A group of a harness (the name tag over sets its wires carry: "Channel 1"): how long it is in all, and how much of
    that, from its left-hand connector, it runs bundled together with the other sets."""
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='groups')
    name = models.CharField(max_length=40)
    length = models.DecimalField('total length (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    bundled = models.DecimalField('bundled together (mm)', max_digits=9, decimal_places=1, null=True, blank=True)

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['harness', 'name'], name='unique_harness_group')]

    def __str__(self):
        return f'{self.harness.number} {self.name}'

    @property
    def breakout(self):
        """Where, along the wires, the bundle ends, as drawn: 1/3 when bundled for less than half the total length, 1/2 at
        half, 2/3 past half; None without both lengths."""
        if not self.length or self.bundled is None:
            return None
        half = self.length / 2
        return '1/3' if self.bundled < half else '2/3' if self.bundled > half else '1/2'


class HarnessMark(DefinitionOrFamily):
    """Something put along a harness's bundle: on its trunk (``start`` mm along it, from its start) or on a connector's
    branch (``start`` mm from the connector); a stretch (a sleeve, shrink) to ``end``."""
    class Kind(models.TextChoices):
        TIE = 'tie', 'Cable tie'
        SLEEVE = 'sleeve', 'Sleeve / loom'
        SHRINK = 'shrink', 'Shrink sleeve'
        STRIP = 'strip', 'Shield stripped'
        SPLICE = 'splice', 'Splice'
        LABEL = 'label', 'Label'

    STRETCHES = ('sleeve', 'shrink')
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='marks')
    kind = models.CharField(max_length=10, choices=Kind)
    on = models.ForeignKey(HarnessEnd, null=True, blank=True, on_delete=models.CASCADE, related_name='marks')   # None: the trunk
    start = models.DecimalField('from (mm)', max_digits=9, decimal_places=1)
    end = models.DecimalField('to (mm)', max_digits=9, decimal_places=1, null=True, blank=True)
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.SET_NULL, related_name='harness_marks')
    text = models.CharField(max_length=100, blank=True)   # a label's; a splice's contact (P1:1)
    wire_set = models.CharField('set', max_length=20, blank=True)   # a shield stripped: its set's

    class Meta:
        ordering = ['on__position', 'start', 'pk']

    def __str__(self):
        return f'{self.get_kind_display()} at {self.start}'


class HarnessVersion(Version):
    harness = models.ForeignKey(Harness, on_delete=models.CASCADE, related_name='versions')

    class Meta(Version.Meta):
        constraints = [models.UniqueConstraint(fields=['harness', 'number'], name='unique_harness_version')]


def signal_key(name):
    """A signal's name as it is matched: without minding case, spaces or underscores ("can h" is "CAN_H", "+24 V" is
    "+24V")."""
    return ''.join(str(name or '').split()).replace('_', '').upper()


def not_connected(name):
    """Whether ``name`` says a contact is assigned nothing (N/C, NC: never matched to another)."""
    return signal_key(name).replace('/', '') in ('NC', 'N.C.', 'NOTCONNECTED')


def mate_name(name, known):
    """What ``name`` expects at a wire's other end, by ``known`` (``mates()``): the Signals page's (TX: RX); else a known
    signal in it swapped for its mate (TX1: RX1, UART1_TX: UART1_RX, Sensor TX: Sensor RX); else itself, as written."""
    import re
    name = str(name or '')
    key = signal_key(name)
    if not key:
        return name
    if key in known:
        there = known[key]
        return name if signal_key(there) == key else there
    upper = name.upper()
    for k in sorted((k for k, m in known.items() if signal_key(m) != k), key=len, reverse=True):
        found = re.search(r'(?<![A-Z])' + re.escape(k) + r'(?![A-Z])', upper)
        if found:
            return name[:found.start()] + known[k] + name[found.end():]
    return name


class SignalGroup(models.Model):
    """A group of signals on the Signals page (Power, Ground, Communication › CAN, …): what the signal popup's tree shows."""
    name = models.CharField(max_length=60)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'pk']

    def __str__(self):
        return f'{self.parent} › {self.name}' if self.parent_id else self.name


class Signal(models.Model):
    """A signal a wire or a device pin carries (PWR, GND, TX, CAN_H, …), set on the Signals page (Design › Signals): the
    group it is in, what it expects at a wire's other end (TX: RX; said one way, the other way follows: RX: TX; none: the
    same, PWR: PWR), and the colour a wire takes when it is given it."""
    name = models.CharField(max_length=100)
    group = models.ForeignKey(SignalGroup, on_delete=models.CASCADE, related_name='signals')
    position = models.PositiveIntegerField(default=0)
    expects = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='expected_by')
    colour = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ['group__position', 'group_id', 'position', 'pk']

    def __str__(self):
        return self.name

    @staticmethod
    def find(name):
        """The signal called ``name`` (without minding case or spaces), else None."""
        key = signal_key(name)
        if not key:
            return None
        return next((s for s in Signal.objects.select_related('expects') if signal_key(s.name) == key), None)

    def mate(self):
        """What it expects at a wire's other end: the one it names, or the one naming it; else itself."""
        if self.expects_id:
            return self.expects
        return Signal.objects.filter(expects=self).first() or self


def mate_of(name):
    """What a wire carrying ``name`` at one end carries at its other (the Signals page's: TX: RX, RX: TX, PWR: PWR); a
    signal Osmia doesn't know: the same."""
    return mate_name(name, mates())


def mates():
    """Every signal's mate at once, by ``signal_key``: {key: what it expects at the other end} (as ``Signal.mate``)."""
    signals = list(Signal.objects.select_related('expects'))
    out = {signal_key(s.name): s.name for s in signals}
    for s in signals:   # the other way: one named by another (and naming none itself) expects that one
        if s.expects_id and not s.expects.expects_id and out[signal_key(s.expects.name)] == s.expects.name:
            out[signal_key(s.expects.name)] = s.name
    for s in signals:
        if s.expects_id:
            out[signal_key(s.name)] = s.expects.name
    return out


def far_label(wire, known=None):
    """What a wire carries at its other end: its own ``to_signal``, else its signal's mate (TX: RX), else ''."""
    if wire.to_signal:
        return wire.to_signal
    if not wire.signal:
        return ''
    return mate_name(wire.signal, known if known is not None else mates())


def colour_of(name):
    """The colour a wire given ``name`` takes (the Signals page's), '' when none."""
    found = Signal.find(name)
    return found.colour if found else ''


def take_signal_colour(wire, old_signal=''):
    """A wire given a signal takes that signal's colour (the Signals page's), when it has none of its own: no colour
    yet, or the one its old signal gave it. A wire lead keeps its lead's colour."""
    if (lead_colours(wire.from_end) or {}).get(wire.from_pin) or (lead_colours(wire.to_end) or {}).get(wire.to_pin):
        return
    now = colour_of(wire.signal)
    if now and (not wire.colour or wire.colour == colour_of(old_signal)):
        wire.colour = now


def signal_colours_text():
    """The signal colours as the file formats say them: `PWR`: red, `GND`: black, … ('none yet' when there are none)."""
    rules = [f'`{s.name}`: {s.colour}' for s in Signal.objects.exclude(colour='')]
    return ', '.join(rules) if rules else 'none yet'


def signal_mates_text():
    """The signal mates as the file formats say them: `TX` expects `RX`, … (the others: the same at both ends)."""
    rules = [f'`{s.name}` expects `{s.expects.name}`' for s in Signal.objects.exclude(expects=None).select_related('expects')]
    return ', '.join(rules) if rules else 'none'

