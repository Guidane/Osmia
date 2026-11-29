"""Archiving: something taken out of Osmia without being lost. It goes, with everything that is deleted with it (a
device's connectors and pins, a project's setups and their harnesses, …) and its files and documentation pages, into
one ``Archived`` row: the rows as they were, and which rows elsewhere pointed to them (those point to nothing while it
is archived). Restoring puts all of it back, with the same ids, and those links again. Uploaded files stay on the disk
meanwhile. Something others can't do without (an item definition on an order) is refused, saying what needs it."""
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core import serializers
from django.core.exceptions import ValidationError
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError
from django.db.models.deletion import Collector


def archive(obj, user=None, title=None):
    """``obj`` archived (and taken out): the ``Archived`` row. ValidationError when something else needs it. ``obj``
    can be a list too (several of one model, one entry: a definition's stock), called ``title`` in the Archive."""
    from .models import Archived, ArchivedEffect
    from .things import KINDS
    owners = {m.lower() for m, _ in KINDS.values()}
    things = list(obj) if isinstance(obj, (list, tuple)) else [obj]
    if not things:
        raise ValidationError('There is nothing to archive.')
    rows, seen, links, collectors, pending = [], set(), [], [], things
    try:
        while pending:   # it and what is deleted with it; then the files and pages of each thing among them, and theirs
            collector = Collector(using=DEFAULT_DB_ALIAS)
            for model in dict.fromkeys(type(p) for p in pending):   # (one model a call: collect() takes them so)
                collector.collect([p for p in pending if type(p) is model])
            collectors.append(collector)
            found = [i for instances in collector.data.values() for i in instances]
            found += [i for qs in collector.fast_deletes for i in qs]
            pending = []
            for i in found:
                key = (i._meta.label_lower, i.pk)
                if key in seen:
                    continue
                seen.add(key)
                i._archived = True   # (its files stay on the disk: see web.apps)
                rows.append(i)
                if key[0] in owners:
                    pending += _files_and_pages(i)
            pending = [p for p in pending if (p._meta.label_lower, p.pk) not in seen]
            for (field, _), groups in collector.field_updates.items():   # rows elsewhere that point to them: SET_NULL
                for objs in groups:
                    pairs = list(objs.values_list('pk', field.attname)) if hasattr(objs, 'values_list') else \
                        [(o.pk, getattr(o, field.attname)) for o in objs]
                    if pairs:
                        links.append([field.model._meta.label, field.attname, [[pk, value] for pk, value in pairs]])
    except (ProtectedError, RestrictedError) as exc:
        others = exc.protected_objects if isinstance(exc, ProtectedError) else exc.restricted_objects
        needs = sorted({f'{o._meta.verbose_name} {o}' for o in list(others)[:5]})
        raise ValidationError(f'{title or obj} can\'t be archived: {", ".join(needs)} need{"s" if len(needs) == 1 else ""} it.')
    content = serializers.serialize('json', _parents_first(rows))
    effects = _effects(links, seen) + _taken_out(rows, seen)
    with transaction.atomic():
        entry = Archived.objects.create(kind=str(things[0]._meta.verbose_name).capitalize(), title=str(title or obj)[:300], count=len(rows),
                                        content=content, links=links, archived_by=user if getattr(user, 'pk', None) else None)
        ArchivedEffect.objects.bulk_create([ArchivedEffect(entry=entry, title=str(entry)[:400], **e) for e in effects])
        for collector in reversed(collectors):   # (the files and pages first; each with its signals)
            collector.delete()
    return entry


def restore(entry):
    """All of ``entry`` put back as it was (same ids, the links to it again); the entry goes. Returns what was archived.
    ValidationError when that can't be (its place taken meanwhile: a number or name used again)."""
    restored = None
    try:
        with transaction.atomic():
            for i, row in enumerate(serializers.deserialize('json', entry.content)):
                model = type(row.object)
                if model._default_manager.filter(pk=row.object.pk).exists():
                    raise ValidationError(f'{model._meta.verbose_name.capitalize()} {row.object} is there already.')
                row.save(save_m2m=False)   # (many-to-many rows are rows of their own in it)
                if i == 0:
                    restored = row.object
            for label, field, pairs in entry.links:
                model = apps.get_model(label)
                for pk, value in pairs:
                    model._default_manager.filter(pk=pk, **{field: None}).update(**{field: value})
            entry.effects.all().delete()   # (put back: nothing to say any more)
            entry.delete()
    except IntegrityError as exc:
        raise ValidationError(f'{entry} can\'t be put back as it was: something has its place now ({exc}).')
    return restored


def archived_or_said(request, obj, title=None):
    """``obj`` archived by the one asking: True; else False, with why on the next page."""
    from django.contrib import messages
    try:
        archive(obj, request.user, title)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return False
    return True


def delete_for_good(entry):
    """An archived entry deleted for good, its uploaded files from the disk too: the one way anything is gone. What it
    took out of others stays said there (and drawn, faded, in a setup), until dismissed."""
    import json

    from django.core.files.storage import default_storage
    names = [r['fields'].get('file') for r in json.loads(entry.content) if r.get('model') == 'web.attachment']
    with transaction.atomic():
        entry.delete()
    for name in names:
        if name:
            default_storage.delete(name)


def _effects(links, seen):
    """What is left pointing to nothing by an archiving (``links``, the rows in it ``seen`` left out): one for each, on
    the thing it belongs to (itself, or what it is part of: a harness end's harness)."""
    found = []
    for label, attname, pairs in links:
        model = apps.get_model(label)
        field = next(f for f in model._meta.concrete_fields if f.attname == attname)
        for pk, _ in pairs:
            if (model._meta.label_lower, pk) in seen:
                continue
            row = model._default_manager.filter(pk=pk).first()
            owner = _owner(row, skip=attname)
            if row is None or owner is None:
                continue
            what = str(field.verbose_name).capitalize() if owner == row else f'{model._meta.verbose_name.capitalize()} {row}: {field.verbose_name}'
            found.append({'kind': _kind(owner), 'object_id': owner.pk, 'what': what[:300], 'model': label, 'field': attname, 'row': pk})
    return found


def _taken_out(rows, seen):
    """What is taken out of something else along with an archiving: a row of it (a device's place in a setup) that goes
    with what is archived, on the thing it is part of (the setup): one for each."""
    from django.db.models import CASCADE
    found = []
    for row in rows:
        if _kind(row):
            continue
        parents = [f for f in row._meta.concrete_fields if f.many_to_one and f.remote_field.on_delete is CASCADE
                   and getattr(row, f.attname) is not None]
        if not parents or (parents[0].related_model._meta.label_lower, getattr(row, parents[0].attname)) in seen:
            continue   # (it went with what it is part of: its first parent, a placement's setup)
        owner = getattr(row, parents[0].name)
        whose = next((getattr(row, f.name) for f in parents[1:] if (f.related_model._meta.label_lower, getattr(row, f.attname)) in seen), None)
        if not _kind(owner) or whose is None or not _kind(whose):
            continue
        ghost = row.ghost() if hasattr(row, 'ghost') else None   # how it was there (a setup's diagram draws it faded)
        found.append({'kind': _kind(owner), 'object_id': owner.pk, 'what': f'{whose._meta.verbose_name.capitalize()} {whose}'[:300],
                      'model': row._meta.label, 'field': '', 'row': row.pk, 'ghost': ghost})
    return found


def _kind(obj):
    from .things import KINDS
    label = obj._meta.label_lower
    return next((k for k, (m, _) in KINDS.items() if m.lower() == label), None)


def _owner(row, depth=3, skip=None):
    """The thing (``web.things``) ``row`` is, or is part of: following what it points to (first what it goes with when
    deleted: a harness end its harness), a few steps at most; ``skip``: the field just left empty."""
    from django.db.models import CASCADE
    if row is None or _kind(row):
        return row
    if depth:
        fields = [f for f in row._meta.concrete_fields if f.many_to_one and f.attname != skip]
        for f in sorted(fields, key=lambda f: f.remote_field.on_delete is not CASCADE):
            if getattr(row, f.attname) is not None:
                found = _owner(getattr(row, f.name), depth - 1)
                if found is not None:
                    return found
    return None


def effects_on(thing):
    """The archivings that left something of ``thing`` pointing to nothing, or took something out of it, still so: the
    ``ArchivedEffect`` rows (``out``: taken out)."""
    from .models import ArchivedEffect
    shown = []
    for e in ArchivedEffect.objects.filter(kind=_kind(thing), object_id=thing.pk).select_related('entry__archived_by'):
        try:
            rows = apps.get_model(e.model)._default_manager.filter(pk=e.row)
            still = rows.filter(**{e.field: None}).exists() if e.field else not rows.exists()   # ('': taken out, still?)
        except LookupError:
            still = False
        if still:
            e.out = not e.field
            shown.append(e)
    return shown


def _files_and_pages(obj):
    from .models import Attachment, Page
    ct = ContentType.objects.get_for_model(obj)
    return list(Attachment.objects.filter(content_type=ct, object_id=obj.pk)) + \
        list(Page.objects.filter(content_type=ct, object_id=obj.pk, parent=None))


def _parents_first(rows):
    """The rows in an order to put back: what was archived itself first, then each model after those it points to."""
    first, models, order, done = rows[0], [], [], set()
    for r in rows:
        if type(r) not in models:
            models.append(type(r))

    def place(model, path=()):
        if model in done or model in path:
            return
        for f in model._meta.concrete_fields:
            if f.is_relation and f.related_model in models and f.related_model is not model:
                place(f.related_model, path + (model,))
        done.add(model)
        order.append(model)
    place(type(first))
    for m in models:
        place(m)
    ranked = {m: i for i, m in enumerate(order)}
    return [first] + sorted((r for r in rows if r is not first), key=lambda r: ranked[type(r)])
