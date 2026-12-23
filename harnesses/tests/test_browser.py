"""The pinout drawing in a real browser: viewing, a contact clicked lights the wires on it and every contact they
join (a splice's branches too); clicked again, nothing is lit."""
import os
import re

from django.core.management import call_command

from harnesses.models import Harness, HarnessEnd, HarnessSplice, Wire
from web.tests.browser import BrowserTestCase, expect


class PinoutDrawingTests(BrowserTestCase):
    def test_a_contact_clicked_lights_its_wires_and_their_contacts(self):
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        hub = loom.ends.get(designator='P1')
        spliced = loom.wires.filter(from_end=hub, from_pin='1').count() + loom.wires.filter(to_end=hub, to_pin='1').count()
        page = self.go(loom.get_absolute_url())
        # a splice: a row of its own (its contact, its symbol), and its symbol where each of its wires starts
        expect(page.locator('#pinout-drawing g.pd-splice[data-splice="S1"]')).to_have_count(spliced + 1)
        contact = page.locator('#pinout-drawing g.pd-contact', has_text='1').first
        contact.click()
        expect(page.locator('#pinout-drawing.picking')).to_have_count(1)
        self.assertGreaterEqual(page.locator('#pinout-drawing g.pd-wire.lit').count(), spliced)   # (a splice's branch: a piece of its own)
        self.assertGreater(page.locator('#pinout-drawing g.pd-contact.lit').count(), spliced)   # its own and those it joins
        contact.click()
        expect(page.locator('#pinout-drawing g.pd-wire.lit')).to_have_count(0)

    def test_a_group_s_name_tag_clicked_lights_all_of_it(self):
        call_command('demo', stdout=open('nul', 'w'))
        harness = Harness.objects.get(name='Controller to load board')
        harness.wires.filter(wire_set='CAN').update(wire_group='Channel 2')
        page = self.go(harness.get_absolute_url())
        page.locator('#pinout-drawing g.pd-group-tag', has_text='Channel 2').click()
        expect(page.locator('#set-chips button[data-set]')).to_have_count(0)            # no set chips above the drawing
        expect(page.locator('#pinout-drawing g.pd-group-tag.lit')).to_contain_text('Channel 2')
        lit = page.locator('#pinout-drawing g.pd-wire.lit').count()   # (a shield is drawn in pieces)
        self.assertGreaterEqual(lit, harness.wires.filter(wire_group='Channel 2').count())
        self.assertLess(lit, page.locator('#pinout-drawing g.pd-wire').count())                  # not the other wires

    def test_editing_keeps_the_rows_where_they_are_sets_apart_a_splice_s_stretch_twisted(self):
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        hub = loom.ends.get(designator='P1')
        HarnessSplice.objects.create(harness=loom, end=hub, pin='1', wire_set='S1', set_type='Twisted')
        HarnessSplice.objects.create(harness=loom, end=hub, pin='14', wire_set='S1', set_type='Twisted')
        page = self.go(loom.get_absolute_url())
        if os.environ.get('PINOUT_SHOT'):
            page.screenshot(path=os.environ['PINOUT_SHOT'].replace('.png', '-view.png'), full_page=True)
        page.locator('#set-chips button[data-mode="edit"]').click()
        sets = page.locator('#pinout-drawing select[data-wire]')
        expect(sets.first).to_be_visible()

        def rows():   # each wire's set picker, top to bottom
            return page.evaluate("""() => [...document.querySelectorAll('#pinout-drawing select[data-wire]')]
                .map(s => [s.dataset.wire, s.closest('foreignObject').getAttribute('y') * 1]).sort((a, b) => a[1] - b[1])""")
        before = rows()
        names = page.locator('#pinout-drawing select[data-wire]').first.locator('option').all_inner_texts()[1:-1]
        self.assertEqual(names, sorted(names, key=lambda n: [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', n)]))
        self.assertFalse([n for n in names if n.startswith('Set ')])          # just its name: 1, 2, … 9, 10, 11
        gaps = sorted({round(b[1] - a[1]) for a, b in zip(before, before[1:])})
        self.assertGreater(gaps[-1], gaps[0], 'room between one set and the next')
        # the first wire put in the last set (its order would put it there): it stays where it is
        first, last = before[0][0], before[-1][0]
        last_set = page.locator(f'#pinout-drawing select[data-wire="{last}"]').input_value()
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#pinout-drawing select[data-wire="{first}"]').select_option(last_set)
        expect(page.locator(f'#pinout-drawing select[data-wire="{first}"]')).to_have_value(last_set)
        self.assertEqual([r[0] for r in rows()], [r[0] for r in before])
        # the splices' own stretches, twisted: their lines bend (a straight one is a single H)
        bent = page.evaluate("""() => [...document.querySelectorAll('#pinout-drawing g.pd-wire:not(.pd-wire-over)[data-wire^="splice-"] path.pd-wire-core')]
            .map(p => p.getAttribute('d').includes('Q'))""")
        self.assertEqual(bent, [True, True])
        # each crossing: the wire going up drawn over the other (each of the two over at every other crossing)
        over = page.evaluate("""() => [...document.querySelectorAll('#pinout-drawing g.pd-wire-over[data-wire^="splice-"]')]
            .map(g => document.querySelectorAll(g.getAttribute('clip-path').slice(4, -1) + ' rect').length)""")
        self.assertEqual(len(over), 2)
        self.assertLessEqual(abs(over[0] - over[1]), 1)
        if os.environ.get('PINOUT_SHOT'):   # (to look at it)
            page.screenshot(path=os.environ['PINOUT_SHOT'], full_page=True)

    def test_a_twisted_wire_whose_set_is_elsewhere_twists_with_its_twins_drawn_faint(self):
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        loom.wires.filter(from_end__designator='P1', from_pin='4').update(wire_set='PWR5', set_type='Twisted')   # (P2 to P7)
        page = self.go(loom.get_absolute_url())
        for mode in ('view', 'edit'):
            if mode == 'edit':
                page.locator('#set-chips button[data-mode="edit"]').click()
            expect(page.locator('#pinout-drawing g.pd-twin-tag')).to_have_count(1)
            expect(page.locator('#pinout-drawing g.pd-twin-tag')).to_contain_text('twisted with P2:4, P2:17')
            self.assertEqual(page.locator('#pinout-drawing g.pd-wire-twin:not(.pd-wire-over)').count(), 2)
            if os.environ.get('PINOUT_SHOT'):
                page.screenshot(path=os.environ['PINOUT_SHOT'].replace('.png', f'-twin-{mode}.png'), full_page=True)

    def test_a_single_contact_connector_is_drawn_once_with_how_many_and_its_contacts_picked_from_a_popup(self):
        from inventory.faces import preset
        from inventory.models import Family
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        bullet = Family.objects.create(name='Bullet terminal trial', face=preset('bullet'))
        p4 = loom.ends.get(designator='P4')
        p8 = HarnessEnd(harness=loom, designator='P8', position=99)
        p8.used = bullet
        p8.save()
        Wire.objects.create(harness=loom, from_end=p8, from_pin='1', to_end=p4, to_pin='3')
        Wire.objects.create(harness=loom, from_end=p8, from_pin='2', to_end=p4, to_pin='4')
        self.assertIn((bullet, 2), loom.parts_list())                           # two terminals in the parts list
        page = self.go(loom.get_absolute_url())
        many = page.locator(f'#pinout-drawing g.pd-many[data-end="{p8.pk}"]')
        expect(many).to_contain_text('x2')
        expect(page.locator('#pinout-drawing text.pd-title', has_text='P8 · Bullet terminal trial x2')).to_have_count(1)   # its name too
        many.click()                                                            # viewing: its contacts, one lights its wire
        expect(page.locator('.pd-contacts .pd-contact-pick')).to_have_count(2)
        page.locator('.pd-contacts .pd-contact-pick[data-pin="2"]').click()
        expect(page.locator('.pd-contacts')).to_have_count(0)
        self.assertGreaterEqual(page.locator('#pinout-drawing g.pd-wire.lit').count(), 1)
        page.locator('#set-chips button[data-mode="edit"]').click()             # editing: a new contact, joined to P4:8
        page.locator(f'#pinout-drawing g.pd-many[data-end="{p8.pk}"]').click()
        expect(page.locator('.pd-contacts .pd-contact-pick')).to_have_count(3)
        page.locator('.pd-contacts .pd-contact-pick.new').click()               # in the list at once, picked; ＋ for another
        expect(page.locator('.pd-contacts .pd-contact-pick')).to_have_count(4)
        expect(page.locator('.pd-contacts .pd-contact-pick.chosen')).to_have_attribute('data-pin', '3')
        expect(page.locator('.pd-contacts .pd-contact-pick.new')).to_have_attribute('data-pin', '4')
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator(f'#pinout-drawing g.pd-pin[data-end="{p4.pk}"][data-pin="8"]').click()
        expect(page.locator(f'#pinout-drawing g.pd-many[data-end="{p8.pk}"]')).to_contain_text('x3')
        self.assertTrue(loom.wires.filter(from_end=p8, from_pin='3', to_end=p4, to_pin='8').exists())
        if os.environ.get('PINOUT_SHOT'):
            page.locator(f'#pinout-drawing g.pd-many[data-end="{p8.pk}"]').click()
            page.screenshot(path=os.environ['PINOUT_SHOT'].replace('.png', '-many.png'), full_page=True)

    def test_the_pinout_has_the_notes_beside_it_and_while_editing_the_room_for_its_boxes(self):
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Rack loom')
        Harness.objects.filter(pk=loom.pk).update(notes='P2 first: its three terminals crimped together.')
        page = self.go(loom.get_absolute_url())
        notes = page.locator('[data-detail] [data-notes]')
        expect(notes).to_be_visible()
        expect(notes).to_contain_text('P2 first')
        expect(page.locator('[data-detail] .brief')).to_be_hidden()                # only the notes
        drawing = page.locator('#pinout-drawing').bounding_box()
        self.assertLess(drawing['x'] + drawing['width'], notes.bounding_box()['x'])   # the drawing to its left
        if os.environ.get('PINOUT_SHOT'):
            page.screenshot(path=os.environ['PINOUT_SHOT'].replace('.png', '-notes.png'))
        page.locator('#set-chips button[data-mode="edit"]').click()
        expect(notes).to_be_hidden()
        page.locator('a[data-section="wires"]').click()                            # another tab: all the details again
        expect(page.locator('[data-detail] .brief')).to_be_visible()


class LeadDrawingTests(BrowserTestCase):
    """A pigtail's leads in their colours: one going on itself, spliced ones, and the loose ones ringed."""
    def test_leads_drawn_in_their_colours_the_loose_ones_ringed(self):
        from inventory.models import Family
        from harnesses.models import HarnessSplice
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(name='Controller to load board')
        tail = Family.objects.get(name='Pigtail 9')   # (the demo's)
        p9 = HarnessEnd(harness=loom, designator='P9', position=9, side='right')
        p9.used = tail
        p9.save()
        other = loom.ends.exclude(pk=p9.pk).first()
        Wire.objects.create(harness=loom, from_end=other, from_pin='4', to_end=p9, to_pin='1', colour='blue')   # goes on itself
        Wire.objects.create(harness=loom, from_end=other, from_pin='5', to_end=p9, to_pin='3')                  # spliced to it
        HarnessSplice.objects.create(harness=loom, end=p9, pin='3', lead=True)
        page = self.go(loom.get_absolute_url())
        expect(page.locator('#pinout-drawing g.pd-pin.lead.loose')).to_have_count(7)
        self.assertEqual(page.locator('#pinout-drawing g[data-splice]').count() > 0, True)
        if os.environ.get('LEAD_SHOT'):
            page.screenshot(path=os.environ['LEAD_SHOT'], full_page=True)
        page.locator('#set-chips button[data-mode="edit"]').click()
        expect(page.locator('[data-lead-splice]')).to_have_count(1)
        expect(page.locator('[data-lead-unsplice]')).to_have_count(1)
        if os.environ.get('LEAD_SHOT'):
            page.screenshot(path=os.environ['LEAD_SHOT'].replace('.png', '-edit.png'), full_page=True)


class WireCardTests(BrowserTestCase):
    """Beside the pinout, under Notes: the details of the wires picked (a contact clicked: the wires on it)."""
    def test_a_contact_clicked_its_wire_s_details(self):
        call_command('demo', stdout=open('nul', 'w'))
        breakout = Harness.objects.get(name='Sensor breakout')
        page = self.go(breakout.get_absolute_url())
        expect(page.locator('[data-wire-detail]')).to_contain_text('Click a contact')
        page.locator('#pinout-drawing g.pd-pin[data-pin="17"]').first.click()
        card = page.locator('[data-wire-detail]')
        expect(card.locator('[data-splice-detail]')).to_contain_text('P1:17 → Splice')   # the lead to its splice
        expect(card.locator('[data-splice-detail]')).to_contain_text('white/grey')
        expect(card.locator('[data-wire-detail-of]')).to_contain_text(re.compile(r'Splice \d → P2:25'))   # then the wire on
        expect(card).to_contain_text('white/blue/red')
        if os.environ.get('WIRE_SHOT'):
            page.screenshot(path=os.environ['WIRE_SHOT'], full_page=True)
        page.locator('#pinout-drawing g.pd-pin[data-pin="17"]').first.click()      # again: nothing picked
        expect(card).to_contain_text('Click a contact')
        page.locator('#pinout-drawing g.pd-pin[data-pin="24"]').first.click()      # one wire of a splice: all of it
        expect(card.locator('[data-wire-detail-of]')).to_have_count(2)
        expect(card.locator('[data-splice-detail]')).to_contain_text('P1:12 → Splice')
        expect(card).to_contain_text('→ P2:12')
        expect(card).to_contain_text('→ P2:24')
        if os.environ.get('WIRE_SHOT'):
            page.screenshot(path=os.environ['WIRE_SHOT'].replace('.png', '-splice.png'), full_page=True)


class PdfTests(BrowserTestCase):
    """⬇ PDF: the harness on paper (the browser's print makes the PDF): its title block, pinout, wire list and notes."""
    def test_the_harness_on_paper(self):
        from django.core.management import call_command
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        h = Harness.objects.get(name='Sensor breakout')
        page = self.go(h.get_absolute_url())
        expect(page.locator('a[href="?pdf=1"]')).to_have_text('⬇ PDF')
        page = self.go(h.get_absolute_url() + '?pdf=1&noprint=1')
        expect(page).to_have_title(re.compile(rf'^{h.number} Sensor breakout'))      # (the PDF's name)
        expect(page.locator('html[data-drawn]')).to_have_count(1)
        expect(page.locator('[data-pinout-draw] svg g[data-pin]').first).to_be_attached()   # the pinout drawn
        expect(page.locator('table.print-list').first).to_contain_text('P1 pin 17 (Shield)')
        page.emulate_media(media='print')
        self.assertGreater(len(page.pdf(prefer_css_page_size=True)), 10000)


class SignalsPageTests(BrowserTestCase):
    def test_a_signal_added_its_mate_and_colour_picked_saved(self):
        from harnesses.models import Signal, colour_of, mate_of
        page = self.go('/harnesses/signals/')
        serial = page.locator('section.signal-group', has=page.locator('input[data-group-name][value="Serial"]'))
        serial.get_by_role('button', name='＋ Signal').click()
        row = serial.locator('[data-signal-row]').last
        row.locator('[data-signal-name]').fill('SEND')
        row.locator('[data-signal-expects]').click()                                    # (its choices under group headers)
        expect(row.locator('[data-signal-expects] optgroup[label="Communication › Serial"]')).to_have_count(1)
        row.locator('[data-signal-expects]').select_option('RX')
        row.locator('.wc-button').click()
        picker = page.locator('dialog.wc-picker')
        picker.locator('[data-wc-col="0"] [data-wc=orange]').click()
        picker.locator('[data-wc-use]').click()
        gnd = page.locator('[data-signal-row]', has=page.locator('input[data-signal-name][value="GND"]'))
        gnd.locator('[data-remove-signal]').click()                                      # GND taken away
        with page.expect_navigation():
            page.get_by_role('button', name='Save').click()
        self.see('The signals are saved')
        self.assertEqual((mate_of('SEND'), colour_of('send')), ('RX', 'orange'))
        self.assertIsNone(Signal.find('GND'))
        expect(page.locator('[data-signal-row]', has=page.locator('input[data-signal-name][value="SEND"]')).locator('[data-signal-expects]')).to_have_value('RX')


class ProblemOutlineTests(BrowserTestCase):
    def test_a_harness_problem_outlined_on_its_wire_and_a_wrong_pin_on_its_pill(self):
        from django.core.management import call_command
        from harnesses.models import Harness, Wire
        call_command('demo', stdout=open('nul', 'w'))
        h = Harness.objects.get(number='H-0001')
        p1, p2 = h.ends.all()[:2]
        first = h.wires.first()
        twice = Wire.objects.create(harness=h, from_end=first.from_end, from_pin=first.from_pin, to_end=first.to_end, to_pin=first.to_pin)
        page = self.go(h.get_absolute_url())
        bad = page.locator(f'.pd-wire.pd-bad[data-wire="{twice.pk}"]').first                # the harness's own: on its wire
        expect(bad).to_be_attached()
        expect(bad.locator('title')).to_contain_text('times')
        twice.delete()
        Wire.objects.create(harness=h, from_end=p1, from_pin='4', to_end=p2, to_pin='4', signal='X')
        page = self.go(h.get_absolute_url())
        expect(page.locator('.pd-wire.pd-bad')).to_have_count(0)                             # a device pin wrong: not on the harness
        page = self.go(h.setup.get_absolute_url())
        expect(page.locator('#diagram .pill.bad')).to_contain_text('⚠ H-0001')               # its pill in the setup says it


class LengthsStripTests(BrowserTestCase):
    def test_the_lengths_over_the_pinout_set_in_edit(self):
        from django.core.management import call_command
        from harnesses.models import Harness
        call_command('demo', stdout=open('nul', 'w'))
        loom = Harness.objects.get(number='H-0003')
        page = self.go(loom.get_absolute_url())
        expect(page.locator('a[data-section="bundle"]')).to_have_count(0)              # no Bundle tab
        expect(page.locator('.lengths-strip .len-name')).to_have_count(loom.ends.count())
        expect(page.locator('.lengths-strip [data-length="bundle"]')).to_contain_text('bundle')   # several: the bundle too
        page.evaluate("window.prompt = () => '1500'")
        page.locator('.lengths-strip [data-length="bundle"]').click()                     # viewing: nothing
        page.wait_for_timeout(300)
        self.assertIsNone(Harness.objects.get(pk=loom.pk).trunk)
        page.click('[data-mode=edit]')
        with page.expect_response(lambda r: r.request.method == 'POST'):
            page.locator('.lengths-strip [data-length="bundle"]').click()
        expect(page.locator('.lengths-strip [data-length="bundle"]')).to_contain_text('1500 mm')
        self.assertEqual(Harness.objects.get(pk=loom.pk).trunk, 1500)
