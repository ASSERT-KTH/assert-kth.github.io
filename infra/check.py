#!/usr/bin/env python3
"""Check that _data/people.yml is valid and every current team member has a unix login and a public SSH key.

Source of truth:
  - _data/people.yml: `role` (one of the keys of `roles` in _config.yml), `image`, `unix_login` per person
  - `keywords` (optional, shown on the website): non-empty list of distinct, non-empty strings
  - `diva_id`, `arxiv_name`, `from`, `until`: used by bib/fetch-pubs.py for the publication list
  - infra/ssh-keys/<unix_login>.pub: one public key per line (authorized_keys format, no options)

Alumni (role ending in "alum") are skipped for login/key checks. Prints nothing and exits 0 when all is fine.

--allow-missing-keys: report members without a key file (🔑) but don't fail on them (used by CI,
so that a newcomer's PR is not blocked by someone else's missing key).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KEYS = ROOT / "infra" / "ssh-keys"
LOGIN_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
DIVA_RE = re.compile(r"^u1[a-z0-9]{6}$")
KEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp\d+|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/=]+( .*)?$")


def main() -> int:
    allow_missing_keys = "--allow-missing-keys" in sys.argv[1:]
    people = yaml.safe_load((ROOT / "_data" / "people.yml").read_text())
    roles = {r["key"] for r in yaml.safe_load((ROOT / "_config.yml").read_text())["roles"]}
    errors: list[str] = []
    missing_keys: list[str] = []
    logins: dict[str, str] = {}
    diva_ids: dict[str, str] = {}
    for pid, p in people.items():
        role = str(p.get("role", ""))
        if role not in roles:
            errors.append(f"❌ {pid}: unknown role {role!r} (known: {', '.join(sorted(roles))})")
        image = p.get("image")
        if image and not (ROOT / str(image).lstrip("/")).is_file():
            errors.append(f"❌ {pid}: image {image} not found")
        if "keywords" in p:
            kws = p["keywords"]
            if not isinstance(kws, list) or not kws or not all(isinstance(k, str) and k.strip() for k in kws):
                errors.append(f"❌ {pid}: keywords must be a non-empty list of strings")
            elif len({k.lower() for k in kws}) != len(kws):
                errors.append(f"❌ {pid}: duplicate keywords")
        diva_id = p.get("diva_id")
        if diva_id is not None and not DIVA_RE.match(str(diva_id)):
            errors.append(f"❌ {pid}: invalid diva_id {diva_id!r}")
        if diva_id and diva_id in diva_ids:
            errors.append(f"❌ {pid}: diva_id {diva_id!r} already used by {diva_ids[diva_id]}")
        diva_ids[diva_id] = pid
        years = [p[k] for k in ("from", "until") if k in p]
        if not all(isinstance(y, int) and 2000 < y < 2100 for y in years) or years != sorted(years):
            errors.append(f"❌ {pid}: from/until must be years, in order")
        if role.endswith("alum") and "until" not in p and (diva_id or "arxiv_name" in p):
            errors.append(f"❌ {pid}: alumni need `until`, the year they left (for the publication list)")
        if role.endswith("alum"):
            continue
        login = p.get("unix_login")
        if not login:
            errors.append(f"❌ {pid}: missing unix_login")
            continue
        if not LOGIN_RE.match(login):
            errors.append(f"❌ {pid}: invalid unix_login {login!r}")
        if login in logins:
            errors.append(f"❌ {pid}: unix_login {login!r} already used by {logins[login]}")
        logins[login] = pid
        keyfile = KEYS / f"{login}.pub"
        lines = [l for l in keyfile.read_text().splitlines() if l.strip() and not l.startswith("#")] if keyfile.exists() else []
        if not lines:
            missing_keys.append(f"🔑 {pid}: no public key in {keyfile.relative_to(ROOT)}")
        for l in lines:
            if not KEY_RE.match(l):
                errors.append(f"❌ {pid}: malformed key line in {keyfile.relative_to(ROOT)}: {l[:40]}...")
    for f in sorted(KEYS.glob("*.pub")):
        if f.stem not in logins:
            errors.append(f"⚠️  orphan key file {f.relative_to(ROOT)} (no current member with this login)")
    for e in errors + missing_keys:
        print(e)
    return 1 if errors or (missing_keys and not allow_missing_keys) else 0


if __name__ == "__main__":
    sys.exit(main())
