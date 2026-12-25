"""Build the Windows x64 launcher and stage its portable release package."""

import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts"
APP_ID = "MCU_Appraiser"
EXE = f"{APP_ID}.exe"
ZIP = f"{APP_ID}-win-x64.zip"
CHECKSUM = f"{ZIP}.sha256"
VERSION_PATTERN = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
CACHE_FILES = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.pdb")


def version_for(tag):
    version_source = (ROOT / "app/mcuid/version.py").read_text(encoding="utf-8")
    version = re.search(rf'^VERSION = "({VERSION_PATTERN})"$', version_source, re.MULTILINE)
    if not version:
        raise ValueError("app/mcuid/version.py must define a MAJOR.MINOR.PATCH version.")
    version = version[1]
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Release tag must be v{version}.")
    resource = (ROOT / "launcher/launcher.rc").read_text(encoding="utf-8")
    fields = (
        f"FILEVERSION {version.replace('.', ',')},0",
        f"PRODUCTVERSION {version.replace('.', ',')},0",
        f'VALUE "FileVersion", "{version}"',
        f'VALUE "ProductVersion", "{version}"',
    )
    if not all(field in [line.strip() for line in resource.splitlines()] for field in fields):
        raise ValueError("The launcher resource version does not match the app version.")
    return version


def build_launcher(work, package):
    target = subprocess.check_output(["gcc", "-dumpmachine"], text=True).strip()
    if target != "x86_64-w64-mingw32":
        raise ValueError("Use an x64 MinGW-w64 GCC and windres on PATH.")
    resource = work / "launcher.o"
    launcher = ROOT / "launcher"
    subprocess.run(["windres", "-F", "pe-x86-64", "launcher.rc", str(resource)], cwd=launcher, check=True)
    subprocess.run(
        ["gcc", "-O2", "-s", "-static", "-municode", "-mwindows", "-finput-charset=UTF-8",
         "launcher.c", str(resource), "-o", str(package / EXE)],
        cwd=launcher, check=True,
    )


def copy_runtime(runtime, package, work):
    runtime_info = subprocess.check_output(
        [runtime, "-I", "-B", "-c",
         "import sys, sysconfig; print(sysconfig.get_platform(), *sys.version_info[:2])"],
        text=True,
    ).strip()
    if runtime_info != "win-amd64 3 12":
        raise ValueError("Use a full Windows x64 CPython 3.12 runtime with Tcl/Tk.")

    source = runtime.parent
    destination = package / "python"
    destination.mkdir()
    for name in ("python.exe", "pythonw.exe", "LICENSE.txt"):
        shutil.copy2(source / name, destination)
    for library in source.glob("*.dll"):
        shutil.copy2(library, destination)
    shutil.copytree(source / "DLLs", destination / "DLLs",
                    ignore=shutil.ignore_patterns("_test*.pyd", "_ctypes_test.pyd", "*.pdb"))
    shutil.copytree(source / "Lib", destination / "Lib", ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", "*.pyo", "site-packages", "ensurepip", "idlelib", "venv", "test", "tests"))
    shutil.copytree(source / "tcl", destination / "tcl", ignore=shutil.ignore_patterns("*.lib", "nmake", "demos"))

    dependencies = work / "dependencies"
    subprocess.run(
        [sys.executable, "-I", "-m", "pip", "--isolated", "--python", str(runtime), "install",
         "--disable-pip-version-check", "--no-compile", "--ignore-installed", "--target", str(dependencies),
         "-r", str(ROOT / "requirements.txt")],
        check=True,
    )
    installed = destination / "Lib/site-packages"
    shutil.copytree(dependencies, installed, ignore=shutil.ignore_patterns("bin", "Scripts", "__pycache__", "*.pyc"))
    shutil.copy2(source / "LICENSE.txt", package / "licenses/python-LICENSE.txt")


def verify_runtime(package, work):
    python = package / "python/python.exe"
    subprocess.run([python, "-I", "-B", "-c",
                    "import tkinter; assert tkinter.Tcl().eval('info patchlevel').startswith('8.6.')"],
                   check=True, timeout=30)
    report = work / "selftest.txt"
    subprocess.run([python, "-I", "-B", package / "app/app.py", "--selftest", report],
                   check=True, timeout=60)
    results = report.read_text(encoding="utf-8").splitlines()
    if not results or any(not line.startswith("OK ") for line in results) or "OK libusb backend: None" in results:
        raise ValueError("Packaged dependency self-test failed.\n" + "\n".join(results))


def package_zip(package, output):
    archive_path = output / ZIP
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(package.rglob("*")):
            if path.is_file():
                archive.write(path, f"{APP_ID}/{path.relative_to(package).as_posix()}")
    with archive_path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    (output / CHECKSUM).write_text(f"{digest}  {ZIP}\n", encoding="utf-8", newline="\n")


def write_release_notes(output, repository, tag):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Specify the repository as owner/repo.")
    template = (ROOT / ".github/release-notes.md").read_text(encoding="utf-8")
    download = f"https://github.com/{repository}/releases/download/{tag}/{ZIP}"
    body = template.replace("{zip_url}", download).replace("{checksum_url}", f"{download}.sha256")
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", body):
        raise ValueError("Release notes must be in English.")
    (output / "release-notes.md").write_text(body, encoding="utf-8", newline="\n")


def install_release(package, release, backup):
    release.mkdir(exist_ok=True)
    backup.mkdir()
    backed_up = []
    installed = []
    try:
        names = {path.name for path in package.iterdir()} | {"release-notes.md"}
        for name in sorted(names):
            current = release / name
            if current.exists() or current.is_symlink():
                current.rename(backup / name)
                backed_up.append(name)
            new = package / name
            if new.exists():
                new.rename(current)
                installed.append(name)
    except OSError:
        for name in reversed(installed):
            (release / name).rename(package / name)
        for name in reversed(backed_up):
            (backup / name).rename(release / name)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=Path(sys.executable),
                        help="Full Windows x64 CPython 3.12 python.exe (defaults to the build interpreter)")
    parser.add_argument("--release-tag", help="Validate a release tag and generate English release notes")
    parser.add_argument("--repository", default="fa-yoshinobu/MCU_Appraiser")
    args = parser.parse_args()
    ARTIFACTS.mkdir(exist_ok=True)
    try:
        version_for(args.release_tag)
        with tempfile.TemporaryDirectory(dir=ARTIFACTS, prefix="release-build-") as directory:
            work = Path(directory)
            package = work / APP_ID
            package.mkdir()
            build_launcher(work, package)
            shutil.copytree(ROOT / "app", package / "app", ignore=CACHE_FILES)
            shutil.copytree(ROOT / "licenses", package / "licenses")
            for name in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
                shutil.copy2(ROOT / name, package)
            copy_runtime(args.runtime.resolve(), package, work)
            verify_runtime(package, work)
            output = work / "assets"
            output.mkdir()
            package_zip(package, output)
            if args.release_tag:
                write_release_notes(output, args.repository, args.release_tag)
            for path in output.iterdir():
                path.rename(package / path.name)
            install_release(package, ARTIFACTS / "release", work / "previous")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Release build failed. {exc}\n")
    print(f"Windows x64 release files are in {ARTIFACTS / 'release'}.")


if __name__ == "__main__":
    main()
