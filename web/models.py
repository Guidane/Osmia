"""What the website keeps of its own: the notifications people get; and what other parts build on: trees
(categories, locations, budgets, departments) and saved versions of designs."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=500)
    url = models.CharField(max_length=300, blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return self.message


class Version(models.Model):
    """A saved version of a design (a device, a harness): ``data`` is everything about it then, as the design's
    ``snapshot()`` makes it; ``restore(data)`` puts it back."""
    number = models.PositiveIntegerField()
    note = models.CharField(max_length=300, blank=True)
    data = models.JSONField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ['-number']

    def __str__(self):
        return f'v{self.number}'


class TreeWalk:
    """Walking a tree of records with a ``parent`` of their own kind."""
    def chain(self):
        """From the top of its tree down to this one."""
        nodes, node, seen = [], self, set()
        while node is not None and node.pk not in seen:
            seen.add(node.pk)
            nodes.append(node)
            node = node.parent
        return list(reversed(nodes))

    def chain_pks(self):
        return [node.pk for node in self.chain()]

    def below(self):
        """The pks of this one and every one under it."""
        found, todo = set(), [self.pk]
        while todo:
            found.update(todo)
            todo = list(type(self).objects.filter(parent_id__in=todo).exclude(pk__in=found).values_list('pk', flat=True))
        return found

    @classmethod
    def ordered(cls, nodes=None):
        """Every node (or those of ``nodes``, whole trees), depth first, as (node, depth): for lists and dropdowns."""
        children = {}
        for node in cls.objects.all() if nodes is None else nodes:
            children.setdefault(node.parent_id, []).append(node)
        out = []

        def walk(parent, depth):
            for node in children.get(parent, []):
                out.append((node, depth))
                walk(node.pk, depth + 1)
        walk(None, 0)
        return out


class Tree(TreeWalk, models.Model):
    """A record with a parent of its own kind: categories, locations."""
    name = models.CharField(max_length=100)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')

    class Meta:
        abstract = True
        ordering = ['name']

    def __str__(self):
        return self.path

    @property
    def path(self):
        """"Main building / Store / Shelf 3"."""
        return ' / '.join(node.name for node in self.chain())




IMAGES = ('png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp')


class Attachment(models.Model):
    """A file or picture with something (an item definition, an order, a project, a documentation page, …): a photo, a datasheet,
    a drawing. One of its pictures can be its preview, shown on its page and in lists."""
    content_type = models.ForeignKey('contenttypes.ContentType', on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    file = models.FileField(upload_to='files/%Y/%m/')
    name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField(default=0)
    preview = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-preview', 'name']
        indexes = [models.Index(fields=['content_type', 'object_id'])]

    def __str__(self):
        return self.name

    @property
    def is_image(self):
        return self.name.lower().rsplit('.', 1)[-1] in IMAGES


class Page(models.Model):
    """A documentation page: a title and its text (the editor's HTML, cleaned: see ``web.markup``), under another page
    or on its own; it belongs to something (a project, an item definition, a device, …) or to the general documentation."""
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')
    content_type = models.ForeignKey('contenttypes.ContentType', null=True, blank=True, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['position', 'title']
        indexes = [models.Index(fields=['content_type', 'object_id'])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('web:page', args=[self.pk])

    @property
    def owner(self):
        """What the page belongs to (None: the general documentation)."""
        if self.content_type_id is None:
            return None
        return self.content_type.get_all_objects_for_this_type(pk=self.object_id).first()

    def ancestors(self):
        out, at = [], self.parent
        while at is not None:
            out.insert(0, at)
            at = at.parent
        return out

    def below(self):
        """Its pages under it, all the way down."""
        out, todo = [], list(self.children.all())
        while todo:
            page = todo.pop(0)
            out.append(page)
            todo.extend(page.children.all())
        return out


class PageVersion(models.Model):
    """A page as it was saved: its history."""
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='versions')
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    saved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-number']
        constraints = [models.UniqueConstraint(fields=['page', 'number'], name='unique_page_version')]


class LabelLayout(models.Model):
    """What labels of item definitions or assets show by default, and on which sheet (see ``web.labels``)."""
    kind = models.CharField(max_length=10, unique=True)   # "definition" or "asset"
    data = models.JSONField(default=dict)

    def __str__(self):
        return f'Labels of {self.kind}s'


class DemoRecord(models.Model):
    """A row the demo data made (see ``web.demo``): taken away when the demo data is switched off."""
    model = models.CharField(max_length=100)   # "inventory.ItemDefinition"
    object_id = models.PositiveBigIntegerField()


class Archived(models.Model):
    """Something archived (see ``web.archive``): taken out of Osmia with all that belongs to it (its connectors, its
    setups, its files and pages, …), kept here as it was, and put back as it was when it is restored. Nothing is ever
    deleted for good."""
    kind = models.CharField(max_length=60)   # "Device"
    title = models.CharField(max_length=300)   # "DEV-0003 Controller"
    count = models.PositiveIntegerField(default=1)   # how many rows, it among them
    content = models.TextField()   # the rows, as Django's JSON serializer writes them: in the order they are put back
    links = models.JSONField(default=list)   # rows elsewhere that pointed to them: [[model, field, [[pk, value]]]]
    archived_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    archived_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-archived_at', '-pk']
        verbose_name_plural = 'archived'

    def __str__(self):
        return f'{self.kind} {self.title}'


class ArchivedEffect(models.Model):
    """Something left without what it pointed to while ``entry`` is archived (a harness end's item definition), or taken
    out of it (a device out of a setup): shown on the page of the thing it belongs to (``kind``/``object_id``, see
    ``web.things``) until restored, filled in again or dismissed. What was taken out (``ghost``: how it was, for a setup's
    diagram to draw faded) is kept even once ``entry`` is deleted for good (then None)."""
    entry = models.ForeignKey(Archived, null=True, blank=True, on_delete=models.SET_NULL, related_name='effects')
    title = models.CharField(max_length=400, blank=True)   # what was archived: "Device CAM-50 Camera"
    at = models.DateTimeField(default=timezone.now)
    ghost = models.JSONField(null=True, blank=True)
    kind = models.CharField(max_length=30)   # the thing it is shown on: "harness"
    object_id = models.PositiveBigIntegerField()
    what = models.CharField(max_length=300)   # "Harness end P2: item definition"
    model = models.CharField(max_length=100)   # the row left pointing to nothing, and its field: still empty?
    field = models.CharField(max_length=100)
    row = models.PositiveBigIntegerField()

    class Meta:
        indexes = [models.Index(fields=['kind', 'object_id'])]


class Report(models.Model):
    """What someone sends from any page with the header's 💬: a bug, something to tell the administrators, or an
    improvement. The page it was sent from comes with it by itself (``page``, ``title``, and ``about``: the browser,
    the screen, what the page last went wrong with); the administrators hear of it, and its sender when it is done."""
    class Kind(models.TextChoices):
        BUG = 'bug', 'Bug'
        NOTICE = 'notice', 'For the administrators'
        IDEA = 'idea', 'Improvement'

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BUG)
    text = models.TextField('what happened')
    page = models.CharField(max_length=500, blank=True)
    title = models.CharField(max_length=300, blank=True)
    about = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='reports')
    created_at = models.DateTimeField(default=timezone.now)
    done = models.BooleanField(default=False)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    answer = models.TextField(blank=True)

    class Meta:
        ordering = ['done', '-created_at', '-id']

    def __str__(self):
        return f'{self.get_kind_display()} #{self.pk}'

    @property
    def icon(self):
        return {'bug': '🐞', 'notice': '📣', 'idea': '💡'}.get(self.kind, '💬')
