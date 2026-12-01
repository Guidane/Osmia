"""A face with contacts bigger than usual (the format's Gecko-MT 4+4 example), in a real browser: drawn so on the
family's page and in the connector editor, where a picked contact's size is changed."""
import json
import re

from django.urls import reverse

from inventory.faces import FORMAT, import_families
from inventory.models import Family
from web.tests.browser import BrowserTestCase, expect


class SizedContactTests(BrowserTestCase):
    def test_big_contacts_drawn_big_and_a_size_changed_in_the_editor(self):
        import_families(json.loads(re.search(r'```json\n(.*?)\n```', FORMAT, re.S).group(1)))
        gecko = Family.objects.get(name='Gecko-MT 4+4')
        page = self.go(reverse('inventory:family', args=[gecko.pk]))
        radius = lambda n: page.locator(f'svg[data-face] g[data-pin="{n}"] circle').first.get_attribute('r')
        self.assertEqual((radius('P1'), radius('1')), ('15', '10'))
        page = self.go(reverse('inventory:connector', args=[gecko.pk]))
        page.locator('.conn-contact', has_text='2').last.click()                     # a signal contact
        page.locator('[data-size]').select_option('2')
        expect(page.locator('.conn-contact', has_text='2').last.locator('circle')).to_have_attribute('r', '20')
        page.get_by_role('button', name='Save').click()
        page.wait_for_load_state('networkidle')
        gecko.refresh_from_db()
        self.assertEqual(gecko.face['sizes'], {'P1': 1.5, 'P2': 1.5, 'P3': 1.5, 'P4': 1.5, '2': 2})
