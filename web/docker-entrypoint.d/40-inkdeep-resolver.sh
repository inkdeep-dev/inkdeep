#!/bin/sh
set -eu

# Nginx resolves a proxy_pass host at startup unless the upstream is stored in
# a variable. Use the container's resolver so api can be re-resolved after a
# restart without restarting the web container too.
resolver="$(awk '$1 == "nameserver" { print $2; exit }' /etc/resolv.conf)"
if [ -z "$resolver" ]; then
    echo "No nameserver found in /etc/resolv.conf" >&2
    exit 1
fi

printf 'resolver %s valid=10s ipv6=off;\n' "$resolver" > /etc/nginx/conf.d/resolver.inc
