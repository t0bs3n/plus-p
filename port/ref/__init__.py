"""PLUS-P reference port (memory-faithful translation of LE1.EXE procedures).

Every original procedure P<seg>_<offset> becomes a Python function with the same name,
signature f(m, *words) where words are the 16-bit arguments in Pascal push order
(far pointers as seg, off). Procedures call each other through the namespace P.
Modules that fail to import are reported in LOAD_ERRORS and skipped, so one broken area
does not block the others.
"""
import importlib, pkgutil, os, sys, traceback

class _NS:
    pass
P = _NS()
LOAD_ERRORS = {}

def _load():
    here = os.path.dirname(__file__)
    for mod in sorted(pkgutil.iter_modules([here]), key=lambda x: x.name):
        if mod.name.startswith('_'): continue
        try:
            mdl = importlib.import_module(f'{__name__}.{mod.name}')
        except Exception:
            LOAD_ERRORS[mod.name] = traceback.format_exc()
            print(f'[ref] module {mod.name} failed to import (skipped):\n{LOAD_ERRORS[mod.name]}', file=sys.stderr)
            continue
        if hasattr(mdl, 'file_exists'): P.file_exists = mdl.file_exists
        for k, v in vars(mdl).items():
            if k.startswith('P') and '_' in k and callable(v) and k[1:].split('_')[0].isdigit() and getattr(v, '__module__', '') == mdl.__name__:
                if hasattr(P, k) and getattr(P, k) is not v:
                    print(f'[ref] WARNING duplicate procedure {k} in {mod.name} (keeping first)', file=sys.stderr)
                    continue
                setattr(P, k, v)
_load()
