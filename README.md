# Homelab Status

Shows the state of your servers in Home Assistant: health, usage, containers, guests, backups and active alerts. It reads one JSON file that your own monitoring writes, so it works with Prometheus, a shell script or anything else that can produce JSON.

```text
your monitoring ──writes──> status.json <──HTTPS, once a minute── Home Assistant
       └────────────"something changed"─────webhook────────────────────┘
```

The integration makes no judgements of its own. What counts as red, and why, is decided where the file is written. It displays, and it can pass on that you have seen an issue. Nothing else on your servers can be changed from here.

## What you need

- Home Assistant 2026.10 or newer
- Something that writes the file once a minute — see [the format](docs/format.md) and the [example script](examples/producer.sh)
- A web server that delivers it over HTTPS and checks a token — see the [nginx example](examples/nginx.conf)

## Installation

1. In HACS, open the menu at the top right and choose **Custom repositories**.
2. Add `https://github.com/PPP01/ha-homelab-status` with the type **Integration**.
3. Install **Homelab Status** and restart Home Assistant.

Without HACS, copy `custom_components/homelab_status` into the `custom_components` folder of your configuration.

## Setup

### 1. Certificate and token

On the machine with the web server:

```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -days 3650 -subj "/CN=homelab-status" -keyout tls.key -out tls.crt
openssl x509 -in tls.crt -noout -fingerprint -sha256   # you need this in step 2
printf '"Bearer %s" 1;\n' "$(openssl rand -hex 32)" > token.map
chmod 600 tls.key token.map
```

The token is the part after `Bearer` in `token.map`. With the fingerprint, Home Assistant accepts exactly this certificate, no matter what name or address the server has. If you use a certificate from a public authority, leave the fingerprint empty.

### 2. Home Assistant

Go to **Settings → Devices & services → Add integration → Homelab Status** and enter the address, such as `https://192.0.2.20:8443/status.json`, the fingerprint and the token. Home Assistant fetches the file once before it saves anything.

### 3. Push, if you like

The last step of the dialog shows a webhook address. Call it whenever something changes, and Home Assistant fetches the file right away instead of within a minute:

```bash
curl -fsS -m 5 -X POST "$WEBHOOK_URL"
```

The address is a secret, and it only works from your local network. The call carries no data. Somebody who knows the address can cause an extra fetch, nothing more. You can look it up later under **Reconfigure**.

## Entities

Each server becomes a device. Which entities it has depends on the fields in the file; [the format](docs/format.md) lists them all. The device **Homelab Status** has the overall view:

| Entity | Shows |
|---|---|
| `sensor.homelab_status_alerts` | Number of active alerts, with all of them in the attribute `alerts` |
| `sensor.homelab_status_connection` | `ok`, or why there is no data |
| `sensor.homelab_status_evaluated` | When the file was written |
| `binary_sensor.homelab_status_complete` | Whether all sources could be asked |
| `sensor.homelab_status_last_push` | When the webhook was last called |

Entity IDs do not depend on the language of your installation, so dashboards can be shared.

"Unknown" and "unavailable" mean different things: **unknown** is a value your monitoring could not determine, **unavailable** means there is no current file, or the entry is no longer in it.

## Acknowledge issues

If your monitoring supports it, you can mark an issue as read, as in Icinga. It stays visible, and your monitoring can stop notifying about it.

```yaml
action: homelab_status.acknowledge
data:
  server: docker_a
  issue: restarts:radio   # leave it out for all open issues of the server
```

`homelab_status.unacknowledge` takes it back. The IDs are in the attribute `issues` of `sensor.<key>_reason`, together with the state of each issue. Only a signed-in administrator can call these actions; automations cannot, because an acknowledgement means that a person has seen the issue.

How long it lasts is up to your monitoring. [The format](docs/format.md#acknowledgements) describes what it has to do.

## When there is no data

Look at `sensor.homelab_status_connection`:

| State | Meaning |
|---|---|
| `cannot_connect` | The server does not answer, or not with the file. The log has the status code. |
| `wrong_certificate` | The certificate does not match. The token was not sent. After renewing the certificate, enter the new fingerprint under **Reconfigure**. |
| `invalid_auth` | The server refused the token. |
| `invalid_data` | The file does not follow the format. The log names the place, such as `servers.docker_a.cpu`. |
| `stale` | The file is more than three minutes old or from the future. Either nobody writes it any more, or a clock is wrong. |

If the first fetch after a restart fails, Home Assistant shows the reason on the integration page and keeps trying.

## Development

See [CLAUDE.md](CLAUDE.md) for the rules and [docker/README.md](docker/README.md) for a throwaway Home Assistant.

## License

MIT
