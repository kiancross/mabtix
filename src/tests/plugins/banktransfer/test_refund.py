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
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils.timezone import now
from django_scopes import scope

from pretix.base.models import (
    Event, Order, OrderPayment, OrderRefund, Organizer, Team, User,
)


@pytest.fixture
def env():
    o = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    event = Event.objects.create(
        organizer=o, name='Dummy', slug='dummy',
        date_from=now(), plugins='pretix.plugins.banktransfer,pretix.plugins.paypal2'
    )
    user = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    t = Team.objects.create(organizer=event.organizer, all_event_permissions=True)
    t.members.add(user)
    t.limit_events.add(event)
    order = Order.objects.create(
        code='1Z3AS', event=event, email='admin@localhost',
        status=Order.STATUS_PAID,
        datetime=now(), expires=now() + timedelta(days=10),
        sales_channel=o.sales_channels.get(identifier="web"),
        total=23
    )
    payment = OrderPayment.objects.create(
        order=order,
        amount=Decimal("23"),
        provider='banktransfer',
        state=OrderPayment.PAYMENT_STATE_CONFIRMED,
        info=json.dumps({
            'payer': "Abc Def",
            'iban': "DE27520521540534534466",
            'bic': "HELADEF1MEG",
        })
    )
    return event, user, payment


@pytest.mark.django_db
def test_perform_refund(client, env):
    event, user, payment = env
    client.login(email='dummy@dummy.dummy', password='dummy')
    with scope(organizer=event.organizer):
        assert not OrderRefund.objects.exists()
    url = "/control/event/dummy/dummy/orders/1Z3AS/refund"
    r = client.post(url, {
        f"refund-{payment.id}": "23.00",
        "start-mode": "full",
        "last_known_refund_id": 0,
        "perform": True,
    })
    assert r.status_code == 302
    with scope(organizer=event.organizer):
        assert OrderRefund.objects.exists()
        refund = OrderRefund.objects.first()
        assert refund.payment == payment
        assert refund.info_data == {
            'payer': "Abc Def",
            'iban': "DE27520521540534534466",
            'bic': "HELADEF1MEG",
        }


@pytest.mark.django_db
def test_cannot_perform_refund_with_invalid_iban(client, env):
    event, user, payment = env
    payment.info_data = {
        'payer': "Abc Def",
        'iban': "DE27520521540534534467",  # invalid IBAN
        'bic': "HELADEF1MEG",
    }
    payment.save()
    assert not payment.payment_provider.payment_refund_supported(payment)

    client.login(email='dummy@dummy.dummy', password='dummy')
    url = "/control/event/dummy/dummy/orders/1Z3AS/refund"
    r = client.post(url, {
        f"refund-{payment.id}": "23.00",
        "start-mode": "full",
        "last_known_refund_id": 0,
        "perform": True,
    })
    assert r.status_code == 200  # no successfull POST
    with scope(organizer=event.organizer):
        assert not OrderRefund.objects.exists()


@pytest.mark.django_db
def test_can_perform_refund_without_valid_bic(client, env):
    event, user, payment = env
    payment.info_data = {
        'payer': "Abc Def",
        'iban': "DE27520521540534534466",
        'bic': "TROLOLOL",
    }
    payment.save()
    assert payment.payment_provider.payment_refund_supported(payment)


@pytest.fixture
def uk_event(env):
    event, _user, _payment = env
    event.currency = 'GBP'
    event.save()
    event.settings.payment_banktransfer_bank_details_type = 'uk'
    return event


def refund_to(client, event, amount_field="newrefund-banktransfer", **details):
    client.login(email='dummy@dummy.dummy', password='dummy')
    return client.post(f"/control/event/{event.organizer.slug}/{event.slug}/orders/1Z3AS/refund", {
        amount_field: "23.00",
        "start-mode": "full",
        "last_known_refund_id": 0,
        "perform": True,
        **{f"refund-banktransfer-{name}": value for name, value in details.items()},
    })


@pytest.mark.django_db
def test_refund_to_sort_code(client, uk_event):
    response = refund_to(
        client, uk_event, payer='Jo Bloggs', sort_code='12-34 56', account_number='0123 4567',
        note='Use the reference PARTY',
    )

    assert response.status_code == 302
    with scope(organizer=uk_event.organizer):
        refund = OrderRefund.objects.get()
        assert refund.state == OrderRefund.REFUND_STATE_CREATED
        assert refund.info_data == {
            'payer': 'Jo Bloggs',
            'sort_code': '123456',
            'account_number': '01234567',
            'note': 'Use the reference PARTY',
        }


@pytest.mark.django_db
def test_refund_to_sort_code_is_logged_without_account_number(client, uk_event):
    refund_to(client, uk_event, payer='Jo Bloggs', sort_code='123456', account_number='01234567')

    with scope(organizer=uk_event.organizer):
        log_entries = Order.objects.get().all_logentries()
        assert log_entries.filter(action_type='pretix.event.order.refund.created').exists()
        for log_entry in log_entries:
            assert '01234567' not in log_entry.data


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["", "refunds/{refund_id}/done"])
def test_page_shows_uk_details_after_account_type_changes(client, uk_event, path):
    refund_to(
        client, uk_event, payer='Jo Bloggs', sort_code='123456', account_number='01234567',
        note='Use the reference PARTY',
    )
    uk_event.settings.payment_banktransfer_bank_details_type = 'sepa'

    with scope(organizer=uk_event.organizer):
        refund_id = OrderRefund.objects.get().pk
    order_url = f"/control/event/{uk_event.organizer.slug}/{uk_event.slug}/orders/1Z3AS/"
    page = client.get(order_url + path.format(refund_id=refund_id)).content.decode()

    assert 'Jo Bloggs' in page
    assert '12-34-56' in page
    assert '01234567' in page
    assert 'Use the reference PARTY' in page
    assert 'data-clipboard-text="23.00"' in page
    assert 'data-clipboard-text="123456"' in page


@pytest.mark.django_db
def test_refund_to_iban_with_uk_account(client, uk_event):
    response = refund_to(client, uk_event, payer='Jo Bloggs', iban='DE27 5205 2154 0534 5344 66')

    assert response.status_code == 302
    with scope(organizer=uk_event.organizer):
        assert OrderRefund.objects.get().info_data == {
            'payer': 'Jo Bloggs',
            'iban': 'DE27520521540534534466',
        }


@pytest.mark.django_db
@pytest.mark.parametrize("details", [
    {},
    {'sort_code': '123456'},
    {'account_number': '01234567'},
    {'account_number': '01234567', 'iban': 'DE27520521540534534466'},
    {'sort_code': '123456', 'account_number': '01234567', 'iban': 'DE27520521540534534466'},
])
def test_refund_needs_either_uk_details_or_iban(client, uk_event, details):
    response = refund_to(client, uk_event, payer='Jo Bloggs', **details)

    assert response.status_code == 200
    assert 'Enter either a sort code and account number, or an IBAN.' in response.content.decode()
    with scope(organizer=uk_event.organizer):
        assert not OrderRefund.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("invalid_detail,error", [
    ({'sort_code': '12345'}, 'Enter a 6-digit sort code.'),
    ({'account_number': '1234567'}, 'Enter an 8-digit account number.'),
    ({'bic': 'HELADEF1MEG'}, 'Enter a BIC only with an IBAN.'),
    ({'note': 'x' * 256}, 'at most 255 characters'),
])
def test_refuse_refund_with_invalid_uk_details(client, uk_event, invalid_detail, error):
    details = {'payer': 'Jo Bloggs', 'sort_code': '123456', 'account_number': '01234567', **invalid_detail}

    response = refund_to(client, uk_event, **details)

    assert response.status_code == 200
    assert error in response.content.decode()
    with scope(organizer=uk_event.organizer):
        assert not OrderRefund.objects.exists()


@pytest.mark.django_db
def test_refuse_bank_details_without_amount(client, uk_event):
    response = refund_to(
        client, uk_event, amount_field="refund-manual", payer='Jo Bloggs', sort_code='123456',
        account_number='01234567',
    )

    assert response.status_code == 200
    page = response.content.decode()
    assert 'Enter the amount to refund by &quot;Bank transfer&quot;' in page
    assert '01234567' in page
    with scope(organizer=uk_event.organizer):
        assert not OrderRefund.objects.exists()


@pytest.mark.django_db
def test_refund_needs_iban_without_uk_account(client, env):
    event, _user, _payment = env
    event.settings.payment_banktransfer_bank_details_type = 'sepa'

    response = refund_to(client, event, payer='Jo Bloggs', sort_code='123456', account_number='01234567')

    assert response.status_code == 200
    page = response.content.decode()
    assert 'This field is required.' in page
    assert 'refund-banktransfer-iban' in page
    assert 'refund-banktransfer-sort_code' not in page
