#!/usr/bin/env python3
"""Exercise the actual InterfacesRemoved callback with real libdbus/GLib.

Run on a development host with cc, pkg-config, dbus-1 and glib-2.0 headers.
The device/transport state and logging hooks are test doubles; no daemon is used.
"""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "plugins/accessories/bluetooth-bluez5.c").read_text()
start = source.rindex("static DBusHandlerResult interfaces_removed_cb(")
end = source.index("static DBusHandlerResult card_added_cb(", start)
callback = source[start:end]

prefix = r'''
#include <dbus/dbus.h>
#include <glib.h>
#include <string.h>
#define BLUEZ_DEVICE_INTERFACE "org.bluez.Device1"
#define BLUEZ_MEDIA_TRANSPORT_INTERFACE "org.bluez.MediaTransport1"
#define BT_ASSERT_ITER(i, t) g_assert_cmpint(dbus_message_iter_get_arg_type(i), ==, t)
#define BT_ERROR(...) ((void)0)
#define BT_TRACE(...) ((void)0)
#define BT_DEBUG(...) ((void)0)
enum { BT_STATE_DISCONNECTED, BT_STATE_CONNECTED, BT_STATE_IDLE, BT_STATE_ACTIVE };
struct bt_device { char *path; int uuid; int state; };
struct bt_transport { char *path; struct bt_device *device; };
static GHashTable *bt_devices, *bt_transports;
static unsigned device_freed, transport_freed, transitions;
static void bt_device_free(gpointer p) {
    struct bt_device *d = p;
    ++device_freed;
    g_free(d->path);
    g_free(d);
}
static void bt_transport_free(gpointer p) {
    struct bt_transport *t = p;
    ++transport_freed;
    g_free(t->path);
    g_free(t);
}
static void bt_state_changed(struct bt_device *d, int state) {
    ++transitions;
    d->state = state;
}
'''

suffix = r'''
#define DEV "/org/bluez/hci0/dev_00_7F_1D_27_E2_BE"
#define TR DEV "/fd0"
#define BAT "org.bluez.Battery1"
#define PROP "org.freedesktop.DBus.Properties"
#define DEV_IF BLUEZ_DEVICE_INTERFACE
#define TR_IF BLUEZ_MEDIA_TRANSPORT_INTERFACE

static void run(const char *label, const char *path, const char *const *names,
                unsigned n, gboolean has_transport, int initial_state,
                unsigned expected_device_free, unsigned expected_transport_free,
                int expected_state, gboolean invalid) {
    struct bt_device *d = g_new0(struct bt_device, 1);
    struct bt_transport *t = NULL;
    DBusMessage *msg;
    DBusMessageIter args, array;
    unsigned i;
    bt_devices = g_hash_table_new_full(g_str_hash, g_str_equal, NULL, bt_device_free);
    bt_transports = g_hash_table_new_full(g_str_hash, g_str_equal, NULL, bt_transport_free);
    d->path = g_strdup(DEV);
    d->uuid = 0x1234;
    d->state = initial_state;
    g_hash_table_insert(bt_devices, d->path, d);
    if (has_transport) {
        t = g_new0(struct bt_transport, 1);
        t->path = g_strdup(TR);
        t->device = d;
        g_hash_table_insert(bt_transports, t->path, t);
    }
    device_freed = transport_freed = transitions = 0;
    msg = dbus_message_new_signal("/", "org.freedesktop.DBus.ObjectManager", "InterfacesRemoved");
    g_assert_nonnull(msg);
    dbus_message_iter_init_append(msg, &args);
    g_assert_true(dbus_message_iter_append_basic(&args, DBUS_TYPE_OBJECT_PATH, &path));
    if (!invalid) {
        g_assert_true(dbus_message_iter_open_container(&args, DBUS_TYPE_ARRAY, "s", &array));
        for (i = 0; i < n; ++i)
            g_assert_true(dbus_message_iter_append_basic(&array, DBUS_TYPE_STRING, &names[i]));
        g_assert_true(dbus_message_iter_close_container(&args, &array));
    }
    g_assert_cmpint(interfaces_removed_cb(NULL, msg, NULL), ==,
                    invalid ? DBUS_HANDLER_RESULT_NOT_YET_HANDLED : DBUS_HANDLER_RESULT_HANDLED);
    dbus_message_unref(msg);
    g_assert_cmpuint(device_freed, ==, expected_device_free);
    g_assert_cmpuint(transport_freed, ==, expected_transport_free);
    g_assert_cmpuint(transitions, ==, expected_device_free + expected_transport_free);
    g_assert_cmpuint(g_hash_table_size(bt_devices), ==, 1 - expected_device_free);
    g_assert_cmpuint(g_hash_table_size(bt_transports), ==, (unsigned)has_transport - expected_transport_free);
    if (!expected_device_free) {
        g_assert_true(g_hash_table_lookup(bt_devices, DEV) == d);
        g_assert_cmpint(d->uuid, ==, 0x1234);
        g_assert_cmpint(d->state, ==, expected_state);
    }
    if (has_transport && !expected_transport_free)
        g_assert_true(g_hash_table_lookup(bt_transports, TR) == t);
    g_hash_table_destroy(bt_transports);
    g_hash_table_destroy(bt_devices);
    g_print("PASS: %s\n", label);
}
int main(void) {
    const char *bat[] = { BAT };
    const char *other[] = { PROP };
    const char *dev[] = { DEV_IF };
    const char *tr[] = { TR_IF };
    const char *mixdev[] = { PROP, BAT, DEV_IF };
    const char *mixtr[] = { TR_IF, PROP };
    const char *mixed[] = { BAT, TR_IF, DEV_IF };
    run("Battery1 only: preserve device and UUID", DEV, bat, 1, FALSE, BT_STATE_CONNECTED, 0, 0, BT_STATE_CONNECTED, FALSE);
    run("Battery1 while transport exists", DEV, bat, 1, TRUE, BT_STATE_ACTIVE, 0, 0, BT_STATE_ACTIVE, FALSE);
    run("unrelated device interface", DEV, other, 1, FALSE, BT_STATE_CONNECTED, 0, 0, BT_STATE_CONNECTED, FALSE);
    run("empty array", DEV, NULL, 0, FALSE, BT_STATE_CONNECTED, 0, 0, BT_STATE_CONNECTED, FALSE);
    run("Device1 removal", DEV, dev, 1, FALSE, BT_STATE_CONNECTED, 1, 0, 0, FALSE);
    run("Device1 last in array", DEV, mixdev, 3, FALSE, BT_STATE_CONNECTED, 1, 0, 0, FALSE);
    run("unrelated transport interface", TR, other, 1, TRUE, BT_STATE_ACTIVE, 0, 0, BT_STATE_ACTIVE, FALSE);
    run("MediaTransport1 on device path", DEV, tr, 1, FALSE, BT_STATE_CONNECTED, 0, 0, BT_STATE_CONNECTED, FALSE);
    run("Device1 on transport path", TR, dev, 1, TRUE, BT_STATE_ACTIVE, 0, 0, BT_STATE_ACTIVE, FALSE);
    run("transport removal: active to connected", TR, tr, 1, TRUE, BT_STATE_ACTIVE, 0, 1, BT_STATE_CONNECTED, FALSE);
    run("transport removal: remains disconnected", TR, mixtr, 2, TRUE, BT_STATE_DISCONNECTED, 0, 1, BT_STATE_DISCONNECTED, FALSE);
    run("mixed array: device path", DEV, mixed, 3, FALSE, BT_STATE_CONNECTED, 1, 0, 0, FALSE);
    run("mixed array: transport path", TR, mixed, 3, TRUE, BT_STATE_ACTIVE, 0, 1, BT_STATE_CONNECTED, FALSE);
    run("unknown path", "/org/bluez/unknown", dev, 1, TRUE, BT_STATE_ACTIVE, 0, 0, BT_STATE_ACTIVE, FALSE);
    run("invalid signature", DEV, NULL, 0, FALSE, BT_STATE_CONNECTED, 0, 0, BT_STATE_CONNECTED, TRUE);
    return 0;
}
'''

flags = shlex.split(subprocess.check_output(
    ["pkg-config", "--cflags", "--libs", "dbus-1", "glib-2.0"], text=True))
with tempfile.TemporaryDirectory(prefix="ohm-interfaces-") as directory:
    cfile = Path(directory) / "test.c"
    binary = Path(directory) / "test"
    cfile.write_text(prefix + callback + suffix)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", str(cfile), "-o", str(binary)] + flags,
                   check=True)
    subprocess.run([str(binary)], check=True)
