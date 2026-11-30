"""💬 on every page: a bug, something for the administrators, or an improvement, sent from a popup with the page it came
from; the administrators hear of it and see it under Reports, and its sender hears when it is done."""
import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from web.models import Notification, Report
from web.tests.browser import BrowserTestCase, expect


class ReportTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('ada', 'ada@example.com', 'pw')
        self.bob = User.objects.create_user('bob', password='pw', first_name='Bob')
        self.client.force_login(self.bob)

    def send(self, **post):
        return self.client.post(reverse('web:report'), {'kind': 'bug', 'text': 'The Save button did nothing.',
                                                        'page': '/orders/9/#lines', 'title': 'PO-0009',
                                                        'about': json.dumps({'window': '1340×900', 'errors': ['x is undefined']}), **post})

    def test_sent_with_its_page_and_the_administrators_hear(self):
        self.assertContains(self.client.get(reverse('web:home')), 'data-report-open')        # on every page
        response = self.send()
        self.assertEqual(response.json()['ok'], True)
        r = Report.objects.get()
        self.assertEqual((r.kind, r.page, r.title, r.created_by), ('bug', '/orders/9/#lines', 'PO-0009', self.bob))
        self.assertEqual(r.about['errors'], ['x is undefined'])
        told = Notification.objects.get(user=self.admin)
        self.assertIn('Bug from Bob on PO-0009: The Save button did nothing.', told.message)
        self.assertEqual(told.url, reverse('web:reports') + f'#report-{r.pk}')

    def test_nothing_written_is_not_sent_and_an_odd_kind_is_a_bug(self):
        self.assertEqual(self.send(text='  ').status_code, 400)
        self.send(kind='nonsense')
        self.assertEqual(Report.objects.get().kind, 'bug')

    def test_only_administrators_see_them_and_done_tells_the_sender(self):
        self.send(kind='idea', text='A dark theme for the diagram.')
        r = Report.objects.get()
        self.assertEqual(self.client.get(reverse('web:reports')).status_code, 404)
        self.client.force_login(self.admin)
        page = self.client.get(reverse('web:reports'))
        self.assertContains(page, 'A dark theme for the diagram.')
        self.assertContains(page, 'Improvement')
        self.client.post(reverse('web:reports'), {'id': r.pk, 'action': 'done', 'answer': 'In the next version.'})
        r.refresh_from_db()
        self.assertTrue(r.done)
        self.assertIn('In the next version.', Notification.objects.get(user=self.bob).message)
        self.assertNotContains(self.client.get(reverse('web:reports')), 'A dark theme for the diagram.')   # open only
        self.assertContains(self.client.get(reverse('web:reports') + '?all=1'), 'A dark theme for the diagram.')


class ReportPopupTests(BrowserTestCase):
    def test_the_popup_sends_what_is_written_with_the_page(self):
        page = self.go(reverse('web:archive') + '#somewhere')
        page.locator('[data-report-open]').click()
        box = page.locator('[data-report]')
        expect(box).to_be_visible()
        expect(box.locator('[data-report-page]')).to_contain_text('#somewhere')                 # the page, said
        box.get_by_text('💡 Improvement').click()
        expect(box.locator('[data-report-text]')).to_have_attribute('placeholder', 'What you would like, and what it would help with.')
        box.locator('[data-report-text]').fill('Sort the archive by date.')
        box.get_by_role('button', name='Send').click()
        expect(box.locator('[data-report-said]')).to_contain_text('Sent')
        expect(box).to_be_hidden()
        r = Report.objects.get()
        self.assertEqual((r.kind, r.text, r.page), ('idea', 'Sort the archive by date.', '/archive/#somewhere'))
        self.assertEqual(r.about['window'], '1400×900')
