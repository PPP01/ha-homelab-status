# Changelog

## 0.3.0 — 2026-12-17

- Reads format version 2 only; a version 1 file is refused. See `docs/format.md`
- When upgrading, update the integration first and the producer of the file second; the data is unavailable in between
- Adds the health value `fading`: the server has only yellow findings and every one of them clears by itself
- Adds the sensor `clears_at` for the time the last of them clears, and `clears_at` for each issue in the attribute `issues` of the reason sensor

## 0.2.0 — 2026-12-16

- Shows each issue with its ID and whether it is acknowledged, in the attribute `issues` of the reason sensor
- Adds the actions `homelab_status.acknowledge` and `homelab_status.unacknowledge`, for servers that support them

## 0.1.0 — 2026-12-16

First version.

- Fetches one JSON file over HTTPS, once a minute and right after a push to a webhook
- Accepts a self-signed certificate by its fingerprint
- Creates a device for each server with health, usage, containers, guests and services
- Shows alerts, the connection and the age of the data
- Deletes entities that have been missing for a day
