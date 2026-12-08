"""py2ts: mechanical translator of the PLUS-P Python reference port into TypeScript.

The Python port (port/ref, port/sp2ref) stays the single source of truth for the game model; this tool
turns it into TypeScript that runs on the runtime in engine/rt (rt.ts), which reproduces the Python
semantics the port relies on (Real48 operators, Pascal-faithful memory views, Python ints/bytes/lists/dicts,
truthiness, floor division, ...).  Every operator becomes a runtime helper call, so the translation is
correct by construction wherever the helpers are; the trace comparison (engine/test) checks the result.

usage: python3 -I py2ts.py OUTDIR MODULE.py [MODULE.py ...]
"""
import ast, sys, os, json

JS_RESERVED = set('''break case catch class const continue debugger default delete do else enum export extends false
finally for function if import in instanceof new null return super switch this throw true try typeof var void while
with yield let static implements interface package private protected public await arguments eval rt'''.split())

PYMETHODS = set('''append pop insert sort extend index count remove reverse copy items keys values get update setdefault
startswith endswith find rfind decode encode join split lower upper rjust ljust strip lstrip rstrip isdigit replace hex
format clear'''.split())
VIEW_KINDS = {'b', 'sb', 'w', 'uw', 'l', 'r', 's', 'p'}
RT_MODULES = {'struct', 'os', 'math', 'sys', 'bpstr', 'r48', 'bprt', 'traceback', 're', 'importlib', 'pkgutil'}
RT_CLASSES = {'View', 'Frame', 'Machine', 'RunError', 'RealOverflow', 'FileVar', 'ValueError', 'RuntimeError',
              'NotImplementedError', 'Exception', 'KeyError', 'IndexError', 'TypeError', 'ZeroDivisionError', 'object'}
BOOL_FUNCS = {'isinstance', 'hasattr', 'callable', 'any', 'all'}

class TransError(Exception):
    pass

def jsname(n):
    return n + '_' if n in JS_RESERVED else n

def assigned_names(body):
    """names bound in a function body (not inside nested scopes), plus global/nonlocal declarations"""
    bound, glob = [], set()
    def add(n):
        if n not in bound: bound.append(n)
    def tgt(t):
        if isinstance(t, ast.Name): add(t.id)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for e in t.elts: tgt(e)
        elif isinstance(t, ast.Starred): tgt(t.value)
    def visit(stmts):
        for s in stmts:
            if isinstance(s, (ast.FunctionDef, ast.ClassDef)): add(s.name); continue
            if isinstance(s, ast.Assign):
                for t in s.targets: tgt(t)
            elif isinstance(s, (ast.AugAssign, ast.AnnAssign)): tgt(s.target)
            elif isinstance(s, ast.For): tgt(s.target)
            elif isinstance(s, ast.With):
                for it in s.items:
                    if it.optional_vars is not None: tgt(it.optional_vars)
            elif isinstance(s, (ast.Import, ast.ImportFrom)):
                for a in s.names:
                    if a.name != '*': add((a.asname or a.name).split('.')[0])
            elif isinstance(s, (ast.Global, ast.Nonlocal)): glob.update(s.names)
            elif isinstance(s, ast.Try):
                for h in s.handlers:
                    if h.name: add(h.name)
            for fld in ('body', 'orelse', 'finalbody'):
                if hasattr(s, fld) and isinstance(getattr(s, fld), list): visit(getattr(s, fld))
            if isinstance(s, ast.Try):
                for h in s.handlers: visit(h.body)
            # walrus not supported
    visit(body)
    return [b for b in bound if b not in glob], glob

class Scope:
    def __init__(s, kind, names, parent=None, glob=()):
        s.kind = kind; s.names = set(names); s.parent = parent; s.glob = set(glob)

class Module:
    def __init__(s, path, sigs, classes, modmap):
        s.path = path; s.src = open(path).read(); s.tree = ast.parse(s.src)
        s.sigs = sigs; s.classes = classes; s.modmap = modmap
        s.consts = {}; s.tmp = 0; s.imports = {}   # local name -> (tsmodule, name)
        s.unknown = set(); s.loopflags = []; s.curexc = None; s.register = True

    # ------------------------------------------------------------------ helpers
    def t(s):
        s.tmp += 1; return f'_t{s.tmp}'

    def bconst(s, b):
        key = b.hex()
        if key not in s.consts: s.consts[key] = f'_B{len(s.consts)}'
        return s.consts[key]

    def resolve(s, name, scope):
        sc = scope
        while sc is not None:
            if name in sc.glob:
                sc = s.top; continue
            if name in sc.names:
                if sc.kind == 'module' and name in s.imports:
                    mod, nm = s.imports[name]
                    if mod == 'rt': return 'rt.' + jsname(nm) if nm != 'R' else 'rt.R_'
                return jsname(name)
            sc = sc.parent
        if name in ('True', 'False', 'None'): return {'True': 'true', 'False': 'false', 'None': 'null'}[name]
        if name == 'R': return 'rt.R_'
        if name == 'P': return 'P'
        if name in RT_MODULES: return 'rt.' + name
        return 'rt.' + jsname(name)

    def is_class(s, node, scope):
        if isinstance(node, ast.Name):
            if node.id in RT_CLASSES: return True
            if node.id in s.classes: return True
        if isinstance(node, ast.Attribute) and node.attr in RT_CLASSES: return True
        return False

    def boolish(s, e):
        if isinstance(e, ast.Compare): return True
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not): return True
        if isinstance(e, ast.Constant) and isinstance(e.value, bool): return True
        if isinstance(e, ast.BoolOp): return all(s.boolish(v) for v in e.values)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in BOOL_FUNCS: return True
        return False

    def test(s, e, scope):
        x = s.expr(e, scope)
        return x if s.boolish(e) else f'rt.tru({x})'

    # ------------------------------------------------------------------ expressions
    def expr(s, e, scope):
        m = getattr(s, 'e_' + type(e).__name__, None)
        if m is None: raise TransError(f'{s.path}:{e.lineno}: unsupported expression {type(e).__name__}: {ast.unparse(e)}')
        return m(e, scope)

    def e_Constant(s, e, scope):
        v = e.value
        if v is None: return 'null'
        if v is True: return 'true'
        if v is False: return 'false'
        if isinstance(v, int):
            if abs(v) > 2 ** 53: raise TransError(f'{s.path}:{e.lineno}: integer constant too large {v}')
            return str(v) if v >= 0 else f'({v})'
        if isinstance(v, float):
            r = repr(v)
            if r in ('inf', '-inf', 'nan'): return {'inf': 'Infinity', '-inf': '(-Infinity)', 'nan': 'NaN'}[r]
            return r if v >= 0 else f'({r})'
        if isinstance(v, str): return json.dumps(v)
        if isinstance(v, bytes): return s.bconst(v)
        raise TransError(f'{s.path}:{e.lineno}: constant {v!r}')

    def e_Name(s, e, scope):
        return s.resolve(e.id, scope)

    def e_Attribute(s, e, scope):
        if isinstance(e.value, ast.Name) and e.value.id in RT_MODULES and s.resolve(e.value.id, scope).startswith('rt.'):
            return f'rt.{e.value.id}.{e.attr}'
        return f'{s.expr(e.value, scope)}.{e.attr}'

    def e_Tuple(s, e, scope):
        return '[' + ', '.join(s.elt(x, scope) for x in e.elts) + ']'
    e_List = e_Tuple

    def elt(s, x, scope):
        if isinstance(x, ast.Starred): return '...rt.list(' + s.expr(x.value, scope) + ')'
        return s.expr(x, scope)

    def e_Set(s, e, scope):
        return 'rt.set_([' + ', '.join(s.elt(x, scope) for x in e.elts) + '])'

    def e_Dict(s, e, scope):
        items = []
        for k, v in zip(e.keys, e.values):
            if k is None: raise TransError(f'{s.path}:{e.lineno}: dict unpacking')
            items.append(f'[{s.expr(k, scope)}, {s.expr(v, scope)}]')
        return 'rt.dict_([' + ', '.join(items) + '])'

    BINOPS = {ast.Add: 'add', ast.Sub: 'sub', ast.Mult: 'mul', ast.Div: 'div', ast.FloorDiv: 'fdiv', ast.Mod: 'mod',
              ast.BitAnd: 'band', ast.BitOr: 'bor', ast.BitXor: 'bxor', ast.LShift: 'shl', ast.RShift: 'shr', ast.Pow: 'pow'}
    def e_BinOp(s, e, scope):
        fn = s.BINOPS.get(type(e.op))
        if fn is None: raise TransError(f'{s.path}:{e.lineno}: binop {type(e.op).__name__}')
        return f'rt.{fn}({s.expr(e.left, scope)}, {s.expr(e.right, scope)})'

    def e_UnaryOp(s, e, scope):
        if isinstance(e.op, ast.Not): return f'!{s.test(e.operand, scope)}' if not s.boolish(e.operand) or True else ''
        if isinstance(e.op, ast.USub):
            if isinstance(e.operand, ast.Constant) and isinstance(e.operand.value, (int, float)) and not isinstance(e.operand.value, bool):
                return s.e_Constant(ast.Constant(-e.operand.value, lineno=e.lineno), scope)
            return f'rt.neg({s.expr(e.operand, scope)})'
        if isinstance(e.op, ast.UAdd): return s.expr(e.operand, scope)
        if isinstance(e.op, ast.Invert): return f'rt.inv({s.expr(e.operand, scope)})'
        raise TransError('unary')

    def e_BoolOp(s, e, scope):
        if s.boolish(e):
            op = ' && ' if isinstance(e.op, ast.And) else ' || '
            return '(' + op.join(s.expr(v, scope) for v in e.values) + ')'
        fn = 'and_' if isinstance(e.op, ast.And) else 'or_'
        out = s.expr(e.values[-1], scope)
        for v in reversed(e.values[:-1]):
            out = f'rt.{fn}({s.expr(v, scope)}, () => {out})'
        return out

    CMP = {ast.Eq: 'eq', ast.NotEq: 'ne', ast.Lt: 'lt', ast.LtE: 'le', ast.Gt: 'gt', ast.GtE: 'ge', ast.In: 'in_', ast.NotIn: 'notin'}
    def cmp1(s, op, a, b):
        if isinstance(op, ast.Is): return f'rt.is_({a}, {b})'
        if isinstance(op, ast.IsNot): return f'!rt.is_({a}, {b})'
        return f'rt.{s.CMP[type(op)]}({a}, {b})'

    def simple(s, e):
        return isinstance(e, (ast.Name, ast.Constant)) or (isinstance(e, ast.Attribute) and s.simple(e.value))

    def e_Compare(s, e, scope):
        if len(e.ops) == 1:
            return s.cmp1(e.ops[0], s.expr(e.left, scope), s.expr(e.comparators[0], scope))
        if all(s.simple(c) for c in e.comparators[:-1]):
            parts = []; left = s.expr(e.left, scope)
            for op, c in zip(e.ops, e.comparators):
                right = s.expr(c, scope); parts.append(s.cmp1(op, left, right)); left = right
            return '(' + ' && '.join(parts) + ')'
        # general: evaluate once each, short-circuit
        code = []; left = s.expr(e.left, scope)
        tmps = []
        body = 'let _l = ' + left + ', _r;'
        for op, c in zip(e.ops, e.comparators):
            body += f' _r = {s.expr(c, scope)}; if (!({s.cmp1(op, "_l", "_r")})) return false; _l = _r;'
        return f'(() => {{ {body} return true; }})()'

    def e_IfExp(s, e, scope):
        return f'({s.test(e.test, scope)} ? {s.expr(e.body, scope)} : {s.expr(e.orelse, scope)})'

    def e_Lambda(s, e, scope):
        params = s.params(e.args, scope)
        inner = Scope('func', [a.arg for a in e.args.args] + ([e.args.vararg.arg] if e.args.vararg else []), scope)
        return f'(({params}) => {s.expr(e.body, inner)})'

    def e_JoinedStr(s, e, scope):
        parts = []
        for v in e.values:
            if isinstance(v, ast.Constant): parts.append(json.dumps(v.value))
            elif isinstance(v, ast.FormattedValue):
                spec = ''
                if v.format_spec is not None:
                    if not all(isinstance(x, ast.Constant) for x in v.format_spec.values): raise TransError('dynamic format spec')
                    spec = ''.join(x.value for x in v.format_spec.values)
                conv = chr(v.conversion) if v.conversion and v.conversion > 0 else ''
                parts.append(f'rt.format_({s.expr(v.value, scope)}, {json.dumps(spec)}, {json.dumps(conv)})')
        return '(' + ' + '.join(parts or ['""']) + ')'

    def comp(s, e, scope, kind):
        names = []
        for g in e.generators:
            def tg(t):
                if isinstance(t, ast.Name): names.append(t.id)
                elif isinstance(t, (ast.Tuple, ast.List)):
                    for x in t.elts: tg(x)
            tg(g.target)
        inner = Scope('func', names, scope)
        code = ''
        if names: code += 'let ' + ', '.join(jsname(n) for n in dict.fromkeys(names)) + '; '
        code += {'list': 'const _r = []; ', 'dict': 'const _r = rt.dict_([]); ', 'set': 'const _r = rt.set_([]); '}[kind]
        opened = 0
        for g in e.generators:
            v = s.t()
            code += f'for (const {v} of rt.iter({s.expr(g.iter, inner)})) {{ {s.assign_target(g.target, v, inner)} '
            opened += 1
            for c in g.ifs:
                code += f'if (!({s.test(c, inner)})) continue; '
        if kind == 'list': code += f'_r.push({s.expr(e.elt, inner)}); '
        elif kind == 'set': code += f'_r.add({s.expr(e.elt, inner)}); '
        else: code += f'rt.setitem(_r, {s.expr(e.key, inner)}, {s.expr(e.value, inner)}); '
        code += '} ' * opened
        return f'(() => {{ {code}return _r; }})()'

    def e_ListComp(s, e, scope): return s.comp(e, scope, 'list')
    def e_GeneratorExp(s, e, scope): return s.comp(e, scope, 'list')
    def e_SetComp(s, e, scope): return s.comp(e, scope, 'set')
    def e_DictComp(s, e, scope): return s.comp(e, scope, 'dict')

    def e_Starred(s, e, scope):
        return '...rt.list(' + s.expr(e.value, scope) + ')'

    def slice_args(s, sl, scope):
        lo = s.expr(sl.lower, scope) if sl.lower is not None else 'null'
        hi = s.expr(sl.upper, scope) if sl.upper is not None else 'null'
        if sl.step is not None: return f'{lo}, {hi}, {s.expr(sl.step, scope)}'
        return f'{lo}, {hi}'

    def view_access(s, e):
        return isinstance(e.value, ast.Attribute) and e.value.attr in VIEW_KINDS and not isinstance(e.slice, ast.Slice)

    def e_Subscript(s, e, scope):
        if isinstance(e.slice, ast.Slice):
            return f'rt.getslice({s.expr(e.value, scope)}, {s.slice_args(e.slice, scope)})'
        if s.view_access(e):
            return f'rt.ga({s.expr(e.value.value, scope)}, "{e.value.attr}", {s.expr(e.slice, scope)})'
        return f'rt.getitem({s.expr(e.value, scope)}, {s.expr(e.slice, scope)})'

    def call_args(s, e, scope, params=None):
        args = [s.elt(a, scope) for a in e.args]
        if e.keywords:
            kw = {k.arg: s.expr(k.value, scope) for k in e.keywords if k.arg is not None}
            if any(k.arg is None for k in e.keywords): raise TransError(f'{s.path}:{e.lineno}: **kwargs call')
            if params is None:
                raise TransError(f'{s.path}:{e.lineno}: keyword call to unknown signature: {ast.unparse(e)}')
            if params == 'KW':
                args.append('rt.kw({' + ', '.join(f'{json.dumps(k)}: {v}' for k, v in kw.items()) + '})')
                return ', '.join(args)
            pos = list(params)
            out = list(args)
            for i in range(len(out), len(pos)):
                out.append(kw.pop(pos[i]) if pos[i] in kw else 'undefined')
            if kw: raise TransError(f'{s.path}:{e.lineno}: unmatched keywords {list(kw)} for {params}')
            while out and out[-1] == 'undefined': out.pop()
            return ', '.join(out)
        return ', '.join(args)

    def e_Call(s, e, scope):
        f = e.func
        # method call
        if isinstance(f, ast.Attribute):
            if isinstance(f.value, ast.Name) and f.value.id in RT_MODULES and s.resolve(f.value.id, scope).startswith('rt.'):
                return f'rt.{f.value.id}.{f.attr}({s.call_args(e, scope, "KW")})'
            obj = s.expr(f.value, scope)
            if f.attr == 'encode' and isinstance(f.value, ast.Constant) and isinstance(f.value.value, str):
                enc = e.args[0].value if e.args else 'utf-8'
                return s.bconst(f.value.value.encode(enc))
            if f.attr == 'fromhex' and isinstance(f.value, ast.Name) and f.value.id == 'bytes':
                return f'rt.bytes_fromhex({s.call_args(e, scope)})'
            if f.attr in PYMETHODS:
                a = s.call_args(e, scope, 'KW')
                return f'rt.pm({obj}, "{f.attr}"' + (f', {a}' if a else '') + ')'
            sig = s.sigs.get(f.attr)
            return f'{obj}.{f.attr}({s.call_args(e, scope, sig)})'
        if isinstance(f, ast.Name):
            nm = f.id
            if nm == 'super' : raise TransError('super')
            target = s.resolve(nm, scope)
            sig = s.sigs.get(nm)
            if nm in ('sorted', 'print', 'min', 'max', 'sum', 'enumerate', 'open', 'bytes', 'int', 'range', 'getattr') and target.startswith('rt.'):
                sig = 'KW'
            a = s.call_args(e, scope, sig)
            if s.is_class(f, scope):
                return f'new {target}({a})'
            return f'{target}({a})'
        return f'({s.expr(f, scope)})({s.call_args(e, scope)})'

    # ------------------------------------------------------------------ targets
    def assign_target(s, t, val, scope):
        """statement(s) assigning the JS expression val to target t"""
        if isinstance(t, ast.Name): return f'{s.resolve(t.id, scope)} = {val};'
        if isinstance(t, ast.Attribute): return f'{s.expr(t.value, scope)}.{t.attr} = {val};'
        if isinstance(t, ast.Subscript):
            if isinstance(t.slice, ast.Slice):
                return f'rt.setslice({s.expr(t.value, scope)}, {s.slice_args(t.slice, scope)}, {val});'
            if s.view_access(t):
                return f'rt.sa({s.expr(t.value.value, scope)}, "{t.value.attr}", {s.expr(t.slice, scope)}, {val});'
            return f'rt.setitem({s.expr(t.value, scope)}, {s.expr(t.slice, scope)}, {val});'
        if isinstance(t, (ast.Tuple, ast.List)):
            tv = s.t()
            star = [i for i, x in enumerate(t.elts) if isinstance(x, ast.Starred)]
            code = f'{{ const {tv} = rt.unpack({val}, {len(t.elts)}, {star[0] if star else -1}); '
            for i, x in enumerate(t.elts):
                code += s.assign_target(x.value if isinstance(x, ast.Starred) else x, f'{tv}[{i}]', scope) + ' '
            return code + '}'
        raise TransError(f'{s.path}: target {type(t).__name__}')

    # ------------------------------------------------------------------ statements
    def params(s, args, scope):
        out = []
        pos = args.posonlyargs + args.args
        defaults = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
        for a, d in zip(pos, defaults):
            out.append(jsname(a.arg) + (f' = {s.expr(d, scope)}' if d is not None else ''))
        if args.vararg: out.append('...' + jsname(args.vararg.arg))
        if args.kwonlyargs or args.kwarg: raise TransError(f'{s.path}: keyword-only/kwargs parameters')
        return ', '.join(out)

    def block(s, stmts, scope, ind):
        out = []
        for st in stmts:
            out.extend(s.stmt(st, scope, ind))
        return out

    def stmt(s, st, scope, ind):
        p = '  ' * ind
        T = type(st).__name__
        if isinstance(st, ast.Expr):
            if isinstance(st.value, ast.Constant) and isinstance(st.value.value, str): return []   # docstring
            return [p + s.expr(st.value, scope) + ';']
        if isinstance(st, ast.Pass): return []
        if isinstance(st, ast.Return):
            return [p + ('return ' + s.expr(st.value, scope) + ';' if st.value is not None else 'return null;')]
        if isinstance(st, ast.Assign):
            if len(st.targets) == 1:
                return [p + s.assign_target(st.targets[0], s.expr(st.value, scope), scope)]
            tv = s.t()
            out = [p + f'{{ const {tv} = {s.expr(st.value, scope)};']
            for t in st.targets: out.append(p + '  ' + s.assign_target(t, tv, scope))
            return out + [p + '}']
        if isinstance(st, ast.AugAssign):
            fn = s.BINOPS[type(st.op)]
            t = st.target
            if isinstance(t, ast.Name):
                n = s.resolve(t.id, scope); return [p + f'{n} = rt.{fn}({n}, {s.expr(st.value, scope)});']
            if isinstance(t, ast.Attribute):
                o = s.t(); return [p + f'{{ const {o} = {s.expr(t.value, scope)}; {o}.{t.attr} = rt.{fn}({o}.{t.attr}, {s.expr(st.value, scope)}); }}']
            if isinstance(t, ast.Subscript) and not isinstance(t.slice, ast.Slice):
                o, k = s.t(), s.t()
                if s.view_access(t):
                    return [p + f'{{ const {o} = {s.expr(t.value.value, scope)}, {k} = {s.expr(t.slice, scope)}; rt.sa({o}, "{t.value.attr}", {k}, rt.{fn}(rt.ga({o}, "{t.value.attr}", {k}), {s.expr(st.value, scope)})); }}']
                return [p + f'{{ const {o} = {s.expr(t.value, scope)}, {k} = {s.expr(t.slice, scope)}; rt.setitem({o}, {k}, rt.{fn}(rt.getitem({o}, {k}), {s.expr(st.value, scope)})); }}']
            raise TransError(f'{s.path}:{st.lineno}: augassign target')
        if isinstance(st, ast.If):
            out = [p + f'if ({s.test(st.test, scope)}) {{'] + s.block(st.body, scope, ind + 1)
            orelse = st.orelse
            while len(orelse) == 1 and isinstance(orelse[0], ast.If):
                o = orelse[0]
                out += [p + f'}} else if ({s.test(o.test, scope)}) {{'] + s.block(o.body, scope, ind + 1)
                orelse = o.orelse
            if orelse: out += [p + '} else {'] + s.block(orelse, scope, ind + 1)
            return out + [p + '}']
        if isinstance(st, ast.While):
            if st.orelse: raise TransError(f'{s.path}:{st.lineno}: while-else')
            s.loopflags.append(None)
            out = [p + f'while ({s.test(st.test, scope)}) {{'] + s.block(st.body, scope, ind + 1) + [p + '}']
            s.loopflags.pop(); return out
        if isinstance(st, ast.For):
            flag = s.t() if st.orelse else None
            out = []
            if flag: out.append(p + f'let {flag} = false;')
            s.loopflags.append(flag)
            it = st.iter
            if (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == 'range' and not it.keywords
                    and s.resolve('range', scope) == 'rt.range' and 1 <= len(it.args) <= 3 and not any(isinstance(a, ast.Starred) for a in it.args)):
                a = [s.expr(x, scope) for x in it.args]
                lo, hi, step = ('0', a[0], '1') if len(a) == 1 else (a[0], a[1], a[2] if len(a) == 3 else '1')
                i, e_, st_ = s.t(), s.t(), s.t()
                if step.lstrip('(').lstrip('-').rstrip(')').isdigit():
                    stv = int(step.strip('()'))
                    cond = f'{i} < {e_}' if stv > 0 else f'{i} > {e_}'
                    out.append(p + f'for (let {i} = rt.int_({lo}), {e_} = rt.int_({hi}); {cond}; {i} += {stv}) {{')
                else:
                    out.append(p + f'for (let {i} = rt.int_({lo}), {e_} = rt.int_({hi}), {st_} = rt.int_({step}); {st_} > 0 ? {i} < {e_} : {i} > {e_}; {i} += {st_}) {{')
                out.append(p + '  ' + s.assign_target(st.target, i, scope))
            else:
                v = s.t()
                out.append(p + f'for (const {v} of rt.iter({s.expr(it, scope)})) {{')
                out.append(p + '  ' + s.assign_target(st.target, v, scope))
            out += s.block(st.body, scope, ind + 1) + [p + '}']
            s.loopflags.pop()
            if flag:
                out += [p + f'if (!{flag}) {{'] + s.block(st.orelse, scope, ind + 1) + [p + '}']
            return out
        if isinstance(st, ast.Break):
            if s.loopflags and s.loopflags[-1]: return [p + f'{{ {s.loopflags[-1]} = true; break; }}']
            return [p + 'break;']
        if isinstance(st, ast.Continue): return [p + 'continue;']
        if isinstance(st, ast.FunctionDef):
            return s.funcdef(st, scope, ind)
        if isinstance(st, ast.ClassDef):
            return s.classdef(st, scope, ind)
        if isinstance(st, ast.Try):
            out = [p + 'try {'] + s.block(st.body, scope, ind + 1)
            if st.handlers:
                ev = s.t()
                out.append(p + f'}} catch ({ev}) {{')
                first = True
                for h in st.handlers:
                    if h.type is None or (isinstance(h.type, ast.Name) and h.type.id in ('Exception', 'BaseException')):
                        cond = 'true'
                    else:
                        types = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
                        cond = ' || '.join(f'rt.isexc({ev}, {s.expr(x, scope)})' for x in types)
                    out.append(p + ('  if' if first else '  } else if') + f' ({cond}) {{')
                    if h.name: out.append(p + f'    {s.resolve(h.name, scope)} = {ev};')
                    s.curexc = ev
                    out += s.block(h.body, scope, ind + 2)
                    first = False
                out.append(p + f'  }} else throw {ev};')
            if st.orelse: raise TransError(f'{s.path}:{st.lineno}: try-else')
            if st.finalbody:
                out.append(p + '} finally {'); out += s.block(st.finalbody, scope, ind + 1)
            return out + [p + '}']
        if isinstance(st, ast.Raise):
            if st.exc is None: return [p + f'throw {s.curexc};']
            ex = st.exc
            if isinstance(ex, ast.Name) and s.is_class(ex, scope): return [p + f'throw new {s.resolve(ex.id, scope)}();']
            return [p + f'throw {s.expr(ex, scope)};']
        if isinstance(st, (ast.Import, ast.ImportFrom)):
            return s.importstmt(st, scope, p)
        if isinstance(st, (ast.Global, ast.Nonlocal)): return []
        if isinstance(st, ast.Delete):
            out = []
            for t in st.targets:
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Slice):
                    if not isinstance(t.value, ast.Name): raise TransError(f'{s.path}:{st.lineno}: del slice of non-name')
                    n = s.resolve(t.value.id, scope)
                    out.append(p + f'{n} = rt.delslice({n}, {s.slice_args(t.slice, scope)});')
                elif isinstance(t, ast.Subscript): out.append(p + f'rt.delitem({s.expr(t.value, scope)}, {s.expr(t.slice, scope)});')
                else: raise TransError('del')
            return out
        if isinstance(st, ast.Assert):
            return [p + f'rt.assert_({s.test(st.test, scope)});']
        raise TransError(f'{s.path}:{st.lineno}: unsupported statement {T}')

    def importstmt(s, st, scope, p):
        if scope.kind != 'module':
            return []   # local imports of runtime names (from bprt import Frac) resolve to rt anyway
        return []

    def funcdef(s, st, scope, ind):
        p = '  ' * ind
        for d in st.decorator_list: raise TransError(f'{s.path}:{st.lineno}: decorator')
        names, glob = assigned_names(st.body)
        params = [a.arg for a in st.args.posonlyargs + st.args.args] + ([st.args.vararg.arg] if st.args.vararg else [])
        inner = Scope('func', params + names, scope, glob)
        locs = [jsname(n) for n in names if n not in params]
        ps = s.params(st.args, scope)
        body = []
        if locs: body.append(p + '  let ' + ', '.join(locs) + ';')
        saved = s.loopflags; s.loopflags = []
        body += s.block(st.body, inner, ind + 1)
        s.loopflags = saved
        if scope.kind == 'module':
            return [p + f'export function {jsname(st.name)}({ps}) {{'] + body + [p + '}']
        return [p + f'{s.resolve(st.name, scope)} = function ({ps}) {{'] + body + [p + '};']

    def classdef(s, st, scope, ind):
        raise TransError(f'{s.path}:{st.lineno}: class {st.name} not supported yet')

    # ------------------------------------------------------------------ module
    def translate(s, modname):
        names, glob = assigned_names(s.tree.body)
        s.top = Scope('module', names, None)
        # imports
        for st in s.tree.body:
            if isinstance(st, ast.ImportFrom):
                mod = st.module or ''
                if st.level == 1 and mod == '':
                    for a in st.names:
                        if a.name == 'P': s.imports['P'] = ('P', 'P')
                    continue
                target = s.modmap.get(mod.split('.')[-1] if st.level else mod, 'rt')
                for a in st.names:
                    if a.name == 'P': s.imports['P'] = ('P', 'P'); continue
                    if a.name == '*':
                        if target != 'rt': raise TransError(f'star import from {mod}')
                        continue
                    s.imports[a.asname or a.name] = (target, a.name)
            elif isinstance(st, ast.Import):
                for a in st.names:
                    s.imports[(a.asname or a.name).split('.')[0]] = ('rt', a.name.split('.')[0])
        body = []
        decl = [n for n in names if n not in s.imports and not any(isinstance(x, (ast.FunctionDef, ast.ClassDef)) and x.name == n for x in s.tree.body)]
        if decl: body.append('export let ' + ', '.join(jsname(n) for n in decl) + ';')
        for st in s.tree.body:
            if isinstance(st, (ast.Import, ast.ImportFrom)): continue
            if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant): continue
            if isinstance(st, ast.Assign) and '__file__' in ast.unparse(st.value): continue
            if isinstance(st, ast.Expr) and 'sys.path' in ast.unparse(st): continue
            body += s.stmt(st, s.top, 0)
        head = ['// @ts-nocheck', f'// GENERATED by engine/py2ts.py from {os.path.relpath(s.path)}; do not edit, regenerate.',
                "import * as rt from '../rt/rt.ts';", "import { P } from '../rt/P.ts';"]
        mods = {}
        for local, (mod, nm) in s.imports.items():
            if mod in ('rt', 'P'): continue
            mods.setdefault(mod, []).append((nm, local))
        for mod, lst in sorted(mods.items()):
            head.append(f"import {{ {', '.join(n if n == l else f'{n} as {jsname(l)}' for n, l in lst)} }} from './{mod}.ts';")
        for key, nm in s.consts.items():
            head.append(f"const {nm} = rt.B('{key}');")
        # registration in P (like ref/__init__._load: procedure names P<seg>_<off>, first definition wins)
        procs = [x.name for x in s.tree.body if isinstance(x, ast.FunctionDef) and x.name.startswith('P') and '_' in x.name and x.name[1:].split('_')[0].isdigit()]
        tail = [f'rt.register(P, {json.dumps(modname)}, {{ ' + ', '.join(procs) + ' });'] if s.register else []
        if any(isinstance(x, ast.FunctionDef) and x.name == 'file_exists' for x in s.tree.body):
            tail.append('if (!P.file_exists) P.file_exists = file_exists;')
        return '\n'.join(head + [''] + body + [''] + tail) + '\n'

def collect_sigs(paths):
    sigs, classes = {}, set()
    for pth in paths:
        tree = ast.parse(open(pth).read())
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef):
                ps = [a.arg for a in n.args.posonlyargs + n.args.args]
                if ps and ps[0] in ('s', 'self') and False: ps = ps[1:]
                if n.name in sigs and sigs[n.name] != ps: sigs[n.name] = None
                else: sigs[n.name] = ps
            if isinstance(n, ast.ClassDef): classes.add(n.name)
    return sigs, classes

if __name__ == '__main__':
    out = sys.argv[1]; paths = [p for p in sys.argv[2:] if not p.startswith('--')]
    noreg = {os.path.splitext(os.path.basename(p.split('=', 1)[1]))[0] for p in sys.argv[2:] if p.startswith('--noreg=')}
    os.makedirs(out, exist_ok=True)
    sigs, classes = collect_sigs(paths)
    modmap = {os.path.splitext(os.path.basename(p))[0]: os.path.splitext(os.path.basename(p))[0] for p in paths}
    errors = 0
    for pth in paths:
        name = os.path.splitext(os.path.basename(pth))[0]
        try:
            m = Module(pth, sigs, classes, modmap)
            m.register = name not in noreg
            code = m.translate(name)
            open(os.path.join(out, name + '.ts'), 'w').write(code)
            print(f'{pth}: {code.count(chr(10))} lines')
        except TransError as ex:
            errors += 1; print('ERROR', ex)
    sys.exit(1 if errors else 0)
