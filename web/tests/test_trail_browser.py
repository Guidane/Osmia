"""The "← …" link at a page's top goes back the way you came (named after that page), not always to its list."""
from django.core.management import call_command

from devices.models import Device
from harnesses.models import Harness
from web.tests.browser import BrowserTestCase, expect


class TrailTests(BrowserTestCase):
    def test_from_a_device_to_its_harness_and_back(self):
        call_command('demo', stdout=open('nul', 'w'))
        device = Device.objects.get(number='CTRL-100')
        harness = Harness.objects.get(number='H-0001')
        page = self.go(device.get_absolute_url())
        page.goto(self.live_server_url + harness.get_absolute_url())                  # (as its link there goes)
        back = page.locator('[data-trail-back]')
        expect(back).to_contain_text('← CTRL-100')
        back.click()
        page.wait_for_load_state('networkidle')
        self.assertEqual(page.url.split('?')[0], self.live_server_url + device.get_absolute_url())
        page = self.go(harness.get_absolute_url())                                     # come from nowhere else: as it was
        page2 = self.context.new_page()
        page2.goto(self.live_server_url + harness.get_absolute_url())
        expect(page2.locator('.content a', has_text='←').first).to_contain_text('Harnesses')   # a new tab: its own way
        page2.close()
