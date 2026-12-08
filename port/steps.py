"""The 'Neue Periode' sequence (LE1.EXE P2_0c7f) as a list of steps usable by both the emulator
(original code) and the Python reference port. Each step: (name, kind, seg, off, args)
args are given as a function of an accessor `A` with A.b(addr), A.w(addr), A.p(addr) for DS reads.
kind: 'far' | 'near' | 'py' (python action on the accessor, for inlined driver code)."""

W = 0   # HWindow (dialogs are stubbed)
TEXT_FILEVARS = [0x39f8, 0x3af8, 0x40a4, 0x3df8, 0x2eee]
TYPED_FILEVARS = [0x5302, 0x5223, 0x9a91, 0x4a92, 0xa44f, 0x54c0, 0x5144, 0x5885, 0x4342, 0x42b6, 0x30ee, 0x53e1, 0x3467]
# DS ranges not compared (System unit internals other than RandSeed, file variables, stack)
def ds_mask():
    m = [(0x2bc0, 0x2be4), (0x2be8, 0x2c0e)]
    m += [(a, a + 256) for a in TEXT_FILEVARS] + [(a, a + 128) for a in TYPED_FILEVARS]
    return m
DS_COMPARE_END = 0xaa6e

def _reset_flags(A):
    for u in range(1, A.b(0xa551) + 1):
        if 'reset' in A.skip: return
        A.Uset(u, 0xae9, 'w', 0); A.Uset(u, 0xaeb, 'w', 0); A.Uset(u, 0xaed, 'w', 0); A.Uset(u, 0x89c, 'b', 0)
def _period_inc(A):
    A.setw(0xa552, A.w(0xa552) + 1)
    for k in range(1, 21): A.setw(0xa81a + k * 2, 0)
    for k in range(1, 21): A.setw(0xa842 + k * 2, 1)
def _flags_again(A):
    for k in range(1, 21): A.setw(0xa81a + k * 2, 0)
    for k in range(1, 21): A.setw(0xa842 + k * 2, 1)
def _bankrupt(A):
    out = []
    return out

STEPS = [
    ('P18_2164', 'far', 18, 0x2164, lambda A: [W]),
    ('P15_48d2_start', 'far', 15, 0x48d2, lambda A: []),
    ('P20_093f_start', 'far', 20, 0x093f, lambda A: [W]),
    ('P2_048c', 'near', 2, 0x048c, lambda A: [A.b(0xa551), A.w(0xa552), A.ds, 0xa56b]),
    ('P20_0a31', 'far', 20, 0x0a31, lambda A: [W]),
    ('P20_093f', 'far', 20, 0x093f, lambda A: [W]),
    ('P20_1357', 'far', 20, 0x1357, lambda A: [W]),
    ('P20_008b', 'far', 20, 0x008b, lambda A: [W]),
    ('P20_0259', 'far', 20, 0x0259, lambda A: [W]),
    ('P10_adee', 'far', 10, 0xadee, lambda A: [W] if A.w(0xa552) == 0 else None),
    ('P8_9c17', 'far', 8, 0x9c17, lambda A: [W]),
    ('P7_02c5', 'far', 7, 0x02c5, lambda A: []),
    ('P7_5343_1', 'far', 7, 0x5343, lambda A: [1]),
    ('P7_5343_2', 'far', 7, 0x5343, lambda A: [2]),
    ('P7_5343_3', 'far', 7, 0x5343, lambda A: [3]),
    ('P7_5343_4', 'far', 7, 0x5343, lambda A: [4]),
    ('P7_3e34', 'far', 7, 0x3e34, lambda A: []),
    ('P4_c7af', 'far', 4, 0xc7af, lambda A: [W]),
    ('P10_ae3e', 'far', 10, 0xae3e, lambda A: [W]),
    ('P7_7d45', 'far', 7, 0x7d45, lambda A: []),
    ('P4_b66e', 'far', 4, 0xb66e, lambda A: [W]),
    ('P15_30cc', 'far', 15, 0x30cc, lambda A: [W]),
    ('P15_47a1', 'far', 15, 0x47a1, lambda A: []),
    ('P1_3115', 'far', 1, 0x3115, lambda A: []),
    ('P2_0720', 'near', 2, 0x0720, lambda A: []),
    ('P4_25a9', 'far', 4, 0x25a9, lambda A: []),
    ('P18_2c51', 'bankrupt', 18, 0x2c51, None),
    ('P3_7b94', 'far', 3, 0x7b94, lambda A: [W]),
    ('P2_0a5d', 'near', 2, 0x0a5d, lambda A: []),
    ('P5_3717', 'far', 5, 0x3717, lambda A: []),
    ('reset_flags', 'py', 0, 0, _reset_flags),
    ('P7_9877', 'far', 7, 0x9877, lambda A: []),
    ('P20_04dc', 'far', 20, 0x04dc, lambda A: [W]),
    ('P20_018b', 'far', 20, 0x018b, lambda A: []),
    ('period_inc', 'py', 0, 0, _period_inc),
    ('P18_1f27', 'far', 18, 0x1f27, lambda A: []),
    ('P20_10fb', 'far', 20, 0x10fb, lambda A: [W]),
    ('P20_0a31_b', 'far', 20, 0x0a31, lambda A: [W]),
    ('P20_0b2b', 'far', 20, 0x0b2b, lambda A: [W]),
    ('P2_3d9d', 'far', 2, 0x3d9d, lambda A: []),
    ('P1_359d', 'far', 1, 0x359d, lambda A: []),
    ('flags_again', 'py', 0, 0, _flags_again),
]
