# The settings files and their checksums

Worked out from one unit, firmware SMEG6.1.D.R8. The method below reproduces all 14 original file pairs byte for byte.

The settings are in `/USER_DATA/user_data/sqlite/`. Most `.sqlite` files are gzip-compressed SQLite databases with a matching `.inf` file.

## The .inf file

```
<A>0000
CRC_UNCOMPRESSED:<B>
USIZE:<size of the unzipped database>
SIZE:0
```

There is no newline at the end.

- **B** is the checksum of the unzipped database.
- **A** is the checksum of the `.inf` text itself, from its fifth character (the `0000`) to the end.

## The checksum

CRC-16 with the reflected polynomial `0xD415`, starting value 0 and no final XOR. It is written as 4 hex digits, **low byte first**.

```python
def crc(data):
    k = 0
    for b in data:
        k ^= b
        for _ in range(8):
            k = (k >> 1) ^ (0xD415 if k & 1 else 0)
    return "%02x%02x" % (k & 255, k >> 8)
```

## Compression

gzip level 6 with no file name, time 0, extra flags 0 and OS byte 3. With zlib this gives the same bytes as the car.

`make_inf` and `pack` in [smegfiles.py](../smegfiles.py) do all of this.

The firmware update files also use `.inf` files, but with different checksums. This method does not cover them.
