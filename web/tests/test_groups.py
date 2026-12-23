"""The apps in groups (Work, Stock, Design, Equipment), each its colour: the top-left menu's icons, each group's page
of its apps as tiles; the apps' own pages where they were."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from web.groups import GROUPS


class GroupTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_superuser('admin', 'admin@example.com', 'pw')   # (else: the first run's page)
        self.client.force_login(get_user_model().objects.create_user('ada', password='pw'))

    def test_each_group_its_page_and_the_menu_has_them(self):
        home = self.client.get(reverse('web:home'))
        for key, name, icon, colour, apps in GROUPS:
            self.assertContains(home, reverse('web:group', args=[key]))                    # in the menu
            page = self.client.get(reverse('web:group', args=[key]))
            self.assertContains(page, f'--group: {colour}')                                 # its colour
            for url, app, _, _ in apps:
                self.assertContains(page, reverse(url))                                     # its apps, where they were
            self.assertContains(page, 'At a glance')                                        # as Home
        design = self.client.get(reverse('web:group', args=['design']))
        self.assertContains(design, 'Signals')
        for title in ('Harnesses to look at', 'Harnesses lately', 'Being built'):   # its reports, as Home's (asked for: only with some)
            self.assertContains(design, title)
        self.assertContains(self.client.get(reverse('web:group', args=['stock'])), 'Below their minimum')
        self.assertContains(self.client.get(reverse('web:group', args=['equipment'])), 'What I have out')
        self.assertEqual(self.client.get(reverse('web:group', args=['nope'])).status_code, 404)

    def test_the_apps_pages_where_they_were(self):
        for path in ('/projects/', '/item-definitions/', '/orders/', '/setups/', '/harnesses/', '/devices/', '/assets/'):
            self.assertEqual(self.client.get(path).status_code, 200, path)


class NavbarTests(TestCase):
    """The left navbar: on a group's page and on each page of its apps (and pages under them), the group's apps, this
    one lit; none on a page of no group."""
    def setUp(self):
        get_user_model().objects.create_superuser('admin', 'admin@example.com', 'pw')
        self.client.force_login(get_user_model().objects.create_user('ada', password='pw'))

    def test_the_groups_apps_on_the_left(self):
        page = self.client.get(reverse('web:group', args=['design']))
        self.assertContains(page, 'class="group-rail"')
        self.assertContains(page, 'class="rail-group on"')
        self.assertNotContains(page, 'class="group-apps"')                                 # (not a row of buttons any more)
        page = self.client.get(reverse('harnesses:list'))
        self.assertEqual((page.context['nav_group']['key'], page.context['nav_app']['name']), ('design', 'Harnesses'))
        page = self.client.get(reverse('harnesses:signals'))                               # under /harnesses/: its own
        self.assertEqual(page.context['nav_app']['name'], 'Signals')
        self.assertContains(page, 'class="rail-app on"')
        self.assertIsNone(self.client.get(reverse('web:archive')).context['nav_group'])    # no group: no navbar
        self.assertNotContains(self.client.get(reverse('web:archive')), 'class="group-rail"')
