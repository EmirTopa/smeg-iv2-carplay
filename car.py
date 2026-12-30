"""Small telnet client for the VxWorks shell of the SMEG+ iV2."""
import re
import socket
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

from smegfiles import Problem, unpack

SETTINGS_DIR = "/USER_DATA/user_data/sqlite"
DONE = rb"value = -?\d+ = 0x[0-9a-f]+[^\n]*\n"


def find(port=23):
    """Addresses on an iPhone hotspot (172.20.10.x) that answer on the telnet port."""
    def probe(i):
        ip = "172.20.10.%d" % i
        for _ in range(2):
            try:
                socket.create_connection((ip, port), 3).close()
                return ip
            except OSError:
                pass
    with ThreadPoolExecutor(14) as pool:
        return [ip for ip in pool.map(probe, range(1, 15)) if ip]


class Car:
    def __init__(self, ip, port=23):
        self.address = ip, port
        try:
            self.s = socket.create_connection((ip, port), 5)
        except OSError as e:
            raise Problem("could not connect to the car at %s: %s" % (ip, e))
        self.s.settimeout(0.05)
        self.raw(2, rb"-> ?$")
        self.s.sendall(b"\r\n")
        if b"->" not in self.raw(3, rb"-> ?$"):
            self.s.close()
            raise Problem("%s answered, but not with the car's '->' prompt" % ip)

    def raw(self, seconds, stop=None):
        out, end = b"", time.time() + seconds
        while time.time() < end:
            try:
                d = self.s.recv(65536)
            except socket.timeout:
                d = None
            if d == b"":
                break
            if d:
                if len(d) < 64:  # refuse telnet options; longer chunks are file data
                    for m in re.finditer(rb"\xff([\xfb\xfd])(.)", d, re.S):
                        self.s.sendall(b"\xff" + (b"\xfe" if m[1] == b"\xfb" else b"\xfc") + m[2])
                out += d
            if stop and re.search(stop, out):
                break
        return out

    def run(self, command, seconds=15):
        """Run one shell command. Returns (raw reply, return value or None)."""
        self.raw(0.2)
        self.s.sendall(command.encode() + b"\r\n")
        b = self.raw(seconds, DONE)
        m = re.findall(rb"value = (-?\d+) = 0x", b)
        return b, int(m[-1]) if m else None

    def text(self, command, seconds=15):
        b, value = self.run(command, seconds)
        t = b.replace(b"\r", b"").replace(b"\0", b"").decode("latin1")
        return "\n".join(l for l in t.split("\n") if "BCM_BT" not in l), value

    def listing(self, folder):
        """{file name: size}, or None if the folder is not there."""
        t, value = self.text('ll "%s"' % folder)
        if value != 0:
            return None
        rows = re.findall(r"^-\S+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\w+\s+\d+\s+\S+\s+(.+?)\s*$", t, re.M)
        return {name: int(size) for size, name in rows}

    def same(self, path, data):
        """True if the file in the car holds exactly these bytes, no more and no less."""
        # the shell sends CR as CR NUL and LF as CR LF
        sent = data.replace(b"\r", b"\r\0").replace(b"\n", b"\r\n")
        for _ in range(3):
            b, _ = self.run('copy "%s"' % path)
            for m in re.finditer(re.escape(sent), b):
                # only line ends may stand between the echoed command, the file and the result
                if (re.search(rb'"[\r\n\0]+$', b[:m.start()])
                        and re.match(rb"[\r\n\0]*value = 0 = 0x0", b[m.end():])):
                    return True
        return False

    def _content(self, path):
        b, value = self.run('copy "%s"' % path)
        m = re.search(rb'"[\r\n\0]+(.*)value = 0 = 0x0', b, re.S)
        if value != 0 or not m:
            raise Problem("no complete reply")
        return re.sub(rb"\r([\0\n])", lambda x: b"\r" if x[1] == b"\0" else b"\n", m[1])

    def read(self, name):
        """Read and unzip one settings file, checked against its own .inf file."""
        error = None
        for _ in range(4):
            try:
                packed, inf = (self._content("%s/%s" % (SETTINGS_DIR, f)) for f in (name, name + ".inf"))
                z = zlib.decompressobj(31)
                z.decompress(packed)
                packed = packed[:len(packed) - len(z.unused_data)]
                return unpack(packed, inf.strip(b"\r\n\0"), name)
            except (Problem, zlib.error) as e:
                error = e
        raise Problem("could not read %s from the car (%s)" % (name, error))

    def send(self, command):
        self.s.sendall(command.encode() + b"\r\n")
        self.raw(2)

    def close(self):
        try:
            self.s.sendall(b"logout\r\n")
            time.sleep(0.3)
        except OSError:
            pass
        self.s.close()
