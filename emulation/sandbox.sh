#!/bin/bash
# Run one command in a throwaway space, as root:
#   sandbox.sh COMMAND...
# It has its own network, processes and Open vSwitch. When the script ends, all of
# that disappears. The machine's real network is never visible from inside.
set -e
if [ "$1" != inside ]; then
    exec unshare --net --mount --pid --fork --mount-proc --kill-child "$0" inside "$@"
fi
shift
for folder in /run/openvswitch /etc/openvswitch /var/log/openvswitch; do
    mount -t tmpfs none "$folder"  # hides the machine's own Open vSwitch
done
for folder in /proc/sys/kernel /proc/sys/fs; do
    mount --bind "$folder" "$folder"
    mount -o remount,ro,bind "$folder"  # stops Mininet changing machine-wide settings
done
ip link set lo up
ovsdb-tool create /etc/openvswitch/conf.db /usr/share/openvswitch/vswitch.ovsschema
ovsdb-server --remote=punix:/run/openvswitch/db.sock --pidfile --detach --log-file -vconsole:err
ovs-vsctl --no-wait init
ovs-vswitchd --pidfile --detach --log-file -vconsole:err
"${@}"
