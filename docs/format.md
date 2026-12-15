# The status file, version 1

One JSON file describes all servers. Whoever writes it decides what is healthy and why; the integration only shows the result.

Three rules apply everywhere:

- **`null` means unknown.** The entity exists and shows "unknown". Write `null` when you could not find out, never `0` or `false`.
- **A missing field means the value does not exist.** There is no entity for it. A server without a temperature sensor simply has no `temperature`.
- **Unknown extra fields are ignored.** A wrong type is an error, and then the whole file is refused: half of a status would be misleading.

```json
{
  "version": 1,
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

Every field is required.

| Field | Type | Meaning |
|---|---|---|
| `version` | number | Always `1`. |
| `time` | time | When the file was written. If it is more than 180 seconds old, or more than 60 seconds ahead of Home Assistant's clock, all values become unavailable. |
| `complete` | boolean | `false` if a source could not be asked, so something may be missing from the file. While it is `false`, the integration deletes nothing. |
| `alerts` | list or `null` | All active alerts. Empty if there are none, `null` if unknown. |
| `servers` | object | The servers by key. |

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
| `health` | text | `sensor.<key>_health` | `green`, `yellow` or `red`. |
| `reason` | text | `sensor.<key>_reason` | The most important reason in one sentence. Shortened to 255 characters. `null` shows as empty text while `health` is known. |
| `findings` | list of texts | attribute of `reason` | Everything that stands out. |
| `muted` | list of texts | attribute of `reason` | Known and deliberately ignored. |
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

## When something disappears

An entry that is no longer in the file becomes unavailable. After 24 hours the integration deletes its entity, and the device once a server has no entities left. Only complete files count, and `null` instead of an object keeps everything in it.
