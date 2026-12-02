# Code scanning with Semgrep

The code is scanned with [Semgrep](https://semgrep.dev) for pull requests and in the merge queue. Semgrep is one of the M0 gates. CodeQL and ruff's security rules are run as well, and they cover part of the same ground.

## What is scanned, and with which rules

In the pipeline, `tools/run-semgrep.sh` is run in the job "Semgrep" in `.github/workflows/ci.yml`. The same script can be run on a computer with uv installed, from the top of the checkout:

```sh
tools/run-semgrep.sh
```

There are two sets of rules:

| Rules | Where they are | Licence |
|---|---|---|
| Franca's own rules | `.semgrep/`, with a test file next to each rule | Apache-2.0, like the rest of this repository |
| The security rules for Python, JavaScript and TypeScript, Dockerfiles and GitHub Actions from the Semgrep registry | The repository github.com/semgrep/semgrep-rules, fetched by the script at the commit in `rules_commit` and kept in `~/.cache/franca` | Semgrep Rules License v1.0 |

Franca's own rules are for these cases:

- SQL built from strings with f-strings, `%`, `.format()` or `+`
- commands run through a shell (`shell=True`, `os.system` or `os.popen`)
- HTML written into the page with `innerHTML`, `srcdoc` and similar properties, or with `dangerouslySetInnerHTML` in React
- text parsed as HTML (`DOMParser`, `createContextualFragment`, `setHTMLUnsafe`, `parseHTMLUnsafe`) and Trusted Types policies made, outside `client/src/components/rule-card/rule-html.ts`, which has the one policy of the page (story E15-004)
- workflows started by `pull_request_target` or `workflow_run`

Before the scan, these rules are run against their test files with `semgrep --test`. The job fails if a rule misses a case or matches a line it should not.

The registry's rules are under the Semgrep Rules License v1.0 (semgrep.dev/legal/rules-license). It says: "You may use the rules only for your own internal business purposes" and "This license does not allow you to distribute the rules, or to make them available to others as a service." A copy committed to this public repository would be distributed, so the rules are not in this repository, and they are fetched at a pinned commit when the script runs. The other rule sets that were looked at are not under licences that suit an Apache-2.0 repository either: the Opengrep fork of the rules has the Commons Clause added to the LGPL, and the Trail of Bits rules are under the AGPL. Only the folders named `security` are used, because the other folders are about style and correctness.

Files in folders named `tests` or `e2e`, client test files named `*.test.ts(x)` or `*.spec.ts(x)`, and the test files in `.semgrep/` are not scanned. They are listed in `.semgrepignore`. Only the files that git tracks are scanned, so a new file is scanned after it is added with `git add`.

Semgrep is installed from `tools/semgrep/uv.lock`, which pins it and its packages by version and SHA-256, with the same seven-day rule as the app's packages. Semgrep 1.186.0 asks for versions of `mcp`, OpenTelemetry and `wcmatch` that have known vulnerabilities, so newer versions with the fixes are installed in their place (`override-dependencies` in `tools/semgrep/pyproject.toml`). The lockfile is scanned by OSV-Scanner like the others. When a Semgrep release asks for the fixed versions itself, the overrides can be removed. Its environment is checked for start-up files before Semgrep is started. Semgrep's metrics and its version check are switched off. In the pipeline, the job can reach GitHub (for the rules and the uv download), the Python package index and uv's download site, and no other hosts.

## The required check

The job "Semgrep" stops a merge only when it is one of the required checks of the ruleset for `main`. The product owner adds it once:

1. On GitHub, open the repository's **Settings**, then **Rules**, then **Rulesets**, and open the ruleset for `main`.
2. Under **Require status checks to pass**, select **Add checks**, type `Semgrep`, and select the check.
3. Select **Save changes**.

## Updates

Renovate updates Semgrep and the commit of the registry's rules. Both are reviewed by a person before they are merged, and their pull requests have the label `needs-review`. The commit of the rules has no release date, so Renovate cannot apply the seven-day rule to it, and the rules are updated once a month. Before merging such a pull request, open the commit on GitHub and check that it is at least seven days old.

## When Semgrep finds something

The job "Semgrep" fails, and each finding is listed in its log with the file, the line and the rule.

1. Open the pull request on GitHub, select the **Checks** tab, and open the job "Semgrep". The findings are under the step "Semgrep (tools/run-semgrep.sh)", after the line `== Scan`.
2. Read the rule's message. Change the code so that the rule no longer applies, for example by passing values to SQL as bound parameters, or by passing a command as a list without a shell.
3. If the code is safe as it is, add a comment with the last part of the rule's name and the reason, for example `# nosemgrep: dangerous-subprocess-use-audit - a list of arguments from this module, run without a shell`. The comment goes at the end of the line that the finding names, or on a line of its own just above it. In TypeScript the comment starts with `//`. Name the rules that the finding lists, and no others. The reason is needed, so that the person who reviews the change can judge it. Before the scan, `tools/check_nosemgrep.py` checks each such comment, and the job fails for a comment without the names of its rules and a reason of at least ten characters.
4. Run `tools/run-semgrep.sh` again, or push the change and wait for the job.

To change one of Franca's rules, change the rule in `.semgrep/` and the test file next to it in the same change. A line in the test file that the rule should find has a comment `ruleid: <rule>` on the line above it, and a line that it should not find has `ok: <rule>`.
