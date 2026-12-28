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
from io import BytesIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image

from pretix.helpers.thumb import get_sizes, get_thumbnail, resize_image


def test_no_resize():
    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "100x100")
    width, height = img.size
    assert width == 40
    assert height == 20

    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "100x100^")
    width, height = img.size
    assert width == 40
    assert height == 20


def test_resize():
    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "10x10")
    width, height = img.size
    assert width == 10
    assert height == 5

    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "100x10")
    width, height = img.size
    assert width == 20
    assert height == 10

    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "10x100")
    width, height = img.size
    assert width == 10
    assert height == 5


def test_crop():
    img = Image.new('RGB', (40, 20))
    img = resize_image(img, "10x10^")
    width, height = img.size
    assert width == 10
    assert height == 10


def test_exactsize():
    img = Image.new('RGB', (6912, 3456))
    img = resize_image(img, "600_x5000")
    width, height = img.size
    assert width == 600
    assert height == 300

    img = Image.new('RGB', (60, 20))
    img = resize_image(img, "10_x10")
    width, height = img.size
    assert width == 10
    assert height == 3

    img = Image.new('RGB', (10, 20))
    img = resize_image(img, "10_x10")
    width, height = img.size
    assert width == 10
    assert height == 10

    img = Image.new('RGB', (60, 20))
    img = resize_image(img, "10x10_")
    width, height = img.size
    assert width == 10
    assert height == 10

    img = Image.new('RGB', (20, 60))
    img = resize_image(img, "10x10_")
    width, height = img.size
    assert width == 3
    assert height == 10

    img = Image.new('RGB', (20, 60))
    img = resize_image(img, "10_x10_")
    width, height = img.size
    assert width == 10
    assert height == 10

    img = Image.new('RGB', (20, 60))
    img = resize_image(img, "100_x100_")
    width, height = img.size
    assert width == 100
    assert height == 100


def test_exactsize_padding_color():
    img = Image.new('RGBA', (20, 60), (0, 0, 0, 255))
    img = resize_image(img, "100_x100_")
    assert img.getpixel((0, 0)) == (255, 255, 255, 0)

    img = Image.new('L', (20, 60))
    img = resize_image(img, "100_x100_")
    assert img.getpixel((0, 0)) == (255, 255, 255)


def test_crop_does_not_stretch_small_pictures():
    assert get_sizes("120x120^", (300, 80)) == ((300, 80), (90, 0, 210, 80))
    assert get_sizes("120x120^", (80, 300)) == ((80, 300), (0, 90, 80, 210))


def save_picture(name, image, **kwargs):
    buffer = BytesIO()
    image.save(buffer, **kwargs)
    return default_storage.save(name, ContentFile(buffer.getvalue()))


@pytest.mark.django_db
@pytest.mark.parametrize('mode', ['1', 'L', 'P', 'RGB', 'RGBA'])
def test_avif(mode):
    source = save_picture('pub/picture.png', Image.new(mode, (40, 20)), format='PNG')

    with Image.open(get_thumbnail(source, '10x10^.avif').thumb) as thumb:
        assert thumb.format == 'AVIF'
        assert thumb.size == (10, 10)

    with Image.open(get_thumbnail(source, '10x10^').thumb) as thumb:
        assert thumb.format == 'PNG'


@pytest.mark.django_db
def test_avif_omits_colour_profile():
    source = save_picture('pub/cmyk.jpg', Image.new('CMYK', (40, 20)), format='JPEG', icc_profile=b'CMYK profile')

    with Image.open(get_thumbnail(source, '10x10.avif').thumb) as thumb:
        assert 'icc_profile' not in thumb.info


@pytest.mark.django_db
def test_avif_keeps_transparent_colour():
    source = save_picture('pub/logo.png', Image.new('RGB', (40, 20), 'red'), format='PNG', transparency=(255, 0, 0))

    with Image.open(get_thumbnail(source, '10x10.avif').thumb) as thumb:
        assert thumb.getpixel((0, 0))[3] == 0


@pytest.mark.django_db
def test_animated_picture_keeps_its_format():
    frames = [Image.new('RGB', (40, 20), colour) for colour in ('red', 'blue')]
    source = save_picture('pub/animated.gif', frames[0], format='GIF', save_all=True, append_images=frames[1:])

    with Image.open(get_thumbnail(source, '10x10.avif').thumb) as thumb:
        assert thumb.format == 'GIF'
        assert thumb.n_frames == 2
