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
from django.utils.translation import gettext as _
from django_scopes import scope
from i18nfield.strings import LazyI18nString

from pretix.base.models import Event, Order, Organizer
from pretix.plugins.banktransfer.payment import BankTransfer


def save_bank_details(provider, **details):
    for name, value in details.items():
        provider.settings.set(f'bank_details_{name}', value)


def save_sepa_details(provider):
    save_bank_details(
        provider, sepa_name='Party GmbH', sepa_iban='DE27520521540534534466', sepa_bic='HELADEF1MEG',
        sepa_bank='Sparkasse'
    )


def save_extra_text(provider, text):
    provider.settings.set('bank_details', LazyI18nString({'en': text}))


@pytest.fixture
def event():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    with scope(organizer=organizer):
        yield Event.objects.create(
            organizer=organizer, name='Dummy', slug='dummy', currency='GBP',
            date_from=now(), plugins='pretix.plugins.banktransfer'
        )


@pytest.fixture
def provider(event):
    provider = BankTransfer(event)
    save_bank_details(
        provider, type='uk', uk_name='Party Committee', uk_sort_code='012345', uk_account_number='01234567'
    )
    save_extra_text(provider, '')
    return provider


@pytest.fixture
def payment(event):
    order = Order.objects.create(
        code='FOO', event=event, email='dummy@dummy.test', status=Order.STATUS_PENDING,
        datetime=now(), expires=now() + timedelta(days=10), total=23, locale='en',
        sales_channel=event.organizer.sales_channels.get(identifier='web'),
    )
    return order.payments.create(provider='banktransfer', amount=Decimal('23.00'), state='created')


def render_payment_form(provider, payment):
    return provider.payment_form_render(RequestFactory().get('/'), order=payment.order)


def render_order_page(provider, payment):
    return provider.payment_pending_render(RequestFactory().get('/'), payment)


def render_email(provider, payment):
    return provider.order_pending_mail_render(payment.order, payment)


def render_all(provider, payment):
    return [render_payment_form(provider, payment), render_order_page(provider, payment), render_email(provider, payment)]


def labels_and_values_in(description_list):
    return {
        label.text.strip(): label.find_next_sibling('dd').text.strip()
        for label in description_list.select('dt')
    }


def main_details_in(html):
    return labels_and_values_in(BeautifulSoup(html, 'lxml').select_one(':not(details) > dl'))


def international_details_in(html):
    section = BeautifulSoup(html, 'lxml').select_one('details')
    assert section.select_one('summary').text.strip() == 'Paying from outside the UK?'
    return labels_and_values_in(section.select_one('dl'))


@pytest.mark.django_db
@pytest.mark.parametrize('account_type', ['uk', 'sepa', 'other'])
def test_no_bank_details_before_ordering(provider, account_type):
    save_bank_details(provider, type=account_type)
    save_sepa_details(provider)
    save_extra_text(provider, 'Thank you')
    request = RequestFactory().get('/')

    for html in (provider.payment_form_render(request), provider.checkout_confirm_render(request)):
        page_text = BeautifulSoup(html, 'lxml').text.strip()
        assert page_text == _('You will see the bank details after you place your order.')


@pytest.mark.django_db
def test_paying_for_existing_order(client, provider, payment, event):
    provider.settings.set('_enabled', True)
    event.live = True
    event.save()
    order = payment.order

    response = client.get(f'/dummy/dummy/order/{order.code}/{order.secret}/pay/{payment.pk}/')

    assert response.status_code == 200
    assert '01-23-45' in response.content.decode()


@pytest.mark.django_db
def test_payment_form(provider, payment):
    assert main_details_in(render_payment_form(provider, payment)) == {
        _('Reference code (important):'): 'DUMMY-FOO',
        _('Account name') + ':': 'Party Committee',
        _('Sort code') + ':': '01-23-45',
        _('Account number') + ':': '01234567',
    }


@pytest.mark.django_db
def test_order_page(provider, payment):
    assert main_details_in(render_order_page(provider, payment)) == {
        _('Reference code (important):'): 'DUMMY-FOO',
        _('Amount:'): '£23.00',
        _('Account name') + ':': 'Party Committee',
        _('Sort code') + ':': '01-23-45',
        _('Account number') + ':': '01234567',
    }


@pytest.mark.django_db
def test_email(provider, payment):
    assert render_email(provider, payment) == (
        'Please transfer the full amount to the following bank account:\n\n'
        '**Reference:** DUMMY\\-FOO  \n'
        '**Amount:** £23\\.00  \n'
        '**Account name:** Party Committee  \n'
        '**Sort code:** 01\\-23\\-45  \n'
        '**Account number:** 01234567'
    )


@pytest.mark.django_db
def test_extra_text(provider, payment):
    save_extra_text(provider, 'Thank you')

    assert 'Thank you' in render_payment_form(provider, payment)
    assert 'Thank you' in render_order_page(provider, payment)
    assert render_email(provider, payment).endswith('**Account number:** 01234567  \nThank you')


@pytest.mark.django_db
@pytest.mark.parametrize('render_page', [render_payment_form, render_order_page])
def test_international_details_on_pages(provider, payment, render_page):
    save_bank_details(provider, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22')

    assert international_details_in(render_page(provider, payment)) == {
        _('Reference code (important):'): 'DUMMY-FOO',
        _('Account name') + ':': 'Party Committee',
        _('IBAN') + ':': 'GB33 BUKB 2020 1555 5555 55',
        _('SWIFT/BIC') + ':': 'BUKBGB22',
    }


@pytest.mark.django_db
def test_international_details_in_email(provider, payment):
    save_bank_details(provider, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22')
    save_extra_text(provider, 'Thank you')

    assert render_email(provider, payment) == (
        'Please transfer the full amount to the following bank account:\n\n'
        '**Reference:** DUMMY\\-FOO  \n'
        '**Amount:** £23\\.00  \n'
        '**Account name:** Party Committee  \n'
        '**Sort code:** 01\\-23\\-45  \n'
        '**Account number:** 01234567\n\n'
        'Paying from outside the UK?\n\n'
        '**Reference:** DUMMY\\-FOO  \n'
        '**Account name:** Party Committee  \n'
        '**IBAN:** GB33 BUKB 2020 1555 5555 55  \n'
        '**SWIFT/BIC:** BUKBGB22\n\n'
        'Thank you'
    )


@pytest.mark.django_db
def test_name_of_bank(provider, payment):
    save_bank_details(provider, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22', uk_bank='Example Bank')

    details = international_details_in(render_order_page(provider, payment))
    assert details['Bank:'] == 'Example Bank'
    assert 'Bank address:' not in details
    assert render_email(provider, payment).endswith('**SWIFT/BIC:** BUKBGB22  \n**Bank:** Example Bank\n\n')


@pytest.mark.django_db
def test_address_of_bank(provider, payment):
    save_bank_details(provider, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22', uk_bank_address='1 High Street')

    details = international_details_in(render_order_page(provider, payment))
    assert details['Bank address:'] == '1 High Street'
    assert 'Bank:' not in details
    assert render_email(provider, payment).endswith('**SWIFT/BIC:** BUKBGB22  \n**Bank address:** 1 High Street\n\n')


@pytest.mark.django_db
@pytest.mark.parametrize('saved_detail', [{'uk_iban': 'GB33BUKB20201555555555'}, {'uk_bic': 'BUKBGB22'}])
def test_no_international_details_without_both_iban_and_bic(provider, payment, saved_detail):
    save_bank_details(provider, **saved_detail)

    for text in render_all(provider, payment):
        assert 'Party Committee' in text
        assert 'Paying from outside the UK?' not in text


@pytest.mark.django_db
def test_payment_form_before_reference_is_known(provider, payment, event):
    # The reference is the invoice number, but the order has no invoice until it is paid.
    provider.settings.set('include_invoice_number', True)
    provider.settings.set('invoice_immediately', True)
    event.settings.invoice_generate = 'paid'
    save_bank_details(provider, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22')
    save_extra_text(provider, 'Thank you')

    html = render_payment_form(provider, payment)
    assert main_details_in(html) == {
        _('Account name') + ':': 'Party Committee',
        _('Sort code') + ':': '01-23-45',
        _('Account number') + ':': '01234567',
    }
    assert international_details_in(html) == {
        _('Account name') + ':': 'Party Committee',
        _('IBAN') + ':': 'GB33 BUKB 2020 1555 5555 55',
        _('SWIFT/BIC') + ':': 'BUKBGB22',
    }


@pytest.mark.django_db
@pytest.mark.parametrize('other_type', ['sepa', 'other'])
def test_no_uk_details_after_changing_account_type(provider, payment, other_type):
    save_bank_details(provider, type=other_type, uk_iban='GB33BUKB20201555555555', uk_bic='BUKBGB22')
    save_sepa_details(provider)

    for text in render_all(provider, payment):
        assert 'Party Committee' not in text
        assert 'Paying from outside the UK?' not in text


@pytest.mark.django_db
def test_sepa_details_of_existing_order(provider, payment):
    save_bank_details(provider, type='sepa')
    save_sepa_details(provider)

    for html in (render_payment_form(provider, payment), render_order_page(provider, payment)):
        assert main_details_in(html)[_('IBAN') + ':'] == 'DE27 5205 2154 0534 5344 66'


@pytest.mark.django_db
def test_text_box_details_of_existing_order(provider, payment):
    save_bank_details(provider, type='other')
    save_extra_text(provider, 'Our account number is 7654321')

    for html in (render_payment_form(provider, payment), render_order_page(provider, payment)):
        assert 'Our account number is 7654321' in html


@pytest.mark.django_db
def test_no_sepa_details_after_changing_to_uk_account(provider, payment):
    save_sepa_details(provider)

    for text in render_all(provider, payment):
        assert 'Party GmbH' not in text
        assert 'HELADEF1MEG' not in text


def settings_form_data(**details):
    details = {
        'type': 'uk', 'uk_name': 'Party Committee', 'uk_sort_code': '012345', 'uk_account_number': '01234567',
        'uk_iban': '', 'uk_bic': '', **details
    }
    return {f'payment_banktransfer_bank_details_{name}': value for name, value in details.items()}


@pytest.mark.django_db
@pytest.mark.parametrize('international_details', [
    {},
    {'uk_iban': 'GB33BUKB20201555555555', 'uk_bic': 'BUKBGB22'},
])
def test_valid_settings(provider, international_details):
    data = settings_form_data(**international_details)

    assert provider.settings_form_clean(data) == data


@pytest.mark.django_db
@pytest.mark.parametrize('empty_field', ['uk_name', 'uk_sort_code', 'uk_account_number'])
def test_settings_with_required_field_empty(provider, empty_field):
    with pytest.raises(ValidationError) as error:
        provider.settings_form_clean(settings_form_data(**{empty_field: ''}))

    assert error.value.message_dict == {
        f'payment_banktransfer_bank_details_{empty_field}': ['Please fill out your bank account details.']
    }


@pytest.mark.django_db
@pytest.mark.parametrize('filled_field,value,empty_field', [
    ('uk_iban', 'GB33BUKB20201555555555', 'uk_bic'),
    ('uk_bic', 'BUKBGB22', 'uk_iban'),
])
def test_settings_with_only_one_of_iban_and_bic(provider, filled_field, value, empty_field):
    with pytest.raises(ValidationError) as error:
        provider.settings_form_clean(settings_form_data(**{filled_field: value}))

    assert error.value.message_dict == {
        f'payment_banktransfer_bank_details_{empty_field}': [
            'Enter both an IBAN and a SWIFT/BIC, or leave both empty.'
        ]
    }
