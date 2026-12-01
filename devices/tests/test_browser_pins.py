"""A device pin's signal picked in a real browser from the same popup a harness's wires use."""
from django.urls import reverse

from devices.models import Connector, Device, Pin
from web.tests.browser import BrowserTestCase, expect


class PinSignalPopupTests(BrowserTestCase):
    def test_a_signal_picked_from_the_tree(self):
        device = Device.objects.create(number='D-1', name='Board')
        j1 = Connector.objects.create(device=device, designator='J1')
        pin = Pin.objects.create(connector=j1, number='1')
        page = self.go(reverse('devices:pins', args=[device.pk, j1.pk]))
        page.locator('[data-signal-pick]').first.click()
        box = page.locator('dialog.purpose-finder')
        expect(box).to_be_visible()
        box.get_by_role('button', name='CAN', exact=True).click()                    # the CAN branch of the tree
        box.locator('[data-purpose="CAN_H"]').click()
        expect(page.locator(f'input[name=signal_{pin.pk}]')).to_have_value('CAN_H')
        page.get_by_role('button', name='Save').click()
        page.wait_for_load_state('networkidle')
        pin.refresh_from_db()
        self.assertEqual(pin.signal, 'CAN_H')
