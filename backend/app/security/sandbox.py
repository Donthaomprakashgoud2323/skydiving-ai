import ast
import io
import math
import statistics
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Dict
from app.config.settings import get_settings

settings = get_settings()

# Safe builtins for restricted Python evaluation (no imports, no file I/O, no exec/eval/open)
SAFE_BUILTINS = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "pow": pow,
    "print": print,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
}

BLOCKED_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.AsyncFunctionDef,
    ast.AsyncFor,
    ast.AsyncWith,
    ast.Await,
)

BLOCKED_NAMES = {
    "__import__",
    "__builtins__",
    "__class__",
    "__subclasses__",
    "__globals__",
    "__code__",
    "open",
    "exec",
    "eval",
    "compile",
    "input",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "dir",
    "breakpoint",
}


def resolve_sandbox_path(relative_path: str) -> Path:
    """Resolve a user-supplied path strictly inside SANDBOX_DIR."""
    sandbox_root = settings.sandbox_path
    clean_rel = relative_path.strip().lstrip("/\\")
    if not clean_rel:
        return sandbox_root
    target = (sandbox_root / clean_rel).resolve()
    try:
        target.relative_to(sandbox_root)
    except ValueError:
        raise ValueError("Access denied: path escapes the restricted sandbox directory.")
    return target


def validate_safe_python(code: str) -> ast.Module:
    """Parse and statically validate Python code to disallow dangerous operations."""
    if len(code) > 8000:
        raise ValueError("Code snippet exceeds maximum allowed length (8000 characters).")
    tree = ast.parse(code, mode="exec")
    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_AST_NODES):
            raise ValueError(f"Blocked syntax in sandbox: {type(node).__name__} is not permitted.")
        if isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            raise ValueError(f"Blocked identifier in sandbox: '{node.id}' is not permitted.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ValueError(f"Blocked private attribute access in sandbox: '{node.attr}'.")
    return tree


def execute_sandboxed_python(code: str) -> Dict[str, Any]:
    """Execute validated Python computation inside a restricted namespace with no I/O or imports."""
    tree = validate_safe_python(code)
    stdout_buf = io.StringIO()
    env: Dict[str, Any] = {
        "__builtins__": SAFE_BUILTINS,
        "math": math,
        "statistics": statistics,
    }
    compiled = compile(tree, filename="<skydiving-sandbox>", mode="exec")
    with redirect_stdout(stdout_buf):
        exec(compiled, env, env)

    result_val = env.get("result", None)
    output_text = stdout_buf.getvalue()
    return {
        "stdout": output_text[:4000],
        "result": repr(result_val) if result_val is not None else None,
        "variables": {
            k: repr(v)[:200]
            for k, v in env.items()
            if k not in ("__builtins__", "math", "statistics") and not callable(v)
        },
    }


SENSITIVE_ACTION_KEYWORDS = {
    "send_email",
    "email_send",
    "delete_data",
    "delete_file",
    "delete_memory",
    "submit_application",
    "job_apply",
    "drop_table",
    "sql_write",
    "github_push",
    "github_create_pr",
    "browser_submit",
}


def is_sensitive_action(action_name: str, prompt_text: str = "") -> bool:
    action_lower = action_name.lower()
    if any(k in action_lower for k in SENSITIVE_ACTION_KEYWORDS):
        return True
    text_lower = prompt_text.lower()
    risky_phrases = (
        "send an email",
        "send email",
        "delete all",
        "submit my application",
        "apply for the job",
        "drop table",
        "wipe memory",
        "remove all memories",
    )
    return any(p in text_lower for p in risky_phrases)
