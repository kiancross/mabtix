# mabtix

[![Tests](https://github.com/kiancross/mabtix/actions/workflows/tests.yml/badge.svg?branch=master&event=push)](https://github.com/kiancross/mabtix/actions/workflows/tests.yml)

mabtix is a ticketing system for Cambridge May Balls and events like them, built
on [pretix](https://github.com/pretix/pretix). It is not an official pretix
release, and the pretix team does not support it.

## What it changes

mabtix is a pretix release with a small set of changes that May Balls need and
pretix does not include. Those that other events could use are offered to
pretix, and removed from mabtix once pretix includes them, which keeps the set
as small as possible.

The changes affect how customers sign in, what they can see and edit in their
accounts, how carts, payment deadlines, and payment reminders work, and how the
admin pages look. They also let plugins do more.

Each change is one commit on top of a pretix release, so `git log` shows what is
different and why. At least once a year, the changes are rebased onto a newer
pretix release.

## Using it

Install mabtix from one of its
[releases](https://github.com/kiancross/mabtix/releases). For everything else,
it works in the same way as pretix, so
[pretix's documentation](https://docs.pretix.eu/) covers how to set it up, use
it, and write plugins for it.

## Contributing

To report a problem or suggest a change, see [CONTRIBUTING.md](CONTRIBUTING.md).
To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Licence

mabtix is licensed under the GNU AGPL, version 3, with the additional terms that
pretix sets, and one of our own: web pages must credit mabtix. Some parts have
other licences. See [LICENSE](LICENSE) for the details.
