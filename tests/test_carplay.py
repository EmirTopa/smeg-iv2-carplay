"""Tests against a pretend car. No real car, and no real settings files, are used."""
import contextlib
import gzip
import io
import os
import re
import socketserver
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import carplay
import smegfiles as sf

D = "/USER_DATA/user_data/sqlite"


def db(sql):
    path = tempfile.mktemp(suffix=".sqlite")
    c = sqlite3.connect(path)
    c.executescript(sql)
    c.commit()
    c.close()
    with open(path, "rb") as f:
        b = f.read()
    os.remove(path)
    return b


def settings_files(cd="30468", filler=""):
    keys = "".join("INSERT INTO UP_Keys(Section,Name,IntValue) VALUES('AUX','%s',%d);" % kv for kv in
                   (("SVR_Apple_Dipo", 0), ("SVR_Apple_Dipo_On_Off", 0), ("SVR_Apple_Siri", 1)))
    keys += "".join("INSERT INTO UP_Keys(Section,Name,IntValue) VALUES('X%s','k%d',%d);" % (filler, i, i * 7919)
                    for i in range(400))
    plain = {
        "up_config.sqlite": db("CREATE TABLE UP_Keys(Section VARCHAR,Name VARCHAR,Idx INTEGER DEFAULT 0,"
                               "IntValue INTEGER,PRIMARY KEY(Section,Name,Idx));" + keys),
        "config_options.sqlite": db("CREATE TABLE sw_option(name VARCHAR,value INTEGER);"
                                    "INSERT INTO sw_option VALUES('SW_OPTION_IPOD_OUT',0),('SW_OPTION_USB',1);"),
        "version_history.sqlite": db("CREATE TABLE version_history(CD TEXT);"
                                     "INSERT INTO version_history VALUES('%s');" % cd)}
    out = {}
    for n, p in plain.items():
        out[n], out[n + ".inf"] = sf.pack(p), sf.make_inf(p)
    return out


class FakeCar(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, files, before=b"\r\n", after=b""):
        self.files, self.before, self.after = dict(files), before, after
        self.break_copies = 0      # damage this many copies into the car
        self.drop_after_copy = False
        self.rebooted, self.writes, self.portsc = False, [], 0x1C001000
        super().__init__(("127.0.0.1", 0), Shell)
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()


class Shell(socketserver.StreamRequestHandler):
    def handle(self):
        s, w = self.server, self.wfile.write
        w(b"\xff\xfb\x03\xff\xfb\x01\r\n-> ")
        for line in self.rfile:
            line = re.sub(rb"\xff[\xfb-\xfe].", b"", line).strip()
            cmd = line.decode("latin1")
            if cmd == "logout":
                return
            if cmd == "reboot":
                s.rebooted = True
                return
            if not cmd:
                w(b"\r\n-> ")
                continue
            value = 0
            w(line + s.before)
            m = re.match(r'(\w+) "([^"]*)"(?:,"([^"]*)")?$', cmd)
            if m and m[1] == "copy":
                if m[2] in s.files:
                    w(s.files[m[2]].replace(b"\r", b"\r\0").replace(b"\n", b"\r\n") + s.after)
                else:
                    value = -1
            elif m and m[1] == "ll":
                here = {p[len(m[2]) + 1:]: b for p, b in s.files.items() if p.startswith(m[2] + "/")}
                if not here and m[2] != "/bd0":
                    value = -1
                for n, b in here.items():
                    if "/" not in n:
                        w(b"-rwxrwxrwx  1 0       0       %d Dec 26 15:50 %s \r\n" % (len(b), n.encode()))
            elif m and m[1] == "cp":
                src, dst = m[2][:-2], m[3]
                s.writes.append(dst)
                bad = dst == D and s.break_copies > 0
                s.break_copies -= bad
                for p, b in list(s.files.items()):
                    if p.startswith(src + "/") and "/" not in p[len(src) + 1:]:
                        s.files[dst + p[len(src):]] = b[:-1] if bad else b
                if dst == D and s.drop_after_copy:
                    s.drop_after_copy = False
                    return
            elif cmd.startswith("d 0x"):
                w(b"0x02184180:  00000000 %08x 00000000 00000000   *................*\r\n" % s.portsc)
            w(b"value = %d = 0x%x\r\n-> " % (value, value & 0xFFFFFFFF))


class Base(unittest.TestCase):
    CAR = {}

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.backup, self.stick = os.path.join(t.name, "backup"), os.path.join(t.name, "stick")
        os.mkdir(self.backup)
        os.mkdir(self.stick)
        self.files = settings_files()
        self.save(self.files)
        self.car = FakeCar({D + "/" + n: b for n, b in self.files.items()}, **self.CAR)
        self.addCleanup(self.car.server_close)
        self.addCleanup(self.car.shutdown)

    def save(self, files):
        for n, b in files.items():
            with open(os.path.join(self.backup, n), "wb") as f:
                f.write(b)

    def go(self, *args, answer="no"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("builtins.input", return_value=answer), \
                mock.patch("time.sleep"):
            code = carplay.main(["--car", "127.0.0.1", "--port", str(self.car.server_address[1]),
                                 "--settle", "0", "--backup", self.backup] + list(args))
        self.out = out.getvalue()
        return code

    def plug_in_stick(self):
        self.assertEqual(self.go("prepare", self.stick), 0, self.out)
        for d in ("new", "orig"):
            for n in os.listdir(os.path.join(self.stick, d)):
                with open(os.path.join(self.stick, d, n), "rb") as f:
                    self.car.files["/bd0/%s/%s" % (d, n)] = f.read()

    def in_car(self):
        return {n: self.car.files[D + "/" + n] for n in self.files}

    def flags(self):
        return sf.read_settings({n: gzip.decompress(self.in_car()[n]) for n in sf.FILES[::2]})


class Files(Base):
    def test_checksum_known_values(self):
        self.assertEqual(sf.crc(b""), "0000")
        self.assertEqual(sf.crc(b"\x01"), "%02x%02x" % (sf._T[1] & 255, sf._T[1] >> 8))

    def test_check(self):
        self.assertEqual(self.go("check"), 0, self.out)

    def test_damaged_backup_is_refused(self):
        for n in ("up_config.sqlite", "up_config.sqlite.inf"):
            b = bytearray(self.files[n])
            b[len(b) // 2] ^= 1
            self.save({**self.files, n: bytes(b)})
            self.assertEqual(self.go("check"), 1, n)

    def test_other_version_is_refused(self):
        self.save(settings_files(cd="30490"))
        self.assertEqual(self.go("check"), 1)
        self.assertIn("30490", self.out)

    def test_only_three_values_change(self):
        new, changes = sf.edited({n: self.files[n] for n in sf.FILES})
        self.assertEqual(len(changes), 3)
        self.assertEqual(set(sf.read_settings({n: gzip.decompress(new[n]) for n in sf.FILES[::2]}).values()), {1})

    def test_prepare_never_overwrites(self):
        os.mkdir(os.path.join(self.stick, "new"))
        open(os.path.join(self.stick, "new", "mine.txt"), "w").close()
        self.assertEqual(self.go("prepare", self.stick), 1)


class CarTests(Base):
    def test_backup_only_writes_to_stick(self):
        self.assertEqual(self.go("backup"), 0, self.out)
        self.assertEqual(self.car.writes, ["/bd0"])
        self.assertEqual(self.go("backup"), 1)  # does not overwrite the first one
        self.assertEqual(self.car.writes, ["/bd0"])

    def test_write_status_undo(self):
        self.plug_in_stick()
        self.assertEqual(self.go("write", answer="WRITE"), 0, self.out)
        self.assertEqual(set(self.flags().values()), {1})
        self.assertEqual(self.go("status"), 0, self.out)
        self.assertEqual(self.out.count(" on"), 3)
        self.assertEqual(self.go("undo", answer="UNDO"), 0, self.out)
        self.assertEqual(self.in_car(), self.files)

    def test_no_confirmation_no_write(self):
        self.plug_in_stick()
        self.assertEqual(self.go("write"), 1)
        self.assertEqual(self.car.writes, [])

    def assert_refused(self):
        self.assertEqual(self.go("write", answer="WRITE"), 1, self.out)
        self.assertEqual(self.car.writes, [])

    def test_changed_car_is_refused(self):
        self.plug_in_stick()
        self.car.files.update({D + "/" + n: b for n, b in settings_files(filler="z").items()})
        self.assert_refused()

    def test_other_car_version_is_refused(self):
        self.plug_in_stick()
        self.car.files.update({D + "/" + n: b for n, b in settings_files(cd="30490").items()})
        self.assert_refused()

    def test_extra_file_on_stick_is_refused(self):
        self.plug_in_stick()
        self.car.files["/bd0/new/._up_config.sqlite"] = b"x"
        self.assert_refused()

    def test_damaged_stick_is_refused(self):
        self.plug_in_stick()
        self.car.files["/bd0/orig/up_config.sqlite"] += b"x"
        self.assert_refused()

    def test_bad_copy_is_undone(self):
        self.plug_in_stick()
        self.car.break_copies = 2  # the write and the first restore both fail
        self.assertEqual(self.go("write", answer="WRITE"), 1)
        self.assertEqual(self.in_car(), self.files)

    def test_lost_connection_is_undone(self):
        self.plug_in_stick()
        self.car.drop_after_copy = True
        self.car.break_copies = 1
        self.assertEqual(self.go("write", answer="WRITE"), 1)
        self.assertEqual(self.in_car(), self.files)

    def test_restart(self):
        self.assertEqual(self.go("restart"), 1)
        self.assertFalse(self.car.rebooted)
        self.assertEqual(self.go("restart", answer="RESTART"), 0, self.out)
        self.assertTrue(self.car.rebooted)

    def test_no_restart_with_damaged_settings(self):
        self.car.files[D + "/up_config.sqlite"] = self.files["up_config.sqlite"][:-1]
        self.assertEqual(self.go("restart", answer="RESTART"), 1)
        self.assertFalse(self.car.rebooted)

    def test_usb_result(self):
        for reg, text in ((0x1C001000, "nothing was detected"), (0x10001801, "never came up"),
                          (0x18001205, "carries data")):
            self.car.portsc = reg
            self.assertEqual(self.go("usb", "--seconds", "1"), 0, self.out)
            self.assertIn(text, self.out)


class CarTestsOtherLineEnds(CarTests):
    CAR = {"before": b"\r\0\r\n", "after": b"\r\n"}


if __name__ == "__main__":
    unittest.main()
