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
from typing import List, Tuple

from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from pretix.base.shredder import BaseDataShredder

from .models import BankTransaction, RefundExport


def _order_codes_of(row):
    # A row can combine several refunds, so its ID can be "ABCDE-R-1, FGHJK-R-1".
    return {refund_id.split('-R-')[0] for refund_id in row['id'].split(', ')}


class BankTransferShredder(BaseDataShredder):
    verbose_name = _('Bank transfer data')
    identifier = 'banktransfer'
    tax_relevant = True
    description = _('This will remove names, bank accounts, references, and comments from imported bank '
                    'transactions, and remove this event\'s refunds from refund export files, except rows shared '
                    'with another event. No download will be offered.')

    def generate_files(self) -> List[Tuple[str, str, str]]:
        pass

    def shred_data(self, progress_callback=None):
        # Transactions that were imported for the whole organizer have no event, only an order.
        transactions = BankTransaction.objects.filter(
            Q(event=self.event) | Q(order__event=self.event)
        )
        for transaction in transactions:
            transaction.shred_private_data()
            transaction.comment = ""
            transaction.save()

        RefundExport.objects.filter(event=self.event).delete()

        # Export files for the whole organizer can also have refunds of other events. A row that also holds another
        # event's refund stays, because that event still needs it.
        order_codes = set(self.event.orders.values_list('code', flat=True))
        for export in RefundExport.objects.filter(organizer=self.event.organizer):
            rows = [row for row in export.rows_data if not _order_codes_of(row).issubset(order_codes)]
            if not rows:
                export.delete()
            elif len(rows) != len(export.rows_data):
                export.rows = json.dumps(rows)
                export.save(update_fields=['rows'])
