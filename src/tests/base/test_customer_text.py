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
from pathlib import Path

from babel.messages.pofile import read_po

import pretix

LOCALE_DIR = Path(pretix.__file__).parent / 'locale'


def texts_in(path):
    with path.open() as f:
        # Skip the plural rule, which babel can't parse in `django.pot`.
        lines = [line for line in f if 'Plural-Forms' not in line]

    return {(message.context, message.id) for message in read_po(lines) if message.id}


def test_replaced_text_exists_in_pretix():
    replaced = texts_in(LOCALE_DIR / 'en/LC_MESSAGES/django.po')
    original = texts_in(LOCALE_DIR / 'django.pot')

    assert replaced
    assert replaced <= original, 'mabtix replaces text that pretix does not have'
