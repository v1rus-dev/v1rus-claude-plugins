"""Read-only views of the repository: the working tree, or the tree of one git commit.

Both expose the same two calls, so every extractor works unchanged on the present state and
on any point of history:
    files(prefix) -> sorted list of POSIX paths relative to the repo root
    read(path)    -> file text, or None when the file is missing or not UTF-8
"""
import os
import pathlib
import subprocess

_SKIP_DIRS = {".git", "__pycache__", "node_modules"}
_SKIP_FILES = {".DS_Store"}


def git(root, *args):
    p = subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout


def _keep(path):
    name = pathlib.PurePosixPath(path).name
    return name not in _SKIP_FILES and not name.endswith(".pyc") and "__pycache__/" not in path


class WorkTree:
    """The working tree. Inside a git repository only tracked and not-ignored files count, so
    local clutter (.idea/, *.swp, ignored settings) never reaches the atlas."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.ref = None
        self._tracked = None
        try:
            out = git(self.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
            self._tracked = sorted({p for p in out.split("\0") if p and _keep(p) and (self.root / p).is_file()})
        except (RuntimeError, OSError):
            self._tracked = None

    def files(self, prefix=""):
        if self._tracked is not None:
            pre = prefix.rstrip("/") + "/" if prefix else ""
            return [p for p in self._tracked if p.startswith(pre)]
        base = self.root / prefix if prefix else self.root
        if not base.is_dir():
            return []
        out = []
        for dirpath, dirnames, filenames in os.walk(str(base)):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for f in filenames:
                rel = pathlib.Path(dirpath, f).relative_to(self.root).as_posix()
                if _keep(rel):
                    out.append(rel)
        return sorted(out)

    def read(self, path):
        try:
            return (self.root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None


class GitTree:
    """The tree of one commit. Paths come from `ls-tree -z` (no quoting of unusual names) and
    contents are read by blob id through one `git cat-file --batch` process."""

    def __init__(self, root, ref):
        self.root = pathlib.Path(root)
        self.ref = ref
        self._proc = None
        self._blobs = None

    def _listing(self):
        if self._blobs is None:
            self._blobs = {}
            for rec in git(self.root, "ls-tree", "-r", "-z", self.ref).split("\0"):
                if not rec:
                    continue
                meta, path = rec.split("\t", 1)
                _mode, kind, sha = meta.split()
                if kind == "blob" and _keep(path):
                    self._blobs[path] = sha
        return self._blobs

    def files(self, prefix=""):
        pre = prefix.rstrip("/") + "/" if prefix else ""
        return sorted(p for p in self._listing() if p.startswith(pre))

    def read(self, path):
        sha = self._listing().get(path)
        if sha is None:
            return None
        if self._proc is None:
            self._proc = subprocess.Popen(
                ["git", "cat-file", "--batch"], cwd=str(self.root),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self._proc.stdin.write((sha + "\n").encode("ascii"))
        self._proc.stdin.flush()
        header = self._proc.stdout.readline().decode("ascii", "replace").split()
        if len(header) != 3 or header[1] != "blob":
            return None
        data = self._proc.stdout.read(int(header[2]))
        self._proc.stdout.read(1)  # trailing newline
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    def close(self):
        if self._proc is not None:
            self._proc.stdin.close()
            self._proc.wait()
            self._proc.stdout.close()
            self._proc = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
