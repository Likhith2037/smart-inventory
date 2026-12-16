"""Bounded startup probe for CI."""
import time
from urllib.request import urlopen
for attempt in range(30):
    try:
        with urlopen("http://127.0.0.1:8001/api/ready/", timeout=2) as response:
            if response.status == 200:
                break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("Application did not become ready within 30 probes.")
