# vmarea

Python client for the VMArea API (sandboxes, CI, servers, billing). Sync and async, built on httpx.

```python
from vmarea import VMArea

client = VMArea()  # reads VMAREA_API_KEY
sb = client.sandboxes.create(template="python", timeout_seconds=300)
print(client.sandboxes.exec(sb["id"], "python -c 'print(2+2)'")["stdout"])
client.sandboxes.kill(sb["id"])
```

Async: `from vmarea import AsyncVMArea`, then `await client.sandboxes.create(...)`.
Pagination: `for vm in client.vms.iter(): ...`. Errors derive from `vmarea.VMAreaError` and carry `code`, `status`, `request_id`.
See the repository README for details.
