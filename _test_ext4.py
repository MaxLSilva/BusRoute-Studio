from busroute import gamemap, vectortile

def varint(buf, i):
    r = 0; s = 0
    while True:
        b = buf[i]; i += 1
        r |= (b & 0x7F) << s
        if not (b & 0x80): return r, i
        s += 7

raw = gamemap._download(9, 243, 196)
i = 0
while i < len(raw):
    key, i = varint(raw, i)
    field, wire = key >> 3, key & 7
    if wire == 2:
        length, i = varint(raw, i)
        if field == 3:
            buf = raw[i:i+length]
            j = 0
            nome = None
            while j < len(buf):
                k2, j = varint(buf, j)
                f2, w2 = k2 >> 3, k2 & 7
                if w2 == 2:
                    ln, j = varint(buf, j)
                    if f2 == 1:
                        nome = buf[j:j+ln].decode("utf-8", "replace")
                    j += ln
                elif w2 == 0:
                    v, j = varint(buf, j)
                    if f2 == 5:
                        print("camada %r extent = %d (parser usa %d)" % (nome, v, vectortile.EXTENT))
                else:
                    j = vectortile._skip(buf, j, w2)
        i += length
    elif wire == 0:
        _, i = varint(raw, i)
    else:
        i += 1
