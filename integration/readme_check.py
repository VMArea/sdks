"""Runs every fenced "python run" block of a README against the real API harness (VMAREA_TEST_ENV)."""
import json
import os
import re
import subprocess
import sys
import tempfile

readme = sys.argv[1]
env = json.load(open(os.environ["VMAREA_TEST_ENV"]))
blocks = re.findall(r"```python run\n(.*?)```", open(readme).read(), re.S)
failed = 0
for i, code in enumerate(blocks):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
    r = subprocess.run([sys.executable, f.name], capture_output=True, text=True, env={**os.environ, "VMAREA_API_KEY": env["apiKey"], "VMAREA_API_URL": env["apiUrl"]})
    print(f"block {i}: {'ok' if r.returncode == 0 else 'FAILED'}\n{r.stdout}{r.stderr}")
    failed += r.returncode != 0
    os.unlink(f.name)
print(f"{len(blocks)} blocks, {failed} failed")
sys.exit(1 if failed or not blocks else 0)
