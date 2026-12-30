#
# This file is part of pretix (Community Edition).
#
# Copyright (C) 2014-2020  Raphael Michel and contributors
# Copyright (C) 2020-today pretix GmbH and contributors
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General
# Public License as published by the Free Software Foundation in version 3 of the License.
#
# ADDITIONAL TERMS APPLY: Pursuant to Section 7 of the GNU Affero General Public License, additional terms are
# applicable granting you additional permissions and placing additional restrictions on your usage of this software.
# Please refer to the pretix LICENSE file to obtain the full terms applicable to this work. If you did not receive
# this file, see <https://pretix.eu/about/en/license>.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU Affero General Public License for more
# details.
#
# You should have received a copy of the GNU Affero General Public License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.
#
import json
import runpy

import pytest
from bs4 import BeautifulSoup
from django.contrib.staticfiles import finders
from django.core.checks import run_checks
from django.core.files.storage import default_storage
from django.test import override_settings
from django.utils.timezone import now
from PIL import Image

import pretix.settings
from pretix.base.models import Event, Organizer, Team, User
from pretix.base.views.errors import server_error
from pretix.base.views.webmanifest import webmanifest

DEFAULT_ICON = 'pretixbase/img/icons/android-chrome-512x512.png'


def test_settings_from_config(monkeypatch):
    monkeypatch.setenv('PRETIX_PRETIX_INSTANCE_LOGO', 'example/logo.png')
    monkeypatch.setenv('PRETIX_PRETIX_INSTANCE_ICON', 'example/icon.png')

    settings = runpy.run_path(pretix.settings.__file__, run_name='pretix.settings')

    assert settings['PRETIX_INSTANCE_LOGO'] == 'example/logo.png'
    assert settings['PRETIX_INSTANCE_ICON'] == 'example/icon.png'


@pytest.fixture
def static_dir(tmp_path):
    with override_settings(STATICFILES_DIRS=[str(tmp_path)]):
        finders.get_finder.cache_clear()
        yield tmp_path
    finders.get_finder.cache_clear()


def messages_of_check():
    return [error.msg for error in run_checks(tags=['staticfiles'])]


def test_check_passes_without_pictures():
    assert messages_of_check() == []


@override_settings(PRETIX_INSTANCE_LOGO=DEFAULT_ICON, PRETIX_INSTANCE_ICON=DEFAULT_ICON)
def test_check_passes_with_pictures():
    assert messages_of_check() == []


def test_check_passes_with_logo_of_any_size(static_dir):
    Image.new('RGBA', (600, 200)).save(static_dir / 'logo.png')

    with override_settings(PRETIX_INSTANCE_LOGO='logo.png'):
        assert messages_of_check() == []


@pytest.mark.parametrize('path', ['example/missing.png', '/example/missing.png'])
def test_check_reports_missing_file(path):
    with override_settings(PRETIX_INSTANCE_LOGO=DEFAULT_ICON, PRETIX_INSTANCE_ICON=path):
        assert messages_of_check() == [
            f'The setting "instance_icon" is "{path}", but there is no static file with that path.'
        ]


def test_check_reports_file_left_from_earlier_collectstatic(tmp_path):
    (tmp_path / 'old.png').touch()

    # "collectstatic" and the compressor write their files to these directories.
    with override_settings(
        STATIC_ROOT=str(tmp_path), COMPRESS_ROOT=str(tmp_path), PRETIX_INSTANCE_ICON='old.png'
    ):
        assert messages_of_check() == [
            'The setting "instance_icon" is "old.png", but there is no static file with that path.'
        ]


@pytest.mark.parametrize('setting', ['instance_logo', 'instance_icon'])
def test_check_reports_file_that_is_not_png(static_dir, setting):
    Image.new('RGB', (512, 512)).save(static_dir / 'photo.jpg')

    with override_settings(**{f'PRETIX_{setting.upper()}': 'photo.jpg'}):
        assert messages_of_check() == [
            f'The setting "{setting}" is "photo.jpg", but that file is not a PNG picture.'
        ]


def test_check_reports_damaged_png(static_dir):
    path = static_dir / 'damaged.png'
    Image.new('RGB', (512, 512)).save(path)
    complete_file = path.read_bytes()
    path.write_bytes(complete_file[:len(complete_file) // 2])

    with override_settings(PRETIX_INSTANCE_LOGO='damaged.png'):
        assert messages_of_check() == [
            'The setting "instance_logo" is "damaged.png", but that file is not a PNG picture.'
        ]


@pytest.mark.parametrize('width, height', [(511, 511), (600, 512), (512, 600), (1024, 1024)])
def test_check_reports_icon_with_wrong_size(static_dir, width, height):
    Image.new('RGBA', (width, height)).save(static_dir / 'icon.png')

    with override_settings(PRETIX_INSTANCE_ICON='icon.png'):
        assert messages_of_check() == [
            f'The setting "instance_icon" is "icon.png", but that picture is {width}x{height} pixels '
            'instead of 512x512.'
        ]


@pytest.fixture
def event():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy')
    return Event.objects.create(organizer=organizer, name='Dummy', slug='dummy', date_from=now(), live=True)


def icon_links_in(html):
    return [link.attrs for link in BeautifulSoup(html, 'lxml').select('link[rel*=icon]')]


@pytest.mark.django_db
@override_settings(PRETIX_INSTANCE_ICON=None, DEBUG=False)
def test_public_pages_have_default_icon(client, event):
    event_url = f'/{event.organizer.slug}/{event.slug}/'
    page_not_found_url = f'/{event.organizer.slug}/missing/'

    for url in ('/control/login', event_url, page_not_found_url):
        icon_links = icon_links_in(client.get(url).content)
        assert '/static/pretixbase/img/favicon.ico' in [link['href'] for link in icon_links]


@pytest.mark.django_db
@override_settings(PRETIX_INSTANCE_ICON='example/icon.png', DEBUG=False)
def test_public_pages_have_only_instance_icon(client, event):
    event_url = f'/{event.organizer.slug}/{event.slug}/'
    page_not_found_url = f'/{event.organizer.slug}/missing/'

    for url in ('/control/login', event_url, page_not_found_url):
        assert icon_links_in(client.get(url).content) == [
            {'rel': ['icon'], 'type': 'image/png', 'href': '/static/example/icon.png'},
            {'rel': ['apple-touch-icon'], 'href': '/static/example/icon.png'},
        ]


@pytest.mark.django_db
@override_settings(PRETIX_INSTANCE_ICON='example/icon.png', DEBUG=False)
def test_backend_pages_have_only_instance_icon(client, event):
    user = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    team = Team.objects.create(organizer=event.organizer, all_events=True, all_event_permissions=True)
    team.members.add(user)
    client.force_login(user)
    event_url = f'/control/event/{event.organizer.slug}/{event.slug}/'

    for url in (event_url, f'{event_url}webcheckin/'):
        assert icon_links_in(client.get(url).content) == [
            {'rel': ['icon'], 'type': 'image/png', 'href': '/static/example/icon.png'},
            {'rel': ['apple-touch-icon'], 'href': '/static/example/icon.png'},
        ]


@override_settings(PRETIX_INSTANCE_ICON='example/icon.png')
def test_server_error_page_has_instance_icon_without_database(rf):
    assert icon_links_in(server_error(rf.get('/')).content) == [
        {'rel': ['icon'], 'type': 'image/png', 'href': '/static/example/icon.png'},
        {'rel': ['apple-touch-icon'], 'href': '/static/example/icon.png'},
    ]


def icons_in_manifest(rf):
    # The page is cached, so call the view without its cache.
    view = webmanifest.__wrapped__
    return json.loads(view(rf.get('/')).content)['icons']


@override_settings(PRETIX_INSTANCE_ICON=None)
def test_manifest_has_default_icons(rf):
    assert icons_in_manifest(rf) == [
        {'src': '/static/pretixbase/img/icons/android-chrome-192x192.png', 'sizes': '192x192', 'type': 'image/png'},
        {'src': '/static/pretixbase/img/icons/android-chrome-512x512.png', 'sizes': '512x512', 'type': 'image/png'},
    ]


@override_settings(PRETIX_INSTANCE_ICON='example/icon.png')
def test_manifest_has_only_instance_icon(rf):
    assert icons_in_manifest(rf) == [
        {'src': '/static/example/icon.png', 'sizes': '512x512', 'type': 'image/png'},
    ]


@pytest.mark.django_db
@override_settings(PRETIX_INSTANCE_ICON='example/icon.png')
def test_favicon_url_redirects_to_instance_icon(client, event):
    response = client.get(f'/{event.organizer.slug}/favicon.ico')

    assert response['Location'] == '/static/example/icon.png'


@pytest.mark.django_db
@override_settings(PRETIX_INSTANCE_ICON='example/icon.png', DEBUG=False)
def test_favicon_of_organizer_replaces_instance_icon(client, event):
    with open(finders.find(DEFAULT_ICON), 'rb') as picture:
        name = default_storage.save('favicon.png', picture)
    event.organizer.settings.favicon = f'file://{name}'

    event_page = client.get(f'/{event.organizer.slug}/{event.slug}/').content.decode()
    assert 'example/icon.png' not in event_page

    response = client.get(f'/{event.organizer.slug}/favicon.ico')
    assert response.status_code == 302
    assert response['Location'] != '/static/example/icon.png'
