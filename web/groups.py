"""Osmia's apps in groups (Work, Stock, Design, Equipment), each group a colour of its own: the top-left menu shows the
groups as icons, each opening its page of the group's apps (``web.views.group``). The pages themselves keep their own
addresses; this only says where they are found."""
from django.urls import reverse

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
    """The groups as pages and menus show them: [{key, name, icon, colour, url, apps: [{name, icon, what, url}]}]."""
    return [{'key': key, 'name': name, 'icon': icon, 'colour': colour, 'url': reverse('web:group', args=[key]),
             'apps': [{'name': n, 'icon': i, 'what': what, 'url': reverse(u)} for u, n, i, what in apps]}
            for key, name, icon, colour, apps in GROUPS]


def find(key):
    return next((g for g in groups() if g['key'] == key), None)
