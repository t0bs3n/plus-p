"""Generate test/r48_vectors.json (30,000 Real48 operations computed by port/r48.py + bpstr.py) for test_r48.ts.
usage: cd port && python3 -I ../engine/test/gen_r48_vectors.py"""
import random, json, struct, sys, os
sys.path.insert(0, os.getcwd())
from r48 import *
import bpstr
random.seed(7)
def rnd():
    k = random.random()
    if k < 0.1: return R(0.0)
    if k < 0.3: return q(random.randint(-100000, 100000))
    if k < 0.5: return q(random.uniform(-1000, 1000))
    e = random.randint(1, 255) if k < 0.6 else random.randint(100, 170)
    return from_bytes(bytes([e]) + bytes(random.getrandbits(8) for _ in range(5)))
V = []
for i in range(30000):
    a = rnd(); b = rnd(); op = random.choice(['add', 'sub', 'mul', 'div', 'q', 'str', 'trunc', 'round', 'int'])
    rec = {'op': op, 'a': to_bytes(a).hex(), 'b': to_bytes(b).hex()}
    try:
        if op == 'add': rec['r'] = to_bytes(radd(a, b)).hex()
        elif op == 'sub': rec['r'] = to_bytes(rsub(a, b)).hex()
        elif op == 'mul': rec['r'] = to_bytes(rmul(a, b)).hex()
        elif op == 'div': rec['r'] = to_bytes(rdiv(a, b)).hex()
        elif op == 'q':
            x = random.choice([random.uniform(-1e6, 1e6), random.random() * 1e-20, float(random.randint(-2**40, 2**40)), random.uniform(-1, 1) * 2**random.randint(-120, 120)])
            rec['x'] = struct.pack('<d', x).hex(); rec['r'] = to_bytes(q(x)).hex()
        elif op == 'str':
            w = random.randint(0, 20); d = random.randint(-3, 11); rec['w'] = w; rec['d'] = d
            if abs(float(a)) > 1e30: a = q(random.uniform(-1e9, 1e9)); rec['a'] = to_bytes(a).hex()
            rec['r'] = bpstr.str_real(a, w, d)
        elif op == 'trunc': rec['r'] = trunc(a)
        elif op == 'round': rec['r'] = round_(a)
        elif op == 'int': rec['r'] = to_bytes(rint(a)).hex()
    except Exception: rec['r'] = 'ERR'
    V.append(rec)
json.dump(V, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'r48_vectors.json'), 'w'))
print(len(V))
