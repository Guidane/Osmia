"""What a wire or a device pin carries (its signal: PWR, GND, TX+, …), to pick from as a tree; and what it expects at a
wire's other end (TX: RX). All set on the Signals page (Design › Signals: ``harnesses.models.Signal``); ``PURPOSES`` and
``EXPECTS`` are what Osmia starts with."""

PURPOSES = [
    ('Power', ['PWR', 'VCC', 'VIN', '+3.3V', '+5V', '+12V', '+24V', '+48V', 'VBAT', 'VBUS']),
    ('Ground', ['GND', '0V', 'AGND', 'DGND', 'PE', 'SHIELD']),
    ('Communication', [
        ('Serial', ['TX', 'RX', 'RTS', 'CTS', 'DTR', 'DSR']),
        ('RS-422 / RS-485', ['TX+', 'TX-', 'RX+', 'RX-', 'A', 'B']),
        ('CAN', ['CAN_H', 'CAN_L']),
        ('SPI', ['SCK', 'MOSI', 'MISO', 'CS']),
        ('I²C', ['SCL', 'SDA']),
        ('USB', ['D+', 'D-']),
        ('Ethernet', ['TD+', 'TD-', 'RD+', 'RD-']),
    ]),
    ('I/O', ['IN', 'OUT', 'AIN', 'AOUT', 'SIG', 'EN', 'RESET']),
    ('Unassigned', ['N/C']),
]

NOT_CONNECTED = 'N/C'   # a contact assigned nothing: never matched to another, drawn not connected

# one way each: a send expects the receive at the wire's other end (the other way follows); the rest: the same
EXPECTS = [('TX', 'RX'), ('RTS', 'CTS'), ('DTR', 'DSR'), ('TX+', 'RX+'), ('TX-', 'RX-'), ('TD+', 'RD+'), ('TD-', 'RD-'),
           ('OUT', 'IN'), ('AOUT', 'AIN')]


def mate(label):
    """What a wire carrying ``label`` at one end carries at its other: TX: RX, RX: TX; one with no mate: the same."""
    from .models import mate_of
    return mate_of(label)


def _groups():
    from .models import Signal, SignalGroup
    groups = list(SignalGroup.objects.all())
    names = {}
    for s in Signal.objects.all():
        names.setdefault(s.group_id, []).append(s.name)
    return groups, names


def tree():
    """The signals as the signal popup takes them: each group with its depth and its lists of signals ([name, [signals]]; a
    group with groups under it: theirs, and its own)."""
    groups, names = _groups()
    below = {}
    for g in groups:
        below.setdefault(g.parent_id, []).append(g)
    out = []

    def walk(group, depth):
        lists = ([[group.name, names[group.pk]]] if names.get(group.pk) else []) + \
            [[c.name, names.get(c.pk, [])] for c in below.get(group.pk, []) if names.get(c.pk)]
        out.append({'name': group.name, 'depth': depth, 'groups': lists})
        for c in below.get(group.pk, []):
            walk(c, depth + 1)
    for g in below.get(None, []):
        walk(g, 0)
    return out


def flat():
    """Every group's signals: (its name, its signals), those with any."""
    groups, names = _groups()
    for g in groups:
        if names.get(g.pk):
            yield g.name, names[g.pk]


COLOURS = {'PWR': 'red', 'GND': 'black', 'TX+': 'white', 'TX-': 'blue', 'RX+': 'white', 'RX-': 'blue'}


def start():
    """Osmia's starting signal list (``PURPOSES``, ``EXPECTS``, ``COLOURS``), put in when there is none (as its migration
    does; the browser tests, whose database is emptied between tests, too)."""
    from .models import Signal, SignalGroup
    if SignalGroup.objects.exists():
        return
    made, position = {}, 0
    for g, (name, below) in enumerate(PURPOSES):
        top = SignalGroup.objects.create(name=name, position=g * 20)
        lists = [(SignalGroup.objects.create(name=sub, parent=top, position=g * 20 + i), names) for i, (sub, names) in enumerate(below, 1)] \
            if below and isinstance(below[0], tuple) else [(top, below)]
        for group, names in lists:
            for n in names:
                position += 1
                made[n] = Signal.objects.create(name=n, group=group, position=position, colour=COLOURS.get(n, ''))
    for a, b in EXPECTS:
        Signal.objects.filter(pk=made[a].pk).update(expects=made[b])
