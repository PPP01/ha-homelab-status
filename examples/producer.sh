#!/bin/sh
# Writes the status of the machine it runs on to standard output, in the format
# described in docs/format.md. Needs Linux and jq. It is a starting point: with
# several servers, something like Prometheus is the better source.
#
# Never write straight into the published file, or Home Assistant may catch half
# of it. Write next to it and rename:
#
#   producer.sh > /srv/status/.new && mv /srv/status/.new /srv/status/status.json
#
# Run it once a minute. Data older than three minutes counts as outdated.

NAME=${NAME:-$(uname -n)}
DISK=${DISK:-/}                 # mount point to watch
DISK_LIMIT=${DISK_LIMIT:-90}    # percent; from here on the health is red

# Keys allow a-z, 0-9 and single underscores, because they end up in entity IDs.
key=$(printf '%s' "$NAME" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '_' | sed 's/^_//; s/_$//')

# A value that cannot be read stays empty and becomes null below, never 0.
cpu_times() { awk '$1 == "cpu" { print $5 + $6, $2 + $3 + $4 + $5 + $6 + $7 + $8 + $9 }' /proc/stat; }
before=$(cpu_times)
sleep 1
cpu=$(echo "$before $(cpu_times)" | awk 'NF == 4 && $4 > $2 { printf "%.0f", 100 - 100 * ($3 - $1) / ($4 - $2) }')
memory=$(awk '/^MemTotal:/ { total = $2 } /^MemAvailable:/ { free = $2 }
    END { if (total && free != "") printf "%.0f", 100 - 100 * free / total }' /proc/meminfo)
disk=$(df -P "$DISK" 2>/dev/null | awk 'NR == 2 { print $5 + 0 }')
boot=$(awk '$1 == "btime" { print $2 }' /proc/stat)

jq -n --arg key "$key" --arg name "$NAME" --arg path "$DISK" --argjson limit "$DISK_LIMIT" \
    --arg cpu "$cpu" --arg memory "$memory" --arg disk "$disk" --arg boot "$boot" '
    def number: if . == "" then null else tonumber end;
    ($disk | number) as $disk
    | {
        version: 1,
        time: (now | todate),
        complete: true,
        alerts: [],
        servers: {($key): {
            name: $name,
            health: (if $disk == null then null elif $disk >= $limit then "red" else "green" end),
            reason: (if $disk == null then "Disk usage of \($path) is unknown"
                elif $disk >= $limit then "Disk \($path) is \($disk) % full"
                else null end),
            online: true,
            cpu: ($cpu | number),
            memory: ($memory | number),
            disk: $disk,
            disk_path: $path,
            boot: (if $boot == "" then null else $boot | tonumber | todate end)
        }}
    }'
