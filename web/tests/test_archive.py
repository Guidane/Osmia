"""Archiving (``web.archive``): anything taken out with all that belongs to it, kept, and put back as it was (same ids,
the links to it from elsewhere again); refused while something needs it; deleted for good only from the Archive, and
only by an administrator."""
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from harnesses.models import Harness, HarnessEnd
from inventory.models import ItemDefinition
from web.models import Archived, Page
from work.models import Project


def everything():
    """How many rows of each model there are (the archive's own left out)."""
    return {m._meta.label: m.objects.count() for m in apps.get_models() if m is not Archived and m._meta.app_label != 'sessions'}


class ArchiveTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('demo', stdout=open('nul', 'w'))
        cls.admin = get_user_model().objects.filter(is_superuser=True).first() or \
            get_user_model().objects.create_superuser('ada', 'ada@example.com', 'pw')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_a_harness_archived_with_all_under_it_and_restored_as_it_was(self):
        loom = Harness.objects.get(name='Rack loom')
        Page.objects.create(title='How to build it', content_type_id=self.ct(loom), object_id=loom.pk)
        before, snapshot = everything(), loom.snapshot()
        page = self.client.post(reverse('web:archive_thing', args=['harness', loom.pk]), follow=True)
        self.assertContains(page, 'is archived')
        self.assertFalse(Harness.objects.filter(pk=loom.pk).exists())
        self.assertFalse(HarnessEnd.objects.filter(harness=loom.pk).exists())          # its ends, wires, … with it
        self.assertFalse(Page.objects.filter(title='How to build it').exists())        # and their pages
        entry = Archived.objects.get()
        self.assertContains(self.client.get(reverse('web:archive')), loom.name)
        self.client.post(reverse('web:archive'), {'entry': entry.pk, 'action': 'restore'})
        self.assertEqual(everything(), before)                                         # every row back
        self.assertEqual(Harness.objects.get(pk=loom.pk).snapshot(), snapshot)         # as it was
        self.assertFalse(Archived.objects.exists())

    def test_a_project_s_setups_in_it_again_when_it_is_restored(self):
        from setups.models import Setup
        project = Project.objects.create(name='Trial project')
        Setup.objects.filter(pk__in=Setup.objects.values('pk')[:2]).update(in_project=project)
        setups = set(project.setups.values_list('pk', flat=True))
        self.client.post(reverse('web:archive_thing', args=['project', project.pk]))
        self.assertFalse(Setup.objects.filter(in_project=project.pk).exists())         # meanwhile in no project
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        self.assertEqual(set(Project.objects.get(pk=project.pk).setups.values_list('pk', flat=True)), setups)

    def test_what_pointed_to_it_points_to_it_again(self):
        plug = ItemDefinition.objects.create(number='TRIAL-PLUG', description='A plug to archive')
        end = HarnessEnd.objects.filter(definition__isnull=True).first() or HarnessEnd.objects.first()
        HarnessEnd.objects.filter(pk=end.pk).update(definition=plug, family=None)
        self.client.post(reverse('web:archive_thing', args=['definition', plug.pk]))
        self.assertIsNone(HarnessEnd.objects.get(pk=end.pk).definition_id)             # meanwhile: none
        shown = self.client.get(end.harness.get_absolute_url())
        self.assertContains(shown, 'data-archived-effects')                            # said on the harness
        self.assertContains(shown, 'TRIAL-PLUG')
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        self.assertEqual(HarnessEnd.objects.get(pk=end.pk).definition_id, plug.pk)
        self.assertNotContains(self.client.get(end.harness.get_absolute_url()), 'data-archived-effects')

    def test_the_notice_goes_once_it_is_filled_in_again(self):
        plug = ItemDefinition.objects.create(number='TRIAL-PLUG', description='A plug to archive')
        other = ItemDefinition.objects.create(number='OTHER-PLUG')
        end = HarnessEnd.objects.first()
        HarnessEnd.objects.filter(pk=end.pk).update(definition=plug, family=None)
        self.client.post(reverse('web:archive_thing', args=['definition', plug.pk]))
        self.assertContains(self.client.get(end.harness.get_absolute_url()), 'data-archived-effects')
        HarnessEnd.objects.filter(pk=end.pk).update(definition=other)
        self.assertNotContains(self.client.get(end.harness.get_absolute_url()), 'data-archived-effects')

    def test_refused_while_something_needs_it(self):
        from records.models import Record
        used = Record.objects.exclude(definition=None).first().definition
        page = self.client.post(reverse('web:archive_thing', args=['definition', used.pk]), follow=True)
        self.assertContains(page, 'can&#x27;t be archived')
        self.assertTrue(ItemDefinition.objects.filter(pk=used.pk).exists())
        self.assertFalse(Archived.objects.exists())

    def test_deleted_for_good_only_from_the_archive_and_by_an_administrator(self):
        project = Project.objects.create(name='Trial project')
        self.client.post(reverse('web:archive_thing', args=['project', project.pk]))
        entry = Archived.objects.get()
        self.client.force_login(get_user_model().objects.create_user('bob'))
        self.assertContains(self.client.get(reverse('web:archive')), 'Restore')
        self.assertNotContains(self.client.get(reverse('web:archive')), 'Delete for good')
        self.assertEqual(self.client.post(reverse('web:archive'), {'entry': entry.pk, 'action': 'delete'}).status_code, 404)
        self.client.force_login(self.admin)
        self.client.post(reverse('web:archive'), {'entry': entry.pk, 'action': 'delete'})
        self.assertFalse(Archived.objects.exists())
        self.assertFalse(Project.objects.filter(pk=project.pk).exists())

    def test_a_setup_s_harnesses_stay_on_their_own(self):
        loom = Harness.objects.get(name='Rack loom')
        setup = loom.setup
        self.client.post(reverse('web:archive_thing', args=['setup', setup.pk]))
        loom.refresh_from_db()
        self.assertIsNone(loom.setup)                                                   # made in it, not tied to it
        shown = self.client.get(loom.get_absolute_url())
        self.assertContains(shown, 'data-archived-effects')
        self.assertContains(shown, setup.name)
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        loom.refresh_from_db()
        self.assertEqual(loom.setup, setup)                                             # in it again
        self.assertTrue(setup.placements.filter(harness=loom).exists())

    def test_a_device_in_setups_taken_out_of_them_and_back(self):
        from devices.models import Device
        from setups.models import Placement
        device = Device.objects.filter(placements__isnull=False).distinct().first()
        places = set(Placement.objects.filter(device=device).values_list('pk', flat=True))
        setup = Placement.objects.get(pk=min(places)).setup
        page = self.client.post(reverse('web:archive_thing', args=['device', device.pk]), follow=True)
        self.assertContains(page, 'is archived')
        self.assertFalse(Placement.objects.filter(pk__in=places).exists())             # out of its setups
        shown = self.client.get(setup.get_absolute_url())
        self.assertContains(shown, 'data-archived-effects')                            # which say so
        self.assertContains(shown, 'and taken out of it')
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        self.assertEqual(set(Placement.objects.filter(device=device).values_list('pk', flat=True)), places)
        self.assertNotContains(self.client.get(setup.get_absolute_url()), 'data-archived-effects')

    def test_every_thing_s_page_has_its_archive_button(self):
        loom = Harness.objects.get(name='Rack loom')
        self.assertContains(self.client.get(loom.get_absolute_url()), reverse('web:archive_thing', args=['harness', loom.pk]))

    def test_devices_harnesses_and_setups_archived_from_their_lists(self):
        loom = Harness.objects.get(name='Rack loom')
        for url, kind, pk in ((reverse('harnesses:list'), 'harness', loom.pk), (reverse('setups:list'), 'setup', loom.setup_id),
                              (reverse('devices:list'), 'device', None)):
            page = self.client.get(url)
            self.assertContains(page, '/archive/' + kind + '/')                         # a 🗄 on each row
        page = self.client.post(reverse('web:archive_thing', args=['harness', loom.pk]), {'next': reverse('harnesses:list') + '?q=x'})
        self.assertEqual(page['Location'], reverse('harnesses:list') + '?q=x')        # the list again, as it was
        self.assertFalse(Harness.objects.filter(pk=loom.pk).exists())

    def test_every_list_has_its_archive_buttons(self):
        for url, kind in (('inventory:definitions', 'definition'), ('inventory:families', 'family'), ('inventory:vendors', 'vendor'),
                          ('orders:list', 'order'), ('budgets:list', 'budget'), ('records:stock', 'stock'),
                          ('records:assets', 'record'), ('work:list', 'project')):
            self.assertContains(self.client.get(reverse(url), {'status': 'all'}), '/archive/' + kind + '/', msg_prefix=url)

    def test_a_definition_s_stock_archived_as_one(self):
        from records.models import Record
        stocked = Record.objects.filter(quantity__gt=0).exclude(location=None).exclude(definition=None)
        definition = stocked.first().definition
        n = stocked.filter(definition=definition).count()
        self.client.post(reverse('web:archive_thing', args=['stock', definition.pk]), {'next': reverse('records:stock')})
        entry = Archived.objects.get()
        self.assertEqual(entry.title, f'Stock of {definition}')
        self.assertFalse(stocked.filter(definition=definition).exists())
        self.assertGreaterEqual(entry.count, n)
        self.client.post(reverse('web:archive'), {'entry': entry.pk, 'action': 'restore'})
        self.assertEqual(stocked.filter(definition=definition).count(), n)

    def test_what_was_taken_out_of_a_setup_drawn_faded_even_deleted_for_good(self):
        from setups.models import Placement
        from web.models import ArchivedEffect
        loom = Harness.objects.get(name='Rack loom')
        setup = loom.setup
        device = Placement.objects.filter(setup=setup, kind='device').first()
        self.client.post(reverse('web:archive_thing', args=['harness', loom.pk]))
        self.client.post(reverse('web:archive_thing', args=['device', device.device_id]))
        drawn = self.client.get(setup.get_absolute_url()).context['diagram']
        ghost = [h for h in drawn['harnesses'] if h.get('ghost')]
        self.assertEqual([h['number'] for h in ghost], [loom.number])                  # its lines, where they plugged in
        self.assertTrue(all(e['device'] for e in ghost[0]['ends']))
        self.assertEqual([(d['key'], d['x']) for d in drawn['devices'] if d.get('ghost')], [(device.key, device.x)])
        for entry in Archived.objects.all():
            self.client.post(reverse('web:archive'), {'entry': entry.pk, 'action': 'delete'})
        shown = self.client.get(setup.get_absolute_url())
        self.assertEqual(sum(1 for d in shown.context['diagram']['devices'] if d.get('ghost')), 1)   # still: deleted for good
        self.assertContains(shown, 'deleted for good')
        for e in ArchivedEffect.objects.filter(kind='setup', object_id=setup.pk):
            self.client.post(reverse('web:forget_effect', args=[e.pk]))
        shown = self.client.get(setup.get_absolute_url())
        self.assertFalse(any(d.get('ghost') for d in shown.context['diagram']['devices'] + shown.context['diagram']['harnesses']))
        self.assertNotContains(shown, 'data-archived-effects')

    def test_a_thing_s_files_and_pages_archived_and_restored_together(self):
        from devices.models import Device
        from web.models import Attachment, PageVersion
        device = Device.objects.get(number='HUB-500')
        ct = self.ct(device)
        page = Page.objects.filter(content_type_id=ct, object_id=device.pk).first()
        others = (Attachment.objects.exclude(content_type_id=ct, object_id=device.pk).count(), Page.objects.count() - 1)
        versions = PageVersion.objects.filter(page=page).count()
        self.client.post(reverse('web:archive_thing', args=['device', device.pk]))
        self.assertFalse(Page.objects.filter(pk=page.pk).exists())                     # its page went with it
        self.assertEqual((Attachment.objects.count(), Page.objects.count()), others)    # nothing else
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        self.assertEqual(PageVersion.objects.filter(page=page).count(), versions)       # its history too

    def test_restored_it_is_drawn_again_not_faded(self):
        from setups.models import Placement
        loom = Harness.objects.get(name='Rack loom')
        device = Placement.objects.filter(setup=loom.setup, kind='device').first()
        self.client.post(reverse('web:archive_thing', args=['device', device.device_id]))
        self.client.post(reverse('web:archive'), {'entry': Archived.objects.get().pk, 'action': 'restore'})
        self.assertFalse(Archived.objects.exists())
        drawn = self.client.get(loom.setup.get_absolute_url()).context['diagram']
        self.assertFalse(any(d.get('ghost') for d in drawn['devices']))
        self.assertIn(device.key, [d['key'] for d in drawn['devices']])

    @staticmethod
    def ct(obj):
        from django.contrib.contenttypes.models import ContentType
        return ContentType.objects.get_for_model(obj).pk