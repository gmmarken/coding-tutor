"""Child process for the Python runner. Reads one job as JSON on stdin, runs the user's
function on each case, and writes the raw results as JSON on stdout. It never grades:
the parent compares. Run only by tutor.pyrunner, as `python -I _pychild.py`.

Encoding shared with the parent (values that JSON can't carry directly):
  {"df": [records]}   a pandas DataFrame (index reset if it isn't the default)
  {"set": [...]}      a set
  {"dict": [[k, v]]}  a dict (keys may be ints)
"""
import contextlib
import io
import json
import math
import sys
import traceback


def decode(v):
    if isinstance(v, dict):
        if set(v) == {"df"}:
            import pandas as pd
            return pd.DataFrame(v["df"])
        return {k: decode(x) for k, x in v.items()}
    if isinstance(v, list):
        return [decode(x) for x in v]
    return v


def encode(v):
    try:
        import pandas as pd
        import numpy as np
    except ImportError:  # pragma: no cover - pandas is a dependency
        pd = np = None
    if pd is not None:
        if isinstance(v, pd.DataFrame):
            # A named index (what groupby leaves behind) becomes columns; an unnamed one
            # (left over from filtering or sorting) is just row labels and is dropped.
            named = isinstance(v.index, pd.MultiIndex) or v.index.name is not None
            df = v.reset_index() if named else v.reset_index(drop=True)
            df.columns = [str(c) for c in df.columns]
            return {"df": [{k: encode(x) for k, x in row.items()} for row in df.to_dict("records")]}
        if isinstance(v, pd.Series):
            return {"series": {"name": None if v.name is None else str(v.name),
                               "items": [[encode(k), encode(x)] for k, x in v.items()]}}
        if isinstance(v, np.generic):
            v = v.item()
        if v is pd.NaT:
            return None
        if isinstance(v, pd.Timestamp):
            return v.isoformat()
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [encode(x) for x in v]
    if isinstance(v, (set, frozenset)):
        return {"set": [encode(x) for x in v]}
    if isinstance(v, dict):
        return {"dict": [[encode(k), encode(x)] for k, x in v.items()]}
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return {"repr": repr(v)}


def user_error(exc: BaseException) -> str:
    """The exception plus the last line of the user's own code that raised it."""
    frames = [f for f in traceback.extract_tb(exc.__traceback__) if f.filename == "<your code>"]
    where = f" (line {frames[-1].lineno}: {frames[-1].line})" if frames and frames[-1].line else (
        f" (line {frames[-1].lineno})" if frames else "")
    return f"{type(exc).__name__}: {exc}{where}"


def main() -> None:
    job = json.load(sys.stdin)
    out = {"load_error": None, "cases": [], "stdout": ""}
    printed = io.StringIO()
    namespace = {"__name__": "__solution__"}
    with contextlib.redirect_stdout(printed):
        try:
            code = compile(job["code"], "<your code>", "exec")
            exec(code, namespace)
            fn = namespace.get(job["function"])
            if not callable(fn):
                raise NameError(f"no function named {job['function']!r} is defined")
        except SyntaxError as exc:
            out["load_error"] = f"SyntaxError: {exc.msg} (line {exc.lineno})"
        except BaseException as exc:  # noqa: BLE001 - report anything the user's code raises
            out["load_error"] = user_error(exc)
        if not out["load_error"]:
            for case in job["cases"]:
                try:
                    result = fn(*decode(case["args"]))
                    out["cases"].append({"ok": True, "value": encode(result)})
                except BaseException as exc:  # noqa: BLE001
                    out["cases"].append({"ok": False, "error": user_error(exc)})
    out["stdout"] = printed.getvalue()[-2000:]
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    main()
