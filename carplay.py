#!/usr/bin/env python3
"""Switch on wired Apple CarPlay on a Magneti Marelli SMEG+ iV2 (firmware SMEG6.1.D.R8).

Read README.md first. Tested on one car. Use at your own risk.
"""
import argparse
import gzip
import os
import re
import sys
import time

from car import SETTINGS_DIR, Car, find
from smegfiles import (FILES, Problem, edited, load_backup, read_cd, read_settings,
                       require_tested, short)

STICK = "/bd0"  # the USB stick, as the car sees it
PORT = 0x02184184  # i.MX6 USB port status register (read only here)


def confirm(word, what):
    print("\n" + what)
    if input("Type %s to go ahead, anything else to stop: " % word).strip() != word:
        raise Problem("stopped, nothing was done")


def connect(a):
    ip = a.car
    if not ip:
        found = find()
        if len(found) != 1:
            raise Problem("found %s. Check the hotspot and the car's Internet option, "
                          "or give the address with --car" % (found or "no car on the hotspot"))
        ip = found[0]
    print("Connecting to", ip)
    return Car(ip, a.port)


def car_is(c, files, folder=SETTINGS_DIR):
    return all(c.same("%s/%s" % (folder, f), files[f]) for f in FILES)


def stick_holds(c, folder, files):
    path = "%s/%s" % (STICK, folder)
    there = c.listing(path)
    if there is None:
        raise Problem("the stick has no '%s' folder, or it is not in the car" % folder)
    if sorted(there) != sorted(FILES):
        raise Problem("the stick's '%s' folder must hold exactly the 4 files, it has: %s"
                      % (folder, ", ".join(sorted(there)) or "nothing"))
    if not car_is(c, files, path):
        raise Problem("the files in the stick's '%s' folder are not the expected ones" % folder)


def copy_in(c, folder):
    t, _ = c.text('cp "%s/%s/*","%s"' % (STICK, folder, SETTINGS_DIR), 30)
    print("\n".join("  " + l for l in t.split("\n") if l.startswith("copying")))
    time.sleep(2)


def cmd_find(a):
    print("Answering on the hotspot:", ", ".join(find()) or "nothing")


def cmd_backup(a):
    c = connect(a)
    try:
        there = c.listing(STICK)
        if there is None:
            raise Problem("the car does not see a USB stick")
        if any(".sqlite" in n for n in there):
            raise Problem("the stick already holds a backup. Use an empty one, so nothing is overwritten")
        want = c.listing(SETTINGS_DIR)
        if not want:
            raise Problem("the settings folder was not found, this is probably a different unit")
        # source first, destination second: this only writes to the stick
        c.text('cp "%s/*","%s"' % (SETTINGS_DIR, STICK), 75)
        got = c.listing(STICK) or {}
        wrong = [n for n in want if got.get(n) != want[n]]
        if wrong:
            raise Problem("these files did not copy properly: " + ", ".join(wrong))
        print("Copied %d files to the stick. The car was not changed." % len(want))
    finally:
        c.close()


def cmd_check(a):
    originals, n = load_backup(a.backup)
    print("Backup is good: %d files match their checksums, software number is the tested one." % n)
    plains = {f: gzip.decompress(originals[f]) for f in FILES[::2]}
    for k, v in read_settings(plains).items():
        print("  %-24s %s" % (k, "on" if v == 1 else "off"))


def cmd_prepare(a):
    originals, _ = load_backup(a.backup)
    new, changes = edited(originals)
    if not changes:
        raise Problem("the CarPlay settings are already on in this backup, there is nothing to change")
    if not os.path.isdir(a.stick):
        raise Problem("stick not found: %s" % a.stick)
    for folder in ("new", "orig"):
        p = os.path.join(a.stick, folder)
        if os.path.isdir(p) and os.listdir(p):
            raise Problem("%s already exists and is not empty. Look at it first, "
                          "then use an empty stick or move it away" % p)
    print("Rows that will change:")
    for f, old, now in changes:
        print("  %s\n    before %s\n    after  %s" % (f, short(old), short(now)))
    for folder, files in (("new", new), ("orig", originals)):
        p = os.path.join(a.stick, folder)
        os.makedirs(p, exist_ok=True)
        for f in FILES:
            with open(os.path.join(p, f), "wb") as o:
                o.write(files[f])
                o.flush()
                os.fsync(o.fileno())
        for f in FILES:
            with open(os.path.join(p, f), "rb") as i:
                if i.read() != files[f]:
                    raise Problem("%s did not write properly to the stick" % f)
    print("Stick is ready. Eject it before you unplug it.")


def cmd_write(a):
    originals, _ = load_backup(a.backup)
    new, changes = edited(originals)
    if not changes:
        raise Problem("the CarPlay settings are already on in this backup")
    c = connect(a)
    try:
        require_tested(read_cd(c.read("version_history.sqlite")))
        stick_holds(c, "new", new)
        stick_holds(c, "orig", originals)
        if not car_is(c, originals):
            raise Problem("the car's settings changed since the backup. Make a new backup first")
        print("All checks passed: right version, stick is good, car matches your backup.")
        confirm("WRITE", "This copies 4 settings files into the car. Keep the ignition on.")
        ok = False
        try:
            copy_in(c, "new")
            ok = car_is(c, new)
            if ok:
                time.sleep(a.settle)
                ok = car_is(c, new)
        except (OSError, Problem) as e:
            print("Problem during the copy:", e)
        if not ok:
            c = restore(c, originals)
            raise Problem("the copy did not check out, so your original settings were put back")
        print("Written and checked twice. Next: restart (python3 carplay.py restart)")
    finally:
        c.close()


def restore(c, originals):
    """Put the originals back, reconnecting if needed. Returns the open connection."""
    print("Putting the original settings back...")
    for _ in range(5):
        try:
            copy_in(c, "orig")
            if car_is(c, originals):
                print("Original settings are back.")
                return c
        except (OSError, Problem) as e:
            print("  trying again:", e)
        time.sleep(2)
        try:
            c.close()
            c = Car(*c.address)
        except (OSError, Problem) as e:
            print("  reconnecting:", e)
    raise Problem("COULD NOT CONFIRM THE RESTORE. Do not restart the car or switch it off. "
                  "Reconnect and run: python3 carplay.py undo")


def cmd_undo(a):
    originals, _ = load_backup(a.backup)
    c = connect(a)
    try:
        require_tested(read_cd(c.read("version_history.sqlite")))
        stick_holds(c, "orig", originals)
        confirm("UNDO", "This puts the 4 original settings files back. Other settings changed "
                        "since the backup may go back too.")
        c = restore(c, originals)
        print("Next: restart (python3 carplay.py restart)")
    finally:
        c.close()


def live(c):
    return {f: c.read(f) for f in FILES[::2]}


def cmd_status(a):
    c = connect(a)
    try:
        print("Software number:", read_cd(c.read("version_history.sqlite")))
        for k, v in read_settings(live(c)).items():
            print("  %-24s %s" % (k, "on" if v == 1 else "off"))
    finally:
        c.close()


def cmd_restart(a):
    c = connect(a)
    try:
        require_tested(read_cd(c.read("version_history.sqlite")))
        live(c)  # refuses to restart if a settings file does not match its checksum
        confirm("RESTART", "The settings files are intact. This restarts the car's screen. Be parked.")
        c.send("reboot")
        print("Restart sent. The screen goes dark and comes back by itself.")
    finally:
        c.close()


def cmd_usb(a):
    """Watch the USB port. Only reads one status register."""
    c = connect(a)
    try:
        require_tested(read_cd(c.read("version_history.sqlite")))
        print("Watching the USB port for %d seconds. Plug the phone in now." % a.seconds)
        end, last, seen, linked = time.time() + a.seconds, None, False, False
        while time.time() < end:
            t, _ = c.text("d 0x%08x,4,4" % (PORT - 4), 3)
            m = re.search(r"%08x:\s+[0-9a-f]{8} ([0-9a-f]{8})" % (PORT - 4), t)
            if not m:
                raise Problem("could not read the USB port status")
            v = int(m[1], 16)
            state = ("connected" if v & 4 else "something is there, but no connection yet") if v & 1 else "nothing detected"
            seen, linked = seen or bool(v & 1), linked or bool(v & 4)
            if state != last:
                print(time.strftime("  %H:%M:%S"), state)
                last = state
        print("\nResult:", "the USB data link came up. The cable carries data." if linked else
              "the phone was noticed but the data link never came up. Try another cable first." if seen else
              "nothing was detected. The cable may be charge-only, or the plug is not making contact.")
    finally:
        c.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--car", help="address of the car, if it is not found by itself")
    p.add_argument("--port", type=int, default=23, help=argparse.SUPPRESS)
    p.add_argument("--settle", type=float, default=5, help=argparse.SUPPRESS)
    p.add_argument("--backup", default="backup", help="folder with your backup (default: backup)")
    s = p.add_subparsers(dest="cmd", required=True)
    for name, fn, text in (("find", cmd_find, "look for the car on the iPhone hotspot"),
                           ("backup", cmd_backup, "copy the car's settings to the USB stick"),
                           ("check", cmd_check, "check the backup on your computer"),
                           ("prepare", cmd_prepare, "put the edited and original files on the stick"),
                           ("write", cmd_write, "copy the edited files into the car (asks first)"),
                           ("restart", cmd_restart, "restart the car's screen (asks first)"),
                           ("status", cmd_status, "show whether CarPlay is switched on in the car"),
                           ("undo", cmd_undo, "put the original settings back (asks first)"),
                           ("usb", cmd_usb, "watch whether a phone connects over USB")):
        q = s.add_parser(name, help=text)
        q.set_defaults(fn=fn)
        if name == "prepare":
            q.add_argument("stick", help="where the stick is, for example /Volumes/CAR")
        if name == "usb":
            q.add_argument("--seconds", type=int, default=60)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Problem as e:
        print("\nSTOP:", e)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
