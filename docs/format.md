# The status file, version 2

One JSON file describes all servers. Whoever writes it decides what is healthy and why; the integration only shows the result.

Three rules apply everywhere:

- **`null` means unknown.** The entity exists and shows "unknown". Write `null` when you could not find out, never `0` or `false`.
- **A missing field means the value does not exist.** There is no entity for it. A server without a temperature sensor simply has no `temperature`.
- **Unknown extra fields are ignored.** A wrong type is an error, and then the whole file is refused: half of a status would be misleading.

```json
{
  "version": 2,
  "time": "2026-12-15T17:33:00Z",
  "complete": true,
  "alerts": [
    {
      "name": "ContainerDown",
      "server": "docker_a",
      "severity": "critical",
      "text": "Container wiki is not running",
      "since": "2026-12-15T17:20:00Z"
    }
  ],
  "servers": {
    "docker_a": {
      "name": "Docker A",
      "health": "red",
      "reason": "Container wiki is not running",
      "online": true,
      "cpu": 2,
      "memory": 36,
      "containers": {
        "wiki": {"running": false},
        "media": {"running": true, "healthy": true}
      }
    },
    "pi_a": {
      "name": "Pi A",
      "health": null,
      "reason": "Not reachable",
      "online": false,
      "cpu": null
    }
  }
}
```

## Top level

Every field but the last is required.

| Field | Type | Meaning |
|---|---|---|
| `version` | number | Always `2`. A file with another version is refused. |
| `time` | time | When the file was written. If it is more than 180 seconds old, or more than 60 seconds ahead of Home Assistant's clock, all values become unavailable. |
| `complete` | boolean | `false` if a source could not be asked, so something may be missing from the file. While it is `false`, the integration deletes nothing. |
| `alerts` | list or `null` | All active alerts. Empty if there are none, `null` if unknown. |
| `servers` | object | The servers by key. |
| `accepts_acknowledgements` | boolean | `true` if the server takes [acknowledgements](#acknowledgements). Missing means `false`. |

Times follow ISO 8601 and need a time zone, such as `2026-12-15T17:33:00Z`.

A server key consists of `a-z`, `0-9` and single underscores, because it becomes part of the entity IDs: `docker_a` leads to `sensor.docker_a_cpu`. Renaming a key creates new entities.

## Alerts

| Field | Type | Meaning |
|---|---|---|
| `name` | text, required | Name of the alert. |
| `text` | text, required | What is wrong. |
| `since` | time, required | When it started. |
| `server` | text or `null` | Key of the server. |
| `severity` | text or `null` | Any word you like. |

## Servers

Only `name` (text) is required. Everything else may be missing or `null`.

| Field | Type | Entity | Meaning |
|---|---|---|---|
| `health` | text | `sensor.<key>_health` | `green`, `fading`, `yellow` or `red`. `fading` is between green and yellow: every yellow finding clears by itself. |
| `clears_at` | time | `sensor.<key>_clears_at` | When the last of them clears. Only meaningful while `health` is `fading`; otherwise write `null`. |
| `reason` | text | `sensor.<key>_reason` | The most important reason in one sentence. Shortened to 255 characters. `null` shows as empty text while `health` is known. |
| `findings` | list of texts | attribute of `reason` | Everything that stands out. |
| `muted` | list of texts | attribute of `reason` | Known and deliberately ignored. |
| `issues` | list | attribute of `reason` | What is wrong, one by one, see below. |
| `online` | boolean | `binary_sensor.<key>_online` | Whether the server answers. |
| `cpu` | number | `sensor.<key>_cpu` | Percent. |
| `memory` | number | `sensor.<key>_memory` | Percent. |
| `disk` | number | `sensor.<key>_disk` | Percent used. |
| `disk_path` | text | attribute `path` of `disk` | Which file system that is. |
| `temperature` | number | `sensor.<key>_temperature` | Degrees Celsius. |
| `boot` | time | `sensor.<key>_boot` | Last start. |
| `updates` | number | `sensor.<key>_updates` | Pending packages. |
| `image_updates` | number | `sensor.<key>_image_updates` | Containers with a newer image. |
| `reboot_required` | boolean | `binary_sensor.<key>_reboot_required` | |
| `undervoltage` | boolean | `binary_sensor.<key>_undervoltage` | `true` is a problem. |
| `mounts_ok` | number | `sensor.<key>_mounts` | Network mounts that work. |
| `mounts_total` | number | attribute `total` of `mounts` | How many there should be. |
| `mounts_missing` | list of texts | attribute `missing` of `mounts` | The ones that do not work. |
| `backup_ok` | boolean | `binary_sensor.<key>_backup_problem` | On if `false`. |
| `backup_time` | time | `sensor.<key>_backup_time` | Last backup. |
| `storage` | number | `sensor.<key>_storage` | Percent used of the fullest storage, for hypervisors. |
| `storage_name` | text | attribute `storage_name` of `storage` | Which storage that is. |
| `disks_ok` | boolean | `binary_sensor.<key>_disks_problem` | On if `false`, for example after a SMART error. |
| `containers` | object | `binary_sensor.<key>_container_<name>` | By container name, see below. |
| `guests` | object | `binary_sensor.<key>_guest_<name>` | By number, see below. |
| `services` | object | `binary_sensor.<key>_service_<name>` | By name, the value is `true`, `false` or `null`. |

Write `null` instead of the whole object when a server does not answer: its containers are unknown then, not gone.

### Issues

`findings` is for reading, `issues` is for acting: each one has an ID and can be [acknowledged](#acknowledgements). Put the open ones first.

| Field | Type | Meaning |
|---|---|---|
| `id` | text, required | Stays the same as long as it is the same issue, and is unique within the server. |
| `severity` | text, required | `red` or `yellow`. |
| `text` | text, required | What is wrong. |
| `acknowledged` | boolean, required | Somebody has seen it, or it is planned. |
| `acknowledged_at` | time or `null` | When somebody acknowledged it. |
| `planned_until` | time or `null` | End of the planned maintenance that explains it. |
| `clears_at` | time or `null` | When the issue clears by itself, if it does. |

An acknowledged issue stays in the list, and `health` stays what it is.

### Containers

All of them boolean, and all may be missing or `null`.

| Field | Meaning |
|---|---|
| `running` | The state of the entity. |
| `healthy` | Result of the container's health check. |
| `image_update` | A newer image is available. |
| `expected_off` | It is off on purpose. |

### Guests

Virtual machines and containers of a hypervisor. The key is their number, which stays the same when a guest is renamed. `name` (text) is required, `running` and `expected_off` work as they do for containers.

## Acknowledgements

Optional. With `accepts_acknowledgements` set to `true`, the actions `homelab_status.acknowledge` and `homelab_status.unacknowledge` send an order to your web server. It is a `PUT` request to the folder `acknowledge` next to the status file, with the same token and a random name of 32 hexadecimal digits:

```text
PUT https://192.0.2.20:8443/acknowledge/3f2b8c1d5e6f47a0b9c8d7e6f5a4b3c2

{"action": "acknowledge", "server": "docker_a", "issues": ["restarts:radio"]}
```

`action` is `acknowledge` or `unacknowledge`. Any answer from 200 to 299 means the order has arrived; a web server that stores the file is enough. Whoever writes the status file then reads the orders, deletes them, and decides how long an acknowledgement lasts and whether it silences notifications. The integration shows the result with the next status file, so write one and push right after an order arrives.

Treat the content as input from outside: ignore servers and issues you do not know.

## When something disappears

An entry that is no longer in the file becomes unavailable. After 24 hours the integration deletes its entity, and the device once a server has no entities left. Only complete files count, and `null` instead of an object keeps everything in it.
