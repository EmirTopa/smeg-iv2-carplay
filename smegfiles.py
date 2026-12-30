"""The settings files of the SMEG+ iV2: checksums, packing and the three CarPlay settings.

Nothing in this file talks to the car.
"""
import gzip
import os
import re
import sqlite3
import struct
import tempfile
import zlib

TESTED_CD = "30468"  # firmware SMEG6.1.D.R8, the only version this was tried on
FILES = ["up_config.sqlite", "up_config.sqlite.inf",
         "config_options.sqlite", "config_options.sqlite.inf"]

GET_KEY = "SELECT IntValue FROM UP_Keys WHERE Section='AUX' AND Name=? AND Idx=0"
SET_KEY = "UPDATE UP_Keys SET IntValue=1 WHERE Section='AUX' AND Name=? AND Idx=0 AND IntValue=0"
GET_OPT = "SELECT value FROM sw_option WHERE name=?"
SET_OPT = "UPDATE sw_option SET value=1 WHERE name=? AND value=0"
SETTINGS = [("up_config.sqlite", "SVR_Apple_Dipo", GET_KEY, SET_KEY),
            ("up_config.sqlite", "SVR_Apple_Dipo_On_Off", GET_KEY, SET_KEY),
            ("config_options.sqlite", "SW_OPTION_IPOD_OUT", GET_OPT, SET_OPT)]


class Problem(Exception):
    """Something is not as expected. The message is shown to the user."""


def _table():
    t = []
    for i in range(256):
        for _ in range(8):
            i = (i >> 1) ^ (0xD415 if i & 1 else 0)
        t.append(i)
    return t


_T = _table()


def crc(data):
    """CRC-16, reflected polynomial 0xD415, start 0, printed low byte first."""
    k = 0
    for b in data:
        k = (k >> 8) ^ _T[(k ^ b) & 255]
    return "%02x%02x" % (k & 255, k >> 8)


def pack(plain):
    """gzip exactly the way the car does it: level 6, no name, no time, OS byte 3."""
    o = zlib.compressobj(6, zlib.DEFLATED, -15, 8, 0)
    body = o.compress(plain) + o.flush()
    return (b"\x1f\x8b\x08\0\0\0\0\0\0\x03" + body
            + struct.pack("<II", zlib.crc32(plain), len(plain) & 0xFFFFFFFF))


def make_inf(plain):
    rest = ("0000\nCRC_UNCOMPRESSED:%s\nUSIZE:%d\nSIZE:0" % (crc(plain), len(plain))).encode()
    return crc(rest).encode() + rest


def unpack(packed, inf, name):
    """Unzip a settings file and check it against its .inf file."""
    try:
        plain = gzip.decompress(packed)
    except (OSError, EOFError, zlib.error):
        raise Problem("%s is damaged: it does not unzip" % name)
    if make_inf(plain) != inf:
        raise Problem("%s does not match its .inf checksum file" % name)
    return plain


def with_db(plain, work):
    """Run work(db) on a temporary copy. Returns (result, file contents afterwards)."""
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(plain)
        db = sqlite3.connect(path)
        try:
            result = work(db)
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Problem("a settings file failed the database check")
        except sqlite3.DatabaseError as e:
            raise Problem("a settings file is not the expected database: %s" % e)
        finally:
            db.close()
        with open(path, "rb") as f:
            return result, f.read()
    finally:
        os.remove(path)


def read_cd(plain):
    """Software (CD) number from version_history.sqlite."""
    rows = with_db(plain, lambda d: d.execute("SELECT CD FROM version_history").fetchall())[0]
    return str(rows[-1][0]) if rows else "unknown"


def require_tested(cd):
    if cd != TESTED_CD:
        raise Problem("this unit has software number %s. Only %s (SMEG6.1.D.R8) was tested, "
                      "so this tool stops here." % (cd, TESTED_CD))


def read_settings(plains):
    """{setting: value} from {'up_config.sqlite': bytes, 'config_options.sqlite': bytes}."""
    out = {}
    for f, name, get, _ in SETTINGS:
        rows = with_db(plains[f], lambda d: d.execute(get, (name,)).fetchall())[0]
        if len(rows) != 1:
            raise Problem("setting %s was not found in %s" % (name, f))
        out[name] = rows[0][0]
    return out


def switch_on(plain, f):
    """Turn on the CarPlay settings in one file. Returns (new contents, changed lines)."""
    def work(d):
        before = list(d.iterdump())
        for f2, name, get, put in SETTINGS:
            if f2 != f:
                continue
            row = d.execute(get, (name,)).fetchall()
            if row == [(1,)]:
                continue
            if row != [(0,)] or d.execute(put, (name,)).rowcount != 1:
                raise Problem("setting %s is not 0 or 1 as expected" % name)
        after = list(d.iterdump())
        return [(a, b) for a, b in zip(before, after) if a != b]
    changes, new = with_db(plain, work)
    return new, changes


def load_backup(folder):
    """Check a whole backup folder. Returns {name: bytes} for the four files we may touch."""
    if not os.path.isdir(folder):
        raise Problem("backup folder not found: %s" % folder)
    data = {}
    for n in sorted(os.listdir(folder)):
        if n.endswith((".sqlite", ".sqlite.inf")) and not n.startswith("."):
            with open(os.path.join(folder, n), "rb") as f:
                data[n] = f.read()
    for need in FILES + ["version_history.sqlite", "version_history.sqlite.inf"]:
        if need not in data:
            raise Problem("the backup is incomplete, %s is missing" % need)
    checked = 0
    for n in data:
        if n.endswith(".inf"):
            base = n[:-4]
            if base not in data:
                raise Problem("the backup is incomplete, %s is missing" % base)
            plain = unpack(data[base], data[n], base)
            if base in FILES and pack(plain) != data[base]:
                raise Problem("%s cannot be rebuilt byte for byte, so editing it is not safe" % base)
            checked += 1
    require_tested(read_cd(unpack(data["version_history.sqlite"],
                                  data["version_history.sqlite.inf"], "version_history.sqlite")))
    return {n: data[n] for n in FILES}, checked


def edited(originals):
    """The four files with CarPlay switched on, plus a list of changed database rows."""
    out, changes = {}, []
    for f in FILES[::2]:
        new, ch = switch_on(gzip.decompress(originals[f]), f)
        out[f], out[f + ".inf"] = pack(new), make_inf(new)
        changes += [(f, a, b) for a, b in ch]
    return out, changes


def short(row):
    """Readable form of a changed database row."""
    return re.sub(r'^INSERT INTO "?\w+"? VALUES', "", row).rstrip(";")
