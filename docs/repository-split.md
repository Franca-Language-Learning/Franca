# What goes in which repository

The product owner decided on 26 November 2026 that Franca's code is kept in a public repository and its content in a private one (decision record [0001](decisions/0001-public-code-private-content.md)). On 30 November 2026 the owner amended that decision (decision record [0007](decisions/0007-own-text-may-be-public.md)). Text written for Franca may be public, such as Dutch course text and IPA transcriptions. Material taken from the owner's sources, which are his books and the other material in `franca-content`, has to stay private. A file that is pushed to a public repository can be copied before anyone notices, so that material must not reach this repository even for a moment.

## The three places

| Place | What is kept there |
|---|---|
| `franca` (this repository, public) | The app's code, tests, contracts, documentation, the made-up fixture pack `fx`, and other text written for Franca |
| `franca-content` (private) | The material taken from the owner's sources, language packs, pictures, sound, video, harvested texts, and the source of the content guard's fingerprints |
| The owner's PC | Learner data, backups, secrets, and material that may not be shared under its licence |

A paraphrase that is close to a source counts as source material, so in content sessions it is kept in `franca-content`. If you are not sure where a file belongs, put it in `franca-content`.

## The content guard

The content guard, `tools/content_guard.py`, is run by both Git hooks (before a commit and before a push), by `scripts/check`, and by the pipeline (GitHub's automatic checks) after a push. It refuses a file version when:

- its path is under `packs/` (other than `packs/fixture/` and the notes in `packs/CLAUDE.md`), `harvest/`, `learner-data/`, `backups/` or `secrets/` at any level, or under `content/` or `media/` at the top level
- it is a database file, an `.env` file (other than `.env.example`), a key or certificate file, or `.gitmodules`
- its extension is a picture, sound, video, subtitle, e-book, office document or archive type
- its first bytes show that it is media, a PDF, an archive or a database, whatever it is called
- it is an SVG with an embedded picture, or a Git LFS pointer
- it is larger than 2 MB
- it has the private-content marker, which is written at the top of the files in `franca-content`
- it has text that looks like an API key, a token or a private key
- it is a copy of a file in `franca-content`, or has a line of 40 characters or more copied from one

Submodules are refused, because their address would be public. The push and pipeline checks also look at commit and tag messages for the marker, secrets and copied lines, and at files or folders that a tag points to directly.

A leak is prevented by the pre-push hook. The pipeline runs the same check on every branch and tag, but only after the push, when the file is already public. A pushed branch or tag is checked over its own history. GitHub sends no push event for some pushes, such as more than three tags at once, so a weekly run checks every branch and tag as well. Before the weekly check, the heads of the pull requests (`refs/pull/*/head`) are fetched, so a pull request that was not merged is checked too, such as one from a fork. Do not skip the hooks with `--no-verify`. The hooks are installed by `scripts/setup`.

When the repository is created, the product owner turns on secret scanning with push protection in its GitHub settings, as a second check for secrets.

### Checking a list of commits

To check some commits that are not on `main`, such as the commits of a draft branch, put their IDs in a text file, one at the start of each line. The output of `git log --oneline` can be used as it is. Blank lines and lines that start with `#` are left out. Then:

1. Run `git fetch origin`, so that `origin/main` is the latest commit on GitHub and the listed commits are in the checkout.
2. Run:

   ```sh
   python3 -I tools/content_guard.py --commits commits.txt
   ```

Each listed commit is checked with the commits before it that are not in `origin/main`, in the same way as a push. A listed commit that is already in `origin/main` adds nothing, and its ID is printed with a notice. If all the listed commits are in `origin/main`, the guard stops with a message, because there is nothing to check. The guard stops with a message when a line does not start with a commit ID, or when a commit or `origin/main` cannot be read. For the copy check, the guard needs the fingerprint key, as for the other checks.

To check the heads of pull requests on your own computer with `--history`, fetch them first with `git fetch origin '+refs/pull/*/head:refs/pull/*/head'`.

## Fingerprints

### What the fingerprints cover

The fingerprints are made from `franca-content`, so the copy check finds text that is in that repository, whoever wrote it. Text that was written somewhere else has no fingerprint and is not refused. For example, Dutch examples written for a test from the design notes pass the guard, and under decision record 0007 they may be public.

The guard cannot find a paraphrase that is close to a source, because its lines are not the same as the lines in `franca-content`. It cannot find text from one of the owner's sources that is not in `franca-content` either, such as a book that has not been added to it yet. Keeping that text out of this repository is up to the people who write the content. Whether a text is close to a source is decided in the content session that writes it. If that is not clear, the text is kept in `franca-content`.

### The fingerprint file

The fingerprints for the copy check are in `tools/content-fingerprints.txt`, as HMAC-SHA-256 values of the private files and of their long lines. The values are made with a key that is kept in `franca-content` as `secrets/fingerprint-key`, and in this repository's Actions secrets as `FRANCA_FINGERPRINT_KEY`. Anyone who can read `franca-content` can read the content itself, so keeping the key there gives them nothing more. Without the key, nobody can tell from the values whether a given text is in `franca-content`.

When the fingerprint file has values, the guard needs the key and stops with a message if it is missing. Pull requests from forks get no Actions secrets, so the fingerprints are skipped in their check. They are checked in the merge queue before the merge, if the merge queue is turned on for `main`. On a developer's computer, the key is read from `~/.config/franca/fingerprint-key` or from the variable `FRANCA_FINGERPRINT_KEY`.

To refresh the fingerprints:

1. In the checkout of `franca`, run `git fetch`, so that `origin/main` is the latest public commit. The public values are read from that commit (`refs/remotes/origin/main`), not from the files in the checkout.
2. In the top folder of a checkout of `franca-content`, run:

   ```sh
   python3 -I ../franca/tools/content_guard.py --fingerprint . --public ../franca --output ../franca/tools/content-fingerprints.txt
   ```

   The command expects the checkout of `franca` to be in the same parent folder as `franca-content`. If it is somewhere else, replace each `../franca` with its path.

3. Read what is printed. The first line has the public commit and the URL of its remote. The URL should be the address of `Franca-Language-Learning/Franca` on GitHub. If it is another address, stop and tell the product owner. After that line there may be a list of pairs of paths for values that were left out (see "Values that are also in this repository" below).

   If the command stops with a list of pairs of paths, send the list to the product owner, without any text from the files, and do not go on to step 4.
4. If the output ends with a list of files that are not added to Git or that have changes that are not staged, their new text is not in the fingerprint file. Commit those files in `franca-content` and go back to step 2.
5. Commit `tools/content-fingerprints.txt` in `franca` on a new branch and open a pull request.

The fingerprint file is replaced in one step at the end of the run. If the command stops with a message, for example because the folder is not the top folder of a Git checkout, the old file is kept as it was. Do not redirect the output into the fingerprint file with `>`, because the shell empties the file before the command starts.

The guard stops with a message when the fingerprint file has no values, so a file that was emptied by mistake is caught. A fingerprint file for a test that is meant to have no values has the line `# No fingerprints`. That line is not accepted in `tools/content-fingerprints.txt`.

### Which files are fingerprinted

The fingerprints are made from the files in the Git index of `franca-content`, which are the files that Git tracks, in the version that was last staged. Files that Git does not track are not fingerprinted, such as the files in the `.venv` folder made by `uv sync` and in the caches of the test tools. Because the version in the index is read, a file that is not in the work tree because of a sparse checkout, or that was deleted from it, is still fingerprinted. Files with changes that are not staged, and files that are not added to Git and not ignored, are named when the command finishes (see step 4).

A file of 64 bytes or more has a value for the whole file. A file whose content is text also has a value for each line of 40 characters or more. A file counts as text when there is no NUL byte in its first 8000 bytes, which is the rule Git uses, and its extension is not looked at. So a subtitle file such as `.vtt` or `.srt` has values for its lines in the same way as a lesson file, and so does a file with no extension. A file whose first bytes show a known binary type, such as a picture or a PDF, counts as binary data even when it has no NUL byte. A binary file has a value for the whole file only, whatever it is called.

Text in Windows-1252 counts as text as well. Its lines are read as UTF-8, and a line that is not valid UTF-8 is also read as Windows-1252. So a line is found when it is copied byte for byte and when it is saved again as UTF-8. Text in UTF-16 has NUL bytes, so it counts as text only when it starts with a byte order mark and its first 8000 bytes are UTF-16 text without NUL characters. Its lines are then read as UTF-8 and as UTF-16 in the same way. UTF-16 text without a byte order mark counts as binary data. NUL characters are left out of a line before it is fingerprinted, here and in the check of `franca`, so a short line of a UTF-16 file read as UTF-8 does not count as long.

The lines of `uv.lock`, `pyproject.toml`, `.gitignore` and `.gitattributes` are not fingerprinted, in whatever folder these files are. The lines of `uv.lock` and `pyproject.toml` change when packages are updated in either repository. The lines of `.gitignore` and `.gitattributes` are common settings, such as the settings for Git LFS. If these lines had values, a later package update or change of settings in `franca` could be refused. The lines of licence files are not fingerprinted either, because licence texts are standard text that is in `franca` as well. A licence file is a file named `LICENSE`, `LICENCE`, `NOTICE` or `COPYING`, with any extension and in any folder, such as `LICENSE.md` or `COPYING.LESSER`. These files have a value for the whole file when they are 64 bytes or more. The lists are `NO_LINE_VALUES_NAMES` and `NO_LINE_VALUES_LICENCE_NAMES` in `tools/content_guard.py`.

Scripts and other code files in `franca-content` can have word lists or course text, so their lines are fingerprinted. A line of code in `franca` can be refused because the same line is in a script of `franca-content`. In that case, change the line in `franca`, or change it in `franca-content` and refresh the fingerprints.

For a file stored with Git LFS, the index has a small pointer file in place of the content. The content is read with `git lfs smudge`. That is done for each path that uses the Git LFS filter, whatever the index has for it. If Git LFS is not installed or the content has not been downloaded, the command stops with a message that names the files. Install Git LFS, run `git lfs pull` in `franca-content` and run the command again.

Symbolic links that Git tracks are not followed, so the file a link points to is not read. If the checkout has a submodule or a merge conflict, the command stops with a message that names the paths. For a submodule, move its files into `franca-content` itself. For a merge conflict, finish the merge. Then run the command again.

These tracked files are not fingerprinted:

| Not fingerprinted | Where it is matched |
|---|---|
| The folder `secrets/`, with everything in it | At the top of the checkout |
| `course-config.yaml` | In any folder |

The keys in `secrets/` are not content. The fixture pack in this repository has a copy of the planner settings in `course-config.yaml` for the tests. If the file were fingerprinted, the guard would refuse that copy. The two lists are `NOT_FINGERPRINTED` and `NOT_FINGERPRINTED_NAMES` in `tools/content_guard.py`.

### Values that are also in this repository

Some files in `franca-content` have lines that are the same as lines in this repository, such as the line in a workflow that pins `actions/checkout`. If their values were in the fingerprint file, the guard would refuse the files of this repository that have the same line. With `--public`, the files in `origin/main` of the given checkout of `franca` are fingerprinted too, so that values in both repositories can be found. Another commit can be given with `--public-ref`. The commit and the URL of the remote are printed, so that a fork or an old commit can be noticed.

A private value that is the same as a public value is left out when:

- the private file is on the list of tooling files below, and the public file is outside `packs/`
- the public file is in `packs/fixture/` and has one comment line of the private file, such as the schema comment at the top of a lesson

In any other case the command stops with the pairs of paths, and the fingerprint file is not changed.

For the fixture pack, this means that the command stops when `packs/fixture/` has more of a file of `franca-content` than one comment line, such as a second line or the whole file. The lines are counted over all the files in `packs/fixture/` together. A comment line is a line of a YAML file that starts with `#` in the first column.

Course text can be in any folder of `franca-content`, such as `tests/` or `notes/`. For that reason the command also stops when a file that is not on the tooling list has text in a public file outside `packs/fixture/`. Even if that text is already public, its values are kept, so that the guard goes on refusing new copies of it.

The tooling files are listed in `TOOLING_PATHS` in `tools/content_guard.py`. A path that ends in `/` is a folder with everything in it. The paths are matched from the top of the checkout of `franca-content`, with their case. If a file has a path that differs from one of them only in case, such as `.GITHUB/workflows/check.yml`, the command stops. In that case, rename the file in `franca-content`, or tell the product owner.

| Path in `franca-content` | What it is |
|---|---|
| `.github/workflows/` | The GitHub Actions workflows |
| `.github/renovate.json` | The settings of Renovate, the tool that updates packages, in `.github/` |
| `pyproject.toml` | The Python project file at the top |
| `uv.lock` | The locked Python packages |
| `renovate.json` | The settings of Renovate, at the top |
| `.gitattributes` | Git's file for line endings and Git LFS |
| `.gitignore` | The list of files that Git ignores |

The files on the list are fingerprinted like the other files. The list is used only when a value is found in both repositories. If a refresh stops because of a file of `franca-content` that has no course text, tell the product owner. A file is added to the list only after a review.

For the left-out values, the pairs of paths are printed, the public file first and then the private file, with no text from the files. A pair is shown as "is a copy of" when the whole file is the same, and as "has lines that are in" otherwise. The pairs with tooling files and the pairs with the fixture pack are printed in two groups.

Before any public file is read, the checkout given with `--public` is checked, and the command stops in these cases:

- the commit has no `tools/content_guard.py`
- the commit has files that the guard keeps out of `franca`
- the commit and `HEAD` of `franca-content` start from the same first commit, which means that they share history

With these checks, a clone or a worktree of `franca-content` is refused. Because of the last check, the command also stops if `franca-content` has history from `franca`, for example because it was made from a copy of `franca`. If that happens with a real checkout of `franca`, tell the product owner.

The command stops if `--public` is missing. With `--skip-public`, all the values are kept. That option is meant for tests. Do not use it for a real refresh, because without `--public` the guard is likely to refuse files of this repository.

The folders where icons and documentation screenshots may be kept are listed in `tools/content-guard-allowed-media.txt`. A file that matches one of those entries has to be a real PNG or ICO file.

In the pipeline, the job "Content guard" runs two guards on the new commits: the guard of the commit under test, and the guard of the base commit with the base commit's fingerprints and allowed-media list (`tools/content-guard-from-base.sh`). Both have to pass. The script that runs the second guard is read from the base commit as well. A pull request that weakens the guard, its lists or that script is then still checked by the guard as it was. A change to `.github/workflows/content-guard.yml` itself is not caught this way, and a guard that was weakened in a merged pull request is the base for the next one, so a person reviews each change to the guard, its lists and that workflow. For this reason, a new entry in the allowed-media list and the file that it allows go in two pull requests: the entry first, and the file after the entry is merged. A fix for a guard that refuses a file by mistake is merged on its own before the file in the same way. The second guard is skipped, with a message in the log, for the weekly run and for a push that has no base commit, such as a new branch.

### Accepted risk: the key is a repository secret

`FRANCA_FINGERPRINT_KEY` is a repository secret. It is not kept in an environment that is limited to `main`, so a workflow run from any branch of this repository, or from the merge queue, can read it. A person who has the key and the public fingerprint file can test guessed sentences against the files in `franca-content`. Under Harden-Runner, the content guard job can reach `github.com:443` and nothing else, but a person who pushes a branch can change the workflow on it and take that step out.

On 30 November 2026 the owner decided to keep the key as a repository secret and to accept this risk (whole-app audit, SUPPLY-17). With an environment limited to `main` and the merge queue, the fingerprints would no longer be checked on pushes to other branches or in pull requests, so a copied text would be found in the merge queue, after the branch with it is already public. A workflow can be run from a branch of this repository only by people with write access, and the owner decides who has that access. Pull requests from forks get no Actions secrets.

## If the guard stops a commit

Take the file out of the commit with `git restore --staged <file>` and move it to `franca-content`. If the guard is wrong about a file, ask for a review before changing the guard.

## Interaction limit on the organisation's public repositories

Only members of the organisation and people with write access to this repository can take part in its issues and pull requests. This is an interaction limit in the settings of the organisation `Franca-Language-Learning`, and it applies to the organisation's public repositories. The longest limit on GitHub is six months, so the limit runs out and has to be renewed by hand. The limit that is on now runs out on 27 May 2027 at 07:27 UTC. A reminder from a scheduled task in Claude is due in May 2027.

To renew the limit:

1. Sign in to GitHub with an account that is an owner of the organisation `Franca-Language-Learning`.
2. Open the organisation's page and click **Settings**. In the menu on the left, under **Access**, click **Moderation** and then **Interaction limits**.
3. Under **Temporary interaction limits**, find **Limit to repository collaborators**.
4. To the right of it, open the **Enable** list and click **6 months**. If there is a **Disable** button in place of **Enable**, the old limit is still on. Click **Disable**, then open the **Enable** list and click **6 months**.
5. Check the end date that GitHub shows on the page. Change the date in this section to the new one, and make a reminder for a week before it.

Someone who uses the GitHub command line and is an owner can renew the limit with one command instead, with no gap between the old limit and the new one:

```sh
gh api --method PUT orgs/Franca-Language-Learning/interaction-limits -f limit=collaborators_only -f expiry=six_months
```

## If private material was pushed by mistake

1. Tell the product owner straight away.
2. Make the repository private in its GitHub settings, so that no more copies can be made.
3. Remove the file from the history and force-push, then ask GitHub Support to remove cached views of the commit. A force-push does not change the commits of a closed pull request or of a pull request from a fork, which can still be read as `refs/pull/<number>/head`. Ask GitHub Support to remove those refs as well. The weekly run of the content guard reads them, so it fails until they are removed.
4. Treat anything in the file as possibly copied, and check whether a source's licence requires telling its owner.
