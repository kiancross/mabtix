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
import pytest
from django.core.exceptions import ValidationError

from pretix.plugins.banktransfer.forms import AccountNumberField, SortCodeField
from pretix.plugins.banktransfer.templatetags.sortcodeformat import (
    sortcodeformat,
)


@pytest.mark.parametrize("value", ['012345', '01-23-45', '01 23 45', '01–23–45'])
def test_sort_code(value):
    assert SortCodeField().clean(value) == '012345'


@pytest.mark.parametrize("value", ['12345', '1234567', '12345a'])
def test_invalid_sort_code(value):
    with pytest.raises(ValidationError, match='6-digit'):
        SortCodeField().clean(value)


def test_account_number():
    assert AccountNumberField().clean('0123 4567') == '01234567'


@pytest.mark.parametrize("value", ['1234567', '123456789', '1234567a'])
def test_invalid_account_number(value):
    with pytest.raises(ValidationError, match='8-digit'):
        AccountNumberField().clean(value)


def test_format_sort_code():
    assert sortcodeformat('012345') == '01-23-45'
    assert sortcodeformat(123456) == '12-34-56'
    assert sortcodeformat(None) == ''
