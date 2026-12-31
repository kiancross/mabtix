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
import re

from django import forms
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _


class DigitsField(forms.CharField):
    def to_python(self, value):
        return re.sub(r'[\s–-]', '', super().to_python(value))


class SortCodeField(DigitsField):
    default_validators = [
        RegexValidator('^[0-9]{6}$', _('Enter a 6-digit sort code.')),
    ]


class AccountNumberField(DigitsField):
    default_validators = [
        RegexValidator('^[0-9]{8}$', _('Enter an 8-digit account number. If it has fewer digits, add zeros at the '
                                       'start.')),
    ]
