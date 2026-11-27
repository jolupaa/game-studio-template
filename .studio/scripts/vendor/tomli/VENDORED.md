# Vendored tomli 2.3.0

TOML 1.0 parser used on Python 3.10; Python 3.11+ uses the standard `tomllib`.

- Author: Taneli Hukkinen. License: MIT, see `LICENSE`.
- Source: https://pypi.org/project/tomli/2.3.0/ (upstream https://github.com/hukkin/tomli)
- Artifact: `tomli-2.3.0-py3-none-any.whl`
- Artifact SHA-256: `e95b1af3c5b07d9e643909b5abbec77cd9f1217e6d0bca72b0234736b9fb1f1b`
- Files are unmodified. `LICENSE` comes from the wheel's `dist-info/licenses/`.

SHA-256 with LF line endings:

```text
ab310697c40786a8103c2b8bcdf2b23c8b87dca28fb297fe5153db674a69043e  __init__.py
6cef2d5189a7c80d8aea6e139db41b7d4aa6205703bfb986d4ab82f60a915660  _parser.py
9fcf88a3c64ad54f85ea3ce583b3da6dce3484b149b1ac04dae34b287f70ee25  _re.py
f864c6d9552a929c7032ace654ee05ef26ca75d21b027b801d77e65907138b74  _types.py
b80816b0d530b8accb4c2211783790984a6e3b61922c2b5ee92f3372ab2742fe  LICENSE
```

To upgrade, replace the files from a newer wheel, verify its hash against PyPI, and update this record and the tests. Releases from 2.4.0 accept TOML 1.1, which `tomllib` on current Python versions rejects.
