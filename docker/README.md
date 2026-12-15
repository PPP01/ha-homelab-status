# A throwaway Home Assistant

The test package ships an older Home Assistant than the newest release. This instance runs the newest one, with the integration straight from the working tree and a server that delivers the example file.

```bash
export HA_TEST_CONFIG=$(mktemp -d)
docker compose -f docker/compose.yaml up -d
docker logs homelab-status-example   # address, fingerprint and token
```

Open <http://127.0.0.1:8125>, create any user and add **Homelab Status**. It is only reachable from this machine.

- Let the data grow old: `docker exec homelab-status-example touch /tmp/stop-the-clock`. Within four minutes everything except the connection and the last push becomes unavailable. Remove the file to go on.
- Load changed code: `docker restart homelab-status-test`.
- Messages of the integration: `docker logs homelab-status-test 2>&1 | grep homelab_status`.
- Clean up: `docker compose -f docker/compose.yaml down`, then delete the folder.
