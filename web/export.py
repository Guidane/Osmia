"""The Export page's file: what an administrator picks of Osmia's data (vendors, locations, … orders) as one Osmia data
file (``web.datafile``: the Import page takes it in again, here or in another Osmia). Uploaded files and pictures are
not in it (the full backup, Export / import, has everything)."""
from decimal import Decimal

from .datafile import KIND, ORDER

SECTIONS = [   # (section, what it is called on the page, what it holds)
    ('vendors', 'Vendors', 'name, code, website, email, phone, address, account number, notes'),
    ('locations', 'Locations', 'every place, as its path (Main store / Shelf 1)'),
    ('categories', 'Categories', 'the tree of item definition categories'),
    ('departments', 'Departments', 'their tree, description and manager'),
    ('connector_families', 'Connector families', 'each with its face (how the contacts sit), its branches, its wire leads'),
    ('item_definitions', 'Item definitions', 'what is bought: number, description, category, vendor, price, minimum, …'),
    ('projects', 'Projects', 'with what they are part of'),
    ('setups', 'Setups', 'with the devices placed in them'),
    ('budgets', 'Budgets', 'their tree, amounts, owners, periods'),
    ('devices', 'Devices', 'with their connectors and pins'),
    ('harnesses', 'Harnesses', 'connectors, wires (colours, sets, splices), bundle, and where they plug in'),
    ('stock', 'Stock', 'how many of each item definition there are in each location'),
    ('assets', 'Assets', 'tools and instruments, each with its asset tag'),
    ('orders', 'Orders', 'with their lines (not the requests)'),
]


def _plain(value):
    """A number as a plain JSON number (2.5, not "2.500"); dates as 2026-03-01; nothing as None."""
    if isinstance(value, Decimal):
        value = value.normalize()
        return int(value) if value == value.to_integral() else float(value)
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return value


def _entry(**fields):
    """An entry with only what it has (empty text, None and False defaults left out)."""
    return {k: _plain(v) for k, v in fields.items() if v not in (None, '', [], {})}


def _user(user):
    return user.username if user else None


def _code_or_name(thing):
    return (thing.code or thing.name) if thing else None


def vendors(only=None):
    from inventory.models import Vendor
    return [_entry(name=v.name, code=v.code, website=v.website, email=v.email, phone=v.phone, address=v.address,
                   account_number=v.account_number, notes=v.notes, **({'active': False} if not v.active else {}))
            for v in (only if only is not None else Vendor.objects.order_by('name'))]


def locations():
    from inventory.models import Location
    return [_entry(path=place.path, description=place.description, notes=place.notes) for place, _ in Location.ordered()]


def categories(only=None):
    from inventory.models import Category
    return [{'path': c.path} for c in only] if only is not None else [{'path': c.path} for c, _ in Category.ordered()]


def departments():
    from accounts.models import Department
    return [_entry(path=d.path, description=d.description, manager=_user(d.manager)) for d, _ in Department.ordered()]


def connector_families():
    from inventory.faces import export_families
    found = export_families()
    return {'branches': found['branches'], 'families': found['families']}


def item_definitions(only=None):
    from inventory.models import ItemDefinition
    out = []
    for d in (only if only is not None else ItemDefinition.objects.select_related('category', 'vendor').order_by('number')):
        out.append(_entry(number=d.number, kind=d.kind if d.kind != ItemDefinition.Kind.PHYSICAL else None, description=d.description,
                          category=d.category.path if d.category else None, manufacturer=d.manufacturer, mpn=d.mpn,
                          datasheet=d.datasheet, unit=d.unit, vendor=d.vendor.name if d.vendor else None, vendor_number=d.vendor_number,
                          price=d.price, minimum=d.minimum or None, reorder_quantity=d.reorder_quantity or None,
                          is_asset=d.is_asset or None, notes=d.notes, **({'active': False} if not d.active else {})))
    return out


def projects():
    from work.models import Project
    return [_entry(name=p.name, code=p.code, part_of=_code_or_name(p.parent), status=p.status, description=p.description,
                   owner=_user(p.owner), department=p.department.path if p.department else None, notes=p.notes)
            for p, _ in Project.ordered()]


def setups():
    from setups.models import Placement, Setup
    out = []
    for s in Setup.objects.select_related('owner', 'department', 'in_project').order_by('name'):
        placed = [_entry(key=p.key, device=p.device.number, label=p.label)
                  for p in Placement.objects.filter(setup=s, kind='device').select_related('device') if p.device_id]
        out.append(_entry(name=s.name, code=s.code, description=s.description, owner=_user(s.owner),
                          department=s.department.path if s.department else None, project=_code_or_name(s.in_project), devices=placed))
    return out


def budgets():
    from budgets.models import Budget
    return [_entry(number=b.number, name=b.name, part_of=(b.parent.number or b.parent.name) if b.parent else None, amount=b.amount,
                   owner=_user(b.owner), setup=_code_or_name(b.setup), department=b.department.path if b.department else None,
                   starts_on=b.starts_on, ends_on=b.ends_on, notes=b.notes, **({'active': False} if not b.active else {}))
            for b, _ in Budget.ordered()]


def devices():
    from devices.models import Device
    from devices.transfer import export_device
    out = []
    for d in Device.objects.order_by('number'):
        data = export_device(d)
        data.pop('kind', None), data.pop('version', None)
        out.append(data)
    return out


def harnesses():
    from harnesses.models import Harness
    from harnesses.transfer import export_harness
    from setups.models import Placement
    out = []
    for h in Harness.objects.select_related('setup').order_by('number'):
        data = export_harness(h)
        data.pop('kind', None), data.pop('version', None)
        if h.setup:
            data['setup'] = _code_or_name(h.setup)
            placed = Placement.objects.filter(setup=h.setup, harness=h).first()
            if placed:   # where each of its connectors plugs in: "D1:J2" (the device's key in the setup, its connector)
                from devices.models import Connector
                from setups.contents import spot
                names = dict(Connector.objects.values_list('pk', 'designator'))
                plugs = {}
                for end in h.ends.all():
                    key, connector = spot(placed.ends.get(str(end.pk)))
                    if key:
                        plugs[end.designator] = f'{key}:{names[connector]}' if connector in names else key
                if plugs:
                    data['plugs'] = plugs
        out.append(data)
    return out


def stock():
    from records.models import Record
    counted = {}
    for r in (Record.objects.filter(quantity__gt=0, tag__isnull=True).exclude(definition=None).exclude(location=None)
              .select_related('definition', 'location')):
        key = (r.definition.number, r.location.path)
        counted[key] = counted.get(key, Decimal(0)) + r.quantity
    return [{'item': item, 'location': place, 'quantity': _plain(n)} for (item, place), n in sorted(counted.items())]


def assets():
    from records.models import Record
    out = []
    for r in Record.objects.exclude(tag=None).exclude(definition=None).select_related('definition', 'location', 'keeper').order_by('tag'):
        out.append(_entry(tag=r.tag, item=r.definition.number, location=r.location.path if r.location else None, serial=r.serial,
                          asset_number=r.asset_number, status=r.status, keeper=_user(r.keeper), price=r.price,
                          calibrated_on=r.calibrated_on, calibration_months=r.calibration_months, notes=r.notes))
    return out


def orders(only=None):
    from orders.models import Order
    out = []
    for o in (only if only is not None else Order.objects.exclude(kind=Order.Kind.REQUEST)   # (requests: asked, not ordered)
              .select_related('vendor', 'budget', 'in_project').prefetch_related('lines__definition').order_by('number')):
        lines = [_entry(item=line.definition.number if line.definition else None, quantity=line.quantity, price=line.price,
                        received=line.received or None) for line in o.lines.all()]
        out.append(_entry(number=o.number, vendor=o.vendor.name if o.vendor else None, status=o.status,
                          budget=(o.budget.number or o.budget.name) if o.budget else None, project=_code_or_name(o.in_project),
                          vendor_reference=o.vendor_reference, ordered_on=o.ordered_on, expected_on=o.expected_on,
                          received_on=o.received_on, notes=o.notes, lines=[line for line in lines if line.get('item')]))
    return out


def data_file(sections):
    """The data file of ``sections`` (in ``ORDER``): {"kind": "osmia data", "version": 1, section: [...], …}."""
    makers = {'vendors': vendors, 'locations': locations, 'categories': categories, 'departments': departments,
              'connector_families': connector_families, 'item_definitions': item_definitions, 'projects': projects,
              'setups': setups, 'budgets': budgets, 'devices': devices, 'harnesses': harnesses, 'stock': stock,
              'assets': assets, 'orders': orders}
    out = {'kind': KIND, 'version': 1}
    for section in ORDER:
        if section in sections:
            out[section] = makers[section]()
    return out


def order_file(order):
    """One order as an Osmia data file (its page's ⬇ JSON), with what it names so another Osmia takes it in: its vendor,
    the item definitions of its lines (their categories and vendors), its budget and project (and what they are part of;
    only their names, amounts and dates: the people, setups and departments of another Osmia may not be there)."""
    definitions = sorted({line.definition for line in order.lines.select_related('definition__category', 'definition__vendor')
                          if line.definition}, key=lambda d: d.number)
    shops = {v.pk: v for v in [order.vendor] + [d.vendor for d in definitions] if v}
    kinds = {}
    for d in definitions:
        c = d.category
        while c:   # (a category with what it is under, top first)
            kinds[c.pk] = c
            c = c.parent
    out = {'kind': KIND, 'version': 1}
    if shops:
        out['vendors'] = vendors(sorted(shops.values(), key=lambda v: v.name))
    if kinds:
        out['categories'] = categories(sorted(kinds.values(), key=lambda c: c.path))
    if definitions:
        out['item_definitions'] = item_definitions(definitions)
    chain = lambda thing: (chain(thing.parent) if thing.parent_id else []) + [thing] if thing else []
    if order.in_project_id:
        out['projects'] = [_entry(name=p.name, code=p.code, part_of=_code_or_name(p.parent), status=p.status, description=p.description)
                           for p in chain(order.in_project)]
    if order.budget_id:
        out['budgets'] = [_entry(number=b.number, name=b.name, part_of=(b.parent.number or b.parent.name) if b.parent else None,
                                 amount=b.amount, starts_on=b.starts_on, ends_on=b.ends_on) for b in chain(order.budget)]
    out['orders'] = orders([order])
    return {k: out[k] for k in ['kind', 'version'] + [s for s in ORDER if s in out]}
