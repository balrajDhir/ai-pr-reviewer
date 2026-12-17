---
status: accepted
applies_to: *.py
priority: 80
description: Python starter standards. Use together with general.md.
---
# Python standards

Version 1.0. Rule ids are stable. Use together with `general.md`, which holds the language-neutral rules.

## 1. Language (PY)

- **PY-1** (minor) Public functions and methods have type hints for parameters and the return value, and new code passes the project's type checker.
- **PY-2** (major) No mutable default arguments (`def f(items=[])`, `def f(options={})`). Default to `None` and create the value inside the function.
- **PY-3** (minor) Compare with `is None` and `is not None`, never `== None`. Do not use truthiness where `None` and an empty value mean different things.
- **PY-4** (minor) Build paths with `pathlib.Path` or `os.path.join`, not by joining strings with separators.
- **PY-5** (minor) Pass structured data between modules as a dataclass, `NamedTuple`, `TypedDict` or a validated model, not as loose dicts and tuples.
- **PY-6** (minor) Do not shadow built-in names such as `id`, `list`, `type`, `input` or `file`.
- **PY-7** (minor) Avoid `global` and `nonlocal`. Pass values in and return them.

## 2. Errors and resources (PY)

- **PY-8** (major) No bare `except:` and no `except Exception: pass`. Catch the narrowest exception types and never `BaseException`.
- **PY-9** (major) Chain exceptions with `raise NewError(...) from err`, or use a bare `raise` to keep the traceback.
- **PY-10** (major) Do not use `assert` to validate input or enforce security: assertions are removed when Python runs with `-O`. Raise `ValueError` or `TypeError`.
- **PY-11** (major) Use `with` for files, locks, sockets, database connections and sessions, so they close on every path.
- **PY-12** (minor) Raise specific exception classes for domain errors instead of `Exception("message")`.

## 3. Security (PY)

- **PY-13** (major) Never call `eval`, `exec` or `compile` on external input, and avoid them elsewhere. Use `ast.literal_eval` for literals.
- **PY-14** (major) No `pickle`, `marshal`, `shelve` or `yaml.load` without a safe loader on untrusted data. Use JSON or `yaml.safe_load`.
- **PY-15** (major) `subprocess` calls take an argument list and keep `shell=False`. Never build a command string from input and never use `os.system`.
- **PY-16** (major) SQL uses the driver's or the ORM's parameters (`cursor.execute(sql, params)`), never f-strings, `%` formatting or `+`.
- **PY-17** (major) HTTP calls set an explicit `timeout` (`requests` and `urllib` wait forever by default) and never pass `verify=False`.
- **PY-18** (major) Use the `secrets` module, not `random`, for tokens, passwords and ids that must be unguessable.
- **PY-19** (major) Validate file paths that come from input (resolve them and check they stay inside the base directory). Check member paths before extracting `tarfile` or `zipfile` archives from untrusted sources.
- **PY-20** (major) Debug mode is never enabled in committed code or configuration (Flask `debug=True`, Django `DEBUG = True`).

## 4. Concurrency and async (PY)

- **PY-21** (major) No blocking calls (`time.sleep`, `requests`, blocking file or database drivers) inside `async def`. Use the async equivalent or run them in an executor.
- **PY-22** (major) Keep a reference to every task from `asyncio.create_task` and handle its errors. No fire-and-forget tasks.
- **PY-23** (major) Module-level mutable state shared by requests or threads is protected by a lock, and caches have a size limit.
- **PY-24** (major) Do not share one session, connection or cursor between threads unless its library documents that as safe.

## 5. Data (PY)

- **PY-25** (major) Money uses `decimal.Decimal` built from strings or integers, never `float`. Round with an explicit `quantize`.
- **PY-26** (major) Use timezone-aware datetimes (`datetime.now(timezone.utc)`). No `datetime.utcnow()` and no naive `datetime.now()` in business logic.
- **PY-27** (minor) Open text files with an explicit `encoding="utf-8"`.
- **PY-28** (major) Do not read an unbounded file, response or query result into memory. Iterate, stream or paginate.
- **PY-29** (minor) No side effects inside comprehensions. Use a plain loop for them.

## 6. Structure, logging and tests (PY)

- **PY-30** (minor) Log with lazy formatting (`logger.info("order %s", order_id)`) from `logging.getLogger(__name__)`. No f-strings in log calls and no `print` in library or service code.
- **PY-31** (minor) Imports sit at the top of the module, grouped, and never `from x import *`. Fix circular imports by restructuring, not by importing inside functions.
- **PY-32** (major) Importing a module has no side effects (network calls, file writes). Scripts start under `if __name__ == "__main__":`.
- **PY-33** (minor) Tests use fixtures, `parametrize` and `pytest.raises(...)` instead of loops and try/except. Patch with `monkeypatch` or `mock.patch` so changes are undone after the test.
- **PY-34** (minor) Dependencies are declared (`pyproject.toml` or `requirements.txt`) with pinned or bounded versions. Application code never runs `pip install`.
- **PY-35** (minor) PEP 8 naming: `snake_case` functions and variables, `PascalCase` classes, `UPPER_CASE` constants.
