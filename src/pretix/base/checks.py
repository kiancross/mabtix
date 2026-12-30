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
from django.conf import settings
from django.contrib.staticfiles.finders import get_finders
from django.core.checks import Error, Tags, register
from PIL import Image

ICON_SIZE = (512, 512)


def _find_problem(storage, path, is_icon):
    if not storage:
        return 'there is no static file with that path'

    with storage.open(path) as f:
        try:
            picture = Image.open(f, formats=['PNG'])
            picture.load()
        except (OSError, SyntaxError):
            return 'that file is not a PNG picture'

    if is_icon and picture.size != ICON_SIZE:
        width, height = picture.size
        return f'that picture is {width}x{height} pixels instead of 512x512'

    return None


# The tag makes "collectstatic" run this check, so that building an image fails. Without
# the check, every page that shows the picture would fail instead.
@register(Tags.staticfiles)
def check_instance_pictures(app_configs, **kwargs):
    pictures = {
        'instance_logo': settings.PRETIX_INSTANCE_LOGO,
        'instance_icon': settings.PRETIX_INSTANCE_ICON,
    }

    # These are the files that "collectstatic" collects.
    static_files = {path: storage for finder in get_finders() for path, storage in finder.list([])}

    problems = {
        name: _find_problem(static_files.get(path), path, is_icon=name == 'instance_icon')
        for name, path in pictures.items()
        if path
    }

    return [
        Error(f'The setting "{name}" is "{pictures[name]}", but {problem}.', id='pretixbase.E001')
        for name, problem in problems.items()
        if problem
    ]
