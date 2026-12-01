# Franca server

The application service: the HTTP API in `franca.api`, twelve modules for the learning engine, and `franca.platform` for settings, database access and logging. Each module's `__init__.py` says what it is for.

```sh
uv run pytest                 # tests, including the contract and tool tests
uv run mypy                   # type check
PYTHONPATH=src uv run lint-imports   # layers: api, then modules, then platform
```

The tests in `tests/spec/` are the acceptance tests from the specification of 11 and 21 November 2026.

## Building a language pack

The pack builder (story E03-002) is run on a pack folder. When the pack passes its checks and its answer tests, a pack file such as `fx-0.1.0.franca-pack.zip` is written. From this folder:

```sh
PYTHONPATH=src uv run python -m franca.catalogue ../packs/fixture <output folder>
```

The checks, the form of the problem lines and the contents of the pack file are described at the top of `src/franca/catalogue/pack_build.py`.
