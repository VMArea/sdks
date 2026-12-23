# Releasing

Three packages, in this order, because each needs the one before it:

1. `@vmarea/sdk` (npm) and `vmarea` (PyPI), released together by one tag in this repository.
2. `@vmarea/mcp` (npm), which depends on `@vmarea/sdk`, from the `mcp-server` repository.
3. `com.vmarea/mcp` in the MCP registry, which only points at the npm package.

Steps marked **Owner** need an account, a key or DNS access.

## Once, before the first release

- [ ] **Owner**: make `VMArea/sdks` and `VMArea/mcp-server` public. npm provenance needs a public repository, and the MCP server's CI checks out `VMArea/sdks`.
- [ ] **Owner**: create the `npm` environment in both repositories and the `pypi` environment in this one.
- [ ] **Owner**: create the `@vmarea` organization on npm. npm accepts a trusted publisher only for an existing package, so publish a `0.0.0` placeholder of `@vmarea/sdk` and `@vmarea/mcp` by hand (`npm publish --access public --provenance=false`).
- [ ] **Owner**: on each npm package, add the trusted publisher: its repository, `release.yml`, environment `npm`, allow `npm publish`.
- [ ] **Owner**: on PyPI, add a pending publisher for `vmarea`: `VMArea/sdks`, `release.yml`, environment `pypi`.
- [ ] **Owner**: create a key pair for the registry, add the TXT record to the apex of `vmarea.com` (see the registry's DNS authentication guide) and keep the private key secret.

## Every release

### 1. SDKs

- [ ] Sync the API description: `SPEC_SOURCE=<control-plane>/openapi scripts/sync-spec.sh`, then `python python/scripts/gen_types.py` and `gen_async.py`.
- [ ] Set the version in `packages/typescript/package.json`, `packages/typescript/src/version.ts`, `python/pyproject.toml` and `VERSION` in `python/src/vmarea/_core.py`. Update both changelogs.
- [ ] Run the checks in the README, then both integration harnesses (they are not in CI), including `integration/compat/run.sh`.
- [ ] CI is green on `main`.
- [ ] **Owner**: push the tag `vX.Y.Z`.
- [ ] Check `npm view @vmarea/sdk version` and `pip install vmarea==X.Y.Z` in an empty folder.

### 2. MCP server (`mcp-server` repository)

- [ ] Set the version in `package.json`, `src/version.ts` and twice in `server.json`. Update the changelog. Raise the `@vmarea/sdk` range if it needs the new SDK.
- [ ] CI is green on `main`.
- [ ] **Owner**: push the tag `vX.Y.Z`.
- [ ] Check `npx -y @vmarea/mcp@X.Y.Z --version`.

### 3. MCP registry (`mcp-server` repository)

- [ ] `mcp-publisher validate`
- [ ] **Owner**: `mcp-publisher login dns --domain vmarea.com --private-key <key>`, then `mcp-publisher publish`.
- [ ] Check `https://registry.modelcontextprotocol.io/v0.1/servers?search=com.vmarea/mcp`.

A published version cannot be replaced on npm, PyPI or the registry. To fix a mistake, release the next version.
