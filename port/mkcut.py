import sys, os
import os
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')   # repository root
def mkcut(at, out, target=0x0fbf):
    d = bytearray(open(f'{S}/run/LE1_test.EXE', 'rb').read())
    base = 0x7d00  # seg2 file offset
    rel = (target - (at + 3)) & 0xffff
    d[base + at:base + at + 3] = bytes([0xE9, rel & 0xff, rel >> 8])
    open(out, 'wb').write(d)
if __name__ == '__main__':
    mkcut(int(sys.argv[1], 16), sys.argv[2])
