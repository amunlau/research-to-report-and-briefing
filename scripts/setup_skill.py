#!/usr/bin/env python3
"""Read-only setup checks and explicit directory-copy installation.

Python 3.9+, standard library. No dependency installation or host configuration.
check does not launch a host, PPT engine, Office, renderer, or other helper.
Exit codes: 0 completed; 1 package/check problem; 2 invalid request/install failure.
"""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import posixpath
import re
import shutil
import stat
import string
import sys
import uuid
import zipfile
import zlib
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

NAME = "research-to-report-and-briefing"
SOURCE = Path(__file__).resolve().parent.parent
HOST_DIRS = {"codex": ".agents", "claude": ".claude"}
IGNORED = {"__pycache__", ".git", ".DS_Store"}
MAX_JSON_DEPTH = 128
REQUIRED_RESOURCES = (
    "scripts/project_memory.py", "scripts/audit_content.py", "scripts/inspect_pptx.py",
    "scripts/review_pptx.py", "scripts/pptx_typography.py", "scripts/review_text.py",
    "scripts/word_pagination.py", "scripts/chinese_text.py",
    "references/chinese-technical-writing.md",
    "assets/project.schema.json", "assets/memory-templates.json",
    "assets/content-ledger.schema.json", "assets/deck-plan.schema.json",
    "assets/acceptance-receipt.example.json", "assets/preference-profile.example.json",
    "assets/visual-profile.example.json", "assets/dense-technical.profile.example.json",
    "assets/timing-plan.example.json", "assets/word-report-base.docx",
)


def within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def linked(path):
    info = path.lstat()
    return (stat.S_ISLNK(info.st_mode) or
            bool(getattr(info, "st_file_attributes", 0) &
                 getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


def inventory(root):
    """Hash ordinary files; reject links/reparse points and cross-platform collisions."""
    if linked(root) or not root.is_dir():
        raise ValueError("Skill directory must be an ordinary directory: " + str(root))
    files, directories, seen = {}, [], set()

    def visit(folder):
        for path in sorted(folder.iterdir()):
            if path.name in IGNORED or path.suffix in {".pyc", ".pyo"}:
                continue
            if linked(path):
                raise ValueError("Linked files/directories are not copied: " + str(path))
            key = path.relative_to(root).as_posix()
            if key.casefold() in seen:
                raise ValueError("Case-insensitive path collision: " + key)
            seen.add(key.casefold())
            if path.is_dir():
                directories.append(key)
                visit(path)
            elif path.is_file():
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                files[key] = digest.hexdigest()
            else:
                raise ValueError("Unsupported filesystem object: " + str(path))

    visit(root)
    return {"files": files, "directories": sorted(directories)}


def markdown_destination(text, start):
    """Scan one destination, unescaping punctuation without counting escaped parens."""
    angle = text[start:start + 1] == "<"
    index = start + int(angle)
    depth, characters = 0, []
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in string.punctuation:
            characters.append(text[index + 1])
            index += 2
            continue
        if angle:
            if char == ">":
                return "".join(characters), index + 1
            if char in "\r\n<":
                return None
        else:
            if char.isspace() or char == ")" and depth == 0:
                break
            if char == "<" or ord(char) < 32:
                return None
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
        characters.append(char)
        index += 1
    if angle or depth or not characters:
        return None
    return "".join(characters), index


def markdown_destinations(text):
    """Read common inline links/reference definitions, excluding code examples."""
    prose, fence = [], None
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            token, rest = marker.groups()
            if fence is None:
                fence = (token[0], len(token))
            elif token[0] == fence[0] and len(token) >= fence[1] and not rest.strip():
                fence = None
            continue
        if fence is None and not line.startswith(("    ", "\t")):
            prose.append(line)
    text = re.sub(r"(`+).*?\1", "", "\n".join(prose), flags=re.S)
    patterns = (r"!?\[[^\]\n]*\]\(\s*", r"(?m)^ {0,3}\[[^\]\n]+\]:\s*")
    # An inline destination must be followed by its closing delimiter, possibly
    # with a title. Do not return a truncated path from an unfinished link.
    inline_end = re.compile(r'''(?:\s*\)|\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\))\s*\))''')
    for inline, pattern in zip((True, False), patterns):
        for match in re.finditer(pattern, text):
            destination = markdown_destination(text, match.end())
            if destination is not None:
                value, end = destination
                if not inline or inline_end.match(text, end):
                    yield value


def resource_problems(manifest):
    problems = []
    files = manifest["files"]
    available = set(files) | set(manifest["directories"])
    for relative in REQUIRED_RESOURCES:
        if relative not in files:
            problems.append("Missing required package resource: " + relative)
    for relative in files:
        if not relative.endswith(".md"):
            continue
        content = (SOURCE / relative).read_text(encoding="utf-8-sig")
        for destination in markdown_destinations(content):
            parsed = urlsplit(destination)
            # URLs, local anchors and absolute external paths are not bundled dependencies.
            if parsed.scheme or parsed.netloc or not parsed.path or parsed.path.startswith("/"):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(relative), unquote(parsed.path)))
            if target == ".." or target.startswith("../") or target not in available:
                problems.append("Missing/outside package link in " + relative + ": " + destination)
    return problems


def validate_json_string(value):
    if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise ValueError('JSON strings must not contain lone surrogate code points.')


def validate_json_input(value):
    """Count containers only (root = 1); never recurse through untrusted JSON."""
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list)):
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ValueError('JSON container depth exceeds ' + str(MAX_JSON_DEPTH) + '.')
            if isinstance(item, dict):
                for key in item:
                    validate_json_string(key)
                children = item.values()
            else:
                children = item
            pending.extend((child, depth) for child in children)
        elif isinstance(item, str):
            validate_json_string(item)


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        # Validate before constructing duplicate-key diagnostics, which may be
        # printed to a strict UTF-8 stream even when main is called in-process.
        validate_json_string(key)
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def finite_json_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('JSON number exceeds the finite float range: ' + value)
    return number


def reject_json_constant(value):
    raise ValueError('Non-finite JSON constant is not supported: ' + value)


def entry_field(front, key):
    """Check this package's top-level text fields, not arbitrary YAML."""
    lines = front.splitlines()
    names = (key, "'" + key + "'", '"' + key + '"')
    matches = []
    for index, line in enumerate(lines):
        field, colon, value = line.partition(":")
        if colon and field.rstrip() in names and (not value or value[0].isspace()):
            matches.append((index, value.strip()))
    if len(matches) != 1:
        return ""
    index, value = matches[0]
    # The next top-level key must never count as a missing description.
    if key == "description":
        following = iter(lines[index + 1:])
        # The scalar (including a block indicator) may start on the next line.
        while not value or value.startswith("#"):
            line = next(following, None)
            if line is None or (line and not line[0].isspace() and not line.startswith("#")):
                return ""
            value = line.strip()
        block = value.startswith(("|", ">"))
        # YAML permits the indentation and chomping indicators in either order.
        if block and not re.fullmatch(r"[|>](?:[1-9][+-]?|[+-][1-9]?)?(?:\s+#.*)?", value):
            return ""
        width = re.search(r"[1-9]", value.split("#", 1)[0]) if block else None
        indent = int(width[0]) if width else None
        body = [] if block else [value]
        for line in following:
            if line and not line[0].isspace():
                break
            if block and line.strip():
                spaces = len(line) - len(line.lstrip(" "))
                if indent is None:
                    indent = spaces
                if not indent or spaces < indent:
                    if line.lstrip().startswith("#"):
                        break
                    return ""
            if block or not line.lstrip().startswith("#"):
                body.append(line.strip())
        if block:
            return "\n".join(body).strip()
        value = " ".join(body).strip()
    if value.startswith(("'", '"')):
        quoted = re.fullmatch(r"""('(?:[^']|'')*'|"(?:[^"\\]|\\.)*")(?:\s+#.*)?""", value)
        if not quoted:
            return ""
        literal = quoted[1][1:-1]
        if quoted[1].startswith('"') and "\\" in literal:
            try:
                literal = json.loads(quoted[1])
            except ValueError:
                # YAML also permits non-JSON escapes. Leave those to the host.
                pass
        return literal if key == "name" else literal.strip()
    value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
    if (re.search(r"^[#\[{]|(?:^-|:)(?:\s|$)", value)
            or value.lower() in {"null", "~", "true", "false"}
            or re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", value)):
        return ""
    return value


def check_heading_numbering(styles, numbering):
    """Check only the four heading styles and the list levels they use."""
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

    def by_id(parent, name, attr):
        result = {}
        for node in parent.findall(ns + name):
            key = node.get(ns + attr)
            if key is None or key in result:
                raise ValueError('Missing or ambiguous Word numbering ID: ' + name)
            result[key] = node
        return result

    def value(node, tag):
        item = node.find(ns + tag) if node is not None else None
        return item.get(ns + 'val', '') if item is not None else ''

    lists = by_id(numbering, 'num', 'numId')
    definitions = by_id(numbering, 'abstractNum', 'abstractNumId')
    for i in range(4):
        path = f"{ns}style[@{ns}styleId='Heading{i+1}']/{ns}pPr/{ns}numPr"
        props = styles.find(path)
        key = value(props, 'numId')
        num = lists.get(key)
        group = definitions.get(value(num, 'abstractNumId'))
        if not re.fullmatch('[1-9][0-9]*', key) or value(props, 'ilvl') != str(i) or group is None:
            raise ValueError(f'Broken Word numbering reference for Heading{i+1}.')
        # A full override takes precedence. A start-only override keeps the label.
        index = f"[@{ns}ilvl='{i}']"
        level = num.find(f'{ns}lvlOverride{index}/{ns}lvl')
        if level is None:
            level = group.find(ns + 'lvl' + index)
        if level is None or level.get(ns+'ilvl') != str(i):
            raise ValueError(f'Missing Word numbering level for Heading{i+1}.')
        label = value(level, 'lvlText')
        if (not label or re.search(r'[\s\u200b\u25a1\ufeff\ufffd]', label)
                or value(level, 'suff') not in ('space', 'tab')):
            raise ValueError(f'Invalid Word numbering separator for Heading{i+1}.')


def check_word_base(path):
    """Check this package's reusable DOCX, without launching Word or parsing user files."""
    required = {'[Content_Types].xml', '_rels/.rels', 'word/_rels/document.xml.rels',
                'word/document.xml', 'word/styles.xml', 'word/numbering.xml', 'word/settings.xml'}
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names) or not required.issubset(names):
                raise ValueError('Duplicate or missing DOCX parts.')
            if any(not archive.getinfo(part).file_size for part in required) or archive.testzip():
                raise ValueError('Empty or damaged DOCX parts.')
            check_heading_numbering(ET.fromstring(archive.read('word/styles.xml')),
                                    ET.fromstring(archive.read('word/numbering.xml')))
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, ET.ParseError, LookupError) as error:
        raise ValueError('Invalid Word base ' + path.name + ': ' + str(error)) from error


def package_check():
    problems = []
    manifest = None
    try:
        manifest = inventory(SOURCE)
        problems.extend(resource_problems(manifest))
        entry = (SOURCE / "SKILL.md").read_text(encoding="utf-8-sig")
        front = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", entry, re.S)
        if not front:
            problems.append("SKILL.md has no YAML frontmatter block.")
        else:
            if entry_field(front[1], "name") != NAME or SOURCE.name != NAME:
                problems.append("Folder name and frontmatter name must match " + NAME + ".")
            if not entry_field(front[1], "description"):
                problems.append("SKILL.md needs one nonempty description.")
        for relative in manifest["files"]:
            path = SOURCE / relative
            if path.suffix == ".json":
                try:
                    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_json_object,
                                       parse_constant=reject_json_constant, parse_float=finite_json_float)
                    validate_json_input(value)
                except (ValueError, RecursionError) as error:
                    raise ValueError("Invalid JSON in " + relative + ": " + str(error)) from error
            elif relative == "assets/word-report-base.docx":
                check_word_base(path)
            elif path.suffix == ".py":
                compile(path.read_bytes(), str(path), "exec")
    except (OSError, ValueError, SyntaxError, UnicodeError, RecursionError) as error:
        problems.append(str(error))
    if sys.version_info < (3, 9):
        problems.append("Packaged helpers require Python 3.9 or newer.")
    return manifest, problems


def destinations(args):
    if args.skills_dir:
        if args.host or args.scope or args.project:
            raise ValueError("--skills-dir is independent; omit --host, --scope and --project.")
        return {"custom": Path(args.skills_dir).expanduser().resolve()}
    scope = args.scope or "user"
    if scope == "project":
        if not args.project:
            raise ValueError("--scope project requires --project DIR.")
        root = Path(args.project).expanduser().resolve()
        if not root.is_dir():
            raise ValueError("Project directory must already exist: " + str(root))
    else:
        if args.project:
            raise ValueError("--project requires --scope project.")
        root = Path.home()
    if args.command == "install" and not args.host:
        raise ValueError("install requires --host codex|claude or --skills-dir PARENT.")
    hosts = [args.host] if args.host else list(HOST_DIRS)
    return {host: (root / HOST_DIRS[host] / "skills").resolve() for host in hosts}


def destination_status(parent, manifest):
    target = parent / NAME
    if not os.path.lexists(str(target)):
        status = {"status": "absent"}
    else:
        try:
            status = {"status": "same_content" if inventory(target) == manifest else "different_content"}
        except (OSError, ValueError) as error:
            status = {"status": "unreadable_or_unsupported", "detail": str(error)}
    return dict(status, path=str(target))


def check(args):
    parents = destinations(args)
    manifest, problems = package_check()
    candidates = []
    for parent in dict.fromkeys([SOURCE.parent] + list(parents.values())):
        entry = parent / "ppt-master" / "SKILL.md"
        if entry.is_file():
            candidates.append(str(entry))
    return {
        "command": "check", "status": "ok" if not problems else "problem",
        "source": str(SOURCE), "package_problems": problems,
        "package_structure": "basic_checks_passed" if not problems else "needs_attention",
        "host_loading": "not_verified; check discovery in the selected host after installation",
        "python": {"executable": sys.executable, "version": sys.version.split()[0],
                   "helper_syntax": "checked" if not problems else "see_package_problems",
                   "third_party_packages_required_by_bundled_helpers": False},
        "installation_targets": {host: destination_status(parent, manifest)
                                 for host, parent in parents.items()},
        "ppt_master": {"entrypoint_candidates": candidates,
                       "runtime_and_dependencies": "not_verified"},
        "path_candidates": {name: shutil.which(name) for name in
                            ("codex", "claude", "node", "soffice", "libreoffice", "pdftoppm")},
        "external_capabilities": {
            "network_and_search": "not_verified; supplied by the host and its configured tools",
            "ppt_generation": "not_verified; use a separately available PPT engine such as ppt-master",
            "pptx_rendering": "not_verified; a PATH candidate does not prove successful rendering",
            "fonts": "not_verified; confirm Microsoft YaHei for PPT, SimSun, SimHei and Times New Roman for Word reports, or document actual substitutes"},
        "limitations": ["This checks this package, not the complete Agent Skills specification.",
                        "No host, engine, renderer, Office process, or downloaded script was launched."]
    }, (0 if not problems else 1)


def install(args):
    parents = destinations(args)
    parent = next(iter(parents.values()))
    target = parent / NAME
    manifest, problems = package_check()
    if problems:
        raise ValueError("Package checks failed: " + "; ".join(problems))
    if target == SOURCE:
        return {"command": "install", "status": "already_at_target", "path": str(target)}, 0
    if within(target, SOURCE) or within(SOURCE, target):
        raise ValueError("Source and installation target must not contain one another.")
    existing = destination_status(parent, manifest)
    if existing["status"] == "same_content":
        return {"command": "install", "status": "unchanged", "path": str(target)}, 0
    if existing["status"] != "absent":
        raise ValueError("Target already exists with different or unsupported contents; "
                         "nothing was overwritten: " + str(target))
    parent.mkdir(parents=True, exist_ok=True)
    # Inherit the chosen parent's permissions. On recent Windows Python builds,
    # tempfile's 0700 directory can be inaccessible to a restricted process token.
    # Keep the temporary leaf shorter than NAME so staging does not add a second
    # skill-directory level or unnecessarily exceed Windows path limits.
    for unused in range(8):
        stage = parent / (".rb-install-" + uuid.uuid4().hex[:16])
        try:
            stage.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise ValueError("Could not reserve a unique staging directory.")
    stage_resolved = stage.resolve()
    try:
        for relative in manifest["directories"]:
            (stage / relative).mkdir(parents=True, exist_ok=True)
        for relative in manifest["files"]:
            source_file = SOURCE / relative
            if linked(source_file):
                raise ValueError("Source changed to a link while copying: " + relative)
            shutil.copy2(str(source_file), str(stage / relative))
        if inventory(stage) != manifest or inventory(SOURCE) != manifest:
            raise ValueError("Source or copy changed during installation; installation was not published.")
        if os.path.lexists(str(target)):
            raise ValueError("Target appeared during installation; nothing was overwritten.")
        # Renaming publishes the complete directory, never a half-copied SKILL.md.
        # A concurrently created nonempty destination also makes rename fail.
        stage.rename(target)
    finally:
        # stage is the exact unique child created above, never a user-supplied path.
        install_error = sys.exc_info()[1]
        try:
            if os.path.lexists(str(stage)):
                if (linked(stage) or stage.resolve() != stage_resolved or
                        stage_resolved.parent != parent or not stage.name.startswith(".rb-install-")):
                    raise ValueError("Staging path changed; automatic cleanup was skipped: " + str(stage))
                shutil.rmtree(stage_resolved)
        except (OSError, ValueError, shutil.Error) as cleanup_error:
            if isinstance(install_error, Exception):
                raise ValueError("Installation failed: " + str(install_error) +
                                 "; staging cleanup also failed: " + str(cleanup_error) +
                                 "; inspect staging path: " + str(stage)) from install_error
            if install_error is not None:
                # Preserve cancellation/SystemExit while still reporting cleanup failure.
                print("Staging cleanup failed at " + str(stage) + ": " + str(cleanup_error),
                      file=sys.stderr)
                raise install_error from cleanup_error
            raise
    return {"command": "install", "status": "installed", "path": str(target),
            "files_copied": len(manifest["files"]),
            "next_step": "Refresh the host's skill discovery; dependencies and host loading remain unverified."}, 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    for command in ("check", "install"):
        sub = commands.add_parser(command)
        sub.add_argument("--host", choices=sorted(HOST_DIRS))
        sub.add_argument("--scope", choices=("user", "project"))
        sub.add_argument("--project", metavar="DIR")
        sub.add_argument("--skills-dir", metavar="PARENT")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    try:
        result, code = check(args) if args.command == "check" else install(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, shutil.Error, RecursionError) as error:
        result, code = {"command": args.command, "status": "error", "message": str(error)}, 2
        # Error messages can themselves contain undecodable/surrogate text.
        print(json.dumps(result, ensure_ascii=True, indent=2))
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
