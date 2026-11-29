"""The Export page (administrators): what is picked of the data as one Osmia data file, which the Import page takes in
again; pictures and files not in it."""
import json

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from harnesses.models import Harness
from inventory.models import ItemDefinition


class ExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('demo', stdout=open('nul', 'w'))
        cls.admin = get_user_model().objects.filter(is_superuser=True).first() or \
            get_user_model().objects.create_superuser('ada', 'ada@example.com', 'pw')

    def setUp(self):
        self.client.force_login(self.admin)

    def export(self, *sections):
        response = self.client.post(reverse('web:export'), {s: '1' for s in sections})
        self.assertEqual(response['Content-Type'], 'application/json; charset=utf-8')
        self.assertIn('attachment', response['Content-Disposition'])
        return json.loads(response.content)

    def test_only_what_is_picked_and_only_for_administrators(self):
        data = self.export('vendors', 'item_definitions')
        self.assertEqual(set(data) - {'kind', 'version'}, {'vendors', 'item_definitions'})
        self.assertIn({'number': 'DSUB-9-PLUG', 'description': 'D-sub 9 plug housing, crimp'}.items() <= next(
            d for d in data['item_definitions'] if d['number'] == 'DSUB-9-PLUG').items(), [True])
        self.assertContains(self.client.get(reverse('web:export')), 'Connector families')
        self.client.force_login(get_user_model().objects.create_user('bob'))
        self.assertEqual(self.client.get(reverse('web:export')).status_code, 404)

    def test_everything_no_pictures_and_it_goes_in_again(self):
        from web.export import SECTIONS
        data = self.export(*[s for s, _, _ in SECTIONS])
        text = json.dumps(data)
        self.assertNotIn('.png', text)                                                  # no pictures, no files
        loom = next(h for h in data['harnesses'] if h['name'] == 'Rack loom')
        self.assertEqual(loom['setup'], 'BR-4')
        self.assertEqual(loom['plugs']['P1'].split(':')[1], 'J1')                       # where it plugs in
        breakout = next(h for h in data['harnesses'] if h['name'] == 'Sensor breakout')
        self.assertIn('white/blue/red', {w.get('colour') for w in breakout['wires']})
        self.assertTrue(any(f['face'].get('leads') for f in data['connector_families']['families']))
        self.assertTrue(data['stock'] and data['assets'] and data['orders'])
        before = ItemDefinition.objects.count(), Harness.objects.count()
        sent = SimpleUploadedFile('osmia-data.json', json.dumps(data).encode(), 'application/json')
        page = self.client.post(reverse('web:import'), {'file': sent}, follow=True)
        said = [str(m) for m in page.context['messages']]
        self.assertFalse([m for m in said if 'wrong' in m.lower() or "can't" in m.lower() or 'not ' in m.lower()], said)
        self.assertEqual((ItemDefinition.objects.count(), Harness.objects.count()), before)   # all matched: nothing twice

    def test_nothing_picked(self):
        page = self.client.post(reverse('web:export'), {}, follow=True)
        self.assertContains(page, 'Pick what to export.')
