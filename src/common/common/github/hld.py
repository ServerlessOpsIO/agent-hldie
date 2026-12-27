"""Publishing a set of files to a repository as one pull request, as a GitHub App.

The single-document steps in pulls.py write one file with the Contents API, which
cannot change several files at once without leaving a branch, and any pull request on
it, part-way through for a while. This module uses the Git Data API instead:

- `survey` only reads. It pins the default branch and the app's branch to exact
  commits, and finds what is at every path the set would change: nothing, a file
  (with its blob ID), or something that is not a plain file. It checks the app's
  branch holds only the app's own commits, and finds the app's pull request.
- `publish` writes, and only after a person has agreed. It builds one tree holding
  the whole set on top of the default branch, makes one commit of it, checks the tree
  holds exactly the approved bytes and nothing else changed, checks again that no ref
  moved since the survey, and only then points the app's branch at it: by creating the
  branch, or by moving it forward without force. A pull request is opened after that.
  No ref is ever set to a part of the set, and the default branch is never written.
- After a failure it reads, and does not write again: it reports what it can see of
  the app's branch and pull request, or says it cannot tell.

A file's bytes are compared by blob ID, computed here as Git computes it, so equal
bytes are never mistaken for an overwrite and nothing is read that is not needed.

Nothing here logs. A failure is a key (app.Failed), never GitHub's words.
"""

import base64
import hashlib
import urllib.parse
from dataclasses import dataclass, field

from common.github.app import Failed

BRANCH = "docs/hld"
FILE_MODE = "100644"
TREE_MODE = "040000"
MAX_BLOB_BYTES = 64 * 1024
MAX_COMMITS_LOOKED_AT = 250

OPENED, UPDATED, CURRENT, NO_CHANGE = "opened", "updated", "already_current", "no_change"
ABSENT, FILE, OTHER = "absent", "file", "other"


def blob_sha(text):
    """Return the blob ID Git gives a file with exactly this text, as UTF-8."""
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def _quote(text):
    return urllib.parse.quote(text, safe="")


@dataclass(frozen=True)
class At:
    """What is at one path: nothing, a plain file, or something else (a folder, a link, a module)."""

    kind: str
    sha: str = ""


@dataclass
class Survey:
    """What GitHub holds, pinned to exact commits. Nothing of any file's content but the catalogs'."""

    full_name: str
    name: str
    public: bool
    default: str
    base_sha: str
    base_tree: str
    base: dict                       # path -> At, on the default branch
    root_catalog: object = None      # its text, or None when there is no file there
    root_catalog_kind: str = ABSENT  # ABSENT, FILE or OTHER
    destination_catalog: object = None  # the destination catalog's text on the default branch
    branch_sha: str = ""             # the app's branch, when it exists
    branch_tree: str = ""
    branch_status: str = ""          # "ahead", "identical", "behind" or "diverged", from the default
    head: dict = field(default_factory=dict)  # path -> At, on the app's branch
    open_pull: dict = field(default_factory=dict)    # {"number", "url"} of the app's open one
    closed_pull: dict = field(default_factory=dict)  # the latest, when it was closed unmerged

    def facts(self):
        """The plan-critical facts, as plain values, for a fingerprint."""
        return {
            "repository": self.full_name, "public": self.public, "default": self.default,
            "base": self.base_sha, "branch": self.branch_sha,
            "basePaths": {p: [a.kind, a.sha] for p, a in sorted(self.base.items())},
            "headPaths": {p: [a.kind, a.sha] for p, a in sorted(self.head.items())},
            "openPull": self.open_pull.get("number"), "closedPull": self.closed_pull.get("number"),
            "rootCatalog": [self.root_catalog_kind, blob_sha(self.root_catalog or "")],
        }


class Incomplete(Exception):
    """Publishing stopped after it began to write. What is known of what was left is kept.

    branch: "unchanged" (the app's branch does not hold the new set), "complete" (it holds
    the whole new set) or "unknown". pull: "none", "open" or "unknown". url: the pull
    request's address when one is known to be open.
    """

    def __init__(self, stage, branch, pull, url=None, number=None):
        super().__init__(stage)
        self.stage = stage
        self.branch = branch
        self.pull = pull
        self.url = url
        self.number = number


# --- reading ------------------------------------------------------------------


def _tree(repo, sha):
    _, found = repo.get(f"/git/trees/{sha}")
    entries = found.get("tree") if isinstance(found, dict) else None
    if not isinstance(entries, list) or found.get("truncated"):
        raise Failed("cannot_write")
    return {e.get("path"): e for e in entries if isinstance(e, dict)}


def _commit(repo, sha):
    _, found = repo.get(f"/git/commits/{sha}")
    tree = (found or {}).get("tree") or {}
    if not tree.get("sha"):
        raise Failed("cannot_write")
    return found


def _ref(repo, branch):
    """Return the commit a branch points at, or "" when there is no such branch."""
    status, found = repo.get(f"/git/ref/heads/{_quote(branch)}", accept=(200, 404))
    if status == 404:
        return ""
    sha = ((found or {}).get("object") or {}).get("sha")
    if not sha:
        raise Failed("cannot_write")
    return sha


def _paths_at(repo, root_tree, paths):
    """Return {path: At} for every path, walking the tree one folder at a time."""
    found, folders = {}, {}
    for path in paths:
        folders.setdefault(path.rsplit("/", 1)[0], []).append(path)
    listings = {"": _tree(repo, root_tree)}

    def listing(folder):
        if folder in listings:
            return listings[folder]
        parent, _, name = folder.rpartition("/")
        above = listing(parent)
        if above is None:
            listings[folder] = None
            return None
        entry = above.get(name)
        if entry is None:
            listings[folder] = {}
        elif entry.get("type") != "tree" or entry.get("mode") != TREE_MODE:
            listings[folder] = None  # a file, a link or a module where a folder must be
        else:
            listings[folder] = _tree(repo, entry["sha"])
        return listings[folder]

    for folder, inside in folders.items():
        entries = listing(folder)
        for path in inside:
            if entries is None:
                found[path] = At(OTHER)
                continue
            entry = entries.get(path.rsplit("/", 1)[1])
            if entry is None:
                found[path] = At(ABSENT)
            elif entry.get("type") == "blob" and entry.get("mode") == FILE_MODE:
                found[path] = At(FILE, entry.get("sha") or "")
            else:
                found[path] = At(OTHER, entry.get("sha") or "")
    return found


def read_blob(repo, sha):
    """Return a small file's text, or None when it is too large or not text. Raises Failed on a fault."""
    _, found = repo.get(f"/git/blobs/{sha}")
    if not isinstance(found, dict) or not isinstance(found.get("size"), int):
        raise Failed("cannot_write")
    if found["size"] > MAX_BLOB_BYTES:
        return None
    try:
        return base64.b64decode(found.get("content") or "").decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def _pulls(repo, branch):
    head = urllib.parse.quote(f"{repo.app.org}:{branch}", safe="")
    _, found = repo.get(f"/pulls?head={head}&state=all&per_page=100")
    return [p for p in found or [] if (p.get("head") or {}).get("ref") == branch]


def _owned(repo, base_sha, branch_sha):
    """Return how the app's branch stands against the default, or raise when it is not the app's alone."""
    _, compared = repo.get(f"/compare/{base_sha}...{branch_sha}")
    commits = compared.get("commits") or []
    if compared.get("total_commits", len(commits)) > len(commits) or len(commits) > MAX_COMMITS_LOOKED_AT:
        raise Failed("branch_not_mine")
    for commit in commits:
        merging_the_default = len(commit.get("parents") or []) > 1
        mine = ((commit.get("author") or {}).get("login") == repo.bot
                and ((commit.get("commit") or {}).get("verification") or {}).get("verified") is True)
        if not mine and not merging_the_default:
            raise Failed("branch_not_mine")
    return str(compared.get("status") or "")


def survey(repo, paths, root_catalog="catalog-info.yaml", branch=BRANCH):
    """Read what is there for publishing a set of files, without writing. Raises Failed when it cannot go on."""
    repo.connect()
    _, about = repo.get("")
    if str((about.get("owner") or {}).get("login", "")).lower() != repo.app.org.lower():
        raise Failed("bad_repository")
    if about.get("archived") or about.get("disabled"):
        raise Failed("cannot_write")
    name = str(about.get("name") or repo.name)
    if name.lower() != repo.name.lower():
        raise Failed("moved")
    repo.name = name
    default = str(about.get("default_branch") or "")
    if not default:
        raise Failed("cannot_write")
    if default == branch or default.startswith(branch + "/"):
        raise Failed("branch_not_mine")  # the app's branch is never the default branch
    status, ref = repo.get(f"/git/ref/heads/{_quote(default)}", accept=(200, 404, 409))
    if status != 200:
        raise Failed("cannot_write")  # an empty repository has no branch to start from
    base_sha = ref["object"]["sha"]
    base_tree = _commit(repo, base_sha)["tree"]["sha"]

    wanted = list(paths) + [root_catalog]
    at_base = _paths_at(repo, base_tree, wanted)
    found = Survey(
        full_name=f"{repo.app.org}/{name}", name=name,
        public=about.get("private") is not True or about.get("visibility") == "public",
        default=default, base_sha=base_sha, base_tree=base_tree,
        base={p: at_base[p] for p in paths},
        root_catalog_kind=at_base[root_catalog].kind,
    )
    if at_base[root_catalog].kind == FILE:
        found.root_catalog = read_blob(repo, at_base[root_catalog].sha)
        if found.root_catalog is None:
            found.root_catalog_kind = "too_large"

    pulls = _pulls(repo, branch)
    opened = [p for p in pulls if p.get("state") == "open"]
    found.branch_sha = _ref(repo, branch)
    if opened:
        pull = opened[0]
        if (pull.get("user") or {}).get("login") != repo.bot or (pull.get("base") or {}).get("ref") != default:
            raise Failed("branch_not_mine")
        found.open_pull = {"number": pull["number"], "url": pull["html_url"]}
    elif pulls and pulls[0].get("state") == "closed" and not pulls[0].get("merged_at"):
        found.closed_pull = {"number": pulls[0]["number"], "url": pulls[0]["html_url"]}
    if found.branch_sha:
        found.branch_status = _owned(repo, base_sha, found.branch_sha)
        found.branch_tree = _commit(repo, found.branch_sha)["tree"]["sha"]
        found.head = _paths_at(repo, found.branch_tree, list(paths))
    elif opened:
        raise Failed("branch_not_mine")
    return found
