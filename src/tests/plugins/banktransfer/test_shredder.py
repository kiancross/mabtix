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

import pytest
from django.utils.timezone import now
from django_scopes import scope

from pretix.base.models import Event, Order, Organizer
from pretix.plugins.banktransfer.models import (
    BankImportJob, BankTransaction, RefundExport,
)


@pytest.fixture
def organizer():
    organizer = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    with scope(organizer=organizer):
        yield organizer


@pytest.fixture
def event(organizer):
    return Event.objects.create(
        organizer=organizer, name='Party', slug='party', date_from=now(), plugins='pretix.plugins.banktransfer'
    )


@pytest.fixture
def other_event(organizer):
    return Event.objects.create(
        organizer=organizer, name='Concert', slug='concert', date_from=now(), plugins='pretix.plugins.banktransfer'
    )


@pytest.fixture
def import_job(organizer):
    return BankImportJob.objects.create(organizer=organizer)


def create_order(event, code):
    return Order.objects.create(
        code=code, event=event, email='admin@localhost', datetime=now(),
        expires=now() + timedelta(days=10), total=23,
        sales_channel=event.organizer.sales_channels.get(identifier='web'),
    )


def shred_bank_transfer_data(event):
    event.get_data_shredders()['banktransfer'].shred_data()


def import_transaction(import_job, **owner):
    return BankTransaction.objects.create(
        import_job=import_job, payer='Jo Bloggs', reference='PARTY-FOO', iban='DE27520521540534534466',
        bic='HELADEF1MEG', comment='Paid by a parent', amount=23, date='2026-12-01', **owner
    )


def personal_data_of(transaction):
    transaction.refresh_from_db()
    return {
        'payer': transaction.payer,
        'reference': transaction.reference,
        'iban': transaction.iban,
        'bic': transaction.bic,
        'comment': transaction.comment,
    }


@pytest.mark.django_db
def test_shred_transactions(organizer, event, import_job):
    order = create_order(event, code='FOO')
    imported_for_event = import_transaction(import_job, event=event)
    imported_for_organizer = import_transaction(import_job, organizer=organizer, order=order)

    shred_bank_transfer_data(event)

    for transaction in (imported_for_event, imported_for_organizer):
        assert personal_data_of(transaction) == {
            'payer': '',
            'reference': '',
            'iban': '',
            'bic': '',
            'comment': '',
        }


@pytest.mark.django_db
def test_keep_transaction_of_other_event(organizer, event, other_event, import_job):
    other_order = create_order(other_event, code='BAR')
    transaction = import_transaction(import_job, organizer=organizer, order=other_order)
    personal_data_before = personal_data_of(transaction)

    shred_bank_transfer_data(event)

    assert personal_data_of(transaction) == personal_data_before


@pytest.mark.django_db
def test_delete_only_export_files_of_event(event, other_event):
    RefundExport.objects.create(event=event)
    export_of_other_event = RefundExport.objects.create(event=other_event)

    shred_bank_transfer_data(event)

    assert RefundExport.objects.get() == export_of_other_event


@pytest.mark.django_db
def test_remove_rows_of_event_from_export_file_of_organizer(organizer, event, other_event):
    create_order(event, code='PARTY')
    create_order(other_event, code='CONCERT')
    export = RefundExport.objects.create(organizer=organizer, rows=json.dumps([
        {'id': 'PARTY-R-1', 'amount': '1.00'},
        {'id': 'CONCERT-R-1', 'amount': '2.00'},
        {'id': 'CONCERT-R-2, PARTY-R-2', 'amount': '3.00'},
        {'id': 'PARTY-R-3, CONCERT-R-3', 'amount': '4.00'},
    ]))

    shred_bank_transfer_data(event)

    export.refresh_from_db()
    assert export.rows_data == [
        {'id': 'CONCERT-R-1', 'amount': '2.00'},
        {'id': 'CONCERT-R-2, PARTY-R-2', 'amount': '3.00'},
        {'id': 'PARTY-R-3, CONCERT-R-3', 'amount': '4.00'},
    ]


@pytest.mark.django_db
def test_delete_export_file_of_organizer_without_other_rows(organizer, event):
    create_order(event, code='FOO')
    RefundExport.objects.create(organizer=organizer, rows=json.dumps([{'id': 'FOO-R-1', 'amount': '1.00'}]))

    shred_bank_transfer_data(event)

    assert not RefundExport.objects.exists()
