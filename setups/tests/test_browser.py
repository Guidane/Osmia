"""The setup diagram in a real browser: dragging a device moves it in that setup only (its lines going with it while
it moves), clicking a harness picks it in the list below, a connector's square shows its pinout, and the
zoom."""
import re

from django.core.management import call_command

from setups import contents
from setups.models import Setup
from web.tests.browser import BrowserTestCase, expect


class DiagramTests(BrowserTestCase):
    def test_dragging_a_device_and_picking_a_harness(self):
        call_command('demo', stdout=open('nul', 'w'))
        base, two = Setup.objects.get(name='Base'), Setup.objects.get(name='Two load boards')
        page = self.go(two.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')   # (moved only in Edit)
        expect(page.locator('#diagram .device')).to_have_count(3)
        controller = next(k for k, r in contents.rows(two).items() if r['label'] == 'Controller')
        before = contents.rows(two)[controller]['x']
        with page.expect_response(lambda r: r.request.method == 'POST'):
            self.drag(page.locator(f'#diagram .device[data-key="{controller}"]'), (120, 0))
        self.assertGreater(contents.rows(two)[controller]['x'], before + 50)
        self.assertEqual(contents.rows(base)[controller]['x'], before)       # the setup it was copied from stays as it was
        expect(page.locator('.browser-tree a.on')).to_have_text('Diagram')   # the sections as tabs
        page.locator('#diagram .pill', has_text='Load board link').click()   # (its number depends on the tests before)
        card = page.locator('[data-diagram-pick]')   # its details in a card right of the drawing, the drawing still shown
        expect(card).to_be_visible()
        expect(card).to_contain_text('Load board link')
        expect(page.locator('#diagram .pill.lit')).to_contain_text('Load board link')
        expect(card.locator('[data-show-pinout]')).to_have_attribute('href', re.compile(r'/harnesses/\d+/#pinout$'))
        drawing = page.locator('#diagram').bounding_box()
        self.assertGreater(card.bounding_box()['x'], drawing['x'] + drawing['width'] - 5)
        expect(page.locator('[data-detail] [data-notes]')).to_be_visible()   # the setup's Notes beside it, under the card
        card.locator('[data-close]').click()
        expect(card).to_be_hidden()
        page.locator(f'#diagram .device[data-key="{controller}"] .box').click()   # a device too
        expect(card).to_contain_text('CTRL-100')

    def test_a_harness_request_shown_in_the_card_staying_on_the_diagram(self):
        from setups.models import HarnessRequest
        call_command('demo', stdout=open('nul', 'w'))
        two = Setup.objects.get(name='Two load boards')
        keys = list(contents.rows(two))
        wanted = HarnessRequest.objects.create(setup=two, a=keys[0], b=keys[1], request='Sensor cable, 2 m')
        page = self.go(two.get_absolute_url())
        page.locator(f'#diagram .requested-pill[data-request="{wanted.pk}"]').click()
        card = page.locator('[data-diagram-pick]')
        expect(card).to_contain_text('Sensor cable, 2 m')
        expect(card.get_by_role('button', name='✓ Done')).to_be_visible()
        expect(page.locator('.browser-tree a.on')).to_have_text('Diagram')   # the tabs left as they were
        expect(page.locator('#diagram .requested-pill.lit')).to_have_count(1)
        self.assertFalse(page.url.endswith('#requests'))

    def test_in_view_nothing_moves(self):
        call_command('demo', stdout=open('nul', 'w'))
        two = Setup.objects.get(name='Two load boards')
        page = self.go(two.get_absolute_url())
        expect(page.locator('[data-diagram-modes] .on')).to_have_text('View')   # as on a harness's pinout
        controller = next(k for k, r in contents.rows(two).items() if r['label'] == 'Controller')
        before = contents.rows(two)[controller]['x']
        posts = []
        page.on('request', lambda r: posts.append(r) if r.method == 'POST' else None)
        self.drag(page.locator(f'#diagram .device[data-key="{controller}"]'), (120, 0))
        handle = page.locator('#diagram .handle').first.bounding_box()
        page.mouse.move(handle['x'] + 5, handle['y'] + 5)
        page.mouse.down()
        page.mouse.move(handle['x'] + 5, handle['y'] + 120, steps=6)
        page.mouse.up()
        page.wait_for_timeout(300)
        self.assertEqual(posts, [])
        self.assertEqual(contents.rows(two)[controller]['x'], before)
        expect(page.locator('#diagram .handle.pinned')).to_have_count(0)

    def test_lines_follow_a_device_while_it_moves_and_the_zoom(self):
        call_command('demo', stdout=open('nul', 'w'))
        page = self.go(Setup.objects.get(name='Base').get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')   # (moved only in Edit)
        wires = lambda: page.eval_on_selector_all('#diagram .wire', 'ws => ws.map(w => w.getAttribute("d")).join("|")')
        before = wires()
        box = page.locator('#diagram .device').first.bounding_box()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + 20)
        page.mouse.down()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + 140, steps=6)
        self.assertNotEqual(wires(), before)                                    # before letting go
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.mouse.up()
        shown = lambda: float(page.get_attribute('#diagram', 'viewBox').split()[2])
        wide = shown()
        page.click('[data-zoom="in"]')
        self.assertLess(shown(), wide)
        page.click('[data-zoom="fit"]')
        self.assertAlmostEqual(shown(), wide, delta=1)

    def test_a_connector_square_shows_its_pinout(self):
        call_command('demo', stdout=open('nul', 'w'))
        page = self.go(Setup.objects.get(name='Base').get_absolute_url())
        expect(page.locator('#diagram .sq.on').first).to_be_visible()          # where harnesses plug in
        page.locator('#diagram .sq.on').first.click()
        expect(page.locator('#pinout')).to_be_visible()
        expect(page.locator('#pinout tbody tr').first).to_be_visible()
        page.click('#pinout [data-close]')
        expect(page.locator('#pinout')).to_be_hidden()

    def test_dragging_from_square_to_square_makes_a_harness(self):
        call_command('demo', stdout=open('nul', 'w'))
        base = Setup.objects.get(name='Base')
        page = self.go(base.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')   # (moved only in Edit)
        before = page.locator('#diagram .pill').count()
        free = page.locator('#diagram .sq:not(.on)')
        start = free.nth(0)
        other = page.locator(f'#diagram .sq:not(.on):not([data-device="{start.get_attribute("data-device")}"])').first
        self.drag(start, other)                                                 # to a connector of another device
        expect(page.locator('#connect')).to_be_visible()
        expect(page.locator('#connect [name=name]')).not_to_have_value('')
        expect(page.locator('#connect [name=a_definition]')).to_have_value(re.compile(r' / (pin|socket)$'))   # what mates with it
        page.click('#connect button.primary')
        expect(page.locator('#diagram .pill')).to_have_count(before + 1)
        self.assertEqual(base.harnesses.count(), 2)

    def test_a_connector_slides_along_its_box_and_a_line_is_pinned_by_its_handle(self):
        from devices.models import Connector
        call_command('demo', stdout=open('nul', 'w'))
        base = Setup.objects.get(name='Base')
        page = self.go(base.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')   # (moved only in Edit)
        free = page.locator('#diagram .sq:not(.on)').first
        connector = Connector.objects.get(pk=free.get_attribute('data-connector'))
        box = page.locator(f'#diagram .device[data-key="{free.get_attribute("data-device")}"] .box').bounding_box()
        at = free.bounding_box()
        page.mouse.move(at['x'] + at['width'] / 2, at['y'] + at['height'] / 2)
        page.mouse.down()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + 4, steps=8)          # along the outline, to the top
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.mouse.up()
        connector.refresh_from_db()
        self.assertEqual(connector.side, 'top')
        dot = page.locator('#diagram .handle').first
        expect(dot).not_to_have_class('handle pinned')
        with page.expect_response(lambda r: r.request.method == 'POST'):
            dot.click()                                                           # pinned where it is
        expect(page.locator('#diagram .handle.pinned')).to_have_count(1)
        row = next(r for r in contents.rows(base).values() if r['kind'] == 'harness')
        self.assertEqual(len(row['handles']), 1)
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator('#diagram .handle.pinned').click()                      # let go
        expect(page.locator('#diagram .handle.pinned')).to_have_count(0)
        self.assertEqual(next(r for r in contents.rows(base).values() if r['kind'] == 'harness')['handles'], {})
        handle = page.locator('#diagram .handle').first.bounding_box()
        page.mouse.move(handle['x'] + 5, handle['y'] + 5)
        page.mouse.down()
        page.mouse.move(handle['x'] + 5, handle['y'] + 120, steps=6)              # dragged: pinned there
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.mouse.up()
        expect(page.locator('#diagram .handle.pinned')).to_have_count(1)

    def test_pin_sets_from_a_list(self):
        from devices.models import Connector
        call_command('demo', stdout=open('nul', 'w'))
        bus = Connector.objects.get(device__number='CTRL-100', designator='J1')
        page = self.go(f'/devices/{bus.device_id}/connectors/{bus.pk}/pins/')
        rows = page.locator('#pins tr')
        enable = rows.nth(3)                                                         # pin 3, Enable: no set
        enable.locator('[data-set]').select_option('+')
        expect(enable.locator('[data-set]')).to_have_value('1')                      # the next free number
        expect(rows.nth(1).locator('[data-set] option', has_text='1')).to_have_count(1)   # in every list
        rows.nth(1).locator('[data-type]').select_option('Shielded')                # +24 V, set PWR
        expect(rows.nth(2).locator('[data-type]')).to_have_value('Shielded')         # 0 V too

    def test_a_harness_pinout_drawn_and_a_set_lit_up(self):
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        page = self.go(Harness.objects.get(name='Controller to load board').get_absolute_url())
        expect(page.locator('#pinout-drawing .pd-pin')).to_have_count(18)               # two D-sub 9 faces, every position
        page.locator('#pinout-drawing .pd-area[data-set="CAN"]').click()               # where the set's wires run
        expect(page.locator('#pinout-drawing .pd-contact.lit')).to_have_count(6)        # CAN H, CAN L and the shield, both ends
        expect(page.locator('#pinout-drawing .pd-pin.lit')).to_have_count(6)
        page.locator('#pinout-drawing .pd-area[data-set="CAN"]').click()               # again: none
        expect(page.locator('#pinout-drawing .lit')).to_have_count(0)
        page.locator('#pinout-drawing .pd-area[data-set="PWR"]').click()                 # where the set's wires run
        expect(page.locator('#pinout-drawing .pd-contact.lit')).to_have_count(4)
        page.locator('#pinout-drawing .pd-area[data-set^="wire:"]').click()             # Enable, in no set: on its own
        expect(page.locator('#pinout-drawing .pd-contact.lit')).to_have_count(2)

    def test_a_harness_pinout_drawn_in_edit_mode(self):
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        harness = Harness.objects.get(name='Controller to load board')
        page = self.go(harness.get_absolute_url())
        before = harness.wires.count()
        page.click('#set-chips [data-mode=edit]')
        page.locator('#pinout-drawing .pd-pin[data-pin="4"]').first.click()              # P1:4 …
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator('#pinout-drawing .pd-pin[data-pin="4"]').nth(1).click()          # … to P2:4: a new row
        expect(page.locator('#pinout-drawing .pd-contact')).to_have_count(2 * (before + 1))
        made = harness.wires.order_by('-pk').first()
        self.assertEqual((made.from_pin, made.to_pin), ('4', '4'))
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#pinout-drawing select[data-wire="{made.pk}"]').select_option('new:Straight')   # a new set
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#pinout-drawing select[data-wire-type="{made.pk}"]').select_option('Twisted')   # then its type
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#pinout-drawing input[data-wire-gauge="{made.pk}"]').fill('22')
            page.locator(f'#pinout-drawing input[data-wire-gauge="{made.pk}"]').press('Enter')       # its gauge
        expect(page.locator(f'#pinout-drawing input[data-wire-gauge="{made.pk}"]')).to_have_value('22 AWG')
        page.click(f'#pinout-drawing [data-wire-signal="{made.pk}"]')                     # its purpose: from the tree
        page.click('.purpose-finder [data-purpose-tree] button:has-text("Power")')
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.click('.purpose-finder [data-purpose="+5V"]')
        expect(page.locator(f'#pinout-drawing [data-wire-signal="{made.pk}"]')).to_have_text('+5V')
        made.refresh_from_db()
        self.assertEqual((made.set_type, made.gauge, made.signal), ('Twisted', '22 AWG', '+5V'))
        page.locator('#pinout-drawing .pd-contact').filter(has=page.locator('text.pd-num', has_text=re.compile('^4$'))).first.click()           # P1:4 again, now to P2:6: a splice
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator('#pinout-drawing .pd-pin[data-pin="6"]').nth(1).click()
        self.assertEqual(harness.wires.filter(from_pin='4').count(), 2)
        page.click('#set-chips [data-mode=view]')                                         # back: the page again, its table too
        expect(page.locator('table.wire-list')).to_contain_text(made.wire_set)


class GhostTests(BrowserTestCase):
    """What was archived out of a setup drawn faded where it was: there, but not moved by a drag."""
    def test_an_archived_device_and_harness_drawn_faded_and_not_moved(self):
        import os

        from harnesses.models import Harness
        from setups.models import Placement
        from web.archive import archive
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        setup = loom.setup
        device = Placement.objects.filter(setup=setup, kind='device').exclude(label__icontains='hub').first()
        archive(loom)
        archive(device.device)
        page = self.go(setup.get_absolute_url())
        expect(page.locator(f'#diagram .device.ghost[data-key="{device.key}"]')).to_have_count(1)
        expect(page.locator('#diagram .pill.ghost')).to_have_count(1)
        self.assertGreater(page.locator('#diagram .wire.ghost').count(), 1)
        expect(page.locator('[data-archived-effects]')).to_contain_text('taken out of it')
        if os.environ.get('GHOST_SHOT'):
            page.screenshot(path=os.environ['GHOST_SHOT'], full_page=True)
        self.drag(page.locator(f'#diagram .device.ghost[data-key="{device.key}"]'), (120, 0))
        self.assertFalse(Placement.objects.filter(setup=setup, key=device.key).exists())   # (nothing to move)


class AddDeviceTests(BrowserTestCase):
    def test_a_device_added_from_the_diagram_and_edit_kept(self):
        from devices.models import Device
        call_command('demo', stdout=open('nul', 'w'))
        base = Setup.objects.get(name='Base')
        page = self.go(base.get_absolute_url())
        expect(page.locator('[data-panel=devices] button[value=add_device]')).to_have_count(0)    # only from the diagram
        before = page.locator('#diagram .device').count()
        page.get_by_role('button', name='＋ Device').click()
        box = page.locator('#add-device')
        expect(box).to_be_visible()
        expect(page.locator('[data-diagram-modes] .on')).to_have_text('Edit')            # adding: editing
        box.locator('[data-device-q]').fill('psu')
        expect(box.locator('tr[data-pick-device]:visible')).to_have_count(Device.objects.filter(number__icontains='psu').count())
        box.locator('tr[data-pick-device]:visible').first.click()
        page.wait_for_load_state('networkidle')
        expect(page.locator('#diagram .device')).to_have_count(before + 1)
        expect(page.locator('[data-diagram-modes] .on')).to_have_text('Edit')            # still, after the page is made again
        added = [r for r in contents.rows(base).values() if r['kind'] == 'device'][-1]
        others = [r for r in contents.rows(base).values() if r['kind'] == 'device'][:-1]
        self.assertGreater(added['x'], max(r['x'] for r in others))                      # put right of the others
        page.click('[data-diagram-modes] [data-mode=view]')
        page = self.go(base.get_absolute_url())
        expect(page.locator('[data-diagram-modes] .on')).to_have_text('View')


class ResizeDeviceTests(BrowserTestCase):
    def test_a_device_sized_by_its_corner_and_back(self):
        call_command('demo', stdout=open('nul', 'w'))
        base = Setup.objects.get(name='Base')
        key = next(k for k, r in contents.rows(base).items() if r['kind'] == 'device')
        page = self.go(base.get_absolute_url())
        grip = page.locator(f'#diagram .grip[data-grip="{key}"]')
        expect(grip).to_be_hidden()                                                      # only in Edit
        page.click('[data-diagram-modes] [data-mode=edit]')
        box = page.locator(f'#diagram .device[data-key="{key}"] .box')
        before = float(box.get_attribute('width'))
        at = grip.bounding_box()
        page.mouse.move(at['x'] + at['width'] / 2, at['y'] + at['height'] / 2)
        page.mouse.down()
        page.mouse.move(at['x'] + 160, at['y'] + 90, steps=8)
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.mouse.up()
        self.assertGreater(float(box.get_attribute('width')), before + 40)
        row = contents.rows(base)[key]
        self.assertGreater((row['w'], row['h']), (0, 0))                                 # kept in the setup
        page = self.go(base.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        self.assertGreater(float(page.locator(f'#diagram .device[data-key="{key}"] .box').get_attribute('width')), before + 40)
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#diagram .grip[data-grip="{key}"]').dblclick()
        self.assertEqual((contents.rows(base)[key]['w'], contents.rows(base)[key]['h']), (0, 0))   # as its connectors need


class GrowHarnessTests(BrowserTestCase):
    def test_dragged_from_a_connector_with_a_harness_it_grows(self):
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        base = Setup.objects.get(name='Base')
        loom = base.harnesses.first()
        before = loom.ends.count()
        page = self.go(base.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        start = page.locator('#diagram .sq.on').first
        other = page.locator(f'#diagram .sq:not(.on):not([data-device="{start.get_attribute("data-device")}"])').first
        self.drag(start, other)
        box = page.locator('#connect')
        expect(box).to_be_visible()
        expect(box.locator('h3')).to_have_text(f'Add to {loom.number}')
        expect(box.locator('[data-grows]')).to_contain_text(f'Added to {loom.number}')
        expect(box.locator('[name=name]')).to_be_hidden()
        page.click('#connect button.primary')
        page.wait_for_load_state('networkidle')
        self.see(f'now has {before + 1} connectors')
        self.assertEqual(Harness.objects.get(pk=loom.pk).ends.count(), before + 1)
        self.assertEqual(base.harnesses.count(), 1)


class DeleteInDiagramTests(BrowserTestCase):
    def test_a_device_and_a_harness_taken_out_and_a_harness_archived(self):
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        two = Setup.objects.get(name='Two load boards')
        page = self.go(two.get_absolute_url())
        page.locator('#diagram .pill', has_text='Load board link').click()
        card = page.locator('[data-diagram-pick]')
        expect(card.locator('[data-take-out]')).to_be_hidden()                        # only in Edit
        page.click('[data-diagram-modes] [data-mode=edit]')
        expect(card.locator('[data-take-out]')).to_be_visible()
        expect(card.locator('[data-archive-harness]')).to_be_visible()
        link = Harness.objects.get(name='Load board link')
        with page.expect_navigation():
            card.locator('[data-take-out]').click()                                    # (confirmed)
        self.assertFalse(any(r['harness_id'] == link.pk for r in contents.rows(two).values()))
        self.assertTrue(Harness.objects.filter(pk=link.pk).exists())                   # the harness itself kept
        expect(page.locator('[data-diagram-modes] .on')).to_have_text('Edit')
        before = len(contents.rows(two))
        board = next(k for k, r in contents.rows(two).items() if r['label'] == 'Load board 2')
        page.locator(f'#diagram .device[data-key="{board}"] .box').click()
        expect(card).to_contain_text('LOAD-200')
        expect(card.locator('[data-archive-harness]')).to_be_hidden()                  # (a device: taken out only)
        with page.expect_navigation():
            page.keyboard.press('Delete')                                              # (confirmed)
        self.assertEqual(len(contents.rows(two)), before - 1)
        other = next(r for r in contents.rows(two).values() if r['kind'] == 'harness')
        page.locator(f'#diagram .pill', has_text=Harness.objects.get(pk=other['harness_id']).number).click()
        with page.expect_navigation():
            card.locator('[data-archive-harness]').click()                             # the harness itself archived
        self.assertFalse(Harness.objects.filter(pk=other['harness_id']).exists())
        self.see('is archived')


class DeviceToDeviceSignalTests(BrowserTestCase):
    """A harness drawn between two devices whose pins' signals were typed by hand (any case, spaces, a name of a
    product's own) on one and picked from the signal popup on the other: each pin meets the one whose signal its own
    expects (TX: RX, PWR: PWR, UART1_TX: UART1_RX), whatever their numbers; the wires take their signals' colours."""
    def pins_page(self, device, connector):
        from django.urls import reverse
        return self.go(reverse('devices:pins', args=[device.pk, connector.pk]))

    def test_typed_and_picked_signals_meet(self):
        from devices.models import Connector, Device, Pin
        from harnesses.models import Harness
        a = Device.objects.create(number='A-1', name='Board A')
        b = Device.objects.create(number='B-1', name='Board B')
        ja, jb = Connector.objects.create(device=a, designator='J1'), Connector.objects.create(device=b, designator='J1')
        for n in '123456':
            Pin.objects.create(connector=ja, number=n)
            Pin.objects.create(connector=jb, number=n)
        Pin.objects.create(connector=ja, number='7', signal='SPARE')                     # one that meets nothing
        page = self.pins_page(a, ja)                                                    # typed by hand
        for n, typed in zip('123456', ['tx', 'Rx ', 'pwr', 'gnd', 'CAN H', 'Uart1_TX']):
            page.locator(f'input[name="signal_{ja.pins.get(number=n).pk}"]').fill(typed)
        with page.expect_navigation():
            page.get_by_role('button', name='Save').click()
        page = self.pins_page(b, jb)                                                    # picked from the popup
        for n, (group, sig) in zip('12345', [('Ground', 'GND'), ('Power', 'PWR'), ('Serial', 'TX'), ('Serial', 'RX'), ('CAN', 'CAN_H')]):
            field = page.locator(f'input[name="signal_{jb.pins.get(number=n).pk}"]')
            field.locator('xpath=..').locator('[data-signal-pick]').click()
            page.click(f'.purpose-finder [data-purpose-tree] button:text-is("{group}")')
            page.click(f'.purpose-finder [data-purpose="{sig}"]')
            expect(field).to_have_value(sig)
        page.locator(f'input[name="signal_{jb.pins.get(number="6").pk}"]').fill('UART1_RX')
        with page.expect_navigation():
            page.get_by_role('button', name='Save').click()
        setup = Setup.objects.create(name='Two boards')
        ka = contents.place(setup, kind='device', device_id=a.pk, label='A', x=40, y=40)
        kb = contents.place(setup, kind='device', device_id=b.pk, label='B', x=500, y=40)
        page = self.go(setup.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        self.drag(page.locator(f'#diagram .sq[data-device="{ka}"][data-connector="{ja.pk}"]'),
                  page.locator(f'#diagram .sq[data-device="{kb}"][data-connector="{jb.pk}"]'))
        rows = page.locator('#connect tbody tr:not(.loose-pin)')
        expect(rows).to_have_count(6)
        expect(page.locator('#connect tr.loose-pin[data-loose-pin="a:7"]')).to_contain_text('N/C')   # said
        offered = {r.locator('td.pin-a').inner_text(): r.locator('td.pin-b').inner_text() for r in rows.all()}   # (P1 signal, P1, P2, P2 signal)
        self.assertEqual(offered, {'1': '4', '2': '3', '3': '2', '4': '1', '5': '5', '6': '6'})   # each its mate
        with page.expect_navigation():
            page.click('#connect button.primary')
        made = Harness.objects.get(setup=setup)
        wires = {w.from_pin: (w.to_pin, w.signal, w.to_signal, w.colour) for w in made.wires.all()}
        self.assertEqual(wires['1'], ('4', 'tx', '', ''))                               # TX meets RX: nothing more to say
        self.assertEqual(wires['3'], ('2', 'pwr', '', 'red'))                           # its signal's colour (Signals page)
        self.assertEqual(wires['4'], ('1', 'gnd', '', 'black'))
        self.assertEqual(wires['6'][:3], ('6', 'Uart1_TX', ''))                         # a name of its own: UART1_RX expected there
        self.assertEqual(contents.problems(setup), [])                                  # the setup's check is content
        page = self.go(made.get_absolute_url())
        expect(page.locator('.pd-label', has_text='UART1_RX')).to_have_count(1)        # at its other end
        expect(page.locator('.pd-contact.pd-loose')).to_have_count(0)                   # viewing: just the wires
        page.click('[data-mode=edit]')
        expect(page.locator('.pd-contact.pd-loose')).to_have_count(1)                   # editing: the spare, its contact, N/C
        expect(page.locator('.pd-loose-tag .pd-tag-text')).to_have_text('SPARE')


class FreeGroupTests(BrowserTestCase):
    """Auto-connect to free contacts: a D-sub 25 with three groups of four (TX+, TX-, RX+, RX-) and three D-sub 9s, each
    four: each D-sub 9 drawn to the 25 gets the next free group, the contacts used already not twice; an N/C pin never;
    each wire end labelled as the device pin it plugs into, a wire added by hand too."""
    def test_each_to_the_next_free_group(self):
        from devices.models import Connector, Device, Pin
        from harnesses.models import Harness
        big = Device.objects.create(number='HUB', name='Hub')
        j = Connector.objects.create(device=big, designator='J1')
        n = 0
        for ch in (1, 2, 3):
            for sig in ('TX+', 'TX-', 'RX+', 'RX-'):
                n += 1
                Pin.objects.create(connector=j, number=str(n), signal=sig, wire_group=f'Ch{ch}')
        Pin.objects.create(connector=j, number='13', signal='N/C')
        setup = Setup.objects.create(name='Hub and three')
        hub = contents.place(setup, kind='device', device_id=big.pk, label='Hub', x=40, y=40)
        small = []
        for i in range(3):
            d = Device.objects.create(number=f'NODE-{i}', name=f'Node {i}')
            c = Connector.objects.create(device=d, designator='J1')
            for num, sig in (('1', 'RX+'), ('2', 'RX-'), ('3', 'TX+'), ('4', 'TX-'), ('5', 'N/C')):
                Pin.objects.create(connector=c, number=num, signal=sig)
            small.append((contents.place(setup, kind='device', device_id=d.pk, label=f'Node {i}', x=500, y=40 + i * 160), c))
        page = self.go(setup.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        for key, c in small:
            self.drag(page.locator(f'#diagram .sq[data-device="{hub}"][data-connector="{j.pk}"]'),
                      page.locator(f'#diagram .sq[data-device="{key}"][data-connector="{c.pk}"]'))
            expect(page.locator('#connect')).to_be_visible()
            expect(page.locator('#connect tr.loose-pin[data-loose-pin="a:13"]')).to_contain_text('N/C')   # N/C: never
            with page.expect_navigation():
                page.click('#connect button.primary')
            page.click('[data-diagram-modes] [data-mode=edit]') if page.locator('[data-diagram-modes] .on').inner_text() != 'Edit' else None
        harness = Harness.objects.get(setup=setup)
        hub_end = next(e for e in harness.ends.all() if any(w.from_end_id == e.pk for w in harness.wires.all()))
        by_node = {}
        for w in harness.wires.all():
            by_node.setdefault(w.to_end_id, set()).add(int(w.from_pin))
        self.assertEqual(sorted(sorted(v) for v in by_node.values()), [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]])   # a group each
        self.assertFalse(harness.wires.filter(from_pin='13').exists())
        page = self.go(harness.get_absolute_url())
        expect(page.locator('.pd-loose-tag')).to_have_count(0)                               # viewing: just the wires
        self.assertGreater(page.locator('.pd-label').count(), 0)
        p1 = harness.ends.get(pk=hub_end.pk)
        page.click('[data-mode=edit]')                                                       # editing: the N/C contacts
        expect(page.locator('.pd-loose-tag .pd-tag-text', has_text='N/C')).to_have_count(4)
        # a wire added by hand
        page.locator('#pinout-drawing .pd-contact.pd-loose').first.click()
        node_end = harness.ends.exclude(pk=p1.pk).first()
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.evaluate("""([end, pin]) => fetch(document.getElementById('pinout-draw').dataset.url, {method: 'POST',
                credentials: 'same-origin', headers: {'X-CSRFToken': document.getElementById('pinout-draw').dataset.csrf},
                body: new URLSearchParams({action: 'add', from_end: end[0], from_pin: '1', to_end: end[1], to_pin: '1'})})""",
                [[p1.pk, node_end.pk], '1'])
        added = harness.wires.order_by('-pk').first()
        self.assertEqual((added.signal, added.to_signal), ('TX+', ''))                       # from the devices: not left blank


class BlankPinsSummaryTests(BrowserTestCase):
    """A small connector drawn to a big one: the wires its pins make, the big one's pins with no signal not listed one
    by one but in one line ("5–25: no signal")."""
    def test_a_d9_to_a_d25(self):
        from devices.models import Connector, Device, Pin
        small, big = Device.objects.create(number='S', name='Small'), Device.objects.create(number='B', name='Big')
        j9, j25 = Connector.objects.create(device=small, designator='J1'), Connector.objects.create(device=big, designator='J1')
        for n, sig in (('1', 'TX+'), ('2', 'TX-'), ('3', 'RX+'), ('4', 'RX-')):
            Pin.objects.create(connector=j9, number=n, signal=sig)
        for n in range(1, 26):
            Pin.objects.create(connector=j25, number=str(n), signal={1: 'RX+', 2: 'RX-', 3: 'TX+', 4: 'TX-'}.get(n, ''))
        setup = Setup.objects.create(name='Small to big')
        ks = contents.place(setup, kind='device', device_id=small.pk, label='Small', x=40, y=40)
        kb = contents.place(setup, kind='device', device_id=big.pk, label='Big', x=500, y=40)
        page = self.go(setup.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        self.drag(page.locator(f'#diagram .sq[data-device="{ks}"][data-connector="{j9.pk}"]'),
                  page.locator(f'#diagram .sq[data-device="{kb}"][data-connector="{j25.pk}"]'))
        expect(page.locator('#connect tbody tr:not(.loose-pin)')).to_have_count(4)          # the D-sub 9's four
        expect(page.locator('#connect tr.loose-pin')).to_have_count(1)                      # the rest of the 25: one line
        expect(page.locator('#connect tr[data-loose-blank="b"]')).to_contain_text('5–25')


class NoSignalNoWireTests(BrowserTestCase):
    """Pins with no signal are not wired to pins that have one by their number (a D-sub 9's spare 5-9 to a D-sub 25's
    channel 2): only signals meet signals; by number only between connectors without any signals."""
    def test_spares_left_alone_and_bare_connectors_by_number(self):
        from devices.models import Connector, Device, Pin
        a, b, c, d = (Device.objects.create(number=n, name=n) for n in ('T2', 'T1', 'X', 'Y'))
        j9, j25 = Connector.objects.create(device=a, designator='J1'), Connector.objects.create(device=b, designator='J1')
        for n in range(1, 10):
            Pin.objects.create(connector=j9, number=str(n), signal={1: 'TX+', 2: 'TX-', 3: 'RX+', 4: 'RX-'}.get(n, ''), wire_group='input' if n < 5 else '')
        for n in range(1, 26):
            Pin.objects.create(connector=j25, number=str(n), signal={1: 'TX+', 2: 'TX-', 3: 'RX+', 4: 'RX-', 5: 'TX+', 6: 'TX-', 7: 'RX+', 8: 'RX-'}.get(n, ''),
                               wire_group='channel 1' if n < 5 else 'channel 2' if n < 9 else '')
        jx, jy = Connector.objects.create(device=c, designator='J1'), Connector.objects.create(device=d, designator='J1')
        for n in '123':
            Pin.objects.create(connector=jx, number=n)
            Pin.objects.create(connector=jy, number=n)
        setup = Setup.objects.create(name='Spares')
        keys = [contents.place(setup, kind='device', device_id=x.pk, label=x.name, x=40 + 460 * (i % 2), y=40 + 200 * (i // 2))
                for i, x in enumerate((a, b, c, d))]
        page = self.go(setup.get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        self.drag(page.locator(f'#diagram .sq[data-device="{keys[0]}"][data-connector="{j9.pk}"]'),
                  page.locator(f'#diagram .sq[data-device="{keys[1]}"][data-connector="{j25.pk}"]'))
        rows = page.locator('#connect tbody tr:not(.loose-pin)')
        expect(page.locator('#connect [data-group-pick="input"]')).to_have_value('')        # ---: none till one is picked
        expect(rows).to_have_count(0)                                                     # its pins: no wires yet
        page.select_option('#connect [data-group-pick="input"]', 'channel 1')
        expect(rows).to_have_count(4)                                                     # just the four with signals
        offered = {r.locator('td.pin-a').inner_text(): r.locator('td.pin-b').inner_text() for r in rows.all()}   # (P1 signal, P1, P2, P2 signal)
        self.assertEqual(offered, {'1': '3', '2': '4', '3': '1', '4': '2'})               # all in channel 1
        page.click('#connect [data-close]')
        self.drag(page.locator(f'#diagram .sq[data-device="{keys[2]}"][data-connector="{jx.pk}"]'),
                  page.locator(f'#diagram .sq[data-device="{keys[3]}"][data-connector="{jy.pk}"]'))
        expect(page.locator('#connect tbody tr:not(.loose-pin)')).to_have_count(3)        # no signals at all: by number
        page.click('#connect [data-close]')
        self.drag(page.locator(f'#diagram .sq[data-device="{keys[0]}"][data-connector="{j9.pk}"]'),
                  page.locator(f'#diagram .sq[data-device="{keys[1]}"][data-connector="{j25.pk}"]'))
        page.select_option('#connect [data-group-pick="input"]', 'channel 1')
        first = page.locator('#connect tbody tr:not(.loose-pin)').first.locator('td')
        self.assertEqual([first.nth(1).get_attribute('data-group')] + [first.nth(i).inner_text() for i in range(2, 8)],
                         ['input', 'TX+', '1', '3', 'RX+', 'channel 1', ''])   # group, signal, pin | pin, signal, group; set
        # each side's group said once, over the four wires in it
        expect(page.locator('#connect tr:not(.loose-pin) td.group-a')).to_have_count(1)
        expect(page.locator('#connect tr:not(.loose-pin) td.group-a')).to_have_attribute('rowspan', '4')
        expect(page.locator('#connect tr:not(.loose-pin) td.group-b')).to_have_count(1)
        expect(page.locator('#connect tr:not(.loose-pin) td.group-b')).to_have_attribute('rowspan', '4')
        expect(page.locator('#connect tr.loose-pin td.group-b')).to_have_attribute('rowspan', '4')   # channel 2's four, N/C
        # the group sent to channel 2 instead: its four wires there, channel 1's left
        page.select_option('#connect [data-group-pick="input"]', 'channel 2')
        rows = page.locator('#connect tbody tr:not(.loose-pin)')
        expect(rows).to_have_count(4)
        offered = {r.locator('td.pin-a').inner_text(): r.locator('td.pin-b').inner_text() for r in rows.all()}
        self.assertEqual(offered, {'1': '7', '2': '8', '3': '5', '4': '6'})
        expect(page.locator('#connect tr:not(.loose-pin) td.group-b')).to_contain_text('channel 2')
        expect(page.locator('#connect [data-group-pick="input"]')).to_have_value('channel 2')
        expect(page.locator('#connect [data-group-pick="input"] option')).to_have_count(3)   # ---, then the groups there
        page.select_option('#connect [data-group-pick="input"]', 'channel 1')              # back to channel 1
        offered = {r.locator('td.pin-a').inner_text(): r.locator('td.pin-b').inner_text() for r in rows.all()}
        self.assertEqual(offered, {'1': '3', '2': '4', '3': '1', '4': '2'})
        page.select_option('#connect [data-group-pick="input"]', '')                       # ---: none again
        expect(rows).to_have_count(0)
        with page.expect_navigation():
            page.select_option('#connect [data-group-pick="input"]', 'channel 2')
            page.click('#connect button.primary')
        from harnesses.models import Wire
        self.assertEqual(sorted((w.from_pin, w.to_pin) for w in Wire.objects.all()), [('1', '7'), ('2', '8'), ('3', '5'), ('4', '6')])


class ConnectorSideTests(BrowserTestCase):
    """A connector square dragged along its box's outline goes to the side it is dragged to: the left and right sides
    too (not only the top and bottom); the squares are squares."""
    def test_to_the_left_and_the_right(self):
        from devices.models import Connector
        call_command('demo', stdout=open('nul', 'w'))
        page = self.go(Setup.objects.get(name='Base').get_absolute_url())
        page.click('[data-diagram-modes] [data-mode=edit]')
        sq = page.locator('#diagram .sq').first
        cid, key = sq.get_attribute('data-connector'), sq.get_attribute('data-device')
        rect = sq.locator('rect')
        self.assertEqual(rect.get_attribute('width'), rect.get_attribute('height'))   # a square
        box = page.locator(f'#diagram .device[data-key="{key}"] .box').bounding_box()
        for side, tx in (('left', box['x'] + 3), ('right', box['x'] + box['width'] - 3)):
            at = page.locator(f'#diagram .sq[data-connector="{cid}"]').bounding_box()
            page.mouse.move(at['x'] + at['width'] / 2, at['y'] + at['height'] / 2)
            page.mouse.down()
            page.mouse.move(tx, box['y'] + box['height'] / 2, steps=12)
            with page.expect_response(lambda r: r.request.method == 'POST'):
                page.mouse.up()
            self.assertEqual(Connector.objects.get(pk=cid).side, side)
