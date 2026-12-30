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

from django.conf import settings
from django.http import HttpResponse
from django.templatetags.static import static
from django.views.decorators.cache import cache_page


@cache_page(3600)
def webmanifest(request):
    if settings.PRETIX_INSTANCE_ICON:
        icons = {'512x512': settings.PRETIX_INSTANCE_ICON}
    else:
        icons = {size: f'pretixbase/img/icons/android-chrome-{size}.png' for size in ('192x192', '512x512')}

    return HttpResponse(
        """{
    "name": "",
    "short_name": "",
    "icons": %s,
    "theme_color": "#3b1c4a",
    "background_color": "#3b1c4a",
    "display": "standalone"
}""" % json.dumps([
            {'src': static(path), 'sizes': size, 'type': 'image/png'} for size, path in icons.items()
        ]), content_type='text/json'
    )
