# Contributing to the VMArea SDKs

Bug reports and pull requests are welcome. Open an issue first for a new method or a change to an existing one, because both SDKs follow the VMArea API and have to stay in step with it.

## TypeScript

The package is in `packages/typescript`. You need Node 20 or later and pnpm.

```sh
pnpm install
pnpm typecheck && pnpm lint && pnpm test && pnpm build
bash scripts/pack-check.sh
```

The last command packs the library and installs it into clean ESM, CommonJS and TypeScript projects.

## Python

The package is in `python`. You need Python 3.10 or later.

```sh
cd python
pip install -e ".[dev]"
ruff check . && mypy src && pytest --ignore=tests/test_integration.py
```

The async client is generated from the sync one. Change the sync client, then run `python scripts/gen_async.py`.

## Generated files

The API description in `spec/` is a copy that we update. Please do not edit it, or the types made from it: `packages/typescript/src/generated/schema.ts` and `python/src/vmarea/types.py`. If the description itself is wrong, open an issue.

## Pull requests

- Make the same change in both SDKs, or say in the pull request that one is missing.
- Add a test. The tests need no API key and no network.
- Add a line to the changelog of the package.

Some integration tests need our API server. We run those before a release, and they skip themselves on your machine.

Contributions are licensed under [Apache 2.0](LICENSE).
