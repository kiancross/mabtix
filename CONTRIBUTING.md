# Contributing to mabtix

mabtix is a set of patches on top of a
[pretix](https://github.com/pretix/pretix) release. Each patch is a commit that
holds everything for one change, including its tests and any later corrections.
At least once a year, the patches are rebased onto a newer pretix release, so we
keep them few and small to reduce conflicts.

## Where a change belongs

Most changes belong in pretix or in a plugin, not in mabtix:

- **pretix**: bugs that also happen in pretix, and features that other events
  could use. See
  [pretix's contributing guide](https://github.com/pretix/pretix/blob/master/CONTRIBUTING.md).

- **A plugin**: features that a
  [plugin](https://docs.pretix.eu/dev/development/api/index.html) can add.

- **mabtix**: anything else that May Balls and similar events need, including
  changes that pretix has turned down or not yet released.

Leave out anything that only one event needs, such as its name, logo, or
wording.

Open an issue to report a problem, or to discuss a larger contribution before
you begin working on it.

## Pull requests

- Branch from `master`, and open the pull request (PR) against `master`.

- Make one change per PR, and add a test for it. The
  [development setup](https://docs.pretix.eu/dev/development/setup.html) and
  [coding style](https://docs.pretix.eu/dev/development/contribution/style.html)
  are the same as pretix's.

- Merging a PR squashes it into one commit, with the PR's title as its subject,
  and the PR's description as its body. Start the description with the problem,
  and end it with the change. If pretix has turned the change down, link to the
  issue or discussion.

- To correct an existing patch, title the PR `fixup!` followed by the subject of
  the patch's commit, such as `fixup! Add cumulative orders graph`. The
  correction is folded into that commit at the next
  [major update](#major-updates). Keeping each patch in one commit makes it
  easier to rebase, and to drop if pretix adopts the change.

- To remove a change, open a PR that reverts its commit.

## Major updates

At least once a year, a major update rebases the patches onto a newer pretix
release, and replaces `master`. The old `master` is kept as a branch such as
`archive/2026.10`. See [MAINTAINING.md](MAINTAINING.md) for how this works.

After a major update, reset your copy of the repository:

> [!WARNING]
>
> This deletes any work on your local `master`. Save it on another branch first.

```sh
git fetch origin
git switch master
git reset --hard origin/master
```

## Licence

Contributions are covered by the same licence as mabtix. See [LICENSE](LICENSE).
