"""Create a new game with the Python port alone: python3 -I pynew.py DST N SIZE AM KONJ"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pyrun, ref
from ref import P
from sp2ref.test_neuesspiel import make_fresh
from sp2ref import neuesspiel as ns

def new_game(dst, n=2, size=0, am=0, konj=0, leader=b'Planspielleiter'):
    make_fresh(dst)
    m = pyrun.machine(dst)
    P.P15_48d2(m); P.P18_2164(m, 0)
    r = ns.neues_spiel(m, n, leader, size, am, konj)
    for fv in m.files.values(): fv.close()
    return r

if __name__ == '__main__':
    d, n, size, am, konj = sys.argv[1], *map(int, sys.argv[2:6])
    print('result', new_game(d, n, size, am, konj))
