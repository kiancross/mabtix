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
from importlib import import_module

import pytest
from django.apps import apps
from django.utils.timezone import now
from django_scopes import scopes_disabled

from pretix.base.models import Event, Organizer

expiry_days_to_hours = import_module('pretix.base.migrations.0274_expiry_days_to_hours')

EXPIRY_WARNING_KEYS = ['mail_days_order_expire_warning', 'mail_hours_order_expire_warning']


def expiry_warning_settings_of(event):
    store = apps.get_model('pretixbase', 'Event_SettingsStore')
    entries = store.objects.filter(object=event, key__in=EXPIRY_WARNING_KEYS)
    return dict(entries.values_list('key', 'value'))


@pytest.mark.django_db
@scopes_disabled()
def test_expiry_warning_days_become_hours():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy')
    event_with_days = Event.objects.create(organizer=organizer, name='Days', slug='days', date_from=now())
    event_without_days = Event.objects.create(organizer=organizer, name='Default', slug='default', date_from=now())
    store = apps.get_model('pretixbase', 'Event_SettingsStore')
    store.objects.create(object=event_with_days, key='mail_days_order_expire_warning', value='3')

    expiry_days_to_hours.migrate_settings(apps, None)

    assert expiry_warning_settings_of(event_with_days) == {'mail_hours_order_expire_warning': '72'}
    assert expiry_warning_settings_of(event_without_days) == {}
