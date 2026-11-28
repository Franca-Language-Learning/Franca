# Tools

- `content_guard.py` uses the Python standard library only and is run with `python3 -I`. Keep it that way: it runs in Git hooks on computers that have no project environment.
- `check-startup-files.sh` must stay a shell script, because starting Python would run the start-up files it checks.
- Tests are in `tests/` and run with the server's tests (`cd server && uv run pytest`).
- `install_program.py` uses the Python standard library only and is run with `python3 -I`, like the content guard. The programs it downloads are listed in `programs.txt`, one per line, with the SHA-256 of the file, under a platform line for the .tar.gz files and the bare program files. Keep the columns as they are: Renovate's managers in `.github/renovate.json` read them, and a test compares the two.
- `run_osv_scanner.py` runs OSV-Scanner and `check_osv_results.py` reads its JSON output in the OSV-Scanner workflow. They use the Python standard library only and are run with `python3 -I`, so the job needs no project environment.
- `check_osv_ignores.py` checks the ignore entries in the `osv-scanner.toml` files and is run by `scripts/check`. It uses the Python standard library only, but needs Python 3.11 or later for `tomllib`, so it is run with the project's Python.
- `list_gpl_packages.py`, `fetch_gpl_sources.py` and `gpl-source-bundle.sh` make the release attachments with the source of the GPL and LGPL packages in the images (`docs/verifying-releases.md`). The Python scripts use the standard library only and are run with `python3 -I` on the runner's Python, so they keep to syntax that Python 3.10 reads. Their tests answer downloads from a dictionary. The real downloads are tried in the *Container bundle* job, once a week and on pull requests that change these files or `release.yml`.
