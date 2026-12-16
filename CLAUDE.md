# ha-homelab-status

Home Assistant integration that shows the state of servers from one JSON file, fetched over HTTPS. `docs/format.md` describes that file.

## Rules

- **No judgement here.** The integration shows what the file says. Thresholds, reasons and exceptions belong to whoever writes the file.
- **`null` means unknown** — never 0, off or green. A missing field means the value does not exist, so there is no entity.
- **`model.py`, `catalog.py` and `cleanup.py` never import Home Assistant**, not even indirectly. `lint-imports` checks it.
- **Public Home Assistant interfaces only.** Display only: `sensor` and `binary_sensor`. The one exception is acknowledging: it sends an order for a person, never for an automation, and never shows a result before the file does.
- **The token and the webhook address never reach a log, an exception text or this repository.** Only the setup dialog shows the webhook address.
- **This repository is public.** No real host names, addresses or local paths, not in tests, comments or commit messages either. Examples use invented names and `192.0.2.0/24`.
- Everything is in English, including commit messages (imperative subject of at most 50 characters, body explains why). Push, tag and publish only on the maintainer's explicit go-ahead.

## Tests

```bash
uv venv --python 3.14 .venv
uv pip install -r requirements_test.txt
./check
```

The test package ships an older Home Assistant than the newest release. Check changes in the throwaway instance under `docker/` as well.
