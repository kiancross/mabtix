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
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.utils.timezone import now
from django_scopes import scope
from freezegun import freeze_time

from pretix.base.models import (
    Event, Item, Order, OrderPayment, OrderPosition, Organizer, Team, User,
)
from pretix.base.services.orders import expire_orders, send_expiry_warnings
from pretix.plugins.banktransfer.models import BankImportJob
from pretix.plugins.banktransfer.payment import BankTransfer
from pretix.plugins.banktransfer.tasks import process_banktransfers

LONDON_TIMEZONE = ZoneInfo('Europe/London')

SUNDAY = date(2027, 1, 10)
END_OF_SUNDAY = datetime(2027, 1, 10, 23, 59, 59, tzinfo=LONDON_TIMEZONE)

MONDAY = date(2027, 1, 11)
MONDAY_EVENING = datetime(2027, 1, 11, 20, 0, tzinfo=LONDON_TIMEZONE)

EVENT_IMPORT_PAGE = '/control/event/dummy/dummy/banktransfer/import/'
ORGANIZER_IMPORT_PAGE = '/control/organizer/dummy/banktransfer/import/'


@pytest.fixture
def event():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    with scope(organizer=organizer):
        event = Event.objects.create(
            organizer=organizer, name='Dummy', slug='dummy', currency='GBP', live=True,
            date_from=MONDAY_EVENING + timedelta(days=150), plugins='pretix.plugins.banktransfer'
        )
        organizer.settings.region = 'GB'
        event.settings.timezone = 'Europe/London'
        event.settings.payment_banktransfer_wait_for_import = True
        event.settings.mail_hours_order_expire_warning = 24
        yield event


@pytest.fixture
def staff_client(event, client):
    user = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    team = Team.objects.create(organizer=event.organizer, all_events=True, all_event_permissions=True)
    team.members.add(user)
    client.force_login(user)
    return client


def place_order(event, order_date, provider='banktransfer'):
    order = Order(
        code='FOO', event=event, email='dummy@dummy.test', status=Order.STATUS_PENDING, datetime=order_date, total=23,
        locale='en', sales_channel=event.organizer.sales_channels.get(identifier='web'),
    )
    order.set_expires(now_dt=order_date)
    order.save()
    ticket = Item.objects.create(event=event, name='Ticket', default_price=23)
    OrderPosition.objects.create(order=order, item=ticket, price=23)
    order.payments.create(provider=provider, amount=23, state=OrderPayment.PAYMENT_STATE_CREATED)
    return order


def import_statement(event, end_date, for_organizer=False, currency='GBP', order_paid_at=None):
    job = BankImportJob.objects.create(
        event=None if for_organizer else event, organizer=event.organizer, currency=currency
    )

    # Money in and money out on the end date, neither of which is for an order.
    transactions = [
        {'payer': 'Alice', 'reference': 'Gift', 'date': end_date.strftime('%d/%m/%Y'), 'amount': amount}
        for amount in ('5.00', '-5.00')
    ]

    has_customer_paid = order_paid_at is not None and order_paid_at < now()

    if has_customer_paid:
        transactions.append({
            'payer': 'Alice', 'reference': 'DUMMY-FOO', 'date': order_paid_at.strftime('%d/%m/%Y'), 'amount': '23.00'
        })

    process_banktransfers(job.pk, transactions)


def payments_synced_up_to(event):
    return BankTransfer(event).payments_synced_up_to


@pytest.mark.django_db
@pytest.mark.parametrize('for_organizer', [False, True])
def test_payments_are_synced_after_review_period(event, for_organizer):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY, for_organizer=for_organizer)

        clock.move_to(MONDAY_EVENING + timedelta(minutes=119))
        assert payments_synced_up_to(event) is None

        clock.move_to(MONDAY_EVENING + timedelta(minutes=120))
        assert payments_synced_up_to(event) == END_OF_SUNDAY


@pytest.mark.django_db
def test_repeated_import_does_not_restart_review_period(event):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY)

        clock.move_to(MONDAY_EVENING + timedelta(hours=1))
        import_statement(event, MONDAY)

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        assert payments_synced_up_to(event) == END_OF_SUNDAY


@pytest.mark.django_db
def test_older_import_does_not_replace_newer_one(event):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY)
        import_statement(event, MONDAY - timedelta(days=3))

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        assert payments_synced_up_to(event) == END_OF_SUNDAY


@pytest.mark.django_db
def test_future_dates_are_ignored(event):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY)
        import_statement(event, MONDAY + timedelta(weeks=4))

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        assert payments_synced_up_to(event) == END_OF_SUNDAY


@pytest.mark.django_db
def test_organizer_import_in_another_currency_is_ignored(event):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY, for_organizer=True, currency='EUR')

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        assert payments_synced_up_to(event) is None


@pytest.mark.django_db
def test_failed_import_is_ignored(event):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY)
        BankImportJob.objects.update(state=BankImportJob.STATE_ERROR)

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        assert payments_synced_up_to(event) is None


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_payments_are_synced_up_to_now_if_not_waiting_for_import(event):
    event.settings.payment_banktransfer_wait_for_import = False
    assert payments_synced_up_to(event) == now()


def set_payment_terms(event, minutes_to_pay=0, days_to_pay=0, expiry_delay_days=0, only_weekdays=True):
    event.settings.payment_term_mode = 'minutes' if minutes_to_pay else 'days'
    event.settings.payment_term_minutes = minutes_to_pay
    event.settings.payment_term_days = days_to_pay
    event.settings.payment_term_expire_delay_days = expiry_delay_days
    event.settings.payment_term_weekdays = only_weekdays


def simulate_two_weeks_after(order, order_paid_at=None):
    """
    Staff import a statement at noon on weekdays, and the periodic tasks run every hour. An import at noon syncs
    payments up to the end of the day before, once its review period ends at 14:00.
    """
    with freeze_time(order.datetime) as clock:
        for _ in range(14 * 24):
            clock.tick(timedelta(hours=1))
            local_time = now().astimezone(LONDON_TIMEZONE)
            is_weekday_noon = local_time.weekday() < 5 and local_time.hour == 12

            if is_weekday_noon:
                import_statement(order.event, local_time.date(), order_paid_at=order_paid_at)

            send_expiry_warnings(None)
            expire_orders(None)


def parse_time(text):
    return datetime.strptime(f'2027 Jan {text}', '%Y %b %a %d %H:%M').replace(tzinfo=LONDON_TIMEZONE)


def format_time(date):
    return date.astimezone(LONDON_TIMEZONE).strftime('%a %d %H:%M')


def time_of_log_entry(order, action_type):
    log_entry = order.all_logentries().filter(action_type=action_type).first()
    return format_time(log_entry.datetime) if log_entry else None


def payment_due_at(order):
    return format_time(order.expires)


def reminder_sent_at(order):
    return time_of_log_entry(order, 'pretix.event.order.email.expire_warning_sent')


def expiry_due_at(order):
    return format_time(order.payment_term_expire_date)


def expired_at(order):
    return time_of_log_entry(order, 'pretix.event.order.expired')


@pytest.mark.django_db
def test_thirty_minutes_to_pay(event):
    set_payment_terms(event, minutes_to_pay=30)
    order = place_order(event, parse_time('Mon 11 20:00'))
    simulate_two_weeks_after(order)

    assert payment_due_at(order) == 'Mon 11 20:30'
    assert reminder_sent_at(order) is None

    assert expiry_due_at(order) == 'Mon 11 20:30'
    assert expired_at(order) == 'Tue 12 14:00'


@pytest.mark.django_db
def test_thirty_minutes_to_pay_with_expiry_delay(event):
    set_payment_terms(event, minutes_to_pay=30, expiry_delay_days=2)
    order = place_order(event, parse_time('Mon 11 20:00'))
    simulate_two_weeks_after(order)

    assert payment_due_at(order) == 'Mon 11 20:30'
    assert reminder_sent_at(order) is None

    assert expiry_due_at(order) == 'Wed 13 23:59'
    assert expired_at(order) == 'Thu 14 14:00'


@pytest.mark.django_db
def test_two_days_to_pay(event):
    set_payment_terms(event, days_to_pay=2)
    order = place_order(event, parse_time('Mon 11 20:00'))
    simulate_two_weeks_after(order)

    assert payment_due_at(order) == 'Wed 13 23:59'
    assert reminder_sent_at(order) == 'Wed 13 14:00'

    assert expiry_due_at(order) == 'Wed 13 23:59'
    assert expired_at(order) == 'Thu 14 14:00'


@pytest.mark.django_db
def test_two_days_to_pay_with_expiry_delay(event):
    set_payment_terms(event, days_to_pay=2, expiry_delay_days=5)
    order = place_order(event, parse_time('Mon 11 20:00'))
    simulate_two_weeks_after(order)

    assert payment_due_at(order) == 'Wed 13 23:59'
    assert reminder_sent_at(order) == 'Wed 13 14:00'

    assert expiry_due_at(order) == 'Mon 18 23:59'
    assert expired_at(order) == 'Tue 19 14:00'


@pytest.mark.django_db
def test_order_due_to_expire_at_weekend(event):
    set_payment_terms(event, minutes_to_pay=30, expiry_delay_days=2, only_weekdays=False)
    order = place_order(event, parse_time('Fri 15 20:00'))
    simulate_two_weeks_after(order)

    assert expiry_due_at(order) == 'Sun 17 23:59'
    assert expired_at(order) == 'Mon 18 14:00'


@pytest.mark.django_db
def test_order_only_due_to_expire_on_weekdays(event):
    set_payment_terms(event, minutes_to_pay=30, expiry_delay_days=2, only_weekdays=True)
    order = place_order(event, parse_time('Fri 15 20:00'))
    simulate_two_weeks_after(order)

    assert expiry_due_at(order) == 'Mon 18 23:59'
    assert expired_at(order) == 'Tue 19 14:00'


@pytest.mark.django_db
@pytest.mark.parametrize('ordered_at', ['Mon 11 20:00', 'Fri 15 20:00'])
@pytest.mark.parametrize('minutes_to_pay, days_to_pay', [(30, 0), (0, 2)])
@pytest.mark.parametrize('expiry_delay_days', [0, 2, 5])
@pytest.mark.parametrize('only_weekdays', [True, False])
def test_order_never_expires_if_customer_pays_in_time(
    event, ordered_at, minutes_to_pay, days_to_pay, expiry_delay_days, only_weekdays
):
    set_payment_terms(event, minutes_to_pay, days_to_pay, expiry_delay_days, only_weekdays)
    order = place_order(event, parse_time(ordered_at))

    # The customer pays at the last moment before the order is due to expire.
    simulate_two_weeks_after(order, order_paid_at=order.payment_term_expire_date)

    order.refresh_from_db()
    assert expired_at(order) is None
    assert order.status == Order.STATUS_PAID


def open_page(client, path):
    return client.get(path).content.decode()


def open_order_page(client, order):
    return open_page(client, f'/dummy/dummy/order/{order.code}/{order.secret}/')


@pytest.mark.django_db
def test_order_page_shows_when_payments_were_last_checked(event, client):
    with freeze_time(MONDAY_EVENING) as clock:
        order = place_order(event, MONDAY_EVENING - timedelta(hours=1))
        assert 'We last checked for payments' not in open_order_page(client, order)

        import_statement(event, MONDAY)
        clock.tick(timedelta(minutes=10))
        assert "11 Jan 2027, 20:00</time>. If you've paid recently" in open_order_page(client, order)


@pytest.mark.django_db
def test_last_check_is_hidden_for_15_minutes_after_ordering(event, client):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, MONDAY)
        order = place_order(event, MONDAY_EVENING)

        clock.move_to(MONDAY_EVENING + timedelta(minutes=14))
        assert 'We last checked for payments' not in open_order_page(client, order)

        clock.move_to(MONDAY_EVENING + timedelta(minutes=15))
        assert 'We last checked for payments' in open_order_page(client, order)


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_last_check_is_hidden_for_other_payment_methods(event, client):
    order = place_order(event, MONDAY_EVENING - timedelta(hours=1), provider='manual')
    import_statement(event, MONDAY)
    assert 'We last checked for payments' not in open_order_page(client, order)


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_last_check_is_hidden_for_paid_orders(event, client):
    order = place_order(event, MONDAY_EVENING - timedelta(hours=1))
    order.status = Order.STATUS_PAID
    order.save()
    import_statement(event, MONDAY)
    assert 'We last checked for payments' not in open_order_page(client, order)


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_last_check_is_hidden_if_not_waiting_for_import(event, client):
    event.settings.payment_banktransfer_wait_for_import = False
    order = place_order(event, MONDAY_EVENING - timedelta(hours=1))
    import_statement(event, MONDAY)
    assert 'We last checked for payments' not in open_order_page(client, order)


@pytest.mark.django_db
def test_import_page_shows_the_date_payments_are_synced_up_to(event, staff_client):
    with freeze_time(MONDAY_EVENING) as clock:
        assert 'Payments are synced up to' not in open_page(staff_client, EVENT_IMPORT_PAGE)

        import_statement(event, MONDAY)
        clock.tick(timedelta(hours=2))
        assert 'Payments are synced up to 2027-01-10' in open_page(staff_client, EVENT_IMPORT_PAGE)


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_import_page_hides_the_date_if_not_waiting_for_import(event, staff_client):
    event.settings.payment_banktransfer_wait_for_import = False
    assert 'Payments are synced up to' not in open_page(staff_client, EVENT_IMPORT_PAGE)


@pytest.mark.django_db
@pytest.mark.parametrize('for_organizer, import_page', [
    (False, EVENT_IMPORT_PAGE),
    (True, ORGANIZER_IMPORT_PAGE),
])
def test_import_page_asks_staff_to_match_recent_payments(event, staff_client, for_organizer, import_page):
    with freeze_time(MONDAY_EVENING) as clock:
        import_statement(event, SUNDAY, for_organizer=for_organizer)
        clock.tick(timedelta(minutes=30))
        import_statement(event, MONDAY, for_organizer=for_organizer)
        page = open_page(staff_client, import_page)
        assert "2 payments from customers aren't matched" in page
        assert '22:00; after this time' in page

        clock.move_to(MONDAY_EVENING + timedelta(hours=2))
        page = open_page(staff_client, import_page)
        assert "1 payment from a customer isn't matched" in page
        assert '22:30; after this time' in page

        clock.move_to(MONDAY_EVENING + timedelta(hours=2, minutes=30))
        assert 'matched to an order' not in open_page(staff_client, import_page)


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_confirmation_page_only_counts_payments_from_its_import(event, staff_client):
    import_statement(event, SUNDAY)
    import_statement(event, MONDAY)
    last_import = BankImportJob.objects.last()
    page = open_page(staff_client, f'/control/event/dummy/dummy/banktransfer/job/{last_import.pk}/')
    assert "1 payment from a customer isn't matched" in page


@pytest.mark.django_db
@freeze_time(MONDAY_EVENING)
def test_staff_are_not_asked_to_match_payments_if_not_waiting_for_import(event, staff_client):
    event.settings.payment_banktransfer_wait_for_import = False
    import_statement(event, MONDAY)
    assert 'matched to an order' not in open_page(staff_client, EVENT_IMPORT_PAGE)
