# Franca

Franca is a web app for learning languages as an adult. The first course is Dutch, in its Belgian standard form. Franca runs on one PC and is reached from other devices over Tailscale, a private network.

This repository is public and has the app's code and other text written for Franca. The material taken from the owner's sources, the real language packs, pictures, sound, harvested texts and learner data are kept in a private repository and on the PC. See [docs/repository-split.md](docs/repository-split.md) for what goes where.

## Folders

| Folder | What is in it |
|---|---|
| `server/` | The application service in Python (FastAPI): the API and the twelve modules of the learning engine |
| `client/` | The web client in TypeScript (React and Vite) |
| `speech/` | The speech runtime test of decision record 0005, and later the speech container (speech recognition and text to speech). It has its own licence, GPL-3.0-or-later |
| `contracts/` | The API description, the pack schemas and the database schema, with their tests |
| `packs/fixture/` | A small made-up pack (`fx`) for the tests. Real packs are kept in the private repository |
| `tools/` | The scripts that are run by the checks and the workflows, such as the content guard and the pin check, with their tests. The first lines of a script say what it is for |
| `infra/` | The Docker Compose bundle, the image files, the Caddy configuration, the updater, the backup and the health monitoring, with their tests and rehearsals |
| `installer/` | The installer for the Windows PC: a PowerShell part for Windows and a Python part that runs in the Franca system in WSL |
| `docs/` | The owner's steps for installing and running Franca, and notes for developers. Decision records are in `docs/decisions/` |
| `scripts/` | `setup`, `check` and `update-contract` |

## Working on the code

You need [uv](https://docs.astral.sh/uv/) at the version pinned in `pyproject.toml` (0.11.32 at the time of writing), Python 3.10 or later for the Git hooks, Node.js 22 and pnpm 12. Then:

```sh
scripts/setup     # once after cloning: Git hooks, Python and npm packages
scripts/check     # the checks that the pipeline (GitHub's automatic checks after each push) runs
scripts/check python client   # some parts: guard, secrets, python, speech, windows, client or browser
```

To start the server and the client during development:

```sh
cd server && PYTHONPATH=src uv run uvicorn franca.api:create_app --factory --reload
pnpm --filter @franca/client dev
```

The client is then at http://localhost:5173.

## Package updates

Renovate, a service that checks for package updates, opens pull requests on Monday mornings. Minor and patch updates are merged automatically when all checks pass. Major updates, and updates of uv itself, wait for a review. A new release is not installed until it is seven days old. The steps for installing a security fix sooner are in [docs/package-updates.md](docs/package-updates.md).

Python packages are installed only as ready-built files (wheels), so no package runs its own build code. An npm package may run an install script only if it is listed under `allowBuilds` in `pnpm-workspace.yaml`. None are listed now, and an unlisted script stops the install.

## Licence

Franca's own work in this repository is licensed under the Apache License 2.0, in [LICENSE](LICENSE), with the copyright line "Copyright 2026 the Franca authors". This is the code and documentation written for Franca, including the made-up test pack in `packs/fixture/`. The `speech/` folder is not included. [NOTICE](NOTICE) has the attribution notices that copies have to keep, and a list of the files in the repository that came from other projects.

The `speech/` folder, for the speech container that is still to be built, was also written by the Franca authors. It is licensed under GPL-3.0-or-later, because espeak-ng, which is used by the Piper voices, has that licence. See [speech/README.md](speech/README.md).

The Apache License does not cover documentation that comes from, or belongs to, the packages and components that Franca uses. Examples are the licence texts and README files that come with a package. Text copied from a package's documentation is not covered either. That documentation keeps its own copyright and licence, as does the packages' code. The material taken from the owner's sources is kept in a private repository and is not covered by the Apache License.

The licence notices of the third-party packages in the web client and in the container images are described in [docs/verifying-releases.md](docs/verifying-releases.md#licence-notices).
