<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner-light.png" alt="VMArea SDKs: TypeScript and Python clients for the VMArea API" width="100%">
</picture>

# VMArea SDKs

[![CI](https://img.shields.io/github/actions/workflow/status/VMArea/sdks/ci.yml?branch=main&label=CI&style=flat-square&labelColor=0B0C0E)](https://github.com/VMArea/sdks/actions/workflows/ci.yml)
[![npm version](https://img.shields.io/npm/v/@vmarea/sdk?label=npm&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://www.npmjs.com/package/@vmarea/sdk)
[![npm downloads per month](https://img.shields.io/npm/dm/@vmarea/sdk?label=npm%20downloads&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://www.npmjs.com/package/@vmarea/sdk)
[![PyPI version](https://img.shields.io/pypi/v/vmarea?label=pypi&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://pypi.org/project/vmarea/)
[![PyPI downloads per month](https://img.shields.io/pypi/dm/vmarea?label=pypi%20downloads&style=flat-square&labelColor=0B0C0E&color=C6F432)](https://pypi.org/project/vmarea/)
[![License: Apache 2.0](https://img.shields.io/github/license/VMArea/sdks?style=flat-square&labelColor=0B0C0E&color=C6F432)](LICENSE)

TypeScript and Python clients for [VMArea](https://vmarea.com): run code in isolated sandboxes, manage Cloud VMs, and read CI jobs and billing.

<p>
  <a href="https://docs.vmarea.com/en/sdks/"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/docs-dark.svg"><img src=".github/assets/docs-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Docs</a>&nbsp;&nbsp;
  <a href="https://app.vmarea.com"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/dashboard-dark.svg"><img src=".github/assets/dashboard-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Dashboard</a>&nbsp;&nbsp;
  <a href="https://status.vmarea.com"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/status-dark.svg"><img src=".github/assets/status-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Status</a>&nbsp;&nbsp;
  <a href="https://vmarea.com/en/contact/"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/support-dark.svg"><img src=".github/assets/support-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Support</a>&nbsp;&nbsp;
  <a href="CHANGELOG.md"><picture><source media="(prefers-color-scheme: dark)" srcset=".github/assets/changelog-dark.svg"><img src=".github/assets/changelog-light.svg" alt="" width="16" height="16" align="absmiddle"></picture>&nbsp;Changelog</a>
</p>

## Install

```sh
npm install @vmarea/sdk    # Node 20 or later
pip install vmarea         # Python 3.10 or later
```

[Create an API key](https://app.vmarea.com/api-keys) with the `sandboxes:write` scope and set it as `VMAREA_API_KEY`.

## Run a command in a sandbox

TypeScript:

```ts
import { VMArea } from "@vmarea/sdk";

const vmarea = new VMArea(); // reads VMAREA_API_KEY
const sandbox = await vmarea.sandboxes.create({ template: "base", timeoutSeconds: 300 });
const run = await vmarea.sandboxes.exec(sandbox.id, { cmd: "echo hello" });
console.log(run.stdout); // hello
await vmarea.sandboxes.kill(sandbox.id);
```

Python:

```python
from vmarea import VMArea

client = VMArea()  # reads VMAREA_API_KEY
sandbox = client.sandboxes.create(template="base", timeout_seconds=300)
run = client.sandboxes.exec(sandbox["id"], "echo hello")
print(run["stdout"])  # hello
client.sandboxes.kill(sandbox["id"])
```

A sandbox is billed per second while it runs. See [pricing](https://vmarea.com/en/pricing/).

## Packages

| Package | Reference | Guide |
|---|---|---|
| `@vmarea/sdk` | [TypeScript README](packages/typescript/README.md) | [TypeScript SDK](https://docs.vmarea.com/en/sdks/typescript/) |
| `vmarea`, sync and async | [Python README](python/README.md) | [Python SDK](https://docs.vmarea.com/en/sdks/python/) |

For other languages there is the [HTTP API](https://docs.vmarea.com/en/api/). Code that already uses the E2B SDK can keep it: [set two environment variables](https://docs.vmarea.com/en/sandboxes/e2b-sdk/).

Both SDKs are in beta until version 1.0, so a minor version can change the interface. Changes are listed in the changelogs for [TypeScript](packages/typescript/CHANGELOG.md) and [Python](python/CHANGELOG.md).

## Support

Report bugs and ask questions in the [issues](https://github.com/VMArea/sdks/issues). For anything about your account, write to [hello@vmarea.com](mailto:hello@vmarea.com). Report security problems to [security@vmarea.com](mailto:security@vmarea.com), not in an issue.

To work on the code, see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache 2.0](LICENSE). Copyright 2026 RENEWBYTE LABS LTD.
