# Maintaining mabtix

## Branches and tags

| Name                 | What it is                                            |
| -------------------- | ----------------------------------------------------- |
| `master`             | A pretix release with our commits on top              |
| `next`               | The next pretix release, during a major update only   |
| `archive/2026.10`    | An old `master`, which was based on pretix 2026.10    |
| `v2026.10.2`         | pretix's own tag for its release, without our commits |
| `mabtix-2026.10.2.1` | Our first release based on pretix 2026.10.2           |

Never create a tag that starts with `v`, because those are pretix's.

## Merging pull requests

Squash each pull request (PR) into `master`, so that each change is one commit.
The only exception is [fixes from pretix](#taking-fixes-from-pretix).

Never force-push `master`. If its commits need reordering, splitting, or
rewording, list the change in the issue titled "Next major update".

## Creating a release

1. On GitHub, draft a new release from `master`.

2. Create its tag, such as `mabtix-2026.10.2.1`: the pretix version, then a
   number that starts at 1 for each pretix version and goes up by one with each
   mabtix release.

3. Publish the release.

## Taking fixes from pretix

pretix publishes security fixes only for its
[last three feature releases](https://docs.pretix.eu/trust/lifecycle/release-cycle/),
and announces them on its [blog](https://pretix.eu/about/en/blog/). These fixes
can't always wait for the next major update.

Open a PR with the fixes, as described below. Merge the PR via a rebase, instead
of squashing it, so that each fix stays a separate commit. Then, create a
[release](#creating-a-release).

### While pretix supports our version

When pretix publishes a bugfix release for our version, such as 2026.10.3,
cherry-pick its commits onto a branch, and open a PR titled "Update to pretix
2026.10.3":

```sh
git fetch https://github.com/pretix/pretix.git --no-tags \
  tag v2026.10.2 tag v2026.10.3
git cherry-pick -x v2026.10.2..v2026.10.3
```

If we are several bugfix releases behind, apply them all at once, such as with
`v2026.10.2..v2026.10.5`.

### After pretix stops supporting our version

First, apply any bugfix releases for our version that we have missed. Then, take
the fixes from the next version, such as 2027.1 after 2026.10.

pretix releases the same fixes for each version on the
[same day](https://github.com/pretix/pretix/tags), so we already have the fixes
from some of the next version's bugfix releases. Start with the first one that
is newer than our last. For example, if we have 2026.10.5, and 2027.1.3 was
released on the same day, start with 2027.1.4. Open a PR titled "Apply the fixes
from pretix 2027.1.4":

```sh
git fetch https://github.com/pretix/pretix.git --no-tags \
  tag v2027.1.3 tag v2027.1.4
git cherry-pick -x v2027.1.3..v2027.1.4
```

When pretix stops supporting 2027.1, move to 2027.2 in the same way, and so on.
Skipping a version could miss some fixes.

Expect conflicts, because the fixes were written for newer code. Skip the commit
that changes the version number. If the fixes become too hard to apply, do a
major update.

## Major updates

A major update moves mabtix to a newer pretix release. Do this at least once a
year. Always move to the latest bugfix release of a version; an earlier one may
lack fixes that we cherry-picked.

The steps below move mabtix from pretix 2026.10.2 to 2027.10.0. The old version
is always the release that `master` started from, not the last bugfix release
that we applied. For example, use `v2026.10.2` even if we have since applied
2026.10.3. To find it, run:

```sh
git describe --tags --abbrev=0 --match 'v*' origin/master
```

### Prepare it

> [!IMPORTANT]
> Our control panel theme relies on pretix's class names and page structure. A
> pretix update can break it without failing a test. Compare the pages before
> and after the update, and fix any differences.

1. Merge or close every open PR, and merge nothing more into `master` until the
   [switch](#switch-to-it).

2. Push pretix's release to GitHub, as its tag and as `next`:

   ```sh
   git fetch https://github.com/pretix/pretix.git tag v2027.10.0 --no-tags
   git push origin v2027.10.0 'v2027.10.0^{commit}:refs/heads/next'
   ```

3. Copy `master` to a new branch, and tidy its commits. Squash the `fixup!`
   commits into their patches, and make the changes listed in the "Next major
   update" issue. Drop each change that was reverted, together with its revert:

   ```sh
   git fetch origin
   git switch -c tidy-2027.10 --no-track origin/master
   git rebase -i v2026.10.2
   ```

   GitHub adds the PR's number, such as `(#12)`, to each subject, so git can't
   match a `fixup!` commit to its patch. Move each one to just below its patch,
   and replace its `pick` with `fixup`.

4. Check that the code hasn't changed. This command must print nothing:

   ```sh
   git diff origin/master
   ```

5. Move the commits to the new release, on a second branch:

   ```sh
   git switch -c rebase-2027.10
   git rebase -i --onto v2027.10.0 v2026.10.2
   ```

   In the list of commits that opens, drop:

   - fixes that we took from pretix, because the new release already has them

   - our patches that pretix has since adopted

   To list the fixes that we took from pretix, run:

   ```sh
   git log --oneline --grep='cherry picked from commit' v2026.10.2..tidy-2027.10
   ```

6. Create a new merge migration, which joins mabtix's migrations to pretix's,
   and squash it into the commit that holds the earlier ones:

   ```sh
   cd src
   python -m pretix makemigrations --merge
   git add pretix/base/migrations
   git commit --fixup <commit>
   git rebase -i --autosquash v2027.10.0
   ```

7. Push both branches, and open a PR from `rebase-2027.10` into `next`:

   ```sh
   git push origin tidy-2027.10 rebase-2027.10
   ```

   In its description, list:

   - each patch of ours that was dropped, and why

   - each patch that needed more than a simple conflict fix, and what changed

   - anything in the new pretix release that affects mabtix or its plugins

### Review it

A reviewer should check the PR as follows.

1. Fetch the branches, and check that our `v2027.10.0` tag matches pretix's. If
   it doesn't, one of these commands fails:

   ```sh
   git fetch origin
   git fetch origin tag v2027.10.0 --no-tags
   git fetch https://github.com/pretix/pretix.git tag v2027.10.0 --no-tags
   ```

2. Check that `next` matches pretix's release, and that `tidy-2027.10` matches
   `master`. Both commands must print nothing:

   ```sh
   git diff v2027.10.0 origin/next
   git diff origin/master origin/tidy-2027.10
   ```

3. Check that each `fixup!` commit was squashed into the correct patch. The
   `fixup!` commit should be marked `<` (dropped), and its patch `!` (changed).
   Any other differences should be reverts, or changes listed in the "Next major
   update" issue:

   ```sh
   git range-diff v2026.10.2 origin/master origin/tidy-2027.10
   ```

4. Review how the rebase changed each patch. There should be no unrelated
   changes, only those needed to move our patches to the new release. Any
   dropped patches should be fixes from pretix, or listed in the PR's
   description:

   ```sh
   git range-diff v2026.10.2..origin/tidy-2027.10 v2027.10.0..origin/rebase-2027.10
   ```

In the output of `git range-diff`, `=` marks a patch that is the same, `!` one
that changed, `<` one that was dropped, and `>` one that is new. A patch that
changed a lot can appear as both dropped and new. Add `-s` to see only the
summary.

### Switch to it

Once the PR is approved and its checks pass, follow these steps on GitHub:

1. Merge the PR with "Rebase and merge", which keeps each commit separate.

2. Make `next` the default branch.

3. Rename `master` to `archive/2026.10`.

4. Rename `next` to `master`.

5. Create a [release](#creating-a-release).

6. Delete `tidy-2027.10` and `rebase-2027.10`.

7. Close the "Next major update" issue, and open a new one with the same title.
