"""Osmia's apps in groups (Work, Stock, Design, Equipment), each group a colour of its own: the top-left menu shows the
groups as icons, each opening its page of the group's apps (``web.views.group``). The pages themselves keep their own
addresses; this only says where they are found."""
from django.urls import reverse

REPORTS = {   # each group's page: Home's reports that are its own (web.views.REPORTS), in this order
    'work': ['projects', 'budgets'],
    'stock': ['waiting', 'to_order', 'received', 'drafts'],
    'design': ['harness_requests', 'design_problems', 'recent_harnesses', 'building'],
    'equipment': ['assets_due', 'my_assets'],
}


def _count(url):
    """How many an app holds, shown by its button on its group's page; None: no count."""
    from devices.models import Device
    from harnesses.models import Harness, Signal
    from inventory.models import ItemDefinition, Location
    from orders.models import Order
    from records.models import Record
    from setups.models import Setup
    from work.models import Project
    from .models import Page
    counts = {
        'work:list': lambda: Project.objects.count(), 'web:docs': lambda: Page.objects.count(),
        'inventory:definitions': lambda: ItemDefinition.objects.filter(active=True).count(),
        'orders:list': lambda: Order.objects.filter(status__in=Order.OPEN).count(), 'inventory:locations': lambda: Location.objects.count(),
        'setups:list': lambda: Setup.objects.count(), 'harnesses:list': lambda: Harness.objects.count(),
        'devices:list': lambda: Device.objects.count(), 'harnesses:signals': lambda: Signal.objects.count(),
        'records:assets': lambda: Record.objects.exclude(tag='').exclude(status=Record.Status.RETIRED).count(),
    }
    return counts[url]() if url in counts else None


GROUPS = [   # key, name, icon, colour, [(url name, name, icon, what it is)]
    ('work', 'Work', '📁', '#2563eb', [
        ('work:list', 'Projects', '📁', 'What is being worked on, and what belongs to each'),
        ('web:docs', 'Documentation', '📖', 'Pages of how things are done, and why'),
    ]),
    ('stock', 'Stock', '📦', '#d97706', [
        ('records:stock', 'Stock', '📦', 'How many of each item definition, and where'),
        ('inventory:definitions', 'Item definitions', '🏷️', 'What is bought: parts, services, licences'),
        ('orders:list', 'Orders', '🧾', 'What is asked for, ordered and received'),
        ('inventory:locations', 'Locations', '📍', 'Where things are kept'),
    ]),
    ('design', 'Design', '🔌', '#7c3aed', [
        ('setups:list', 'Setups', '🗺️', 'Devices and the harnesses between them'),
        ('harnesses:list', 'Harnesses', '🔌', 'Connectors, wires, pinouts'),
        ('devices:list', 'Devices', '🖥️', 'What harnesses plug into: connectors and pins'),
        ('harnesses:signals', 'Signals', '〰️', 'What wires carry, what each expects at the other end'),
    ]),
    ('equipment', 'Equipment', '🛠️', '#0d9488', [
        ('records:assets', 'Assets', '🛠️', 'Tools and instruments, each with its asset tag'),
    ]),
]


def groups():
    """The groups as pages and menus show them: [{key, name, icon, colour, url, reports, apps: [{name, icon, what, url,
    count}]}] (count: None; ``find`` fills it in for a group's page)."""
    return [{'key': key, 'name': name, 'icon': icon, 'colour': colour, 'url': reverse('web:group', args=[key]), 'reports': REPORTS.get(key, []),
             'apps': [{'name': n, 'icon': i, 'what': what, 'url': reverse(u), 'route': u, 'count': None} for u, n, i, what in apps]}
            for key, name, icon, colour, apps in GROUPS]


def find(key, counts=False):
    """The group ``key`` (None when there is none); ``counts``: with how many each of its apps holds."""
    found = next((g for g in groups() if g['key'] == key), None)
    if found and counts:
        for a in found['apps']:
            a['count'] = _count(a['route'])
    return found


def here(path):
    """The group and app a page at ``path`` belongs to (by its address: the app's own, or one under it; a group's page:
    that group): (group, app), app None on a group's page; (None, None) for a page of no group."""
    best = (None, None, 0)
    for g in groups():
        if path == g['url']:
            return g, None
        for a in g['apps']:
            if path.startswith(a['url']) and len(a['url']) > best[2]:
                best = (g, a, len(a['url']))
    return best[0], best[1]
