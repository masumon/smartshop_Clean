"""Step 12 packaging/docs validation (config proof, no GUI, no network).

These tests prove the packaging *configuration* is coherent and the
docs are truthful. They do NOT prove a Windows .exe exists: that proof
must happen on the owner's Windows PC (see packaging/INSTALLER_BANGLA.md).
"""
import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
PKG = ROOT / "packaging"


def read(p):
    return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")


class TestPackagingFiles(unittest.TestCase):
    def test_packaging_files_exist(self):
        for name in ("SmartShopPOS.spec", "build_windows.bat",
                     "build_linux.sh", "installer.iss",
                     "INSTALLER_BANGLA.md", "requirements-build.txt"):
            self.assertTrue((PKG / name).is_file(), name)

    def test_spec_is_valid_python_and_onedir(self):
        src = read(PKG / "SmartShopPOS.spec")
        ast.parse(src)  # syntax valid without PyInstaller installed
        self.assertIn("COLLECT(", src)                 # onedir
        self.assertIn("exclude_binaries=True", src)    # not onefile
        self.assertIn('"main.py"', src)                # single entry point
        self.assertIn("from version import __version__", src)
        self.assertIn("console=False", src)            # windowed

    def test_spec_datas_exist_and_no_dev_database_bundled(self):
        src = read(PKG / "SmartShopPOS.spec")
        for rel in ("config", "assets", "database/migrations", "docs"):
            self.assertTrue((ROOT / rel).exists(), rel)
        # Bundling a developer DB would ship other people's data.
        self.assertNotIn("smartshop.db\"", src.replace("database/smartshop.db is", ""))
        self.assertNotIn("'smartshop.db'", src)

    def test_version_consistency(self):
        ns = {}
        exec(read(ROOT / "version.py"), ns)
        v = ns["__version__"]
        self.assertIn(v, read(PKG / "installer.iss"))
        self.assertIn(v, read(ROOT / "README.md"))
        self.assertIn("SmartShop-POS-%s.exe" % v, read(PKG / "installer.iss"))

    def test_build_scripts_use_spec_and_verify_output(self):
        bat = read(PKG / "build_windows.bat")
        self.assertIn("SmartShopPOS.spec", bat)
        self.assertIn("requirements-build.txt", bat)
        self.assertIn("certutil -hashfile", bat)  # proof, not just claim
        self.assertIn("ERROR", bat)
        sh = read(PKG / "build_linux.sh")
        self.assertIn("NOT a Windows .exe", sh)   # honest about Linux

    def test_installer_writable_dir_not_program_files(self):
        iss = read(PKG / "installer.iss")
        self.assertIn(r"DefaultDirName=C:\SmartShopPOS", iss)
        self.assertNotIn("DefaultDirName={autopf}", iss)

    def test_gitignore_covers_artifacts_but_not_spec(self):
        gi = read(ROOT / ".gitignore")
        for pat in ("x.pdf", "*.exe", "packaging/dist/", "dist/installer/"):
            self.assertIn(pat, gi)
        self.assertNotRegex(gi, r"(?m)^\*\.spec\s*$")  # spec is source


class TestDocsTruthful(unittest.TestCase):
    FALSE_CLAIMS = [r"100%\s*(Complete|Tested|Working|Synced|Done)",
                    r"Production Ready", r"PRODUCTION READY",
                    r"VERIFIED & READY", r"admin123"]

    def test_readme_no_false_claims(self):
        readme = read(ROOT / "README.md")
        for pat in self.FALSE_CLAIMS:
            self.assertNotRegex(readme, pat, pat)

    def test_readme_states_all_pending_blockers(self):
        readme = read(ROOT / "README.md")
        for needle in ("ABO", "bKash", "লাইভ ডিপ্লয়", "Windows PC",
                       "packaging/INSTALLER_BANGLA.md", "connection_pending"):
            self.assertIn(needle, readme)

    def test_secondary_docs_carry_truth_banner(self):
        for name in ("README_MAIN.md", "README_ZIP_PACKAGE.md",
                     "PROJECT_STATUS.md"):
            t = read(ROOT / name)
            self.assertIn("সত্য অবস্থা (2026-12-11)", t, name)
            self.assertNotIn("✅ Production Ready", t, name)
            self.assertNotIn("PRODUCTION READY - ZIP", t, name)

    def test_installer_guide_honest_and_complete(self):
        guide = read(PKG / "INSTALLER_BANGLA.md")
        for needle in ("এখনো মালিকের PC-তে", "Program Files",
                       "database\\smartshop.db", "ABO", "build_windows.bat"):
            self.assertIn(needle, guide)
        self.assertNotRegex(guide, r"100%\s*(Complete|Working)")

    def test_changelog_5_unreleased_not_live(self):
        log = read(ROOT / "docs" / "CHANGELOG.md")
        self.assertIn("5.0.0 (unreleased", log)
        self.assertIn("NOT live yet", log)


if __name__ == "__main__":
    unittest.main()
