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
from django import template

from pretix.base.invoicing.transmission import get_transmission_types

register = template.Library()


@register.filter
def describe_transmission(address, event):
    """
    Describes how an invoice is sent to the address. Omits the type of
    transmission if the customer had no other type to choose.
    """
    if not address:  # The order may not have one.
        return []

    type_row, *detail_rows = address.describe_transmission()
    available_types = [
        t for t in get_transmission_types()
        if t.is_available(event, address.country, address.is_business)
    ]
    is_only_type = [t.identifier for t in available_types] == [address.transmission_type]

    return detail_rows if is_only_type else [type_row, *detail_rows]
