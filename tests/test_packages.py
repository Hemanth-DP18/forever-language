import json
import tempfile
import unittest
from pathlib import Path

from forever.packages import (
    PackageError,
    create_lock,
    install_packages,
    tree_digest,
    verify_packages,
)


class PackageManagerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.registry_dir = self.root / ".forever"
        self.registry_dir.mkdir()
        self.package_paths = {}
        versions = {}
        for version in ("1.2.0", "1.3.0", "2.0.0"):
            source = self.root / "registry" / "math_tools" / version
            entry = source / "src" / "main.fr"
            entry.parent.mkdir(parents=True)
            entry.write_text(f"fn add_{version.replace('.', '_')}(a, b) {{ return a + b }}\n", encoding="utf-8")
            self.package_paths[version] = source
            versions[version] = {
                "source": source.relative_to(self.root).as_posix(),
                "entry": "src/main.fr",
                "sha256": tree_digest(source),
            }
        (self.root / ".forever" / "registry.json").write_text(
            json.dumps({"format": 1, "packages": {"math_tools": versions}}),
            encoding="utf-8",
        )
        (self.root / "forever.json").write_text(
            json.dumps({
                "format": 1,
                "name": "sample_app",
                "version": "1.0.0",
                "entry": "main.fr",
                "dependencies": {"math_tools": "^1.2.0"},
            }),
            encoding="utf-8",
        )
        (self.root / "main.fr").write_text('print "hello"\n', encoding="utf-8")

    def tearDown(self):
        self.temporary.cleanup()

    def test_lock_selects_highest_matching_local_version(self):
        lock = create_lock(self.root)
        self.assertEqual(lock["packages"][0]["version"], "1.3.0")

    def test_lock_is_deterministic_and_install_verifies(self):
        first = create_lock(self.root)
        first_bytes = (self.root / "forever.lock.json").read_bytes()
        second = create_lock(self.root)
        second_bytes = (self.root / "forever.lock.json").read_bytes()
        self.assertEqual(first, second)
        self.assertEqual(first_bytes, second_bytes)
        self.assertEqual(install_packages(self.root), ["math_tools@1.3.0"])
        self.assertEqual(verify_packages(self.root), ["math_tools@1.3.0"])

    def test_stale_manifest_rejects_install_and_verify(self):
        create_lock(self.root)
        manifest_path = self.root / "forever.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = "1.0.1"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "Lockfile is stale"):
            install_packages(self.root)

    def test_tampered_registry_source_is_rejected(self):
        create_lock(self.root)
        entry = self.package_paths["1.3.0"] / "src" / "main.fr"
        entry.write_text("print 999\n", encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "source changed"):
            install_packages(self.root)

    def test_tampered_installed_package_is_rejected(self):
        create_lock(self.root)
        install_packages(self.root)
        installed = self.root / "vendor" / "math_tools" / "1.3.0" / "src" / "main.fr"
        installed.write_text("print 999\n", encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "verification failed"):
            verify_packages(self.root)

    def test_registry_path_traversal_is_rejected(self):
        registry_path = self.root / ".forever" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["packages"]["math_tools"]["1.3.0"]["source"] = "../outside"
        registry_path.write_text(json.dumps(registry), encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "escapes"):
            create_lock(self.root)

    def test_symlink_inside_package_tree_is_rejected(self):
        source = self.package_paths["1.3.0"]
        target = source / "linked.fr"
        try:
            target.symlink_to(source / "src" / "main.fr")
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks are not supported on this platform")
        with self.assertRaisesRegex(PackageError, "symlink"):
            create_lock(self.root)

    def test_empty_dependency_manifest_needs_no_registry(self):
        manifest = {
            "format": 1,
            "name": "empty_app",
            "version": "1.0.0",
            "dependencies": {},
        }
        (self.root / "forever.json").write_text(json.dumps(manifest), encoding="utf-8")
        (self.root / ".forever" / "registry.json").unlink()
        lock = create_lock(self.root)
        self.assertEqual(lock["packages"], [])
        self.assertEqual(install_packages(self.root), [])
        self.assertEqual(verify_packages(self.root), [])


    def test_manifest_symlink_escape_is_rejected(self):
        outside = self.root.parent / (self.root.name + "-outside-manifest.json")
        outside.write_text("{}", encoding="utf-8")
        (self.root / "forever.json").unlink()
        try:
            (self.root / "forever.json").symlink_to(outside)
        except (OSError, NotImplementedError):
            outside.unlink(missing_ok=True)
            self.skipTest("Symlinks are not supported on this platform")
        with self.assertRaisesRegex(PackageError, "must not be a symlink"):
            create_lock(self.root)
        outside.unlink(missing_ok=True)

    def test_registry_symlink_escape_is_rejected(self):
        registry = self.root / ".forever" / "registry.json"
        outside = self.root.parent / (self.root.name + "-outside-registry.json")
        outside.write_text(registry.read_text(encoding="utf-8"), encoding="utf-8")
        registry.unlink()
        try:
            registry.symlink_to(outside)
        except (OSError, NotImplementedError):
            outside.unlink(missing_ok=True)
            self.skipTest("Symlinks are not supported on this platform")
        with self.assertRaisesRegex(PackageError, "must not be a symlink"):
            create_lock(self.root)
        outside.unlink(missing_ok=True)

    def test_install_rejects_symlinked_vendor_parent(self):
        create_lock(self.root)
        vendor = self.root / "vendor"
        vendor.mkdir()
        target = self.root / "other-vendor"
        target.mkdir()
        try:
            (vendor / "math_tools").symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks are not supported on this platform")
        with self.assertRaisesRegex(PackageError, "must not contain symlinks"):
            install_packages(self.root)

    def test_lockfile_cannot_select_version_outside_manifest_range(self):
        create_lock(self.root)
        lock_path = self.root / "forever.lock.json"
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        lock["packages"][0]["version"] = "2.0.0"
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "does not satisfy"):
            install_packages(self.root)

    def test_install_rejects_changed_registry_source_metadata(self):
        create_lock(self.root)
        registry_path = self.root / ".forever" / "registry.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        registry["packages"]["math_tools"]["1.3.0"]["source"] = "registry/math_tools/1.2.0"
        registry_path.write_text(json.dumps(registry), encoding="utf-8")
        with self.assertRaisesRegex(PackageError, "Registry metadata changed"):
            install_packages(self.root)

if __name__ == "__main__":
    unittest.main()
