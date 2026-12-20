#!/usr/bin/env python3
# Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
"""Remove calls, video calls, voice messages and GIFs from ``mail``.

Webdoo keeps the chatter (messages, notes, activities, followers) but not the
chat client: no calls, no SFU, no voice recorder, no GIF picker. Idempotent:
run it after ``sync_upstream.sh`` like ``rebrand.py``; the edits to the files
that stay are listed in PATCHES.md ("No calls or chat").
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIL = ROOT / "addons" / "mail"
PATHS = [
    "controllers/discuss/gif.py",
    "controllers/discuss/voice.py",
    "static/lib/lame",
    "static/lib/odoo_sfu",
    "static/lib/selfie_segmentation",
    "static/src/discuss/call",
    "static/src/discuss/gif_picker",
    "static/src/discuss/voice_message",
    "static/src/discuss/core/public_web/discuss_content_patch.js",
    "static/src/discuss/core/public_web/discuss_content_patch.xml",
    "static/tests/discuss/call",
    "static/tests/core/common/update_19_4_mobile.test.js",
    "static/tests/discuss/voice_message",
    "static/tests/gif_picker",
    "static/tests/tours/discuss_call_invitation_tour.js",
    "static/tests/tours/discuss_channel_call_action.js",
    "static/tests/tours/discuss_channel_call_public_tour.js",
    "static/tests/tours/discuss_channel_meeting_view_tour.js",
]


def main():
    removed = 0
    for rel in PATHS:
        path = MAIL / rel
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
        else:
            continue
        removed += 1
        print(f"removed addons/mail/{rel}")
    # Imports that point to what was removed: fail loudly so a sync is fixed by hand.
    leftovers = []
    for f in (MAIL / "static").rglob("*.js"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        for mark in ('from "@mail/discuss/call/', 'from "@mail/discuss/voice_message/',
                     'from "@mail/discuss/gif_picker/'):
            if mark in text:
                leftovers.append(f"{f.relative_to(ROOT)}: {mark}")
    init = MAIL / "controllers" / "discuss" / "__init__.py"
    for name in ("gif", "voice"):
        if f"import {name}" in init.read_text():
            leftovers.append(f"{init.relative_to(ROOT)}: import {name}")
    if leftovers:
        print("Imports left to fix:\n  " + "\n  ".join(leftovers), file=sys.stderr)
        return 1
    print(f"{removed} paths removed, no imports left.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
