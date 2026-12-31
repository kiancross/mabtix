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
from datetime import timedelta
from decimal import Decimal

import pytest
from bs4 import BeautifulSoup
from django.core.exceptions import ValidationError
from django.test import RequestFactory
from django.utils.timezone import now
from django.utils.translation import gettext_lazy as _
from django_scopes import scope
from i18nfield.strings import LazyI18nString

from pretix.base.models import Event, Order, Organizer
from pretix.plugins.banktransfer.payment import BankTransfer


@pytest.fixture
def provider():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    event = Event.objects.create(
        organizer=organizer, name='Dummy', slug='dummy', currency='GBP',
        date_from=now(), plugins='pretix.plugins.banktransfer'
    )
    provider = BankTransfer(event)
    provider.settings.set('bank_details_type', 'uk')
    provider.settings.set('bank_details_uk_name', 'Party Committee')
    provider.settings.set('bank_details_uk_sort_code', '012345')
    provider.settings.set('bank_details_uk_account_number', '01234567')
    provider.settings.set('bank_details', LazyI18nString({'en': ''}))
    # These remain from when the event had a SEPA account.
    provider.settings.set('bank_details_sepa_name', 'Party GmbH')
    provider.settings.set('bank_details_sepa_iban', 'DE27520521540534534466')
    provider.settings.set('bank_details_sepa_bic', 'HELADEF1MEG')
    provider.settings.set('bank_details_sepa_bank', 'Sparkasse')
    with scope(organizer=organizer):
        yield provider


@pytest.fixture
def payment(provider):
    order = Order.objects.create(
        code='FOO', event=provider.event, email='dummy@dummy.test', status=Order.STATUS_PENDING,
        datetime=now(), expires=now() + timedelta(days=10), total=23, locale='en',
        sales_channel=provider.event.organizer.sales_channels.get(identifier='web'),
    )
    return order.payments.create(provider='banktransfer', amount=Decimal('23.00'), state='created')


@pytest.fixture
def international(provider):
    provider.settings.set('bank_details_uk_iban', 'GB33BUKB20201555555555')
    provider.settings.set('bank_details_uk_bic', 'BUKBGB22')


INTERNATIONAL = [
    (_('Reference code (important):'), 'DUMMY-FOO'),
    ('Account name:', 'Party Committee'),
    ('IBAN:', 'GB33 BUKB 2020 1555 5555 55'),
    ('SWIFT/BIC:', 'BUKBGB22'),
]


def bank_details_in(html):
    return [
        [(dt.text.strip(), dt.find_next_sibling('dd').text.strip()) for dt in dl.select('dt')]
        for dl in BeautifulSoup(html, 'lxml').select('dl')
    ]


def render_payment_form(provider, payment):
    return provider.payment_form_render(RequestFactory().get('/anything'), order=payment.order)


def render_order_page(provider, payment):
    return provider.payment_pending_render(RequestFactory().get('/anything'), payment)


@pytest.mark.django_db
def test_payment_form(provider, payment):
    assert bank_details_in(render_payment_form(provider, payment)) == [[
        (_('Reference code (important):'), 'DUMMY-FOO'),
        ('Account name:', 'Party Committee'),
        ('Sort code:', '01-23-45'),
        ('Account number:', '01234567'),
    ]]


@pytest.mark.django_db
def test_payment_form_before_invoice_number_is_known(provider, payment, international):
    provider.event.settings.invoice_generate = 'paid'
    provider.settings.set('invoice_immediately', True)
    provider.settings.set('include_invoice_number', True)
    provider.settings.set('bank_details', LazyI18nString({'en': 'Thank you'}))
    usual, for_abroad = bank_details_in(render_payment_form(provider, payment))
    assert usual[0] == ('Account name:', 'Party Committee')
    assert for_abroad == INTERNATIONAL[1:]


@pytest.mark.django_db
def test_order_page(provider, payment):
    assert bank_details_in(render_order_page(provider, payment)) == [[
        (_('Reference code (important):'), 'DUMMY-FOO'),
        ('Amount:', '£23.00'),
        ('Account name:', 'Party Committee'),
        ('Sort code:', '01-23-45'),
        ('Account number:', '01234567'),
    ]]


@pytest.mark.django_db
@pytest.mark.parametrize('render', [render_payment_form, render_order_page])
def test_international_details(provider, payment, international, render):
    provider.settings.set('bank_details', LazyI18nString({'en': 'Bank address: 1 High Street'}))
    html = render(provider, payment)
    assert bank_details_in(html)[1:] == [INTERNATIONAL]
    assert BeautifulSoup(html, 'lxml').select_one('details summary').text.strip() == 'Paying from outside the UK?'
    assert 'Bank address: 1 High Street' in html


EMAIL = (
    'Please transfer the full amount to the following bank account:\n\n'
    '**Reference:** DUMMY\\-FOO  \n'
    '**Amount:** £23\\.00  \n'
    '**Account name:** Party Committee  \n'
    '**Sort code:** 01\\-23\\-45  \n'
    '**Account number:** 01234567'
)
INTERNATIONAL_EMAIL = (
    '\n\nPaying from outside the UK?\n\n'
    '**Reference:** DUMMY\\-FOO  \n'
    '**Account name:** Party Committee  \n'
    '**IBAN:** GB33 BUKB 2020 1555 5555 55  \n'
    '**SWIFT/BIC:** BUKBGB22\n\n'
)


@pytest.mark.django_db
def test_email(provider, payment):
    assert provider.order_pending_mail_render(payment.order, payment) == EMAIL
    provider.settings.set('bank_details', LazyI18nString({'en': 'Thank you'}))
    assert provider.order_pending_mail_render(payment.order, payment) == EMAIL + '  \nThank you'


@pytest.mark.django_db
def test_email_with_international_details(provider, payment, international):
    assert provider.order_pending_mail_render(payment.order, payment) == EMAIL + INTERNATIONAL_EMAIL
    provider.settings.set('bank_details', LazyI18nString({'en': 'Thank you'}))
    assert provider.order_pending_mail_render(payment.order, payment) == EMAIL + INTERNATIONAL_EMAIL + 'Thank you'


@pytest.mark.django_db
@pytest.mark.parametrize('key,label,value', [
    ('bank_details_uk_bank', 'Bank', 'Example Bank'),
    ('bank_details_uk_bank_address', 'Bank address', '1 High Street, London'),
])
def test_optional_international_details(provider, payment, international, key, label, value):
    provider.settings.set(key, value)
    for html in (render_payment_form(provider, payment), render_order_page(provider, payment)):
        assert value not in str(bank_details_in(html)[0])
        assert bank_details_in(html)[1] == INTERNATIONAL + [(f'{label}:', value)]
    email = provider.order_pending_mail_render(payment.order, payment)
    assert email == EMAIL + INTERNATIONAL_EMAIL.rstrip() + f'  \n**{label}:** {value}\n\n'


@pytest.mark.django_db
@pytest.mark.parametrize('account_type', ['sepa', 'other'])
def test_uk_details_only_for_uk_accounts(provider, payment, international, account_type):
    provider.settings.set('bank_details_type', account_type)
    for text in (
        render_payment_form(provider, payment), render_order_page(provider, payment),
        provider.order_pending_mail_render(payment.order, payment),
    ):
        assert 'Party Committee' not in text
        assert 'Paying from outside the UK?' not in text


@pytest.mark.django_db
@pytest.mark.parametrize('missing', ['iban', 'bic'])
def test_international_details_need_iban_and_bic(provider, payment, international, missing):
    provider.settings.set(f'bank_details_uk_{missing}', '')
    for text in (
        render_payment_form(provider, payment), render_order_page(provider, payment),
        provider.order_pending_mail_render(payment.order, payment),
    ):
        assert 'Party Committee' in text
        assert 'Paying from outside the UK?' not in text


@pytest.mark.django_db
@pytest.mark.parametrize('missing', ['name', 'sort_code', 'account_number'])
def test_settings_require_all_uk_details(provider, missing):
    data = {
        'payment_banktransfer_bank_details_type': 'uk',
        'payment_banktransfer_bank_details_uk_name': 'Party Committee',
        'payment_banktransfer_bank_details_uk_sort_code': '012345',
        'payment_banktransfer_bank_details_uk_account_number': '01234567',
    }
    assert provider.settings_form_clean(data) == data

    del data[f'payment_banktransfer_bank_details_uk_{missing}']
    with pytest.raises(ValidationError) as e:
        provider.settings_form_clean(data)
    assert list(e.value.message_dict) == [f'payment_banktransfer_bank_details_uk_{missing}']


@pytest.mark.django_db
@pytest.mark.parametrize('iban,bic,error', [
    ('', '', None),
    ('GB33BUKB20201555555555', 'BUKBGB22', None),
    ('GB33BUKB20201555555555', '', 'bic'),
    ('', 'BUKBGB22', 'iban'),
])
def test_settings_require_iban_and_bic_together(provider, iban, bic, error):
    data = {
        'payment_banktransfer_bank_details_type': 'uk',
        'payment_banktransfer_bank_details_uk_name': 'Party Committee',
        'payment_banktransfer_bank_details_uk_sort_code': '012345',
        'payment_banktransfer_bank_details_uk_account_number': '01234567',
        'payment_banktransfer_bank_details_uk_iban': iban,
        'payment_banktransfer_bank_details_uk_bic': bic,
    }
    if error is None:
        assert provider.settings_form_clean(data) == data
    else:
        with pytest.raises(ValidationError) as e:
            provider.settings_form_clean(data)
        assert e.value.message_dict == {
            f'payment_banktransfer_bank_details_uk_{error}': [
                'Enter both an IBAN and a SWIFT/BIC, or leave both empty.'
            ]
        }
