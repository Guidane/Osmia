"""Demo data, to switch on and off (Demo data, for administrators; ``manage.py demo [--off]``).

Switched on, example data is made alongside what is there already: departments, item definitions and assets with their categories'
attributes (an auto ID too), item definitions in locations, budgets, an order on its way and a late one, devices with their
connectors and pins (a bought power supply among them) and the assets that are them, and a project with four setups
and their harnesses. Every row it made is remembered (DemoRecord); switched off, those rows go, and nothing else."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max

from accounts.models import Department
from budgets.models import Budget, Cost
from devices.models import Connector, Device, Pin
from harnesses.models import Harness, HarnessEnd, HarnessItem, HarnessSplice, Wire
from inventory import stock
from inventory.models import Attribute, Branch, Category, Family, Location, ItemDefinition, DefinitionLink, DefinitionValue, Vendor, definition_or_family
from orders import service
from orders.models import Order
from setups import contents
from setups.models import Setup
from records.models import Record
from inventory.attributes import number_up
from web import versions

DEFINITIONS = [  # number, description, category, unit, vendor, price, minimum, on hand
    ('DSUB-9-PLUG', 'D-sub 9 plug housing, crimp', 'D-sub', 'pcs', 'Acme Connectors', '2.40', 10, 6),
    ('DSUB-9-PLUG-B', 'D-sub 9 plug housing, crimp (other make)', 'D-sub', 'pcs', 'Acme Connectors', '2.95', 0, 4),
    ('DSUB-9-RECEPT', 'D-sub 9 receptacle, panel mount', 'D-sub', 'pcs', 'Acme Connectors', '3.10', 5, 8),
    ('DSUB-25-PLUG', 'D-sub 25 plug housing, crimp', 'D-sub', 'pcs', 'Acme Connectors', '4.20', 4, 6),
    ('DSUB-25-RECEPT', 'D-sub 25 receptacle, panel mount', 'D-sub', 'pcs', 'Acme Connectors', '5.10', 2, 4),
    ('DSUB-CONTACT-M', 'D-sub crimp contact, pin, 20-24 AWG', 'Contacts', 'pcs', 'Acme Connectors', '0.18', 100, 240),
    ('M12-5-F', 'M12 5-pin cable socket', 'M12', 'pcs', 'Acme Connectors', '6.80', 4, 2),
    ('WIRE-22-RED', 'Hook-up wire 22 AWG red', 'Wire', 'm', 'Cable World', '0.12', 50, 80),
    ('WIRE-22-BLK', 'Hook-up wire 22 AWG black', 'Wire', 'm', 'Cable World', '0.12', 50, 35),
    ('WIRE-24-TP', 'Twisted pair 24 AWG, shielded', 'Wire', 'm', 'Cable World', '0.85', 20, 25),
    ('TIE-100', 'Cable tie 100 x 2.5 mm', 'Accessories', 'pcs', 'Cable World', '0.02', 200, 500),
]
BOUGHT = [   # what is bought that is not a thing: number, description, kind, (category, under it), unit, vendor, price
    ('CAL-DMM', 'Yearly calibration of a multimeter', 'service', ('Services', 'Calibration'), 'pcs', 'Metrolab Services', '85.00'),
    ('SOW-RIG-2', 'Statement of work: wiring of the second burn-in rack', 'work', ('Services', 'Engineering work'), 'pcs',
     'Metrolab Services', '4800.00'),
    ('ECAD-SEAT-1Y', 'ECAD licence, one seat for a year', 'licence', ('Software', 'Licences'), 'year', 'Circuitry Software', '1200.00'),
    ('CLOUD-TEST-M', 'Cloud storage for test data, per month', 'subscription', ('Software', 'Subscriptions'), 'month',
     'Circuitry Software', '40.00'),
]
ATTRIBUTES = {   # category: [(name, kind, unit, choices)]
    'Connectors': [('Positions', 'integer', '', ''), ('Contact type', 'choice', '', 'pin\nsocket')],
    'D-sub': [('Mounting', 'choice', '', 'cable\npanel'), ('Shielded', 'yesno', '', '')],
    'Wire': [('Gauge', 'integer', 'AWG', ''), ('Colour', 'text', '', ''), ('Max. temperature', 'decimal', '°C', '')],
}
VALUES = {   # item definition: {attribute: value}
    'DSUB-9-PLUG': {'Positions': '9', 'Contact type': 'pin', 'Mounting': 'cable', 'Shielded': 'No'},
    'DSUB-9-RECEPT': {'Positions': '9', 'Contact type': 'socket', 'Mounting': 'panel', 'Shielded': 'Yes'},
    'DSUB-25-PLUG': {'Positions': '25', 'Contact type': 'pin', 'Mounting': 'cable', 'Shielded': 'Yes'},
    'DSUB-25-RECEPT': {'Positions': '25', 'Contact type': 'socket', 'Mounting': 'panel', 'Shielded': 'Yes'},
    'DSUB-CONTACT-M': {'Contact type': 'pin'},
    'M12-5-F': {'Positions': '5', 'Contact type': 'socket'},
    'WIRE-22-RED': {'Gauge': '22', 'Colour': 'red', 'Max. temperature': '105'},
    'WIRE-22-BLK': {'Gauge': '22', 'Colour': 'black', 'Max. temperature': '105'},
    'WIRE-24-TP': {'Gauge': '24', 'Colour': 'white/green', 'Max. temperature': '80'},
}
SETS = {'+24 V': ('PWR', 'Twisted'), '0 V': ('PWR', 'Twisted'), 'CAN H': ('CAN', 'Shielded twisted'),
        'CAN L': ('CAN', 'Shielded twisted')}   # signal: the set its pins are in
PINS = {   # device: [(connector, name, item definition, [(pin, signal)])]
    'CTRL-100': [('J1', 'Bus', 'DSUB-9-RECEPT', [('1', '+24 V'), ('2', '0 V'), ('3', 'Enable'), ('6', 'CAN H'), ('7', 'CAN L'), ('9', 'Shield')]),
                 ('J2', 'Sensor', 'M12-5-F', [('1', '+24 V'), ('2', 'Signal'), ('3', '0 V')])],
    'LOAD-200': [('J1', 'Bus in', 'D-sub 9 / socket', [('1', '+24 V'), ('3', '0 V'), ('5', 'Enable'), ('2', 'CAN H'), ('7', 'CAN L'), ('8', 'Shield')]),
                 ('J2', 'Bus out', 'D-sub 9 / socket', [('1', '+24 V'), ('3', '0 V'), ('2', 'CAN H'), ('7', 'CAN L')])],
    'HUB-500': [('J1', 'Outputs 1-3', 'D-sub 25 / socket', [('1', '+24 V'), ('14', '0 V'), ('2', 'Data +'), ('15', 'Data -'), ('3', 'Shield'), ('4', '+24 V'), ('17', '0 V'), ('5', 'Data +'), ('18', 'Data -'), ('6', 'Shield'), ('7', '+24 V'), ('20', '0 V'), ('8', 'Data +'), ('21', 'Data -'), ('9', 'Shield')]),
                ('J2', 'Outputs 4-5', 'D-sub 25 / socket', [('1', 'Data +'), ('14', 'Data -'), ('2', 'Shield'), ('4', '+24 V'), ('17', '0 V'), ('5', 'Data +'), ('18', 'Data -'), ('6', 'Data GND'), ('7', 'Shield')])],
    'SENS-10': [('J1', 'Power and data', 'D-sub 9 / socket', [('1', '+24 V'), ('6', '0 V'), ('2', 'Data +'), ('7', 'Data -'), ('3', 'Data GND'), ('5', 'Shield')])],
    'FAN-20': [('J1', 'Power and data', 'D-sub 9 / socket', [('1', '+24 V'), ('6', '0 V'), ('2', 'Data +'), ('7', 'Data -'), ('3', 'Data GND'), ('5', 'Shield')])],
    'LED-30': [('J1', 'Power and data', 'D-sub 9 / socket', [('1', '+24 V'), ('6', '0 V'), ('2', 'Data +'), ('7', 'Data -'), ('3', 'Data GND'), ('5', 'Shield')])],
    'MOT-40': [('J1', 'Power and data', 'D-sub 9 / socket', [('1', '+24 V'), ('6', '0 V'), ('2', 'Data +'), ('7', 'Data -'), ('3', 'Data GND'), ('5', 'Shield')])],
    'CAM-50': [('J1', 'Power and data', 'D-sub 9 / socket', [('1', '+24 V'), ('6', '0 V'), ('2', 'Data +'), ('7', 'Data -'), ('3', 'Data GND'), ('5', 'Shield')])],
}


def _make(user):
    """Everything of the demo, made in Osmia as it is."""
    engineering = Department.objects.create(name='Engineering', manager=user)
    Department.objects.create(name='Test', parent=engineering)
    Department.objects.create(name='Operations')
    if user is not None and user.department_id is None:
        get_user_model().objects.filter(pk=user.pk).update(department=engineering)
    store = Location.objects.create(name='Main store')
    shelves = [Location.objects.create(name=f'Shelf {n}', parent=store) for n in (1, 2)]
    Location.objects.create(name='Workbench')
    vendors = {name: Vendor.objects.create(name=name, email=f'sales@{name.split()[0].lower()}.example') for name in ('Acme Connectors', 'Cable World')}
    connectors = Category.objects.create(name='Connectors')
    categories = {'D-sub': Category.objects.create(name='D-sub', parent=connectors), 'M12': Category.objects.create(name='M12', parent=connectors),
                  'Contacts': Category.objects.create(name='Contacts', parent=connectors), 'Wire': Category.objects.create(name='Wire'),
                  'Accessories': Category.objects.create(name='Accessories')}
    attributes = {}
    for category, items in ATTRIBUTES.items():
        for position, (name, kind, unit, choices) in enumerate(items):
            attributes[name] = Attribute.objects.create(category=categories.get(category) or connectors, name=name, kind=kind,
                                                        unit=unit, choices=choices, position=position)
    definitions = {}
    for i, (number, description, category, unit, vendor, price, minimum, have) in enumerate(DEFINITIONS):
        definitions[number] = ItemDefinition.objects.create(number=number, description=description, category=categories[category], unit=unit,
                                            vendor=vendors[vendor], price=Decimal(price), minimum=minimum)
        stock.add(definitions[number], have, shelves[i % 2], user, 'demo')
        for name, raw in VALUES.get(number, {}).items():
            value, figure = attributes[name].clean_value(raw)
            DefinitionValue.objects.create(definition=definitions[number], attribute=attributes[name], value=value, number=figure)
    for number, description, kind, (top, below), unit, vendor, price in BOUGHT:
        top, _ = Category.objects.get_or_create(parent=None, name=top)
        category, _ = Category.objects.get_or_create(parent=top, name=below)
        if vendor not in vendors:
            vendors[vendor] = Vendor.objects.create(name=vendor, email=f'sales@{vendor.split()[0].lower()}.example')
        definitions[number] = ItemDefinition.objects.create(number=number, description=description, kind=kind, category=category,
                                                            unit=unit, vendor=vendors[vendor], price=Decimal(price))
    ItemDefinition.objects.filter(pk=definitions['DSUB-9-PLUG'].pk).update(notes='Use the gold plated contacts with it.\nKeep two spare in the lab.')
    vendors['Cable World'].notes = 'Free delivery above 200. Ask for Jan.'
    vendors['Cable World'].save()
    from inventory.faces import start
    from inventory.models import FamilyBranch
    dsubs = FamilyBranch.objects.create(name='D-sub')
    m12s = FamilyBranch.objects.create(name='M12', parent=FamilyBranch.objects.create(name='Circular'))
    dsub9 = Family.objects.create(name='D-sub 9', face=start('staggered', 9), group=dsubs)
    pin, socket = Branch.objects.create(family=dsub9, name='pin', contacts='pin'), Branch.objects.create(family=dsub9, name='socket', contacts='socket')
    m12 = Family.objects.create(name='M12 5-pin', face=start('circle', 5), group=m12s)
    Branch.objects.create(family=m12, name='pin', contacts='pin')
    ItemDefinition.objects.filter(number='M12-5-F').update(family=m12, branch=Branch.objects.create(family=m12, name='socket', contacts='socket'))
    dsub25 = Family.objects.create(name='D-sub 25', face=start('staggered', 25), group=dsubs)
    ItemDefinition.objects.filter(number='DSUB-25-PLUG').update(family=dsub25, branch=Branch.objects.create(family=dsub25, name='pin', contacts='pin'))
    ItemDefinition.objects.filter(number='DSUB-25-RECEPT').update(family=dsub25, branch=Branch.objects.create(family=dsub25, name='socket', contacts='socket'))
    ItemDefinition.objects.filter(number__in=['DSUB-9-PLUG', 'DSUB-9-PLUG-B']).update(family=dsub9, branch=pin)
    ItemDefinition.objects.filter(number='DSUB-9-RECEPT').update(family=dsub9, branch=socket)
    # connectors with wire leads (pigtails) in place of contacts: a D-sub 9 socket in the colour code, an M12 in the M12 one
    tail9 = Family.objects.create(name='Pigtail 9', group=dsubs, face=dict(start('staggered', 9), leads={
        str(n): c for n, c in enumerate(['black', 'brown', 'red', 'orange', 'yellow', 'green', 'blue', 'violet', 'grey'], 1)}))
    m12_tail = Family.objects.create(name='M12 5-pin pigtail', group=m12s, face=dict(start('circle', 5), leads={
        '1': 'brown', '2': 'white', '3': 'blue', '4': 'black', '5': 'grey'}))
    m12_17 = Family.objects.create(name='M12 17-pin pigtail', group=m12s, face=dict(start('circle', 17), leads={   # (DIN 47100:
        str(n): c for n, c in enumerate(DIN_47100[:17], 1)}))                                                # two-colour leads too)
    for number, description, family, category in (
            ('DSUB-9-PIGTAIL', 'D-sub 9 socket with 300 mm leads', tail9, 'D-sub'),
            ('M12-5-PIGTAIL', 'M12 5-pin socket with 500 mm leads', m12_tail, 'M12'),
            ('M12-17-PIGTAIL', 'M12 17-pin socket with 1 m leads (DIN 47100 colours)', m12_17, 'M12')):
        definitions[number] = ItemDefinition.objects.create(number=number, description=description, category=categories[category],
                                                            vendor=vendors['Acme Connectors'], price=Decimal('6.40'), minimum=2,
                                                            family=family, branch=Branch.objects.create(family=family, name='socket', contacts='socket'))
        Branch.objects.create(family=family, name='pin', contacts='pin')
        stock.add(definitions[number], 6, store, user, 'demo')
    workshop = Category.objects.create(name='Workshop')
    crimpers = Category.objects.create(name='Crimp tools', parent=workshop)
    lab = Category.objects.create(name='Lab equipment', parent=workshop)
    Attribute.objects.create(category=crimpers, name='Wire size', kind='text', help='e.g. 20-24 AWG')
    Attribute.objects.create(category=lab, name='Output', kind='text', help='e.g. 0-30 V, 5 A')
    tools = {number: ItemDefinition.objects.create(number=number, description=description, category=category, manufacturer=make,
                                                   mpn=mpn, is_asset=True)
             for number, description, category, make, mpn in (
                 ('TE-91601', 'D-sub crimp tool', crimpers, 'TE', '91601-1'),
                 ('EXTRACT-DSUB', 'Contact extraction tool', crimpers, '', ''),
                 ('FLUKE-87V', 'Multimeter', lab, 'Fluke', '87V'))}
    Record.objects.create(tag='T-001', definition=tools['TE-91601'], location=store, keeper=user, calibration_months=12,
                          calibrated_on=date.today() - timedelta(days=355))
    Record.objects.create(tag='T-002', definition=tools['EXTRACT-DSUB'], location=store)
    Record.objects.create(tag='M-001', definition=tools['FLUKE-87V'], location=store, keeper=user, calibration_months=12,
                          calibrated_on=date.today() - timedelta(days=100))
    asset_id = Attribute.objects.create(category=None, name='Asset ID', kind='auto', prefix='WS-', digits=4)
    fits = Attribute.objects.create(category=categories['Contacts'], name='Fits into', kind='interacts', target=categories['D-sub'],
                                    reverse_name='Takes contacts')
    crimped = Attribute.objects.create(category=categories['Contacts'], name='Crimped with', kind='link', reverse_name='Crimps')
    DefinitionLink.objects.create(definition=definitions['DSUB-CONTACT-M'], attribute=fits, target=definitions['DSUB-9-PLUG'])
    DefinitionLink.objects.create(definition=definitions['DSUB-CONTACT-M'], attribute=crimped, target=tools['TE-91601'])
    year = Budget.objects.create(number='FY26', name='2026', amount=50000, owner=user)
    eng_budget = Budget.objects.create(number='FY26-ENG', name='Engineering', parent=year, amount=20000, owner=user, department=engineering)
    Budget.objects.create(number='FY26-OPS', name='Operations', parent=year, amount=15000, owner=user)
    Cost.objects.create(budget=eng_budget, spent_on=date.today(), description='EMC test lab, one day', amount=1800, created_by=user)
    late = service.reorder(definitions['M12-5-F'], user).order
    late.budget, late.notes = eng_budget, 'Acme says it ships next week.'
    late.save()
    service.place(late, user, date.today() - timedelta(days=3))
    coming = service.reorder(definitions['WIRE-22-BLK'], user).order
    coming.budget = eng_budget
    coming.save()
    service.place(coming, user, date.today() + timedelta(days=4))
    sam = get_user_model().objects.create_user('demo.sam', first_name='Sam', last_name='Lee', department=engineering.children.get())
    sam.set_unusable_password()
    sam.save()
    asked = Order.objects.create(kind=Order.Kind.REQUEST, budget=eng_budget, created_by=sam, ask=user,
                                 request='200 D-sub crimp contacts (pins) for the next load boards. Needed by Friday.')
    service.ask(asked)
    mine = Order.objects.create(kind=Order.Kind.REQUEST, budget=eng_budget, created_by=user, vendor=vendors['Cable World'],
                                request='A bag of small cable ties (100 mm) for the load board harnesses.')
    mine.lines.create(definition=definitions['TIE-100'], quantity=100, price=definitions['TIE-100'].price)
    service.place(mine, user, date.today() + timedelta(days=6))

    devices = {}
    for number, name, colour in (('CTRL-100', 'Rack controller', '#3b7dd8'), ('LOAD-200', 'Load board', '#c2410c'),
                                 ('HUB-500', 'Rack hub', '#334155'),
                                 ('SENS-10', 'Temperature sensor', '#0f766e'),
                                 ('FAN-20', 'Fan controller', '#7c3aed'),
                                 ('LED-30', 'Light bar', '#ca8a04'),
                                 ('MOT-40', 'Motor driver', '#be123c'),
                                 ('CAM-50', 'Camera', '#0369a1')):
        devices[number] = Device.objects.create(number=number, name=name, colour=colour, manufacturer='In house')
        for position, (designator, title, definition, pins) in enumerate(PINS[number]):
            c = Connector(device=devices[number], designator=designator, name=title, position=position)
            c.used = definition_or_family(definition)   # an item definition, or a family's branch
            c.save()
            Pin.objects.bulk_create(Pin(connector=c, number=p, signal=s, wire_set=SETS.get(s, ('', ''))[0],
                                        set_type=SETS.get(s, ('', 'Straight'))[1]) for p, s in pins)
        versions.save(devices[number], user, 'first')
    for n in (1, 2, 3):
        Record.objects.create(tag=f'LOAD-200-{n:03d}', device=devices['LOAD-200'], version=1, serial=f'LB-{n:04d}',
                              status='in_use' if n < 3 else 'available', location=store)
    psu = Device.objects.create(number='PSU-24', name='Lab power supply 24 V', origin='external', manufacturer='Delta', model='E 030-5',
                                colour='#4b5563')
    out = Connector.objects.create(device=psu, designator='OUT', name='DC out')
    Pin.objects.bulk_create([Pin(connector=out, number='1', signal='+24 V'), Pin(connector=out, number='2', signal='0 V')])
    versions.save(psu, user, 'as bought')
    Record.objects.create(tag='PSU-01', device=psu, version=1, serial='DE-77812', location=store, keeper=user)

    setup = Setup.objects.create(code='BR-1', name='Base', owner=user, department=engineering, description='The controller and one load board.')
    Budget.objects.create(number='FY26-ENG-BR', name='Burn-in rack', parent=eng_budget, setup=setup, amount=8000, owner=user)
    bus = _harness(setup, 'Controller to load board', [('P1', 'DSUB-9-PLUG', devices['CTRL-100'], 'J1'), ('P2', 'DSUB-9-PLUG', devices['LOAD-200'], 'J1')],
                       [('1', '1', 'red', 'WIRE-22-RED', 'PWR', 'Twisted'), ('2', '3', 'black', 'WIRE-22-BLK', 'PWR', 'Twisted'),
                        ('3', '5', 'blue', '', '', 'Straight'), ('6', '2', 'white', 'WIRE-24-TP', 'CAN', 'Shielded twisted'),
                        ('7', '7', 'green', 'WIRE-24-TP', 'CAN', 'Shielded twisted'), ('9', '8', 'grey', '', 'CAN', 'Shield')], definitions, user)
    link = _harness(setup, 'Load board link', [('P1', pin.number, devices['LOAD-200'], 'J2'), ('P2', pin.number, devices['LOAD-200'], 'J1')],
                        [('1', '1', 'red', 'WIRE-22-RED', '', 'Straight'), ('3', '3', 'black', 'WIRE-22-BLK', '', 'Straight'),
                         ('2', '2', 'white', 'WIRE-24-TP', 'P1', 'Shielded twisted'), ('7', '7', 'green', 'WIRE-24-TP', 'P1', 'Shielded twisted')], definitions, user)
    # the rack hub's two D-sub 25s to five devices' D-sub 9s, each with power and shielded data: every kind of set, a
    # shielded twist of three, and splices (the motor driver's power taken off the sensor's)
    hub = devices['HUB-500']
    ends = [('P1', 'D-sub 25 / pin', hub, 'J1'), ('P2', 'D-sub 25 / pin', hub, 'J2')]
    ends += [(f'P{i}', pin.number, devices[n], 'J1') for i, n in enumerate(['SENS-10', 'FAN-20', 'LED-30', 'MOT-40', 'CAM-50'], 3)]
    loom = _harness(setup, 'Rack loom', ends, [
        ('P1:1', 'P3:1', 'red', 'WIRE-22-RED', 'PWR1', 'Twisted'), ('P1:14', 'P3:6', 'black', 'WIRE-22-BLK', 'PWR1', 'Twisted'),
        ('P1:2', 'P3:2', 'white', 'WIRE-24-TP', 'DATA1', 'Shielded twisted'), ('P1:15', 'P3:7', 'brown', 'WIRE-24-TP', 'DATA1', 'Shielded twisted'),
        ('P1:3', 'P3:5', 'grey', '', 'DATA1', 'Shield'),
        ('P1:4', 'P4:1', 'red', 'WIRE-22-RED', 'PWR2', 'Straight'), ('P1:17', 'P4:6', 'black', 'WIRE-22-BLK', 'PWR2', 'Straight'),
        ('P1:5', 'P4:2', 'white', '', 'DATA2', 'Shielded'), ('P1:18', 'P4:7', 'brown', '', 'DATA2', 'Shielded'),
        ('P1:6', 'P4:5', 'grey', '', 'DATA2', 'Shield'),
        ('P1:7', 'P5:1', 'red', 'WIRE-22-RED', '', 'Straight'), ('P1:20', 'P5:6', 'black', 'WIRE-22-BLK', '', 'Straight'),
        ('P1:8', 'P5:2', 'white', 'WIRE-24-TP', 'DATA3', 'Shielded twisted'), ('P1:21', 'P5:7', 'brown', 'WIRE-24-TP', 'DATA3', 'Shielded twisted'),
        ('P1:9', 'P5:5', 'grey', '', 'DATA3', 'Shield'),
        ('P1:1', 'P6:1', 'red', 'WIRE-22-RED', 'PWR4', 'Twisted'), ('P1:14', 'P6:6', 'black', 'WIRE-22-BLK', 'PWR4', 'Twisted'),   # spliced
        ('P2:1', 'P6:2', 'white', 'WIRE-24-TP', 'DATA4', 'Shielded twisted'), ('P2:14', 'P6:7', 'brown', 'WIRE-24-TP', 'DATA4', 'Shielded twisted'),
        ('P2:2', 'P6:5', 'grey', '', 'DATA4', 'Shield'),
        ('P2:4', 'P7:1', 'red', 'WIRE-22-RED', 'PWR5', 'Twisted'), ('P2:17', 'P7:6', 'black', 'WIRE-22-BLK', 'PWR5', 'Twisted'),
        ('P2:5', 'P7:2', 'white', '', 'DATA5', 'Shielded twisted'), ('P2:18', 'P7:7', 'brown', '', 'DATA5', 'Shielded twisted'),
        ('P2:6', 'P7:3', 'green', '', 'DATA5', 'Shielded twisted'),                                                        # a twist of three
        ('P2:7', 'P7:5', 'grey', '', 'DATA5', 'Shield')], definitions, user)
    _pigtail_adapter(definitions, user)
    _sensor_breakout(definitions, user)
    Harness.objects.filter(pk=bus.pk).update(notes='Keep it under 50 cm: the rack is tight behind the controller.')
    ctrl = contents.place(setup, kind='device', device_id=devices['CTRL-100'].pk, label='Controller', x=40, y=60)
    first = contents.place(setup, kind='device', device_id=devices['LOAD-200'].pk, label='Load board 1', x=420, y=40)
    contents.place(setup, kind='harness', harness_id=bus.pk, ends={str(e.pk): [k, bus.plugs[e.pk].pk] for e, k in zip(bus.ends.all(), (ctrl, first))})
    two = contents.copy(setup, 'Two load boards', user)
    Setup.objects.filter(pk=two.pk).update(code='BR-2', description='The controller and two load boards.')
    second = contents.place(two, kind='device', device_id=devices['LOAD-200'].pk, label='Load board 2', x=420, y=260)
    Harness.objects.filter(pk=link.pk).update(setup=two)
    contents.place(two, kind='harness', harness_id=link.pk, ends={str(e.pk): [k, link.plugs[e.pk].pk] for e, k in zip(link.ends.all(), (first, second))})
    rig = contents.copy(two, 'Test rig', user)
    Setup.objects.filter(pk=rig.pk).update(code='BR-3', description='Two load boards, on the bench.')
    rack = Setup.objects.create(code='BR-4', name='Rack hub', owner=user, department=engineering, description='The rack hub and the five devices it feeds.')
    Harness.objects.filter(pk=loom.pk).update(setup=rack)
    at = {'HUB-500': contents.place(rack, kind='device', device_id=hub.pk, label='Rack hub', x=40, y=250)}
    for i, n in enumerate(['SENS-10', 'FAN-20', 'LED-30', 'MOT-40', 'CAM-50']):
        at[n] = contents.place(rack, kind='device', device_id=devices[n].pk, label=devices[n].name, x=840, y=20 + i * 120)
    contents.place(rack, kind='harness', harness_id=loom.pk,
                   ends={str(e.pk): [at[loom.plugs[e.pk].device.number], loom.plugs[e.pk].pk] for e in loom.ends.all()})
    contents.ask_harness(two, ctrl, second, 'The sensor cable from the controller to load board 2, about 2 m, shielded.', user, sam)
    number_up(asset_id, list(Record.objects.filter(definition__category__in=workshop.below()).order_by('pk')))
    _work(user, engineering, [setup, two, rig, rack], devices, psu, definitions, [late, coming, asked, mine])


def _picture(shape, colour, holes=0):
    """A small drawing of something (PNG): a D-sub, a round connector, a coil of wire, a box, a tool, a rack."""
    from io import BytesIO

    from PIL import Image, ImageDraw
    img = Image.new('RGB', (240, 180), '#f8fafc')
    d = ImageDraw.Draw(img)
    if shape == 'dsub':
        d.polygon([(30, 50), (210, 50), (195, 130), (45, 130)], fill=colour, outline='#334155', width=4)
        top, low = (holes + 1) // 2, holes // 2
        for i in range(top):
            x = 60 + i * (120 / max(top - 1, 1))
            d.ellipse([x - 7, 68, x + 7, 82], fill='#f8fafc', outline='#334155', width=2)
        for i in range(low):
            x = 60 + (i + 0.5) * (120 / max(top - 1, 1))
            d.ellipse([x - 7, 98, x + 7, 112], fill='#f8fafc', outline='#334155', width=2)
    elif shape == 'round':
        d.ellipse([60, 30, 180, 150], fill=colour, outline='#334155', width=5)
        for x, y in ((120, 60), (150, 90), (120, 120), (90, 90), (120, 90)):
            d.ellipse([x - 8, y - 8, x + 8, y + 8], fill='#f8fafc', outline='#334155', width=2)
    elif shape == 'wire':
        for i in range(7):
            d.ellipse([40 + i * 14, 40, 120 + i * 14, 140], outline=colour, width=6)
    elif shape == 'tool':
        d.rounded_rectangle([30, 75, 150, 105], 12, fill=colour, outline='#334155', width=3)
        d.polygon([(150, 80), (215, 55), (215, 125), (150, 100)], fill='#94a3b8', outline='#334155')
    elif shape == 'rack':
        d.rounded_rectangle([50, 15, 190, 165], 8, fill='#e2e8f0', outline='#334155', width=4)
        for i in range(4):
            d.rounded_rectangle([62, 26 + i * 34, 178, 52 + i * 34], 4, fill=colour, outline='#334155', width=2)
            d.ellipse([160, 34 + i * 34, 170, 44 + i * 34], fill='#22c55e')
    else:   # a box with lights
        d.rounded_rectangle([35, 45, 205, 135], 12, fill=colour, outline='#334155', width=4)
        for i in range(4):
            d.ellipse([55 + i * 22, 60, 69 + i * 22, 74], fill='#22c55e' if i % 2 == 0 else '#facc15')
        d.rectangle([150, 95, 190, 120], fill='#1e293b')
    out = BytesIO()
    img.save(out, 'PNG')
    return out.getvalue()


PDF = (b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj '
       b'3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 120]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj '
       b'4 0 obj<</Length 52>>stream\nBT /F1 18 Tf 20 60 Td (Demo datasheet) Tj ET\nendstream endobj '
       b'5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF')


def _attach(thing, name, data, user, preview=False):
    from django.contrib.contenttypes.models import ContentType
    from django.core.files.base import ContentFile

    from web.models import Attachment
    item = Attachment(content_type=ContentType.objects.get_for_model(thing), object_id=thing.pk, name=name, size=len(data),
                      preview=preview, uploaded_by=user)
    item.file.save(name, ContentFile(data), save=False)
    item.save()
    return item


def _page(title, body, user, owner=None, parent=None, position=0):
    from django.contrib.contenttypes.models import ContentType

    from web.models import Page, PageVersion
    page = Page.objects.create(title=title, body=body, parent=parent, position=position, created_by=user, updated_by=user,
                               content_type=ContentType.objects.get_for_model(owner) if owner else (parent.content_type if parent else None),
                               object_id=owner.pk if owner else (parent.object_id if parent else None))
    PageVersion.objects.create(page=page, number=1, title=title, body=body, saved_by=user)
    return page


def _work(user, engineering, setups, devices, psu, definitions, orders):
    """Projects with what is in them, documentation pages, and pictures and files of things."""
    from work.models import Project as Work
    tools = list(Record.objects.filter(definition__category__name='Crimp tools').exclude(tag=None))
    burn = Work.objects.create(code='BR', name='Burn-in rack', owner=user, department=engineering,
                               description='The burn-in rack: a controller, its load boards, the rack hub and the five devices it feeds.',
                               notes='Ready for the test lab by the end of the quarter.')
    burn.records.set(tools)
    Setup.objects.filter(pk__in=[s.pk for s in setups]).update(in_project=burn)
    Order.objects.filter(pk__in=[o.pk for o in orders[:3]]).update(in_project=burn)
    for device in sorted(devices.values(), key=lambda d: d.number):   # a sub-project for each of its devices, with the units built
        sub = Work.objects.create(code=f'BR-{device.number.split("-")[0]}', name=device.name, parent=burn, owner=user,
                                  department=engineering, description=f'The {device.name.lower()} of the burn-in rack.')
        sub.devices.set([device])
        sub.records.set(Record.objects.filter(device=device))
    lab = Work.objects.create(code='LAB', name='Lab upkeep', owner=user, department=engineering,
                              description='Keeping the lab going: tools, instruments, the bench supply.')
    lab.devices.set([psu])
    lab.records.set(Record.objects.filter(definition__category__parent__name='Workshop').exclude(tag=None)
                    | Record.objects.filter(device=psu))
    Order.objects.filter(pk=orders[3].pk).update(in_project=lab)
    Work.objects.create(code='TB-0', name='Old test bench', status='done', owner=user, description='The bench before the rack.')

    # pictures (the first of each is its preview) and files
    for number, shape, colour, holes in (('DSUB-9-PLUG', 'dsub', '#cbd5e1', 9), ('DSUB-9-PLUG-B', 'dsub', '#d6d3d1', 9),
                                         ('DSUB-9-RECEPT', 'dsub', '#94a3b8', 9), ('DSUB-25-PLUG', 'dsub', '#cbd5e1', 25),
                                         ('DSUB-25-RECEPT', 'dsub', '#94a3b8', 25), ('M12-5-F', 'round', '#cbd5e1', 0),
                                         ('WIRE-22-RED', 'wire', '#ef4444', 0), ('WIRE-22-BLK', 'wire', '#1f2937', 0),
                                         ('WIRE-24-TP', 'wire', '#22c55e', 0)):
        _attach(definitions[number], f'{number}.png', _picture(shape, colour, holes), user, preview=True)
    _attach(definitions['DSUB-9-PLUG'], 'DSUB-9 datasheet.pdf', PDF, user)
    _attach(definitions['DSUB-25-PLUG'], 'DSUB-25 datasheet.pdf', PDF, user)
    for number, device in devices.items():
        _attach(device, f'{number}.png', _picture('rack' if number == 'HUB-500' else 'box', device.colour), user, preview=True)
    _attach(psu, 'PSU-24.png', _picture('box', '#4b5563'), user, preview=True)
    for tool in tools:
        _attach(tool, f'{tool.number}.png', _picture('tool', '#f59e0b'), user, preview=True)
    _attach(burn, 'Burn-in rack.png', _picture('rack', '#3b7dd8'), user, preview=True)
    _attach(burn, 'Rack layout.pdf', PDF, user)
    _attach(orders[0], 'Quote from Acme.pdf', PDF, user)

    # documentation
    start = _page('Getting started', '<p>Osmia keeps the lab\'s <b>item definitions</b>, <b>orders</b>, <b>devices</b>, <b>setups</b> '
                  'and <b>assets</b> together, grouped by <b>project</b>.</p><h2>Where to look</h2><ul><li>Projects: what the work is for</li>'
                  '<li>Item definitions and orders: what is in stock and what is coming</li><li>Setups: how the devices are wired</li></ul>', user)
    _page('Crimping D-sub contacts', '<h2>Tools</h2><p>Use the <a href="/assets/">D-sub crimp tool</a> (T-001) for 20-24 AWG.</p>'
          '<h2>Steps</h2><ol><li>Strip 3 mm.</li><li>Crimp the contact in the 22 AWG nest.</li><li>Pull test: it must hold 20 N.</li></ol>',
          user, parent=start)
    overview = _page('Overview', '<p>The rack holds the <b>controller</b>, two <b>load boards</b> and the <b>rack hub</b>, which feeds '
                     'five devices over D-sub 25 to D-sub 9 harnesses.</p><table><thead><tr><th>Item definition</th><th>What</th></tr></thead>'
                     '<tbody><tr><td>CTRL-100</td><td>Rack controller</td></tr><tr><td>HUB-500</td><td>Rack hub</td></tr></tbody></table>',
                     user, owner=burn)
    _page('Test procedure', '<ol><li>Power the rack with the lab supply (24 V, 5 A).</li><li>Check every load board answers on CAN.</li>'
          '<li>Run the burn-in for 48 hours.</li></ol>', user, parent=overview)
    _page('Assembly', '<p>Gold plated contacts only. Tighten the jack screws to 0.3 Nm.</p>', user, owner=definitions['DSUB-9-PLUG'])
    _page('Wiring notes', '<p>Each D-sub 9 gets two power wires and one shielded data set. The motor driver\'s power is spliced '
          'from the sensor\'s.</p>', user, owner=devices['HUB-500'])

# the colours of a cable's wires by DIN 47100: one colour, then a base colour with a stripe
DIN_47100 = ['white', 'brown', 'green', 'yellow', 'grey', 'pink', 'blue', 'red', 'black', 'violet', 'grey/pink', 'red/blue',
             'white/green', 'brown/green', 'white/yellow', 'yellow/brown', 'white/grey', 'grey/brown']


def _sensor_breakout(definitions, user):
    """A pigtail with two-colour leads (an M12 17-pin, DIN 47100) to a D-sub 25: each lead going on itself, lead 12
    (red/blue) spliced to two wires, lead 17 (white/grey) spliced to a wire of three colours (white with blue and red)."""
    h = Harness.objects.create(name='Sensor breakout', status='draft',
                               description='An M12 17-pin sensor pigtail broken out to a D-sub 25 for the test rig.')
    p1 = HarnessEnd.objects.create(harness=h, designator='P1', position=0, side='left', definition=definitions['M12-17-PIGTAIL'])
    p2 = HarnessEnd(harness=h, designator='P2', position=1, side='right')
    p2.used = definition_or_family('DSUB-25-PLUG')
    p2.save()
    signals = ['+24 V', '0 V', 'CH1', 'CH2', 'CH3', 'CH4', 'CH5', 'CH6', 'CH7', 'CH8', 'TX', 'ENABLE', 'RX', 'CLK', 'DATA', 'SYNC', 'Shield']
    for n, signal in enumerate(signals, 1):
        lead = DIN_47100[n - 1]
        if n == 17:   # spliced to a wire of its own: white with blue and red stripes
            Wire.objects.create(harness=h, from_end=p1, from_pin='17', to_end=p2, to_pin='25', signal=signal, colour='white/blue/red',
                                gauge='22 AWG', length=Decimal(250), definition=definitions['WIRE-22-BLK'])
            continue
        Wire.objects.create(harness=h, from_end=p1, from_pin=str(n), to_end=p2, to_pin=str(n), signal=signal, colour=lead, gauge='24 AWG')
    Wire.objects.create(harness=h, from_end=p1, from_pin='12', to_end=p2, to_pin='24', signal='ENABLE', colour='red/blue',
                        gauge='24 AWG', length=Decimal(250), definition=definitions['WIRE-22-RED'])   # (lead 12: now two wires, a splice)
    Wire.objects.filter(harness=h, from_pin='12', to_pin='12').update(length=Decimal(250), definition=definitions['WIRE-22-RED'])
    HarnessSplice.objects.create(harness=h, end=p1, pin='17', lead=True)
    Harness.objects.filter(pk=h.pk).update(notes='P1\'s leads are in the DIN 47100 colours: from 11 on, a base colour with a '
                                                 'stripe (11 grey/pink, 12 red/blue, …). Lead 17 is spliced to a white wire with '
                                                 'a blue and a red stripe.')
    versions.save(h, user, 'first')
    return h


def _pigtail_adapter(definitions, user):
    """A harness with two pigtails (connectors with wire leads) on the left, to two D-sub 9s on the right: their leads
    going on themselves, one spliced to a wire of its own, one spliced to two wires (to both D-subs); every lead used."""
    h = Harness.objects.create(name='Pigtail adapter', status='draft',
                               description='The fan controller\'s pigtail and an M12 sensor pigtail, to two D-sub 9s.')
    ends = {}
    for position, (designator, definition, side) in enumerate((('P1', 'DSUB-9-PIGTAIL', 'left'), ('P2', 'DSUB-9-PLUG', 'right'),
                                                               ('P3', 'DSUB-9-PLUG', 'right'), ('P4', 'M12-5-PIGTAIL', 'left'))):
        ends[designator] = HarnessEnd.objects.create(harness=h, designator=designator, position=position, side=side,
                                                     definition=definitions[definition])
    for a, b, colour, signal, definition in (
            ('P1:1', 'P2:1', 'black', '0 V', ''),                    # the lead itself, to the D-sub (in its colour)
            ('P1:2', 'P2:2', 'brown', 'TX', ''),
            ('P1:3', 'P2:3', 'red', '+24 V', 'WIRE-22-RED'),        # spliced to a wire of its own (below)
            ('P1:4', 'P2:4', 'orange', 'FAN', 'WIRE-22-BLK'),       # spliced to two wires: to both D-subs
            ('P1:4', 'P3:4', 'orange', 'FAN', 'WIRE-22-BLK'),
            ('P1:5', 'P3:5', 'yellow', 'RX', ''),
            ('P1:6', 'P3:6', 'green', 'TACH', ''),
            ('P1:7', 'P3:7', 'blue', 'PWM', ''),
            ('P1:8', 'P2:5', 'violet', 'SENSE', ''),
            ('P1:9', 'P3:9', 'grey', 'Shield', ''),
            ('P4:1', 'P2:9', 'brown', '+24 V', ''), ('P4:2', 'P3:2', 'white', 'SENSE 2', ''), ('P4:3', 'P2:8', 'blue', '0 V', ''),
            ('P4:4', 'P3:8', 'black', 'OUT', ''), ('P4:5', 'P3:1', 'grey', 'Shield', '')):
        start, a = ends[a.split(':')[0]], a.split(':')[1]
        to, b = ends[b.split(':')[0]], b.split(':')[1]
        Wire.objects.create(harness=h, from_end=start, from_pin=a, to_end=to, to_pin=b, signal=signal, colour=colour, gauge='22 AWG',
                            length=Decimal(300), definition=definitions[definition] if definition else None)
    HarnessSplice.objects.create(harness=h, end=ends['P1'], pin='3', lead=True)
    HarnessItem.objects.create(harness=h, definition=definitions['TIE-100'], quantity=3)
    Harness.objects.filter(pk=h.pk).update(notes='P1 and P4 are pigtails: their leads go on themselves to the D-subs, except P1\'s '
                                                 'lead 3 (a wire of its own, spliced) and lead 4 (spliced to both D-subs).')
    versions.save(h, user, 'first')
    return h


def _harness(setup, name, ends, wires, definitions, user):
    h = Harness.objects.create(setup=setup, name=name, status='released')
    made, h.plugs = [], {}   # (where each end plugs in is the setup's: kept here for placing it there)
    for position, (designator, definition, device, connector) in enumerate(ends):   # an item definition, or a family
        end = HarnessEnd(harness=h, designator=designator, position=position)
        end.used = definition_or_family(definition) if definition else None
        end.save()
        made.append(end)
        h.plugs[end.pk] = device.connectors.get(designator=connector)
    named = {e.designator: e for e in made}
    for a, b, colour, definition, wire_set, set_type in wires:   # from the first end to the second, or 'P2:7' to 'P7:1'
        start, a = (named[a.split(':')[0]], a.split(':')[1]) if ':' in a else (made[0], a)
        to, b = (named[b.split(':')[0]], b.split(':')[1]) if ':' in b else (made[1], b)
        signal = h.plugs[start.pk].pins.get(number=a).signal
        Wire.objects.create(harness=h, from_end=start, from_pin=a, to_end=to, to_pin=b, signal=signal, colour=colour,
                            gauge='22 AWG', length=Decimal(450), definition=definitions[definition] if definition else None, wire_set=wire_set, set_type=set_type)
    HarnessItem.objects.create(harness=h, definition=definitions['DSUB-CONTACT-M'], quantity=2 * len(wires))
    HarnessItem.objects.create(harness=h, definition=definitions['TIE-100'], quantity=4)
    versions.save(h, user, 'first')
    return h


# -- switching it on and off ----------------------------------------------------------------------------------

def _models():
    from django.apps import apps
    return [m for m in apps.get_models() if m._meta.app_label not in ('admin', 'auth', 'contenttypes', 'sessions')
            and m._meta.label != 'web.DemoRecord']


def is_on():
    from .models import DemoRecord
    return DemoRecord.objects.exists()


@transaction.atomic
def switch_on(user):
    """Make the demo data, and remember every row it made (all that is new in each table) to take away later."""
    from .models import DemoRecord
    if is_on():
        raise ValidationError('The demo data is on already.')
    before = {m: m.objects.aggregate(n=Max('pk'))['n'] or 0 for m in _models()}
    try:
        with transaction.atomic():
            _make(user)
    except IntegrityError:
        raise ValidationError('The demo data can\'t go in: something real already has one of its names or numbers '
                              '(e.g. an item definition DSUB-9-PLUG or a vendor Acme Connectors).')
    made = []
    for model, last in before.items():
        made += [DemoRecord(model=model._meta.label, object_id=pk)
                 for pk in model.objects.filter(pk__gt=last).values_list('pk', flat=True)]
    DemoRecord.objects.bulk_create(made)
    return len(made)


@transaction.atomic
def switch_off():
    """Take away every row the demo made. What real data uses now (a real order line of a demo item definition; a demo item definition real
    stock movements went in or out of, with its records) stays: returns those, as text."""
    from django.apps import apps
    from django.db.models import ProtectedError, RestrictedError

    from .models import DemoRecord
    from inventory.models import Movement
    left = {}
    for record in DemoRecord.objects.all():
        left.setdefault(record.model, set()).add(record.object_id)
    moved = set(Movement.objects.exclude(pk__in=left.get('inventory.Movement', ())).values_list('definition_id', flat=True))
    stays = {('inventory.ItemDefinition', pk) for pk in moved} | {
        ('records.Record', pk) for pk in apps.get_model('records.Record').objects.filter(definition_id__in=moved).values_list('pk', flat=True)}
    for _ in range(20):   # deleting a row can free another (an order line, then its item definition)
        progress = False
        for label, ids in list(left.items()):
            model = apps.get_model(label)
            for pk in list(ids):
                if (label, pk) in stays:
                    continue
                obj = model.objects.filter(pk=pk).first()
                if obj is not None:
                    try:
                        with transaction.atomic():
                            obj.delete()
                    except (ProtectedError, RestrictedError):
                        continue
                ids.discard(pk)
                progress = True
            if not ids:
                del left[label]
        if not left or not progress:
            break
    kept = [str(apps.get_model(label).objects.get(pk=pk)) for label, ids in left.items() for pk in ids
            if apps.get_model(label).objects.filter(pk=pk).exists()]
    DemoRecord.objects.all().delete()
    return kept
