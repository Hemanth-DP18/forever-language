"""Offline-first deterministic package resolution for Forever projects."""

import hashlib
import json
import re
import shutil
from pathlib import Path


class PackageError(ValueError):
    """Raised when a Forever manifest, registry, lockfile, or package is invalid."""


_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")


def _read_json(path, label):
    try:
        return path.read_bytes(), json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PackageError(f"{label} not found: {path.name}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError(f"Cannot read {label} {path.name}: {exc}") from exc


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _parse_version(value):
    if not isinstance(value, str):
        raise PackageError(f"Invalid package version: {value!r}")
    match = _VERSION.fullmatch(value)
    if not match:
        raise PackageError(f"Invalid SemVer version {value!r}; expected MAJOR.MINOR.PATCH")
    return tuple(int(part) for part in match.groups())


def _satisfies(version, constraint):
    actual = _parse_version(version)
    if not isinstance(constraint, str) or not constraint:
        raise PackageError(f"Invalid version constraint: {constraint!r}")
    if constraint == "*":
        return True
    if constraint.startswith("^"):
        target = _parse_version(constraint[1:])
        if target[0] > 0:
            return actual[0] == target[0] and actual >= target
        if target[1] > 0:
            return actual[:2] == target[:2] and actual >= target
        return actual == target
    if constraint.startswith("~"):
        target = _parse_version(constraint[1:])
        return actual[:2] == target[:2] and actual >= target
    return actual == _parse_version(constraint)


def _safe_path(root, relative, label):
    if not isinstance(relative, str) or not relative:
        raise PackageError(f"{label} must be a non-empty relative path")
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise PackageError(f"{label} escapes the project directory")
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    if not resolved.is_relative_to(resolved_root):
        raise PackageError(f"{label} escapes the project directory")
    return resolved


def tree_digest(directory):
    """Hash sorted relative file names and bytes; reject links and special files."""
    raw_directory = Path(directory)
    if raw_directory.is_symlink():
        raise PackageError(f"Package tree root is a symlink: {raw_directory}")
    directory = raw_directory.resolve()
    if not directory.is_dir():
        raise PackageError(f"Package source is not a directory: {directory}")
    digest = hashlib.sha256()
    files = []
    for current, dirs, names in __import__("os").walk(directory, followlinks=False):
        current_path = Path(current)
        for name in list(dirs):
            path = current_path / name
            if path.is_symlink():
                raise PackageError(f"Package tree contains a symlink: {path}")
        for name in names:
            path = current_path / name
            if path.is_symlink():
                raise PackageError(f"Package tree contains a symlink: {path}")
            if not path.is_file():
                raise PackageError(f"Package tree contains a non-regular file: {path}")
            files.append(path)
    for path in sorted(files, key=lambda item: item.relative_to(directory).as_posix()):
        relative = path.relative_to(directory).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        try:
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError as exc:
            raise PackageError(f"Cannot read package file {path}: {exc}") from exc
    return digest.hexdigest()



def _project_file(root, relative):
    root = Path(root).resolve()
    path = root / relative
    if path.is_symlink():
        raise PackageError(f"Project metadata file must not be a symlink: {relative}")
    resolved = path.resolve()
    if not resolved.is_relative_to(root) or not path.parent.resolve().is_relative_to(root):
        raise PackageError(f"Project metadata path escapes the project directory: {relative}")
    return path

def load_manifest(root):
    root = Path(root).resolve()
    raw, manifest = _read_json(_project_file(root, "forever.json"), "project manifest")
    if not isinstance(manifest, dict) or manifest.get("format") != 1:
        raise PackageError("forever.json must be an object with format: 1")
    name = manifest.get("name")
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise PackageError("Project name must use lowercase letters, digits, hyphens or underscores")
    _parse_version(manifest.get("version"))
    entry = manifest.get("entry")
    if entry is not None:
        entry_path = _safe_path(root, entry, "Project entry")
        if not entry_path.is_file() or entry_path.suffix != ".fr":
            raise PackageError("Project entry must be an existing .fr file inside the project")
    dependencies = manifest.get("dependencies", {})
    if not isinstance(dependencies, dict):
        raise PackageError("Manifest dependencies must be an object")
    for package, constraint in dependencies.items():
        if not isinstance(package, str) or not _NAME.fullmatch(package):
            raise PackageError(f"Invalid dependency name: {package!r}")
        if not isinstance(constraint, str) or not constraint:
            raise PackageError(f"Invalid version constraint for {package!r}")
        if constraint != "*":
            _parse_version(constraint[1:] if constraint.startswith(("^", "~")) else constraint)
    return raw, manifest


def load_registry(root):
    _, registry = _read_json(_project_file(root, ".forever/registry.json"), "local registry")
    if not isinstance(registry, dict) or registry.get("format") != 1:
        raise PackageError("Local registry must be an object with format: 1")
    packages = registry.get("packages")
    if not isinstance(packages, dict):
        raise PackageError("Registry packages must be an object")
    return packages


def create_lock(root):
    root = Path(root).resolve()
    manifest_raw, manifest = load_manifest(root)
    dependencies = manifest.get("dependencies", {})
    registry = load_registry(root) if dependencies else {}
    resolved = []
    for name, constraint in sorted(dependencies.items()):
        versions = registry.get(name)
        if not isinstance(versions, dict):
            raise PackageError(f"Package {name!r} is not present in the local registry")
        candidates = []
        for version, metadata in versions.items():
            parsed = _parse_version(version)
            if _satisfies(version, constraint):
                candidates.append((parsed, version, metadata))
        if not candidates:
            raise PackageError(f"No local version of {name!r} satisfies {constraint!r}")
        _, version, metadata = max(candidates, key=lambda item: item[0])
        if not isinstance(metadata, dict):
            raise PackageError(f"Invalid registry metadata for {name}@{version}")
        source = metadata.get("source")
        entry = metadata.get("entry")
        expected_digest = metadata.get("sha256")
        source_path = _safe_path(root, source, f"Registry source for {name}")
        entry_path = _safe_path(source_path, entry, f"Package entry for {name}")
        if not entry_path.is_file() or entry_path.suffix != ".fr":
            raise PackageError(f"Package entry for {name}@{version} must be an existing .fr file")
        actual_digest = tree_digest(source_path)
        if not isinstance(expected_digest, str) or actual_digest != expected_digest.lower():
            raise PackageError(f"SHA-256 mismatch for registry package {name}@{version}")
        resolved.append({
            "name": name,
            "version": version,
            "source": source_path.relative_to(root).as_posix(),
            "entry": entry,
            "sha256": actual_digest,
        })
    lock = {
        "format": 1,
        "manifest_sha256": _sha256(manifest_raw),
        "packages": resolved,
    }
    content = (json.dumps(lock, sort_keys=True, indent=2) + "\n").encode("utf-8")
    _project_file(root, "forever.lock.json").write_bytes(content)
    return lock


def load_lock(root):
    root = Path(root).resolve()
    _, lock = _read_json(_project_file(root, "forever.lock.json"), "package lockfile")
    if not isinstance(lock, dict) or lock.get("format") != 1 or not isinstance(lock.get("packages"), list):
        raise PackageError("forever.lock.json has an unsupported format")
    manifest_raw, manifest = load_manifest(root)
    if lock.get("manifest_sha256") != _sha256(manifest_raw):
        raise PackageError("Lockfile is stale; run 'forever package lock'")
    dependencies = manifest.get("dependencies", {})
    names = set()
    for item in lock["packages"]:
        if not isinstance(item, dict):
            raise PackageError("Invalid package record in lockfile")
        name, version = item.get("name"), item.get("version")
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise PackageError("Invalid package name in lockfile")
        _parse_version(version)
        if name in names:
            raise PackageError(f"Duplicate package in lockfile: {name}")
        if name not in dependencies or not _satisfies(version, dependencies[name]):
            raise PackageError(f"Locked version for {name} does not satisfy the manifest constraint")
        names.add(name)
        _safe_path(root, item.get("source"), f"Locked source for {name}")
        _safe_path(root, item.get("entry"), f"Locked entry for {name}")
        if not isinstance(item.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise PackageError(f"Invalid SHA-256 digest for {name}@{version}")
    _, manifest = load_manifest(root)
    if names != set(manifest.get("dependencies", {})):
        raise PackageError("Lockfile dependencies do not match forever.json; run 'forever package lock'")
    return lock


def install_packages(root):
    root = Path(root).resolve()
    lock = load_lock(root)
    registry = load_registry(root) if lock["packages"] else {}
    prepared = []
    for item in lock["packages"]:
        source = _safe_path(root, item["source"], f"Locked source for {item['name']}")
        if tree_digest(source) != item["sha256"]:
            raise PackageError(f"Package source changed: {item['name']}@{item['version']}")
        versions = registry.get(item["name"])
        if not isinstance(versions, dict):
            raise PackageError(f"Package {item['name']!r} is missing from the local registry")
        metadata = versions.get(item["version"])
        if (
            not isinstance(metadata, dict)
            or metadata.get("sha256") != item["sha256"]
            or metadata.get("entry") != item["entry"]
            or metadata.get("source") != item["source"]
        ):
            raise PackageError(f"Registry metadata changed for {item['name']}@{item['version']}")
        prepared.append((item, source))
    vendor = root / "vendor"
    if vendor.is_symlink():
        raise PackageError("Install destination must not be a symlink")
    vendor.mkdir(exist_ok=True)
    installed = []
    for item, source in prepared:
        destination_relative = f"vendor/{item['name']}/{item['version']}"
        raw_destination = root / destination_relative
        raw_parent = raw_destination.parent
        if raw_parent.is_symlink() or raw_destination.is_symlink():
            raise PackageError(f"Install destination must not contain symlinks: {destination_relative}")
        destination = _safe_path(root, destination_relative, "Install destination")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if tree_digest(destination) != item["sha256"]:
                raise PackageError(f"Installed package differs from lock: {item['name']}@{item['version']}")
        else:
            shutil.copytree(source, destination)
        installed.append(f"{item['name']}@{item['version']}")
    return installed



def resolve_package_entry(root, package_name):
    """Return the verified installed entry file for a locked package."""
    if not isinstance(package_name, str) or not _NAME.fullmatch(package_name):
        raise PackageError(f"Invalid package name: {package_name!r}")
    root = Path(root).resolve()
    lock = load_lock(root)
    matches = [item for item in lock["packages"] if item["name"] == package_name]
    if not matches:
        raise PackageError(f"Package {package_name!r} is not present in forever.lock.json")
    item = matches[0]
    package_root = _safe_path(root, f"vendor/{item['name']}/{item['version']}", "Installed package")
    if tree_digest(package_root) != item["sha256"]:
        raise PackageError(f"Installed package verification failed: {package_name}@{item['version']}")
    entry = _safe_path(package_root, item["entry"], "Installed package entry")
    if not entry.is_file() or entry.suffix != ".fr":
        raise PackageError(f"Installed package entry missing: {package_name}@{item['version']}")
    return entry

def verify_packages(root):
    root = Path(root).resolve()
    lock = load_lock(root)
    verified = []
    for item in lock["packages"]:
        installed = _safe_path(root, f"vendor/{item['name']}/{item['version']}", "Installed package")
        if tree_digest(installed) != item["sha256"]:
            raise PackageError(f"Installed package verification failed: {item['name']}@{item['version']}")
        entry = _safe_path(installed, item["entry"], "Installed package entry")
        if not entry.is_file() or entry.suffix != ".fr":
            raise PackageError(f"Installed package entry missing: {item['name']}@{item['version']}")
        verified.append(f"{item['name']}@{item['version']}")
    return verified
