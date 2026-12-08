"""Create a fresh PLUS-P game with the ORIGINAL 'Neues Spiel' code (emulator). usage: mkgame.py DIR N SIZE(0..2)"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'sp2ref'))
from le1emu import Emu
import test_neuesspiel as T
def make(dst, n=4, size=1, am=1, konj=1):
    T.make_fresh(dst)
    e = Emu(dst); T.startup(e)
    T.orig_neues_spiel(e, n, b'Planspielleiter', size, am, konj)
    for f in e.files.values():
        try: f.close()
        except Exception: pass
    return dst
if __name__ == '__main__':
    make(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
    print('ok')
