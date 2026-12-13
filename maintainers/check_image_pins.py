#!/usr/bin/env python3
"""Find iic-osic-tools image references that don't name the target image.

Usage:
  check_image_pins.py --tag TAG [--digest SHA256 ...] REPO_OR_FOLDER ...

Each REPO_OR_FOLDER is a git checkout or worktree, or a folder whose
immediate subfolders are checkouts. In a checkout the script reads the files
git tracks plus untracked files that .gitignore doesn't exclude; elsewhere it
walks the folder. It looks for:

  - an image name with a tag: hpretl/iic-osic-tools:<tag>,
    hpretl/iic-osic-tools-devcontainer:<tag>, and the courses' local
    screenshot images asic-edu/gui-rig:<tag> and asic-edu/shot-rig:<tag>
  - an image name with a digest, hpretl/iic-osic-tools@sha256:<hex>, also
    when the digest is shortened to 8 or more hex digits, and a bare
    sha256:<hex> on a line that names the image
  - a tag variable: DOCKER_TAG=<tag>, ${DOCKER_TAG:-<tag>}, IMAGE_TAG=<tag>,
    DEFAULT_IMAGE_TAG = '<tag>'
  - prose that names the image and then a tag: "IIC-OSIC-TOOLS <tag>",
    "iic-osic-tools (<tag>)"

where <tag> is a release such as 2026.11, or latest.

Each reference gets one of these statuses:

  stale       its tag isn't --tag, or its digest matches no --digest
  comparison  stale by the rule above, but --tag appears on the same line or
              the line next to it ("on 2026.08 the switcher ...; on 2026.11
              ..."), so it is most likely a deliberate before-and-after
  accepted    stale by the rule above, but listed in the accept file
  unchecked   a digest, when no --digest was given

Only stale references fail the check. References that name the target are
not listed.

The accept file (default: image-pins-accept.txt next to this script, if it
exists) has one entry per line: a repository name, a path glob relative to
the repository, and optionally the tag or digest prefix the entry covers.
The repository name is the last part of the checkout's origin URL
(uoftasic/asic-workspace -> asic-workspace) or, failing that, the folder
name. Text after # is a comment. Files in this script's own folder are
skipped, because they quote old tags as examples. A line containing
"image-pins: ignore" is skipped too.

Exit status: 0 if nothing is stale, 1 if anything is, 2 on a usage error.
Standard library only.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys

IMAGE_NAMES = (
    r"(?:docker\.io/)?hpretl/iic-osic-tools(?:-devcontainer)?"
    r"|asic-edu/[a-z]+-rig"
)
TAG = r"\d{4}\.\d{2}(?:\.\d+)?|latest"

IMAGE_TAG_RE = re.compile(r"(?:" + IMAGE_NAMES + r"):(?P<tag>" + TAG + r")\b", re.IGNORECASE)
IMAGE_DIGEST_RE = re.compile(
    r"(?:" + IMAGE_NAMES + r")(?::(?:" + TAG + r"))?@sha256:(?P<digest>[0-9a-f]{8,64})",
    re.IGNORECASE)
BARE_DIGEST_RE = re.compile(r"(?<![@0-9a-f])sha256:(?P<digest>[0-9a-f]{8,64})", re.IGNORECASE)
TAG_VAR_RE = re.compile(
    r"\b(?:DEFAULT_)?(?:DOCKER|IMAGE)_TAG\b(?:\s*=\s*|:-)?['\"]?(?P<tag>" + TAG + r")\b")
PROSE_RE = re.compile(
    r"iic[-_ ]osic[-_ ]tools(?:[-_ ]devcontainer)?[\s(`'\"]{1,3}(?P<tag>\d{4}\.\d{2})\b",
    re.IGNORECASE)
IMAGE_WORD_RE = re.compile(r"iic-osic-tools|asic-edu/[a-z]+-rig", re.IGNORECASE)
PREFILTER_RE = re.compile(r"iic-osic|-rig\b|_TAG\b", re.IGNORECASE)

DEFAULT_EXCLUDES = [
    "node_modules/*", "*/node_modules/*", "_site/*", "*/_site/*", "_freeze/*", "*/_freeze/*",
    "package-lock.json", "*.min.js",
]
MAX_BYTES = 2_000_000
IGNORE_MARK = "image-pins: ignore"
HERE = os.path.dirname(os.path.abspath(__file__))


def is_checkout(path):
    return os.path.exists(os.path.join(path, ".git"))


def expand_roots(paths):
    roots = []
    for p in paths:
        p = os.path.abspath(p)
        if not os.path.isdir(p):
            print(f"check_image_pins: not a folder: {p}", file=sys.stderr)
            sys.exit(2)
        if is_checkout(p):
            roots.append(p)
            continue
        subs = sorted(os.path.join(p, d) for d in os.listdir(p)
                      if is_checkout(os.path.join(p, d)))
        roots.extend(subs if subs else [p])
    return roots


def repo_name(root):
    try:
        url = subprocess.run(["git", "-C", root, "remote", "get-url", "origin"],
                             check=True, capture_output=True, text=True).stdout.strip()
        name = url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        return name[:-4] if name.endswith(".git") else name
    except (OSError, subprocess.CalledProcessError):
        return os.path.basename(root)


def list_files(root):
    if is_checkout(root):
        try:
            out = subprocess.run(
                ["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                check=True, capture_output=True).stdout
            return sorted(set(f for f in out.decode("utf-8", "replace").split("\0") if f))
        except (OSError, subprocess.CalledProcessError):
            pass
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        files.extend(os.path.relpath(os.path.join(dirpath, f), root) for f in filenames)
    return sorted(files)


def read_text(path):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", "replace")


def load_accept(path):
    entries = []
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            line = raw.split("#", 1)[0].split()
            if not line:
                continue
            if len(line) not in (2, 3):
                print(f"check_image_pins: {path}:{n}: want 'repo path-glob [value]'", file=sys.stderr)
                sys.exit(2)
            entries.append((line[0], line[1], line[2].lower() if len(line) == 3 else None))
    return entries


def is_accepted(entries, repo, rel, value):
    value = value.lower()
    for r, glob, v in entries:
        if r == repo and fnmatch.fnmatch(rel, glob) and (v is None or value.startswith(v)):
            return True
    return False


def references(line):
    """Yield (kind, value) for each image reference on one line."""
    seen = set()
    spans = []
    for m in IMAGE_DIGEST_RE.finditer(line):
        spans.append(m.span())
        seen.add(("digest", m.group("digest").lower()))
    if IMAGE_WORD_RE.search(line):
        for m in BARE_DIGEST_RE.finditer(line):
            if not any(a <= m.start() < b for a, b in spans):
                seen.add(("digest", m.group("digest").lower()))
    for rx in (IMAGE_TAG_RE, TAG_VAR_RE, PROSE_RE):
        for m in rx.finditer(line):
            seen.add(("tag", m.group("tag").lower()))
    return sorted(seen)


def names_tag(line, tag):
    return re.search(r"(?<![\d.])" + re.escape(tag) + r"(?![\d])", line) is not None


def scan_repo(root, tag, digests, excludes, accept):
    repo = repo_name(root)
    findings = []  # (status, relpath, lineno, kind, value, text)
    for rel in list_files(root):
        path = os.path.join(root, rel)
        if os.path.dirname(os.path.abspath(path)) == HERE:
            continue
        if any(fnmatch.fnmatch(rel, pat) for pat in excludes):
            continue
        text = read_text(path)
        if text is None or not PREFILTER_RE.search(text):
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if IGNORE_MARK in line:
                continue
            for kind, value in references(line):
                if kind == "tag":
                    if value == tag:
                        continue
                    status = "stale"
                elif not digests:
                    status = "unchecked"
                elif any(d.startswith(value) for d in digests):
                    continue
                else:
                    status = "stale"
                if status == "stale":
                    near = lines[max(i - 1, 0): i + 2]
                    if is_accepted(accept, repo, rel, value):
                        status = "accepted"
                    elif any(names_tag(x, tag) for x in near):
                        status = "comparison"
                findings.append((status, rel, i + 1, kind, value, line.strip()))
    return repo, findings


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Report iic-osic-tools image references that don't name the target tag or digest.")
    ap.add_argument("--tag", required=True, help="the target release tag, such as 2026.11")
    ap.add_argument("--digest", action="append", default=[], metavar="SHA256",
                    help="a target image digest, sha256:<hex> or the hex alone; repeat it for "
                         "hpretl/iic-osic-tools and hpretl/iic-osic-tools-devcontainer")
    ap.add_argument("--accept", metavar="FILE",
                    help="accept file (default: image-pins-accept.txt next to this script)")
    ap.add_argument("--no-accept", action="store_true", help="don't read an accept file")
    ap.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                    help="skip files whose path in the repository matches GLOB (repeatable)")
    ap.add_argument("--stale-only", action="store_true",
                    help="list only stale references, not comparison, accepted or unchecked ones")
    ap.add_argument("--width", type=int, default=110, help="cut quoted lines to this many characters")
    ap.add_argument("paths", nargs="+", metavar="REPO_OR_FOLDER")
    args = ap.parse_args(argv)

    tag = args.tag.lower()
    if not re.fullmatch(TAG, tag):
        ap.error(f"--tag {args.tag!r} is not a release tag such as 2026.11")
    digests = []
    for d in args.digest:
        d = d.lower()
        d = d[len("sha256:"):] if d.startswith("sha256:") else d
        if not re.fullmatch(r"[0-9a-f]{64}", d):
            ap.error(f"--digest {d!r} is not a full sha256 digest")
        digests.append(d)

    accept = []
    accept_path = args.accept or os.path.join(HERE, "image-pins-accept.txt")
    if not args.no_accept and (args.accept or os.path.exists(accept_path)):
        accept = load_accept(accept_path)

    roots = expand_roots(args.paths)
    statuses = ("stale", "comparison", "accepted", "unchecked")
    total = dict.fromkeys(statuses, 0)
    stale_repos = []

    for root in roots:
        repo, findings = scan_repo(root, tag, digests, DEFAULT_EXCLUDES + args.exclude, accept)
        counts = {k: sum(1 for f in findings if f[0] == k) for k in statuses}
        for k in statuses:
            total[k] += counts[k]
        label = os.path.basename(root)
        if repo != label:
            label += f" ({repo})"
        if counts["stale"]:
            stale_repos.append(label)
        summary = ", ".join(f"{counts[k]} {k}" for k in statuses if counts[k])
        print(f"{'STALE' if counts['stale'] else 'ok':5}  {label}" + (f"  [{summary}]" if summary else ""))
        for status, rel, n, kind, value, text in findings:
            if args.stale_only and status != "stale":
                continue
            if len(text) > args.width:
                text = text[: args.width - 3] + "..."
            shown = value if kind == "tag" else value[:12]
            print(f"       {status:10} {rel}:{n}  {kind} {shown}: {text}")

    print()
    print(f"target {tag}" + (f" with {len(digests)} digest(s)" if digests else ", no digest given")
          + f"; {len(roots)} repositories; "
          + ", ".join(f"{total[k]} {k}" for k in statuses))
    if stale_repos:
        print("stale in: " + ", ".join(stale_repos))
    return 1 if total["stale"] else 0


if __name__ == "__main__":
    sys.exit(main())
