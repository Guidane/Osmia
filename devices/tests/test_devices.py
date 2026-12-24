"""Devices: connectors made with their pins, pins edited as a table, versions saved and restored (what harnesses
plug into keeps its connector), a unit (an asset) made with it, deleting one, CSV."""
from django.core.exceptions import ValidationError
from django.urls import reverse

from devices.models import Connector, Device, Pin
from inventory.tests.test_inventory import Base
from web import versions


class DeviceBase(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.controller = Device.objects.create(number='CTRL-1', name='Controller')
        cls.j1 = Connector.objects.create(device=cls.controller, designator='J1', name='Bus', definition=cls.plug)
        for number, signal in (('1', '+24 V'), ('2', '0 V'), ('6', 'CAN H'), ('7', 'CAN L')):
            Pin.objects.create(connector=cls.j1, number=number, signal=signal)


class DeviceTests(DeviceBase):
    def test_a_connector_with_its_pins_and_editing_them(self):
        self.client.post(reverse('devices:connector_new', args=[self.controller.pk]), {'designator': 'J2', 'name': 'Power', 'pins': '3'})
        j2 = Connector.objects.get(designator='J2')
        self.assertEqual([p.number for p in j2.ordered_pins()], ['1', '2', '3'])
        page = self.client.post(reverse('devices:connector_new', args=[self.controller.pk]), {'designator': 'j2'})
        self.assertContains(page, 'already has a j2')
        pins = {p.number: p for p in j2.pins.all()}
        self.client.post(reverse('devices:pins', args=[self.controller.pk, j2.pk]), {
            f'number_{pins["1"].pk}': '1', f'signal_{pins["1"].pk}': '+24 V',
            f'set_{pins["1"].pk}': 'PWR', f'set_type_{pins["1"].pk}': 'Twisted',
            f'number_{pins["2"].pk}': '2', f'signal_{pins["2"].pk}': '0 V', f'set_{pins["2"].pk}': 'PWR', f'set_type_{pins["2"].pk}': 'Twisted',
            f'gone_{pins["3"].pk}': 'on',
            'new': '2', 'number_new0': '10', 'signal_new0': 'PE', 'set_type_new0': 'nonsense', 'number_new1': ''})
        self.assertEqual([(p.number, p.signal, p.wire_set, p.set_type) for p in j2.ordered_pins()],
                         [('1', '+24 V', 'PWR', 'Twisted'), ('2', '0 V', 'PWR', 'Twisted'), ('10', 'PE', '', 'Straight')])
        url = reverse('devices:device', args=[self.controller.pk])
        page = self.client.get(url)                                       # the device: its connectors in the middle
        self.assertContains(page, f'?connector={self.j1.pk}')
        self.assertNotContains(page, 'CAN H')
        self.assertContains(self.client.get(f'{url}?connector={self.j1.pk}'), 'CAN H')    # a connector: its pins
        brief = self.client.get(reverse('devices:connector_brief', args=[self.controller.pk, self.j1.pk]))
        self.assertContains(brief, 'data-face')
        self.assertContains(self.client.get(f'{url}?c={self.j1.pk}'), 'data-connector-brief')

    def test_a_set_has_one_type(self):
        pins = {p.number: p for p in self.j1.pins.all()}
        self.j1.pins.filter(number__in=['6', '7']).update(wire_set='CAN', set_type='Twisted')
        post = {f'number_{p.pk}': p.number for p in pins.values()}
        post.update({f'set_{pins["6"].pk}': 'CAN', f'set_type_{pins["6"].pk}': 'Twisted',
                     f'set_{pins["7"].pk}': 'CAN', f'set_type_{pins["7"].pk}': 'Shielded twisted',      # changed on one
                     f'set_{pins["1"].pk}': 'CAN', f'set_type_{pins["1"].pk}': 'Straight',              # put into it
                     'new': '1', 'number_new0': '8', 'set_new0': '+'})
        self.client.post(reverse('devices:pins', args=[self.controller.pk, self.j1.pk]), post)
        self.assertEqual({p.number: (p.wire_set, p.set_type) for p in self.j1.pins.all()},
                         {'1': ('CAN', 'Shielded twisted'), '2': ('', 'Straight'), '6': ('CAN', 'Shielded twisted'),
                          '7': ('CAN', 'Shielded twisted'), '8': ('', 'Straight')})

    def test_a_set_is_in_one_group(self):
        pins = {p.number: p for p in self.j1.pins.all()}
        self.j1.pins.filter(number__in=['6', '7']).update(wire_set='1', set_type='Twisted', wire_group='Channel 1')
        post = {f'number_{p.pk}': p.number for p in pins.values()}
        post.update({f'set_{pins["6"].pk}': '1', f'set_type_{pins["6"].pk}': 'Twisted', f'group_{pins["6"].pk}': 'Channel 1',
                     f'set_{pins["7"].pk}': '1', f'set_type_{pins["7"].pk}': 'Twisted', f'group_{pins["7"].pk}': 'Channel 2',   # changed on one
                     f'group_{pins["1"].pk}': 'Channel 2'})                                                                  # in no set: its own
        self.client.post(reverse('devices:pins', args=[self.controller.pk, self.j1.pk]), post)
        self.assertEqual({p.number: p.wire_group for p in self.j1.pins.all()}, {'1': 'Channel 2', '2': '', '6': 'Channel 2', '7': 'Channel 2'})
        self.assertContains(self.client.get(reverse('devices:pins', args=[self.controller.pk, self.j1.pk])), '<option value="Channel 2">', html=False)
        versions.save(self.controller, self.ada)
        self.assertFalse(versions.changed(self.controller))
        self.j1.pins.filter(number='1').update(wire_group='')
        self.assertTrue(versions.changed(self.controller))

    def test_a_connector_s_family_picked_in_a_popup(self):
        from inventory.faces import start
        from inventory.models import Branch, Family
        dsub = Family.objects.create(name='D-sub 9', face=start('staggered', 9))
        Branch.objects.create(family=dsub, name='socket', contacts='socket')
        url = reverse('devices:connector_edit', args=[self.controller.pk, self.j1.pk])
        form = self.client.get(url)
        self.assertContains(form, 'family-finder')
        self.assertContains(form, '"D-sub 9 / socket"')                                     # its genders, to pick
        self.client.post(url, {'designator': 'J1', 'name': 'Bus', 'used': 'D-sub 9 / socket'})
        self.j1.refresh_from_db()
        self.assertEqual(str(self.j1.used), 'D-sub 9 / socket')
        self.assertContains(form, '"D-sub 9 / pin"')                                       # a side it has none of yet
        self.client.post(reverse('devices:connector_new', args=[self.controller.pk]), {'designator': 'J5', 'used': 'D-sub 9 / pin'})
        made = self.controller.connectors.get(designator='J5').used
        self.assertEqual((str(made), made.contacts), ('D-sub 9 / pin', 'pin'))              # made when picked

    def test_connectors_copied_from_another_device(self):
        other = Device.objects.create(number='CTRL-2', name='Other controller')
        Connector.objects.create(device=other, designator='J1', name='Mine')
        self.j1.pins.filter(number='6').update(wire_set='CAN', set_type='Twisted')
        page = self.client.get(reverse('devices:connectors_copy', args=[other.pk]))
        self.assertContains(page, 'CTRL-1')
        self.assertContains(page, '4 pins')
        self.client.post(reverse('devices:connectors_copy', args=[other.pk]), {'connector': [self.j1.pk]})
        copied = other.connectors.get(designator='J2')                          # J1 was taken
        self.assertEqual((copied.name, copied.definition), ('Bus', self.plug))
        self.assertEqual(sorted((p.number, p.signal, p.wire_set) for p in copied.pins.all()),
                         [('1', '+24 V', ''), ('2', '0 V', ''), ('6', 'CAN H', 'CAN'), ('7', 'CAN L', '')])
        self.assertEqual(self.j1.pins.count(), 4)                                 # the original stays

    def test_versions_saved_and_restored(self):
        v1 = versions.save(self.controller, self.ada, 'first')
        self.assertEqual((v1.number, self.controller.version), (1, 1))
        with self.assertRaisesMessage(ValidationError, 'Nothing changed since v1.'):
            versions.save(self.controller, self.ada)
        Pin.objects.filter(connector=self.j1, number='6').update(signal='CAN HIGH')
        Pin.objects.filter(connector=self.j1, number='7').delete()
        Connector.objects.create(device=self.controller, designator='J9')
        self.assertTrue(versions.changed(self.controller))
        self.client.post(reverse('devices:restore', args=[self.controller.pk, 1]))
        self.assertFalse(versions.changed(self.controller))
        self.assertEqual(Connector.objects.get(pk=self.j1.pk).pins.get(number='6').signal, 'CAN H')   # the same connector
        self.assertFalse(Connector.objects.filter(designator='J9').exists())
        page = self.client.get(reverse('devices:version', args=[self.controller.pk, 1]))
        self.assertContains(page, 'CAN L')

    def test_a_version_keeps_the_device_itself_too(self):
        from devices.models import DeviceVersion
        Device.objects.filter(pk=self.controller.pk).update(manufacturer='Acme', colour='#ff0000', origin='external')
        self.controller.refresh_from_db()
        versions.save(self.controller, self.ada)
        Device.objects.filter(pk=self.controller.pk).update(name='Rack controller', colour='#00ff00', origin='in_house')
        self.controller.refresh_from_db()
        self.assertTrue(versions.changed(self.controller))
        self.assertContains(self.client.get(reverse('devices:version', args=[self.controller.pk, 1])), 'Acme')
        self.client.post(reverse('devices:restore', args=[self.controller.pk, 1]))
        self.controller.refresh_from_db()
        self.assertEqual((self.controller.name, self.controller.colour, self.controller.origin), ('Controller', '#ff0000', 'external'))
        old = DeviceVersion.objects.get(device=self.controller, number=1)       # one saved before colour and origin were kept
        old.data = {k: v for k, v in old.data.items() if k not in ('colour', 'origin')}
        old.save()
        self.assertFalse(versions.changed(self.controller))

    def test_a_unit_made_with_the_device_and_deleting_it_from_the_list(self):
        from records.models import Record
        versions.save(self.controller, self.ada)
        page = self.client.get(reverse('devices:device', args=[self.controller.pk]))
        self.assertNotContains(page, reverse('records:new'))                        # no "Add one" any more
        base = {'number': 'CTRL-1', 'name': 'Controller', 'origin': 'in_house', 'colour': '#3b7dd8'}
        self.client.post(reverse('devices:edit', args=[self.controller.pk]), dict(base, make_asset='on'))
        unit = Record.objects.get(tag='CTRL-1-001')
        self.assertEqual((unit.device, unit.version, unit.definition), (self.controller, 1, None))
        self.assertContains(self.client.get(reverse('devices:device', args=[self.controller.pk]) + '?show=assets'), 'CTRL-1-001')
        self.client.post(reverse('devices:edit', args=[self.controller.pk]), dict(base, make_asset='on'))
        self.client.post(reverse('devices:edit', args=[self.controller.pk]), base)                  # not ticked: none
        self.assertEqual(list(self.controller.records.values_list('tag', flat=True)), ['CTRL-1-001', 'CTRL-1-002'])
        self.client.post(reverse('devices:new'), {'number': 'NEW-1', 'name': 'New one', 'origin': 'external', 'colour': '#000000',
                                                  'make_asset': 'on'})
        self.assertEqual(Record.objects.get(tag='NEW-1-001').device.number, 'NEW-1')
        archive = reverse('web:archive_thing', args=['device', self.controller.pk])
        self.assertContains(self.client.get(reverse('devices:list')), archive)       # archived from the list
        self.client.post(archive)
        self.assertTrue(Device.objects.filter(pk=self.controller.pk).exists())      # not while there are records of it
        Record.objects.filter(device=self.controller).delete()
        self.client.post(archive)
        self.assertFalse(Device.objects.filter(pk=self.controller.pk).exists())
        self.assertFalse(Connector.objects.filter(pk=self.j1.pk).exists())

    def test_a_device_in_a_setup_is_not_deleted(self):
        from setups.models import Placement, Setup
        setup = Setup.objects.create(code='WD-1', name='Rack')
        Placement.objects.create(setup=setup, key='d1', kind='device', device=self.controller)
        self.client.post(reverse('devices:delete', args=[self.controller.pk]))
        self.assertTrue(Device.objects.filter(pk=self.controller.pk).exists())

    def test_csv(self):
        from inventory.tests.test_imports import tables
        response = self.client.get(reverse('devices:list'), {'export': 1})
        rows = [tuple(r) for r in tables(response.content)['Pins']]
        self.assertEqual(rows[0][:5], ('Device', 'Connector', 'Connector name', 'Connector item definition', 'Pin'))
        self.assertIn(('CTRL-1', 'J1', 'Bus', 'DSUB-9-PLUG', '6', 'CAN H', '', '', '', ''), rows)


class DeviceTransferTests(DeviceBase):
    def file(self, data):
        import json

        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile('device.json', json.dumps(data).encode('utf-8'), content_type='application/json')

    def test_a_device_file_made_elsewhere_taken_in_and_out_again(self):
        from inventory.models import Family
        Family.objects.create(name='D-sub 9')
        data = {'kind': 'osmia device', 'number': 'LOAD-2', 'name': 'Load board', 'origin': 'bought', 'manufacturer': 'Acme',
                'connectors': [{'designator': 'J1', 'name': 'Bus in', 'family': 'D-sub 9 / socket', 'side': 'Left',
                                'pins': [{'number': 1, 'signal': '+24 V'}, {'number': '2', 'signal': 'CAN H', 'set': 'CAN', 'set_type': 'twisted', 'group': 'Bus'},
                                         {'number': '7', 'signal': 'CAN L', 'set': 'CAN', 'set_type': 'Twisted', 'group': 'Bus'}]},
                               {'designator': 'X2', 'family': 'Nope 4', 'pins': ['1', '2']}]}
        response = self.client.post(reverse('devices:import'), {'file': self.file(data)}, follow=True)
        made = Device.objects.get(number='LOAD-2')
        self.assertEqual((made.origin, made.manufacturer), ('external', 'Acme'))
        j1, x2 = made.connectors.all()
        self.assertEqual((j1.used_name, j1.side, x2.used_name), ('D-sub 9 / socket', 'left', ''))
        self.assertEqual([(p.number, p.signal, p.wire_set, p.set_type, p.wire_group) for p in j1.ordered_pins()],
                         [('1', '+24 V', '', 'Straight', ''), ('2', 'CAN H', 'CAN', 'Twisted', 'Bus'), ('7', 'CAN L', 'CAN', 'Twisted', 'Bus')])
        self.assertEqual([p.number for p in x2.ordered_pins()], ['1', '2'])
        self.assertContains(response, 'Nope 4')
        out = self.client.get(made.get_absolute_url() + '?json=1').json()
        made.delete()
        from devices.transfer import export_device, import_device
        again, _ = import_device(out)
        self.assertEqual(export_device(again), out)   # the same device again

    def test_a_file_that_can_t_be_read_makes_nothing(self):
        before = Device.objects.count()
        for data in ({'number': 'CTRL-1', 'name': 'Taken'},
                     {'number': 'N-1', 'name': 'x', 'connectors': [{'designator': 'J1', 'pins': [{'number': '1'}, {'number': '1'}]}]},
                     {'number': 'N-2', 'name': 'x', 'connectors': [{'designator': 'J1', 'pins': [
                         {'number': '1', 'set': 'A', 'set_type': 'Twisted'}, {'number': '2', 'set': 'A', 'set_type': 'Shielded'}]}]},
                     {'number': 'N-3'}, ['not', 'a', 'device']):
            self.client.post(reverse('devices:import'), {'file': self.file(data)})
        self.assertEqual(Device.objects.count(), before)
        self.assertContains(self.client.get(reverse('devices:format')), 'set_type')


class PinsFromTheFaceTests(DeviceBase):
    """A connector with a family but no pins (imported so, or made so): its family's contact numbers. An imported one
    gets a pin for each; its Pins page offers them to save."""
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from inventory.faces import start
        from inventory.models import Family
        cls.row4 = Family.objects.create(name='Row 4', face=start('row', 4))

    def test_imported_without_pins_a_pin_for_each_contact(self):
        from devices.transfer import import_device
        device, _ = import_device({'kind': 'osmia device', 'number': 'IMP-1', 'name': 'Imported',
                                   'connectors': [{'designator': 'J1', 'family': 'Row 4'},
                                                  {'designator': 'J2', 'family': 'Row 4', 'pins': [{'number': '2', 'signal': 'GND'}]},
                                                  {'designator': 'J3'}]})
        pins = {c.designator: [p.number for p in c.ordered_pins()] for c in device.connectors.all()}
        self.assertEqual(pins, {'J1': ['1', '2', '3', '4'], 'J2': ['2'], 'J3': []})   # those given: only those
        self.assertIn('Left out (or empty): a pin for each contact of its `family`',
                      self.client.get(reverse('devices:format')).content.decode())

    def test_the_pins_page_of_a_connector_without_pins_offers_its_contacts(self):
        bare = Connector.objects.create(device=self.controller, designator='J9', family=self.row4)
        url = reverse('devices:pins', args=[self.controller.pk, bare.pk])
        page = self.client.get(url)
        self.assertContains(page, 'has no pins yet')
        for n in '1234':
            self.assertContains(page, f'name="number_new{int(n) - 1}" value="{n}"')
        self.client.post(url, {'new': '9', 'number_new0': '1', 'signal_new0': 'PWR', 'number_new1': '', 'number_new2': '3', 'number_new3': '4'})
        self.assertEqual([(p.number, p.signal) for p in bare.ordered_pins()], [('1', 'PWR'), ('3', ''), ('4', '')])
        self.assertNotContains(self.client.get(url), 'has no pins yet')                       # (it has pins now)
        self.assertNotContains(self.client.get(reverse('devices:pins', args=[self.controller.pk, self.j1.pk])), 'has no pins yet')


class DuplicateConnectorTests(DeviceBase):
    def test_a_connector_duplicated_on_its_device_with_its_pins(self):
        page = self.client.get(self.controller.get_absolute_url() + f'?connector={self.j1.pk}')
        url = reverse('devices:connector_duplicate', args=[self.controller.pk, self.j1.pk])
        self.assertContains(page, url)
        Pin.objects.filter(connector=self.j1, number='6').update(wire_set='CAN', set_type='Twisted', wire_group='Bus')
        response = self.client.post(url)
        made = Connector.objects.get(device=self.controller, designator='J2')
        self.assertRedirects(response, self.controller.get_absolute_url() + f'?connector={made.pk}')
        self.assertEqual((made.name, made.definition), (self.j1.name, self.j1.definition))
        self.assertEqual([(p.number, p.signal, p.wire_set, p.set_type, p.wire_group) for p in made.ordered_pins()],
                         [(p.number, p.signal, p.wire_set, p.set_type, p.wire_group) for p in self.j1.ordered_pins()])
        self.client.post(url)
        self.assertTrue(Connector.objects.filter(device=self.controller, designator='J3').exists())   # the next free one
        self.assertEqual(self.client.get(url).status_code, 405)                                       # (only sent)


class PinSignalTests(DeviceBase):
    """A pin's signal picked from the same signals as a harness's wires (▾ on the Pins page), and the device and harness
    formats (and the AI instructions) telling a file to use them."""
    def test_the_pins_page_has_the_signal_tree(self):
        page = self.client.get(reverse('devices:pins', args=[self.controller.pk, self.j1.pk]))
        self.assertContains(page, 'data-signal-pick')
        self.assertContains(page, 'id="signal-tree"')
        self.assertContains(page, 'CAN_H')

    def test_the_formats_say_to_use_osmias_signal_names(self):
        for url in (reverse('devices:format'), reverse('harnesses:format'), reverse('web:ai_instructions')):
            text = self.client.get(url).content.decode()
            self.assertIn("Osmia's signal names", text, url)
            self.assertIn('CAN: `CAN_H`, `CAN_L`', text, url)
            self.assertNotIn('SIGNAL_NAMES_HERE', text, url)


class OptionalNumberTests(DeviceBase):
    """A device needs just its name: without a number it is given the next free one (D-0001, …), made here or imported."""
    def test_made_without_a_number(self):
        from devices.transfer import import_device
        self.client.post(reverse('devices:new'), {'name': 'Bench supply', 'origin': 'in_house', 'colour': '#2563eb'})
        made = Device.objects.get(name='Bench supply')
        self.assertEqual(made.number, 'D-0001')
        imported, _ = import_device({'kind': 'osmia device', 'name': 'Scope'})
        self.assertEqual(imported.number, 'D-0002')
        Device.objects.create(number='d-0007', name='By hand')
        self.assertEqual(Device.objects.create(name='Next').number, 'D-0008')          # after the highest
        self.assertIn('Only `name` is needed', self.client.get(reverse('devices:format')).content.decode())


class ConnectorLeftTests(DeviceBase):
    """A device with a connector open: on the left its connector card, the device's Save card, then the tree."""
    def test_the_left_column(self):
        page = self.client.get(self.controller.get_absolute_url() + f'?connector={self.j1.pk}')
        html = page.content.decode()
        card, save, tree = html.index('data-connector-card'), html.index('data-device-save'), html.index('class="card browser-tree"')
        self.assertTrue(card < save < tree)                                                    # in that order
        self.assertContains(page, 'Save as v1')                                                # never saved: its button
        self.assertNotContains(page, 'class="card browser-detail"')                          # (no right pane: the pins wider)
        self.client.post(reverse('devices:save_version', args=[self.controller.pk]), {'note': 'first'})
        page = self.client.get(self.controller.get_absolute_url() + f'?connector={self.j1.pk}')
        self.assertContains(page, 'Nothing new to save')


class LinkedConnectorTests(DeviceBase):
    """A linked connector: a copy of another of the device sharing its pinout; its pins changed (on either one), the
    other's too; made a normal connector again, its pins its own; the source archived, the others stay linked."""
    def _save_pins(self, connector, changes, new=None):
        post = {}
        for p in connector.pins.all():
            post.update({f'number_{p.pk}': p.number, f'signal_{p.pk}': changes.get(p.number, p.signal), f'group_{p.pk}': p.wire_group,
                         f'description_{p.pk}': p.description})
            if p.number in changes.get('gone', ()):
                post[f'gone_{p.pk}'] = '1'
        if new:
            post.update({'new': '1', 'number_new0': new[0], 'signal_new0': new[1]})
        return self.client.post(reverse('devices:pins', args=[self.controller.pk, connector.pk]), post, follow=True)

    def signals(self, connector):
        return {p.number: p.signal for p in connector.pins.all()}

    def test_linked_copy_shares_its_pinout_and_can_be_made_normal(self):
        self.client.post(reverse('devices:connector_duplicate', args=[self.controller.pk, self.j1.pk]), {'linked': '1'})
        j2 = Connector.objects.get(device=self.controller, designator='J2')
        self.assertEqual(j2.linked, self.j1)
        self.assertEqual(self.signals(j2), self.signals(self.j1))
        page = self.client.get(self.controller.get_absolute_url() + f'?connector={j2.pk}')
        self.assertContains(page, 'data-linked')                                    # said on its card, with the way out
        self.assertContains(page, 'Make it a normal connector')
        page = self._save_pins(j2, {'6': 'CAN_H', 'gone': ['7']}, new=('8', 'Shield'))   # changed on the copy …
        self.assertContains(page, 'and of J1 (linked)')
        self.assertEqual(self.signals(self.j1), {'1': '+24 V', '2': '0 V', '6': 'CAN_H', '8': 'Shield'})   # … the source too
        self._save_pins(self.j1, {'1': '+12 V'})                                    # and the other way
        self.assertEqual(self.signals(j2)['1'], '+12 V')
        page = self.client.post(reverse('devices:connector_unlink', args=[self.controller.pk, j2.pk]), follow=True)
        self.assertContains(page, 'normal connector now')
        j2.refresh_from_db()
        self.assertIsNone(j2.linked)
        self._save_pins(j2, {'1': '+5 V'})                                          # its own now
        self.assertEqual(self.signals(self.j1)['1'], '+12 V')
        self.assertEqual(self.signals(j2)['1'], '+5 V')

    def test_the_source_unlinked_or_archived_the_rest_stay_linked(self):
        for _ in range(2):
            self.client.post(reverse('devices:connector_duplicate', args=[self.controller.pk, self.j1.pk]), {'linked': '1'})
        j2, j3 = (Connector.objects.get(device=self.controller, designator=d) for d in ('J2', 'J3'))
        self.assertEqual((j2.linked, j3.linked), (self.j1, self.j1))
        self.assertEqual([c.designator for c in j3.link_set()], ['J1', 'J2', 'J3'])
        self.client.post(reverse('devices:connector_delete', args=[self.controller.pk, self.j1.pk]))   # the source archived
        j2.refresh_from_db(), j3.refresh_from_db()
        self.assertIsNone(j2.linked)
        self.assertEqual(j3.linked, j2)                                             # J2 and J3 still one pinout
        self._save_pins(j3, {'2': 'GND'})
        self.assertEqual(self.signals(j2)['2'], 'GND')

    def test_a_version_keeps_its_links(self):
        self.client.post(reverse('devices:connector_duplicate', args=[self.controller.pk, self.j1.pk]), {'linked': '1'})
        self.client.post(reverse('devices:save_version', args=[self.controller.pk]), {'note': 'linked'})
        j2 = Connector.objects.get(device=self.controller, designator='J2')
        j2.unlink()
        self.client.post(reverse('devices:restore', args=[self.controller.pk, 1]))
        j2.refresh_from_db()
        self.assertEqual(j2.linked, self.j1)


class ConnectorImportTests(DeviceBase):
    """A connector added to a device from a JSON file: one connector, a device file's connectors; a designator taken
    already: the next free one; a broken file: nothing made; ⬇ JSON of a connector taken in again."""
    def upload(self, data, name='c.json'):
        import json

        from django.core.files.uploadedfile import SimpleUploadedFile
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        return self.client.post(reverse('devices:connectors_import', args=[self.controller.pk]),
                                {'file': SimpleUploadedFile(name, body, 'application/json')}, follow=True)

    def test_one_connector_its_pins_and_a_taken_designator(self):
        page = self.upload({'kind': 'osmia connector', 'designator': 'J1', 'name': 'CAN 2',
                            'pins': [{'number': '2', 'signal': 'CAN_L', 'set': 'CAN', 'set_type': 'twisted', 'group': 'Bus'},
                                     {'number': '7', 'signal': 'CAN_H', 'set': 'CAN', 'set_type': 'Twisted', 'group': 'Bus'}]})
        made = Connector.objects.get(device=self.controller, designator='J2')       # J1 there already: J2
        self.assertContains(page, 'Added from c.json: J2')
        self.assertEqual(made.name, 'CAN 2')
        self.assertEqual([(p.number, p.signal, p.wire_set, p.set_type, p.wire_group) for p in made.ordered_pins()],
                         [('2', 'CAN_L', 'CAN', 'Twisted', 'Bus'), ('7', 'CAN_H', 'CAN', 'Twisted', 'Bus')])

    def test_a_device_files_connectors_and_a_round_trip(self):
        import json
        exported = json.loads(self.client.get(self.controller.get_absolute_url() + f'?json=1&connector={self.j1.pk}').content)
        self.assertEqual(exported['kind'], 'osmia connector')
        self.upload(exported)
        j2 = Connector.objects.get(device=self.controller, designator='J2')
        self.assertEqual({p.number: p.signal for p in j2.pins.all()}, {p.number: p.signal for p in self.j1.pins.all()})
        self.upload({'kind': 'osmia device', 'name': 'Other', 'connectors': [{'designator': 'X1', 'pins': ['1', '2']},
                                                                              {'designator': 'X2', 'pins': [{'number': '1', 'signal': 'GND'}]}]})
        self.assertEqual(sorted(self.controller.connectors.values_list('designator', flat=True)), ['J1', 'J2', 'X1', 'X2'])

    def test_a_broken_file_makes_nothing(self):
        before = Connector.objects.count()
        page = self.upload(b'not json')
        self.assertContains(page, 'not a connector file')
        page = self.upload({'kind': 'osmia connector', 'designator': 'J5', 'pins': [{'number': '1'}, {'number': '1'}]})
        self.assertContains(page, 'pin 1 is there twice')
        page = self.upload({'kind': 'something else'})
        self.assertContains(page, 'not a connector file')
        self.assertEqual(Connector.objects.count(), before)

    def test_the_button_on_the_device(self):
        page = self.client.get(self.controller.get_absolute_url())
        self.assertContains(page, reverse('devices:connectors_import', args=[self.controller.pk]))
        page = self.client.get(self.controller.get_absolute_url() + f'?connector={self.j1.pk}')
        self.assertContains(page, f'?json=1&amp;connector={self.j1.pk}')


class ConnectorFormatTests(DeviceBase):
    """⬇ Format beside ⬆ Connector JSON: what a connector file holds, with this Osmia's signals and families."""
    def test_the_format(self):
        page = self.client.get(self.controller.get_absolute_url())
        self.assertContains(page, reverse('devices:connector_format'))
        text = self.client.get(reverse('devices:connector_format')).content.decode()
        self.assertIn('# Osmia connector file', text)
        self.assertIn('"kind": "osmia connector"', text)
        self.assertIn('## The connector', text)
        self.assertIn('## pins', text)
        self.assertIn('`Twisted`', text)                                 # filled in: set types, …
        self.assertNotIn('SIGNAL_NAMES_HERE', text)                     # … signals
        self.assertIn('## The connector families of this Osmia', text)
        self.assertNotIn('## The device', text)                         # (just the connector)
