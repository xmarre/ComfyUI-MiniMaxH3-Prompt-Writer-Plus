"""Build the tracked ComfyUI extension and current release notes from a clean checkout."""
import hashlib
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "ComfyUI-MiniMaxH3-Prompt-Writer-Plus"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def build():
    if git("status", "--porcelain"):
        raise SystemExit("Release builds require a clean checkout")
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = metadata["project"]
    version = project["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise SystemExit("Expected a stable three-part version")
    if project["name"] != PACKAGE.lower() or metadata["tool"]["comfy"]["PublisherId"] != "xmarre":
        raise SystemExit("Unexpected Plus registry identity")
    if (ROOT / "backend/version.py").read_text().strip() != f'VERSION = "{version}"':
        raise SystemExit("Backend and package versions differ")
    tag = f"v{version}"
    notes = (ROOT / "RELEASE_NOTES.md").read_text(encoding="utf-8").split("\n---\n", 1)[0]
    heading, _, body = notes.partition("\n")
    if heading != f"# MiniMax H3 Prompt Writer Plus {tag}" or not body.strip():
        raise SystemExit("Missing current release notes")

    files = git("ls-files", "-z")
    ignored = subprocess.run(
        ["git", "-c", f"core.excludesFile={ROOT / '.comfyignore'}", "check-ignore", "--no-index", "-z", "--stdin"],
        input=files, cwd=ROOT, stdout=subprocess.PIPE, check=True,
    ).stdout
    paths = sorted(set(files.decode().split("\0")) - set(ignored.decode().split("\0")))
    for path in paths:
        if path.startswith((".github/", "scripts/", "tests/", "standalone/", "docs/dev/standalone/")):
            raise SystemExit(f"Unexpected extension file: {path}")
    required = {"__init__.py", "backend/routes.py", "backend/briefs.py", "backend/continuum.py",
                "web/main.js", "web/brief_library.js", "models.json", "LICENSE", "pyproject.toml"}
    if required.difference(paths):
        raise SystemExit(f"Missing package files: {required.difference(paths)}")

    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    archive = dist / f"{PACKAGE}-{tag}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for path in paths:
            info = zipfile.ZipInfo(f"{PACKAGE}/{path}")
            info.external_attr = 0o100644 << 16
            output.writestr(info, (ROOT / path).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(archive) as check:
        if check.testzip() is not None:
            raise SystemExit("ZIP integrity check failed")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (dist / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    (dist / "notes.md").write_text(body.strip() + "\n", encoding="utf-8")
    (dist / "tag").write_text(tag, encoding="ascii")
    print(f"{archive.name}: {len(paths)} files, SHA256 {digest}")


if __name__ == "__main__":
    build()
