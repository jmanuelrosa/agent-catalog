import subprocess

from catalog_tree import ROOT

PATCHES = sorted((ROOT / "patches").glob("*.patch"))


def test_every_local_patch_is_applied():
    assert PATCHES
    for patch in PATCHES:
        result = subprocess.run(
            ["git", "apply", "--reverse", "--check", str(patch)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"{patch.name} is not applied: {result.stderr}"
