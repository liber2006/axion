"""Runtime mappings for standard ontology calls -> Python code."""
from __future__ import annotations


def ont_to_python(path: str, args: list[str]) -> str:
    """Convert an ontology call to Python code. args are already-transpiled strings."""
    mapper = _MAPPINGS.get(path)
    if mapper is not None:
        return mapper(args)
    # Fallback: generic call notation
    return f"O_{path.replace('.', '_')}({', '.join(args)})"


def _a(args: list[str], i: int, default: str = "None") -> str:
    return args[i] if i < len(args) else default


# ── Mapping functions ────────────────────────────────────

# io
def _io_print(a): return f"print({', '.join(a)})"
def _io_println(a): return f"print({_a(a, 0, repr(''))})"
def _io_read(a): return "input()"
def _io_readln(a): return "input()"
def _io_fprint(a): return f"print({_a(a, 0)}.format({', '.join(a[1:])}))" if a else "print()"
def _io_eprint(a): return f"print({_a(a, 0)}, file=__import__('sys').stderr)"

# str
def _str_fmt(a): return f"{_a(a, 0)}.format({', '.join(a[1:])})" if a else "''"
def _str_cat(a): return " + ".join(a) if a else "''"
def _str_upper(a): return f"{_a(a, 0)}.upper()"
def _str_lower(a): return f"{_a(a, 0)}.lower()"
def _str_trim(a): return f"{_a(a, 0)}.strip()"
def _str_split(a): return f"{_a(a, 0)}.split({_a(a, 1)})"
def _str_join(a): return f"{_a(a, 0)}.join({_a(a, 1)})"
def _str_replace(a): return f"{_a(a, 0)}.replace({_a(a, 1)}, {_a(a, 2)})"
def _str_starts(a): return f"{_a(a, 0)}.startswith({_a(a, 1)})"
def _str_ends(a): return f"{_a(a, 0)}.endswith({_a(a, 1)})"
def _str_contains(a): return f"({_a(a, 1)} in {_a(a, 0)})"
def _str_len(a): return f"len({_a(a, 0)})"
def _str_slice(a): return f"{_a(a, 0)}[{_a(a, 1)}:{_a(a, 2)}]"
def _str_repeat(a): return f"({_a(a, 0)} * {_a(a, 1)})"
def _str_pad_l(a): return f"{_a(a, 0)}.rjust({_a(a, 1)}, {_a(a, 2)})"
def _str_pad_r(a): return f"{_a(a, 0)}.ljust({_a(a, 1)}, {_a(a, 2)})"

# math
def _math_add(a): return f"({_a(a, 0)} + {_a(a, 1)})"
def _math_sub(a): return f"({_a(a, 0)} - {_a(a, 1)})"
def _math_mul(a): return f"({_a(a, 0)} * {_a(a, 1)})"
def _math_div(a): return f"({_a(a, 0)} / {_a(a, 1)})"
def _math_mod(a): return f"({_a(a, 0)} % {_a(a, 1)})"
def _math_pow(a): return f"({_a(a, 0)} ** {_a(a, 1)})"
def _math_abs(a): return f"abs({_a(a, 0)})"
def _math_min(a): return f"min({_a(a, 0)}, {_a(a, 1)})"
def _math_max(a): return f"max({_a(a, 0)}, {_a(a, 1)})"
def _math_floor(a): return f"__import__('math').floor({_a(a, 0)})"
def _math_ceil(a): return f"__import__('math').ceil({_a(a, 0)})"
def _math_round(a): return f"round({_a(a, 0)}, {_a(a, 1)})"
def _math_sqrt(a): return f"__import__('math').sqrt({_a(a, 0)})"
def _math_rand(a): return "__import__('random').random()"
def _math_rand_int(a): return f"__import__('random').randint({_a(a, 0)}, {_a(a, 1)})"
def _math_clamp(a): return f"max({_a(a, 1)}, min({_a(a, 2)}, {_a(a, 0)}))"
def _math_sum(a): return f"sum({_a(a, 0)})"

# list
def _list_len(a): return f"len({_a(a, 0)})"
def _list_push(a): return f"({_a(a, 0)} + [{_a(a, 1)}])"
def _list_pop(a): return f"{_a(a, 0)}.pop()"
def _list_head(a): return f"{_a(a, 0)}[0]"
def _list_tail(a): return f"{_a(a, 0)}[1:]"
def _list_last(a): return f"{_a(a, 0)}[-1]"
def _list_get(a): return f"{_a(a, 0)}[{_a(a, 1)}]"
def _list_set(a): return f"({_a(a, 0)}[:{_a(a, 1)}] + [{_a(a, 2)}] + {_a(a, 0)}[{_a(a, 1)} + 1:])"
def _list_slice(a): return f"{_a(a, 0)}[{_a(a, 1)}:{_a(a, 2)}]"
def _list_map(a): return f"list(map({_a(a, 1)}, {_a(a, 0)}))"
def _list_filter(a): return f"list(filter({_a(a, 1)}, {_a(a, 0)}))"
def _list_reduce(a): return f"__import__('functools').reduce({_a(a, 1)}, {_a(a, 0)}, {_a(a, 2)})"
def _list_find(a): return f"next((x for x in {_a(a, 0)} if {_a(a, 1)}(x)), None)"
def _list_findx(a): return f"next((i for i, x in enumerate({_a(a, 0)}) if {_a(a, 1)}(x)), -1)"
def _list_every(a): return f"all({_a(a, 1)}(x) for x in {_a(a, 0)})"
def _list_some(a): return f"any({_a(a, 1)}(x) for x in {_a(a, 0)})"
def _list_flat(a): return f"[item for sub in {_a(a, 0)} for item in (sub if isinstance(sub, list) else [sub])]"
def _list_sort(a): return f"sorted({_a(a, 0)})"
def _list_sortby(a): return f"sorted({_a(a, 0)}, key={_a(a, 1)})"
def _list_rev(a): return f"list(reversed({_a(a, 0)}))"
def _list_uniq(a): return f"list(dict.fromkeys({_a(a, 0)}))"
def _list_zip(a): return f"list(zip({_a(a, 0)}, {_a(a, 1)}))"
def _list_enum(a): return f"list(enumerate({_a(a, 0)}))"
def _list_chunk(a): return f"[{_a(a, 0)}[i:i+{_a(a, 1)}] for i in range(0, len({_a(a, 0)}), {_a(a, 1)})]"
def _list_range(a): return f"list(range({_a(a, 0)}, {_a(a, 1)}))"
def _list_contains(a): return f"({_a(a, 1)} in {_a(a, 0)})"
def _list_count(a): return f"sum(1 for x in {_a(a, 0)} if {_a(a, 1)}(x))"
def _list_join(a): return f"{_a(a, 1)}.join(str(x) for x in {_a(a, 0)})"

# dict
def _dict_get(a): return f"{_a(a, 0)}.get({_a(a, 1)})"
def _dict_set(a): return f"{{**{_a(a, 0)}, {_a(a, 1)}: {_a(a, 2)}}}"
def _dict_del(a): return f"{{k: v for k, v in {_a(a, 0)}.items() if k != {_a(a, 1)}}}"
def _dict_keys(a): return f"list({_a(a, 0)}.keys())"
def _dict_vals(a): return f"list({_a(a, 0)}.values())"
def _dict_items(a): return f"list({_a(a, 0)}.items())"
def _dict_has(a): return f"({_a(a, 1)} in {_a(a, 0)})"
def _dict_merge(a): return f"{{**{_a(a, 0)}, **{_a(a, 1)}}}"
def _dict_len(a): return f"len({_a(a, 0)})"
def _dict_pick(a): return f"{{k: {_a(a, 0)}[k] for k in {_a(a, 1)} if k in {_a(a, 0)}}}"
def _dict_omit(a): return f"{{k: v for k, v in {_a(a, 0)}.items() if k not in {_a(a, 1)}}}"

# conv
def _conv_itoa(a): return f"str({_a(a, 0)})"
def _conv_atoi(a): return f"int({_a(a, 0)})"
def _conv_ftoa(a): return f"str({_a(a, 0)})"
def _conv_atof(a): return f"float({_a(a, 0)})"
def _conv_json_enc(a): return f"__import__('json').dumps({_a(a, 0)})"
def _conv_json_dec(a): return f"__import__('json').loads({_a(a, 0)})"
def _conv_bool(a): return f"bool({_a(a, 0)})"

# fs
def _fs_read(a): return f"open({_a(a, 0)}).read()"
def _fs_write(a): return f"open({_a(a, 0)}, 'w').write({_a(a, 1)})"
def _fs_append(a): return f"open({_a(a, 0)}, 'a').write({_a(a, 1)})"
def _fs_exists(a): return f"__import__('os').path.exists({_a(a, 0)})"
def _fs_rm(a): return f"__import__('os').remove({_a(a, 0)})"
def _fs_ls(a): return f"__import__('os').listdir({_a(a, 0)})"
def _fs_mkdir(a): return f"__import__('os').makedirs({_a(a, 0)}, exist_ok=True)"
def _fs_stat(a): return f"{{k: getattr(__import__('os').stat({_a(a, 0)}), k) for k in ['st_size', 'st_mtime', 'st_mode']}}"
def _fs_cwd(a): return "__import__('os').getcwd()"
def _fs_join(a): return f"__import__('os').path.join({_a(a, 0)}, {_a(a, 1)})"

# http
def _http_get(a): return f"__import__('json').loads(__import__('urllib.request', fromlist=['urlopen']).urlopen({_a(a, 0)}).read())"
def _http_post(a): return f"__import__('json').loads(__import__('urllib.request', fromlist=['urlopen']).urlopen(__import__('urllib.request').Request({_a(a, 0)}, data=__import__('json').dumps({_a(a, 1)}).encode(), headers={{'Content-Type': 'application/json'}})).read())"
def _http_put(a): return f"__import__('json').loads(__import__('urllib.request', fromlist=['urlopen']).urlopen(__import__('urllib.request').Request({_a(a, 0)}, data=__import__('json').dumps({_a(a, 1)}).encode(), headers={{'Content-Type': 'application/json'}}, method='PUT')).read())"
def _http_delete(a): return f"__import__('json').loads(__import__('urllib.request', fromlist=['urlopen']).urlopen(__import__('urllib.request').Request({_a(a, 0)}, method='DELETE')).read())"
def _http_ok(a): return f"{{'status': 200, 'body': {_a(a, 0)}}}"
def _http_created(a): return f"{{'status': 201, 'body': {_a(a, 0)}}}"
def _http_err(a): return f"{{'status': 400, 'error': {_a(a, 0)}}}"
def _http_unauth(a): return f"{{'status': 401, 'error': {_a(a, 0)}}}"
def _http_forbid(a): return f"{{'status': 403, 'error': {_a(a, 0)}}}"
def _http_notfound(a): return f"{{'status': 404, 'error': {_a(a, 0)}}}"
def _http_fail(a): return f"{{'status': 500, 'error': {_a(a, 0)}}}"

# time
def _time_now(a): return "__import__('time').time()"
def _time_fmt(a): return f"__import__('time').strftime({_a(a, 1)}, __import__('time').localtime({_a(a, 0)}))"
def _time_parse(a): return f"__import__('time').mktime(__import__('time').strptime({_a(a, 0)}, {_a(a, 1)}))"
def _time_sleep(a): return f"__import__('time').sleep({_a(a, 0)})"
def _time_elapsed(a): return f"(__import__('time').time() - {_a(a, 0)})"

# err
def _err_new(a): return f"Exception({_a(a, 0)})"
def _err_wrap(a): return f"Exception(f'{{{_a(a, 1)}}}: {{{_a(a, 0)}}}')"
def _err_msg(a): return f"str({_a(a, 0)})"
def _err_try(a): return f"(lambda: (lambda f, h: (lambda: f()) if True else None)({_a(a, 0)}, {_a(a, 1)}))()"
def _err_assert(a): return f"(None if {_a(a, 0)} else (_ for _ in ()).throw(AssertionError({_a(a, 1)})))"
def _err_panic(a): return f"(_ for _ in ()).throw(SystemExit({_a(a, 0)}))"

# re
def _re_match(a): return f"bool(__import__('re').search({_a(a, 1)}, {_a(a, 0)}))"
def _re_find(a): return f"__import__('re').findall({_a(a, 1)}, {_a(a, 0)})"
def _re_replace(a): return f"__import__('re').sub({_a(a, 1)}, {_a(a, 2)}, {_a(a, 0)})"
def _re_split(a): return f"__import__('re').split({_a(a, 1)}, {_a(a, 0)})"

# hash
def _hash_md5(a): return f"__import__('hashlib').md5({_a(a, 0)}.encode()).hexdigest()"
def _hash_sha256(a): return f"__import__('hashlib').sha256({_a(a, 0)}.encode()).hexdigest()"
def _hash_uuid(a): return "str(__import__('uuid').uuid4())"

# env
def _env_get(a): return f"__import__('os').environ.get({_a(a, 0)}, '')"
def _env_set(a): return f"__import__('os').environ.__setitem__({_a(a, 0)}, {_a(a, 1)})"
def _env_args(a): return "__import__('sys').argv[1:]"

# validate
def _validate_email(a): return f"bool(__import__('re').match(r'^[\\w.+-]+@[\\w-]+\\.[\\w.]+$', {_a(a, 0)}))"
def _validate_url(a): return f"bool(__import__('re').match(r'^https?://', {_a(a, 0)}))"
def _validate_nonempty(a): return f"bool({_a(a, 0)} and {_a(a, 0)}.strip())"
def _validate_numeric(a): return f"{_a(a, 0)}.replace('.', '', 1).replace('-', '', 1).isdigit()"
def _validate_range(a): return f"({_a(a, 1)} <= {_a(a, 0)} <= {_a(a, 2)})"
def _validate_len(a): return f"({_a(a, 1)} <= len({_a(a, 0)}) <= {_a(a, 2)})"
def _validate_regex(a): return f"bool(__import__('re').match({_a(a, 1)}, {_a(a, 0)}))"

# log
def _log_info(a): return f"__import__('logging').info({_a(a, 0)})"
def _log_warn(a): return f"__import__('logging').warning({_a(a, 0)})"
def _log_error(a): return f"__import__('logging').error({_a(a, 0)})"
def _log_debug(a): return f"__import__('logging').debug({_a(a, 0)})"

# db — these emit calls to O_db_*() helper functions that must be provided
# by the host runtime (e.g. a dict-backed store, SQLite adapter, or ORM).
# See stdlib/runtime.h for the C interface or provide Python implementations
# at import time via ont_runtime.register_db_backend().
def _db_find(a): return f"O_db_find({', '.join(a)})"
def _db_findall(a): return f"O_db_findall({', '.join(a)})"
def _db_insert(a): return f"O_db_insert({', '.join(a)})"
def _db_update(a): return f"O_db_update({', '.join(a)})"
def _db_delete(a): return f"O_db_delete({', '.join(a)})"
def _db_count(a): return f"O_db_count({', '.join(a)})"


_MAPPINGS: dict[str, callable] = {
    # io
    "io.print": _io_print,
    "io.println": _io_println,
    "io.read": _io_read,
    "io.readln": _io_readln,
    "io.fprint": _io_fprint,
    "io.eprint": _io_eprint,
    # str
    "str.fmt": _str_fmt,
    "str.cat": _str_cat,
    "str.upper": _str_upper,
    "str.lower": _str_lower,
    "str.trim": _str_trim,
    "str.split": _str_split,
    "str.join": _str_join,
    "str.replace": _str_replace,
    "str.starts": _str_starts,
    "str.ends": _str_ends,
    "str.contains": _str_contains,
    "str.len": _str_len,
    "str.slice": _str_slice,
    "str.repeat": _str_repeat,
    "str.pad_l": _str_pad_l,
    "str.pad_r": _str_pad_r,
    # math
    "math.add": _math_add,
    "math.sub": _math_sub,
    "math.mul": _math_mul,
    "math.div": _math_div,
    "math.mod": _math_mod,
    "math.pow": _math_pow,
    "math.abs": _math_abs,
    "math.min": _math_min,
    "math.max": _math_max,
    "math.floor": _math_floor,
    "math.ceil": _math_ceil,
    "math.round": _math_round,
    "math.sqrt": _math_sqrt,
    "math.rand": _math_rand,
    "math.rand_int": _math_rand_int,
    "math.clamp": _math_clamp,
    "math.sum": _math_sum,
    # list
    "list.len": _list_len,
    "list.push": _list_push,
    "list.pop": _list_pop,
    "list.head": _list_head,
    "list.tail": _list_tail,
    "list.last": _list_last,
    "list.get": _list_get,
    "list.set": _list_set,
    "list.slice": _list_slice,
    "list.map": _list_map,
    "list.filter": _list_filter,
    "list.reduce": _list_reduce,
    "list.find": _list_find,
    "list.findx": _list_findx,
    "list.every": _list_every,
    "list.some": _list_some,
    "list.flat": _list_flat,
    "list.sort": _list_sort,
    "list.sortby": _list_sortby,
    "list.rev": _list_rev,
    "list.uniq": _list_uniq,
    "list.zip": _list_zip,
    "list.enum": _list_enum,
    "list.chunk": _list_chunk,
    "list.range": _list_range,
    "list.contains": _list_contains,
    "list.count": _list_count,
    "list.join": _list_join,
    # dict
    "dict.get": _dict_get,
    "dict.set": _dict_set,
    "dict.del": _dict_del,
    "dict.keys": _dict_keys,
    "dict.vals": _dict_vals,
    "dict.items": _dict_items,
    "dict.has": _dict_has,
    "dict.merge": _dict_merge,
    "dict.len": _dict_len,
    "dict.pick": _dict_pick,
    "dict.omit": _dict_omit,
    # conv
    "conv.itoa": _conv_itoa,
    "conv.atoi": _conv_atoi,
    "conv.ftoa": _conv_ftoa,
    "conv.atof": _conv_atof,
    "conv.json_enc": _conv_json_enc,
    "conv.json_dec": _conv_json_dec,
    "conv.bool": _conv_bool,
    # fs
    "fs.read": _fs_read,
    "fs.write": _fs_write,
    "fs.append": _fs_append,
    "fs.exists": _fs_exists,
    "fs.rm": _fs_rm,
    "fs.ls": _fs_ls,
    "fs.mkdir": _fs_mkdir,
    "fs.stat": _fs_stat,
    "fs.cwd": _fs_cwd,
    "fs.join": _fs_join,
    # http
    "http.get": _http_get,
    "http.post": _http_post,
    "http.put": _http_put,
    "http.delete": _http_delete,
    "http.ok": _http_ok,
    "http.created": _http_created,
    "http.err": _http_err,
    "http.unauth": _http_unauth,
    "http.forbid": _http_forbid,
    "http.notfound": _http_notfound,
    "http.fail": _http_fail,
    # time
    "time.now": _time_now,
    "time.fmt": _time_fmt,
    "time.parse": _time_parse,
    "time.sleep": _time_sleep,
    "time.elapsed": _time_elapsed,
    # err
    "err.new": _err_new,
    "err.wrap": _err_wrap,
    "err.msg": _err_msg,
    "err.try": _err_try,
    "err.assert": _err_assert,
    "err.panic": _err_panic,
    # re
    "re.match": _re_match,
    "re.find": _re_find,
    "re.replace": _re_replace,
    "re.split": _re_split,
    # hash
    "hash.md5": _hash_md5,
    "hash.sha256": _hash_sha256,
    "hash.uuid": _hash_uuid,
    # env
    "env.get": _env_get,
    "env.set": _env_set,
    "env.args": _env_args,
    # validate
    "validate.email": _validate_email,
    "validate.url": _validate_url,
    "validate.nonempty": _validate_nonempty,
    "validate.numeric": _validate_numeric,
    "validate.range": _validate_range,
    "validate.len": _validate_len,
    "validate.regex": _validate_regex,
    # log
    "log.info": _log_info,
    "log.warn": _log_warn,
    "log.error": _log_error,
    "log.debug": _log_debug,
    # db
    "db.find": _db_find,
    "db.findall": _db_findall,
    "db.insert": _db_insert,
    "db.update": _db_update,
    "db.delete": _db_delete,
    "db.count": _db_count,
}
