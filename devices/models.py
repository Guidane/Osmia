"""Devices: designs made in-house (a controller, a load board) or bought (a power supply, a meter), with their
connectors and each connector's pins and signals, saved as versions. Each one built or bought is an asset (``assets``)
linked to its design."""
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

from inventory.models import ItemDefinition, DefinitionOrFamily, definition_or_family
from web.models import Version

SET_TYPES = ['Straight', 'Twisted', 'Shielded twisted', 'Shielded']   # how the wires of a set go together
COLOURS = ['#3b7dd8', '#2e7d5b', '#c2410c', '#7c3aed', '#be185d', '#0891b2', '#a16207', '#4b5563']


def pin_order(number):
    """Pins in natural order: 2 before 10, A2 before A10."""
    import re
    return [(0, int(p), '') if p.isdigit() else (1, 0, p.lower()) for p in re.split(r'(\d+)', number or '') if p]


class Device(DefinitionOrFamily):
    class Origin(models.TextChoices):
        IN_HOUSE = 'in_house', 'Made in-house'
        EXTERNAL = 'external', 'Bought (external)'

    number = models.CharField('device number', max_length=100, blank=True,
                              help_text='Left empty: the next free one (D-0001, D-0002, …).')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    origin = models.CharField(max_length=10, choices=Origin, default=Origin.IN_HOUSE)
    manufacturer = models.CharField(max_length=200, blank=True)
    model = models.CharField(max_length=200, blank=True)
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.SET_NULL, related_name='devices')
    colour = models.CharField(max_length=7, default=COLOURS[0])
    notes = models.TextField(blank=True)
    version = models.PositiveIntegerField(default=0, editable=False)   # the last version saved
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['number']
        constraints = [models.UniqueConstraint(Lower('number'), name='unique_device_number',
                                               violation_error_message='There is already a device with this number.')]

    def __str__(self):
        return f'{self.number} {self.name}'

    def save(self, *args, **kwargs):
        if not (self.number or '').strip():   # none given: the next free D-0001, D-0002, …
            self.number = next_device_number()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('devices:device', args=[self.pk])

    def snapshot(self):
        return {'number': self.number, 'name': self.name, 'origin': self.origin, 'colour': self.colour,
                'description': self.description, 'manufacturer': self.manufacturer,
                'model': self.model, 'definition': self.used_name, 'notes': self.notes,
                'connectors': [c.snapshot() for c in self.connectors.prefetch_related('pins').select_related('definition', 'family')]}

    def restore(self, data):
        """As it was in ``data``: its fields, and its connectors and pins matched by designator and number (what
        harnesses plug into keeps its connector)."""
        for key in ('number', 'name', 'description', 'manufacturer', 'model', 'notes'):
            setattr(self, key, data.get(key, ''))
        for key in ('origin', 'colour'):   # not kept by older versions: then as it is
            setattr(self, key, data.get(key, getattr(self, key)))
        self.used = definition_or_family(data.get('definition'))
        self.save()
        wanted = {c['designator']: c for c in data.get('connectors', [])}
        for connector in self.connectors.all():
            if connector.designator not in wanted:
                connector.delete()
        for position, (designator, c) in enumerate(wanted.items()):
            connector, _ = Connector.objects.update_or_create(device=self, designator=designator, defaults={
                'name': c.get('name', ''), 'position': position})
            connector.used = definition_or_family(c.get('definition'))
            connector.save()
            pins = {p['number']: p for p in c.get('pins', [])}
            connector.pins.exclude(number__in=pins).delete()
            for number, p in pins.items():
                Pin.objects.update_or_create(connector=connector, number=number,
                                             defaults={'signal': p.get('signal', ''), 'wire_set': p.get('set', ''),
                                                       'set_type': p.get('set_type', 'Straight'), 'wire_group': p.get('group', ''),
                                                       'description': p.get('description', '')})
        by = {c.designator: c for c in self.connectors.all()}   # linked as they were (once all of them are there)
        for designator, c in wanted.items():
            source = by.get(c.get('linked'))
            Connector.objects.filter(pk=by[designator].pk).update(linked=source if source and not source.linked_id else None)


class Connector(DefinitionOrFamily):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='connectors')
    designator = models.CharField(max_length=30)
    name = models.CharField(max_length=200, blank=True)
    definition = models.ForeignKey(ItemDefinition, null=True, blank=True, on_delete=models.SET_NULL, related_name='device_connectors')
    position = models.PositiveIntegerField(default=0)
    side = models.CharField(max_length=6, blank=True, choices=[(s, s) for s in ('top', 'right', 'bottom', 'left')])
    along = models.FloatField(default=0.5)   # where on that side, 0 to 1 (side empty: placed by itself)
    # a linked connector: one identical to another of the device, sharing its pinout (one of them changed: all of them)
    linked = models.ForeignKey('self', null=True, blank=True, on_delete=models.SET_NULL, related_name='links')

    class Meta:
        ordering = ['position', 'designator']
        constraints = [models.UniqueConstraint(fields=['device', 'designator'], name='unique_connector_designator')]

    def __str__(self):
        return f'{self.device.number} {self.designator}'

    def source(self):
        """The connector the linked ones point to (itself when it is not linked, or the one they are linked to)."""
        return self.linked or self

    def link_set(self):
        """It and the connectors linked with it (sharing one pinout), the source first; just itself when not linked."""
        source = self.source()
        return [source] + sorted(source.links.all(), key=lambda c: pin_order(c.designator))

    def others(self):
        """The connectors linked with it, not itself."""
        return [c for c in self.link_set() if c.pk != self.pk]

    def share_pins(self):
        """Its pins (numbers, signals, groups, sets, descriptions) onto the connectors linked with it: one pinout."""
        mine = {p.number: p for p in self.pins.all()}
        for other in self.others():
            other.pins.exclude(number__in=mine).delete()
            for number, p in mine.items():
                Pin.objects.update_or_create(connector=other, number=number, defaults={
                    'signal': p.signal, 'wire_group': p.wire_group, 'wire_set': p.wire_set, 'set_type': p.set_type,
                    'description': p.description})

    def unlink(self):
        """A normal connector again, its pins kept as they are; the others stay linked with each other (the source
        taken out: the first of the rest is theirs)."""
        if self.linked_id:
            self.linked = None
            self.save(update_fields=['linked'])
            return
        rest = sorted(self.links.all(), key=lambda c: pin_order(c.designator))
        if rest:
            Connector.objects.filter(pk=rest[0].pk).update(linked=None)
            Connector.objects.filter(pk__in=[c.pk for c in rest[1:]]).update(linked=rest[0])

    def snapshot(self):
        return {'designator': self.designator, 'name': self.name, 'definition': self.used_name,
                **({'linked': self.linked.designator} if self.linked_id else {}),
                'pins': [{'number': p.number, 'signal': p.signal, 'set': p.wire_set, 'set_type': p.set_type, 'description': p.description,
                          **({'group': p.wire_group} if p.wire_group else {})}   # (only when there is one: older versions have none)
                         for p in self.ordered_pins()]}

    def ordered_pins(self):
        return sorted(self.pins.all(), key=lambda p: pin_order(p.number))


class Pin(models.Model):
    connector = models.ForeignKey(Connector, on_delete=models.CASCADE, related_name='pins')
    number = models.CharField(max_length=20)
    signal = models.CharField(max_length=100, blank=True)
    wire_group = models.CharField('group', max_length=40, blank=True)   # a name tag over sets: "Channel 1"
    wire_set = models.CharField('set', max_length=20, blank=True)
    set_type = models.CharField(max_length=20, default='Straight', choices=[(t, t) for t in SET_TYPES])
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['connector', 'number'], name='unique_pin_number')]

    def __str__(self):
        return f'{self.connector}:{self.number}'


class DeviceVersion(Version):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='versions')

    class Meta(Version.Meta):
        constraints = [models.UniqueConstraint(fields=['device', 'number'], name='unique_device_version')]


def next_device_number():
    """The next free device number of Osmia's own: D-0001, D-0002, … (after the highest one there is)."""
    import re
    taken = {n.lower() for n in Device.objects.values_list('number', flat=True)}
    last = max([int(m.group(1)) for n in taken if (m := re.fullmatch(r'd-(\d+)', n))] or [0])
    n = last + 1
    while f'd-{n:04d}' in taken:
        n += 1
    return f'D-{n:04d}'
