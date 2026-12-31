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
from django.core import mail as djmail
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import now
from django_scopes import scope

from pretix.base.models import Event, Item, Order, OrderPosition, Organizer
from pretix.base.models.orders import OrderPayment, OrderRefund
from pretix.base.services.invoices import generate_invoice
from pretix.base.services.orders import (
    OrderChangeManager, change_payment_provider, send_expiry_warnings,
)


@pytest.fixture
def event():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy')
    with scope(organizer=organizer):
        yield Event.objects.create(
            organizer=organizer, name='Dummy', slug='dummy', live=True,
            date_from=now() + timedelta(days=30), plugins='tests.testdummy'
        )


@pytest.fixture
def order(event):
    ticket = Item.objects.create(event=event, name='Ticket', default_price=Decimal('23.00'), admission=True)
    order = Order.objects.create(
        event=event, email='dummy@dummy.test', status=Order.STATUS_PENDING, locale='en',
        datetime=now() - timedelta(days=1), expires=now() + timedelta(days=10), total=Decimal('46.00'),
        sales_channel=event.organizer.sales_channels.get(identifier='web'),
    )
    OrderPosition.objects.create(order=order, item=ticket, price=Decimal('23.00'), positionid=1)
    OrderPosition.objects.create(order=order, item=ticket, price=Decimal('23.00'), positionid=2)
    return order


def add_customer_payment(order):
    return order.payments.create(
        provider='testdummy', amount=Decimal('36.00'), state=OrderPayment.PAYMENT_STATE_PENDING
    )


def add_internal_payment(order):
    return order.payments.create(
        provider='testdummy_internal', amount=Decimal('10.00'), state=OrderPayment.PAYMENT_STATE_CONFIRMED
    )


def get_order_url(order):
    return f'/{order.event.organizer.slug}/{order.event.slug}/order/{order.code}/{order.secret}/'


@pytest.mark.django_db
def test_last_customer_payment_is_the_latest(order):
    add_customer_payment(order)
    second_payment = add_customer_payment(order)

    assert order.last_customer_payment == second_payment


@pytest.mark.django_db
def test_last_customer_payment_skips_internal_payments(order):
    customer_payment = add_customer_payment(order)
    add_internal_payment(order)

    assert order.last_customer_payment == customer_payment


@pytest.mark.django_db
def test_no_last_customer_payment_if_all_are_internal(order):
    add_internal_payment(order)

    assert order.last_customer_payment is None


@pytest.mark.django_db
def test_order_page_shows_how_to_complete_customer_payment(order, client, mocker):
    mocker.patch(
        'tests.testdummy.payment.DummyPaymentProvider.payment_pending_render', return_value='Pay at the desk'
    )
    add_customer_payment(order)
    add_internal_payment(order)

    page = client.get(get_order_url(order)).content.decode()

    assert 'Pay at the desk' in page


@pytest.mark.django_db
def test_payment_method_is_fixed_while_customer_payment_is_pending(order, client):
    add_customer_payment(order)
    add_internal_payment(order)

    page = client.get(get_order_url(order) + 'pay/change', follow=True).content.decode()

    assert 'A payment is currently pending for this order.' in page


@pytest.mark.django_db
def test_customer_payment_can_prevent_reminder(event, order):
    # The order expires in 10 days, so it is time for the reminder.
    event.settings.mail_hours_order_expire_warning = 12 * 24
    event.settings.payment_testdummy__prevent_reminder_mail = True
    add_customer_payment(order)
    add_internal_payment(order)

    send_expiry_warnings(sender=event)

    assert djmail.outbox == []


@pytest.mark.django_db
def test_reminders_load_event_once(event, order):
    Order.objects.create(
        event=event, email='dummy@dummy.test', status=Order.STATUS_PENDING, locale='en',
        datetime=now() - timedelta(days=1), expires=now() + timedelta(days=10), total=Decimal('23.00'),
        sales_channel=event.organizer.sales_channels.get(identifier='web'),
    )

    with CaptureQueriesContext(connection) as queries:
        send_expiry_warnings(sender=event)

    event_queries = [query for query in queries if 'FROM "pretixbase_event" ' in query['sql']]
    assert len(event_queries) == 1


@pytest.mark.django_db
@pytest.mark.parametrize('has_new_payment', [False, True])
def test_change_of_payment_method_cancels_customer_payment(event, order, mocker, has_new_payment):
    mocker.patch('tests.testdummy.payment.DummyPaymentProvider.abort_pending_allowed', True)
    customer_payment = add_customer_payment(order)
    add_internal_payment(order)
    new_payment = add_customer_payment(order) if has_new_payment else None

    change_payment_provider(order, event.get_payment_providers()['manual'], new_payment=new_payment)

    customer_payment.refresh_from_db()
    assert customer_payment.state == OrderPayment.PAYMENT_STATE_CANCELED


@pytest.mark.django_db
def test_price_increase_cancels_customer_payment(order, mocker):
    mocker.patch('tests.testdummy.payment.DummyPaymentProvider.abort_pending_allowed', True)
    customer_payment = add_customer_payment(order)
    add_internal_payment(order)

    change = OrderChangeManager(order)
    change.change_price(order.positions.first(), Decimal('30.00'))
    change.commit()

    customer_payment.refresh_from_db()
    assert customer_payment.state == OrderPayment.PAYMENT_STATE_CANCELED


@pytest.mark.django_db
def test_split_order_has_fee_of_customer_payment(event, order):
    event.settings.payment_testdummy__fee_abs = Decimal('1.50')
    add_customer_payment(order)
    add_internal_payment(order)
    last_position = order.positions.last()

    change = OrderChangeManager(order)
    change.split(last_position)
    change.commit()

    last_position.refresh_from_db()
    assert last_position.order.fees.get().value == Decimal('1.50')


@pytest.mark.django_db
def test_invoice_shows_text_of_customer_payment(event, order):
    event.settings.payment_testdummy__invoice_text = 'Pay at the desk'
    add_customer_payment(order)
    add_internal_payment(order)

    invoice = generate_invoice(order)

    assert invoice.payment_provider_text == 'Pay at the desk'


@pytest.mark.django_db
def test_customer_cannot_create_invoice_with_only_internal_payment(event, order, client):
    event.settings.invoice_generate = 'user'
    add_internal_payment(order)

    page = client.get(get_order_url(order)).content.decode()
    client.post(get_order_url(order) + 'invoice')

    assert 'You need to select a payment method' in page
    assert not order.invoices.exists()


@pytest.mark.django_db
def test_order_page_shows_refund_of_customer_payment(order, client):
    order.status = Order.STATUS_PAID
    order.save()
    order.refunds.create(provider='testdummy', amount=Decimal('10.00'), state=OrderRefund.REFUND_STATE_CREATED)

    page = client.get(get_order_url(order)).content.decode()

    assert 'A refund of €10.00 will be sent out to you soon' in page


@pytest.mark.django_db
def test_order_page_hides_refund_of_internal_payment(order, client):
    order.status = Order.STATUS_PAID
    order.save()
    order.refunds.create(
        provider='testdummy_internal', amount=Decimal('10.00'), state=OrderRefund.REFUND_STATE_CREATED
    )

    page = client.get(get_order_url(order)).content.decode()

    assert 'A refund of' not in page
