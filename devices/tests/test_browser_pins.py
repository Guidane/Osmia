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


class PinSortTests(BrowserTestCase):
    """The pins in view (not Edit) sorted by the column clicked: again, the other way; numbers as numbers (2 before
    10), blanks last."""
    def test_by_signal_and_by_pin(self):
        device = Device.objects.create(number='D-2', name='Board')
        j1 = Connector.objects.create(device=device, designator='J1')
        for n, sig in (('1', 'TX'), ('2', ''), ('10', 'GND'), ('3', 'RX')):
            Pin.objects.create(connector=j1, number=n, signal=sig)
        page = self.go(device.get_absolute_url() + f'?connector={j1.pk}')
        pins = lambda: [t.strip() for t in page.locator('table[data-pins] tr[data-pin] td:first-child').all_inner_texts()]
        page.click('table[data-pins] th:has-text("Signal")')
        self.assertEqual(pins(), ['10', '3', '1', '2'])                                 # GND, RX, TX; the blank last
        page.click('table[data-pins] th:has-text("Signal")')
        self.assertEqual(pins(), ['1', '3', '10', '2'])                                 # the other way; blank still last
        page.click('table[data-pins] th:has-text("Pin")')
        self.assertEqual(pins(), ['1', '2', '3', '10'])                                 # 2 before 10
        page.click('table[data-pins] th:has-text("Pin")')
        self.assertEqual(pins(), ['10', '3', '2', '1'])
        expect(page.locator('table[data-pins] th.sort-down')).to_have_text('Pin')
