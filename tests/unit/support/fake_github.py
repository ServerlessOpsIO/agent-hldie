"""A stand-in for GitHub, for tests.

It holds repositories, branches, files and pull requests, answers the calls the
agent makes as GitHub would, and remembers every call. A call it does not know
fails the test, so the agent cannot quietly start doing something new: there is
no answer here for merging, closing or deleting anything.

It also holds Git objects, as GitHub's Git Data API shows them: every commit
with its parents and its tree, every tree, and every blob, addressed by a blob ID
computed as Git computes it. Objects can be staged without any branch pointing
at them. After every write it keeps a snapshot of what each open pull request's
head holds, so a test can see what a reviewer could have seen at each step.
"""

import base64
import hashlib
import json
import re
import urllib.parse

API = "https://api.github.com"
ERROR_TEXT = "GITHUB-ERROR-TEXT-that-must-never-be-repeated"
WRITES = ("POST", "PUT", "PATCH", "DELETE")


def _sha(*parts):
    return hashlib.sha1("\x00".join(str(p) for p in parts).encode()).hexdigest()


def blob_sha(content):
    """Return a blob's ID as Git computes it, from its text."""
    data = content.encode("utf-8")
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


class Repo:
    def __init__(self, name, public, default, installed, archived, empty, suspended, moved):
        self.name = name
        self.public = public
        self.default = default
        self.installed = installed
        self.archived = archived
        self.suspended = suspended
        self.moved = moved
        self.branches = {}  # name -> list of commits; a commit is {"sha", "author", "verified", "files"}
        self.pulls = []     # {"number", "head", "base", "state", "merged", "user", "title", "body"}
        self.refuses_branches = False
        self.commits = {}   # every commit ever made, by sha, with its "parents" and "tree"
        self.trees = {}     # tree sha -> [{"path", "mode", "type", "sha"}]
        self.blobs = {}     # blob sha -> text
        self.tree_files = {}  # root tree sha -> {path: text}
        self.modes = {}     # path -> mode, for a file that is not a plain one (a link, a module)
        if not empty:
            self.branches[default] = [self.commit({"README.md": "# A repository\n"}, "a-person", False)]

    def commit(self, files, author, verified, message="", parents=None):
        if parents is None:
            parents = []
        tree = self.register(files)
        commit = {"sha": _sha(self.name, json.dumps(files, sort_keys=True), author, message, parents),
                  "author": author, "verified": verified, "files": dict(files), "message": message,
                  "parents": list(parents), "tree": tree}
        self.commits[commit["sha"]] = commit
        return commit

    def register(self, files):
        """Keep the trees and blobs of a set of files, and return the root tree's sha."""
        def tree_of(prefix, paths):
            entries, folders = [], {}
            for path in paths:
                rest = path[len(prefix):]
                head, slash, _ = rest.partition("/")
                if slash:
                    folders.setdefault(head, []).append(path)
                else:
                    sha = blob_sha(files[path])
                    self.blobs[sha] = files[path]
                    entries.append({"path": head, "mode": self.modes.get(path, "100644"),
                                    "type": "commit" if self.modes.get(path) == "160000" else "blob",
                                    "sha": sha})
            for name, inside in folders.items():
                entries.append({"path": name, "mode": "040000", "type": "tree",
                                "sha": tree_of(prefix + name + "/", inside)})
            entries.sort(key=lambda e: e["path"])
            sha = _sha("tree", json.dumps(entries, sort_keys=True))
            self.trees[sha] = entries
            return sha
        root = tree_of("", sorted(files))
        self.tree_files[root] = dict(files)
        return root

    def files(self, branch):
        return self.branches[branch][-1]["files"]

    def head(self, branch):
        return self.branches[branch][-1]["sha"]


class FakeGitHub:
    def __init__(self, org="ExampleOrg", slug="dee"):
        self.org = org
        self.slug = slug
        self.bot = f"{slug}[bot]"
        self.repos = {}
        self.calls = []       # (method, path, is a write)
        self.tokens = {}      # token -> repository's name in lower case
        self.token_requests = []
        self.proofs = []
        self._failures = []
        self._hooks = []
        self._next_pull = 0
        self.broken = []      # rules the agent broke: an unknown call, or a forbidden write
        self.ledger = []      # after each write: {"call", "status", "heads": {pull number: files at its head}}

    # --- arranging ------------------------------------------------------------

    def add(self, name, public=False, default="main", installed=True, archived=False, empty=False,
            suspended=False, moved=False):
        repo = Repo(name, public, default, installed, archived, empty, suspended, moved)
        self.repos[name.lower()] = repo
        return repo

    def fail(self, status=None, on="", headers=None, timeout=False, after=0, accepted=False):
        """Make a later call fail: the first whose "METHOD path" holds `on`, after `after` such calls.

        With accepted, the call is carried out first and its answer is then lost: GitHub
        made the change, and the caller is told it failed or hears nothing.
        """
        self._failures.append({"status": status, "on": on, "headers": headers or {},
                               "timeout": timeout, "after": after, "accepted": accepted})

    def before(self, on, action, after=0):
        """Run action() just before the first later call whose "METHOD path" holds `on`: a
        person or another process changing the repository at that moment."""
        self._hooks.append({"on": on, "action": action, "after": after})

    def push(self, name, branch, files, author="a-person", verified=False, removed=()):
        """Put a commit on a branch as a person would, making the branch from the default if need be."""
        repo = self.repos[name.lower()]
        commits = repo.branches.setdefault(branch, list(repo.branches[repo.default]))
        changed = {**commits[-1]["files"], **files}
        for path in removed:
            changed.pop(path, None)
        commits.append(repo.commit(changed, author, verified, parents=[commits[-1]["sha"]]))

    def merge(self, name, number, delete_branch=False):
        """Merge a pull request by squashing, as a person with rights would."""
        repo = self.repos[name.lower()]
        pull = self._pull(repo, number)
        files = {**repo.files(pull["base"]), **repo.files(pull["head"])}
        parents = [repo.head(pull["base"]), repo.head(pull["head"])]
        repo.branches[pull["base"]].append(repo.commit(files, "a-person", True, f"merge {number}", parents))
        pull.update(state="closed", merged=True)
        if delete_branch:
            del repo.branches[pull["head"]]

    def close(self, name, number):
        self._pull(self.repos[name.lower()], number).update(state="closed")

    def open_pull(self, name, head, user="a-person", title="A pull request"):
        repo = self.repos[name.lower()]
        return self._new_pull(repo, head, repo.default, title, "", user)

    # --- looking --------------------------------------------------------------

    def writes(self):
        """Every call that changed a repository. Asking for a token changes nothing."""
        return [(method, path) for method, path, write in self.calls
                if write and not path.startswith("/app/")]

    def open_pulls(self, name):
        return [p for p in self.repos[name.lower()].pulls if p["state"] == "open"]

    def git_writes(self):
        """Every write of a Git object, a ref or a pull request."""
        return [(m, p) for m, p in self.writes() if "/git/" in p or "/pulls" in p or "/contents/" in p]

    def _snapshot(self, method, path, status):
        heads = {}
        for repo in self.repos.values():
            for pull in repo.pulls:
                if pull["state"] == "open" and pull["head"] in repo.branches:
                    heads[pull["number"]] = dict(repo.files(pull["head"]))
        self.ledger.append({"call": (method, path), "status": status, "heads": heads,
                            "branches": {f"{repo.name}:{branch}": commits[-1]["sha"]
                                         for repo in self.repos.values()
                                         for branch, commits in repo.branches.items()}})

    # --- answering ------------------------------------------------------------

    def send(self, method, url, headers, body, timeout):
        assert url.startswith(API), url
        path = url[len(API):]
        write = method in WRITES
        self.calls.append((method, path, write))
        for hook in list(self._hooks):
            if hook["on"] in f"{method} {path}":
                if hook["after"]:
                    hook["after"] -= 1
                    continue
                self._hooks.remove(hook)
                hook["action"]()
        lost = None
        for failure in self._failures:
            if failure["on"] in f"{method} {path}":
                if failure["after"]:
                    failure["after"] -= 1
                    continue
                self._failures.remove(failure)
                if not failure["accepted"]:
                    if failure["timeout"]:
                        raise TimeoutError(ERROR_TEXT)
                    return failure["status"], failure["headers"], json.dumps({"message": ERROR_TEXT}).encode()
                lost = failure
                break
        try:
            status, answer = self._route(method, path, headers, json.loads(body) if body else None)
        except AssertionError as broken:
            # The agent turns any error into "unavailable", so a broken rule is kept
            # here as well, for the test to find when it ends (see `check`).
            self.broken.append(f"{method} {path}: {broken}")
            raise
        if write and not path.startswith("/app/"):
            self._snapshot(method, path, status)
        if lost is not None:
            if lost["timeout"]:
                raise TimeoutError(ERROR_TEXT)
            return lost["status"], lost["headers"], json.dumps({"message": ERROR_TEXT}).encode()
        return status, {}, json.dumps(answer).encode()

    def check(self):
        """Fail the test if the agent asked for something GitHub's stand-in forbids or does not know."""
        assert self.broken == [], self.broken

    def _auth(self, headers):
        value = headers.get("Authorization", "")
        return value[len("Bearer "):] if value.startswith("Bearer ") else None

    def _error(self, status, message=None):
        return status, {"message": f"{message or ''} {ERROR_TEXT}"}

    def _route(self, method, path, headers, body):
        bearer = self._auth(headers)
        path, _, query = path.partition("?")
        query = dict(urllib.parse.parse_qsl(query))

        found = re.fullmatch(r"/app/installations/(\d+)/access_tokens", path)
        if found and method == "POST":
            self.proofs.append(bearer)
            self.token_requests.append(body)
            names = body.get("repositories") or []
            repo = self.repos.get(names[0].lower()) if len(names) == 1 else None
            if repo is None:
                return self._error(422)
            token = f"ghs_fake_{len(self.tokens) + 1}_SECRET-TOKEN"
            self.tokens[token] = repo.name.lower()
            return 201, {"token": token, "expires_at": "2099-01-01T00:00:00Z"}

        found = re.fullmatch(r"/repos/([^/]+)/([^/]+)(/.*)?", path)
        assert found, f"The stand-in for GitHub does not know {method} {path}"
        owner, name, rest = found.group(1), urllib.parse.unquote(found.group(2)), found.group(3) or ""
        repo = self.repos.get(name.lower()) if owner.lower() == self.org.lower() else None

        if rest == "/installation" and method == "GET":
            self.proofs.append(bearer)
            if repo is None or not repo.installed:
                return self._error(404, "Not Found")
            if repo.moved:
                return self._error(301, "Moved Permanently")
            return 200, {"id": 4242, "app_slug": self.slug,
                         "suspended_at": "2026-01-01T00:00:00Z" if repo.suspended else None}

        if bearer is None:
            # Anyone may see a public repository, and nothing else.
            if rest == "" and method == "GET" and repo is not None and repo.public:
                return 200, self._about(repo)
            return self._error(404, "Not Found")
        if repo is None or self.tokens.get(bearer) != repo.name.lower():
            return self._error(401, "Bad credentials")

        if method != "GET" and repo.archived:
            return self._error(403, "Repository was archived so is read-only.")

        if rest == "" and method == "GET":
            return 200, self._about(repo)

        found = re.fullmatch(r"/git/ref/heads/(.+)", rest)
        if found and method == "GET":
            if not repo.branches:
                return self._error(409, "Git Repository is empty.")
            branch = urllib.parse.unquote(found.group(1))
            if branch not in repo.branches:
                return self._error(404, "Not Found")
            return 200, {"ref": f"refs/heads/{branch}", "object": {"sha": repo.head(branch)}}

        if rest == "/git/refs" and method == "POST":
            branch = body["ref"][len("refs/heads/"):]
            if repo.refuses_branches:
                return self._error(403, "Resource not accessible by integration")
            assert branch != repo.default, "the default branch must never be made"
            if branch in repo.branches:
                return self._error(422, "Reference already exists")
            repo.branches[branch] = self._history(repo, body["sha"])
            return 201, {"ref": body["ref"], "object": {"sha": body["sha"]}}

        found = re.fullmatch(r"/git/refs/heads/(.+)", rest)
        if found and method == "PATCH":
            branch = urllib.parse.unquote(found.group(1))
            assert branch != repo.default, "the default branch must never be moved"
            assert set(body) <= {"sha", "force"}, "a ref is moved with a sha and nothing else"
            if body.get("force") is not True:
                if branch not in repo.branches:
                    return self._error(422, "Reference does not exist")
                if repo.head(branch) not in self._ancestors(repo, body["sha"]):
                    return self._error(422, "Update is not a fast forward")
            repo.branches[branch] = self._history(repo, body["sha"])
            return 200, {"object": {"sha": body["sha"]}}

        found = re.fullmatch(r"/git/commits/([0-9a-f]+)", rest)
        if found and method == "GET":
            commit = repo.commits.get(found.group(1))
            if commit is None:
                return self._error(404, "Not Found")
            return 200, self._commit_json(commit)

        if rest == "/git/commits" and method == "POST":
            assert set(body) == {"message", "tree", "parents"}, "no author or committer is given"
            assert body["tree"] in repo.tree_files, "a commit is made of a tree GitHub holds"
            assert all(p in repo.commits for p in body["parents"]), "a commit's parents exist"
            commit = repo.commit(repo.tree_files[body["tree"]], self.bot, True, body["message"],
                                 body["parents"])
            return 201, self._commit_json(commit)

        found = re.fullmatch(r"/git/trees/([0-9a-f]+)", rest)
        if found and method == "GET":
            assert "recursive" not in query, "a tree is read one level at a time"
            entries = repo.trees.get(found.group(1))
            if entries is None:
                return self._error(404, "Not Found")
            return 200, {"sha": found.group(1), "tree": entries, "truncated": False}

        if rest == "/git/trees" and method == "POST":
            assert set(body) == {"base_tree", "tree"}, "a tree is made on a base tree"
            files = dict(repo.tree_files[body["base_tree"]])
            for entry in body["tree"]:
                assert set(entry) == {"path", "mode", "type", "content"}, "each file is given whole"
                assert entry["mode"] == "100644" and entry["type"] == "blob"
                assert not entry["path"].startswith((".github/", ".git/", "/"))
                for other in list(files):  # a file put where a folder was, or under a file
                    if other.startswith(entry["path"] + "/"):
                        del files[other]
                files[entry["path"]] = entry["content"]
            root = repo.register(files)
            return 201, {"sha": root, "tree": repo.trees[root], "truncated": False}

        found = re.fullmatch(r"/git/blobs/([0-9a-f]+)", rest)
        if found and method == "GET":
            content = repo.blobs.get(found.group(1))
            if content is None:
                return self._error(404, "Not Found")
            data = content.encode()
            return 200, {"sha": found.group(1), "size": len(data), "encoding": "base64",
                         "content": base64.encodebytes(data).decode()}

        found = re.fullmatch(r"/contents/(.+)", rest)
        if found and method == "GET":
            return self._read(repo, urllib.parse.unquote(found.group(1)), query.get("ref") or repo.default)
        if found and method == "PUT":
            return self._put(repo, urllib.parse.unquote(found.group(1)), body)

        if rest == "/pulls" and method == "GET":
            assert query.get("state") == "all"
            owner, _, head = query["head"].partition(":")
            listed = [p for p in repo.pulls if p["head"] == head and owner.lower() == self.org.lower()]
            return 200, [self._pull_json(repo, p) for p in reversed(listed)]

        if rest == "/pulls" and method == "POST":
            assert set(body) == {"title", "head", "base", "body"}, "no reviewer, label or draft is given"
            if any(p["head"] == body["head"] and p["state"] == "open" for p in repo.pulls):
                return self._error(422, "A pull request already exists")
            assert body["head"] in repo.branches
            pull = self._new_pull(repo, body["head"], body["base"], body["title"], body["body"], self.bot)
            return 201, self._pull_json(repo, pull)

        found = re.fullmatch(r"/pulls/(\d+)", rest)
        if found and method == "PATCH":
            pull = self._pull(repo, int(found.group(1)))
            assert set(body) <= {"title", "body"}, "only the title and the description may be changed"
            pull.update(body)
            return 200, self._pull_json(repo, pull)

        found = re.fullmatch(r"/pulls/(\d+)/files", rest)
        if found and method == "GET":
            pull = self._pull(repo, int(found.group(1)))
            base, head = repo.files(pull["base"]), repo.files(pull["head"])
            changed = sorted(p for p in set(base) | set(head) if base.get(p) != head.get(p))
            return 200, [{"filename": p} for p in changed]

        found = re.fullmatch(r"/compare/(.+)\.\.\.(.+)", rest)
        if found and method == "GET":
            base, head = (self._resolve(repo, urllib.parse.unquote(part)) for part in found.groups())
            if base is None or head is None:
                return self._error(404, "Not Found")
            below_base, below_head = self._ancestors(repo, base), self._ancestors(repo, head)
            ahead = [c for c in self._ordered(repo, below_head) if c["sha"] not in below_base]
            behind = [sha for sha in below_base if sha not in below_head]
            status = ("identical" if base == head else "ahead" if not behind
                      else "behind" if not ahead else "diverged")
            return 200, {"status": status, "ahead_by": len(ahead), "behind_by": len(behind),
                         "total_commits": len(ahead), "commits": [
                             {"sha": c["sha"], "author": {"login": c["author"]},
                              "parents": [{"sha": p} for p in c["parents"]],
                              "commit": {"verification": {"verified": c["verified"]}}} for c in ahead]}

        raise AssertionError(f"The stand-in for GitHub does not know {method} {path}")

    # --- parts ----------------------------------------------------------------

    def _about(self, repo):
        return {"name": repo.name, "full_name": f"{self.org}/{repo.name}",
                "owner": {"login": self.org}, "private": not repo.public,
                "visibility": "public" if repo.public else "private",
                "default_branch": repo.default, "archived": repo.archived, "disabled": False}

    def _history(self, repo, sha):
        """The commits a branch at this commit holds, along first parents, oldest first."""
        assert sha in repo.commits, "no such commit"
        chain = []
        while sha:
            commit = repo.commits[sha]
            chain.append(commit)
            sha = commit["parents"][0] if commit["parents"] else None
        return list(reversed(chain))

    def _ancestors(self, repo, sha):
        """The commit and every commit it descends from, along all parents."""
        seen, todo = set(), [sha]
        while todo:
            current = todo.pop()
            if current in seen or current not in repo.commits:
                continue
            seen.add(current)
            todo.extend(repo.commits[current]["parents"])
        return seen

    def _ordered(self, repo, shas):
        return [c for c in repo.commits.values() if c["sha"] in shas]

    def _resolve(self, repo, ref):
        if ref in repo.branches:
            return repo.head(ref)
        return ref if ref in repo.commits else None

    def _commit_json(self, commit):
        return {"sha": commit["sha"], "tree": {"sha": commit["tree"]},
                "parents": [{"sha": p} for p in commit["parents"]], "message": commit["message"],
                "author": {"name": commit["author"]},
                "verification": {"verified": commit["verified"]}}

    def _read(self, repo, path, ref):
        if ref not in repo.branches:
            return self._error(404, "No commit found for the ref")
        files = repo.files(ref)
        if path in files:
            content = files[path]
            return 200, {"type": "file", "path": path, "sha": _sha("blob", content),
                         "encoding": "base64",
                         "content": base64.encodebytes(content.encode()).decode()}
        inside = [p for p in files if p.startswith(path.rstrip("/") + "/")]
        if inside:
            return 200, [{"type": "file", "path": p} for p in inside]
        return self._error(404, "Not Found")

    def _put(self, repo, path, body):
        assert set(body) <= {"message", "content", "branch", "sha"}, "no author or committer is given"
        branch = body["branch"]
        assert branch != repo.default, "nothing may be written to the default branch"
        if branch not in repo.branches:
            return self._error(404, "Branch not found")
        files = repo.files(branch)
        if path in files and body.get("sha") != _sha("blob", files[path]):
            return self._error(409, "does not match")
        if path not in files and body.get("sha"):
            return self._error(409, "does not match")
        content = base64.b64decode(body["content"]).decode()
        commit = repo.commit({**files, path: content}, self.bot, True, body["message"],
                             [repo.head(branch)])
        repo.branches[branch].append(commit)
        return (200 if path in files else 201), {"content": {"path": path}, "commit": {"sha": commit["sha"]}}

    def _new_pull(self, repo, head, base, title, body, user):
        self._next_pull += 1
        pull = {"number": self._next_pull, "head": head, "base": base, "state": "open",
                "merged": False, "user": user, "title": title, "body": body}
        repo.pulls.append(pull)
        return pull

    def _pull(self, repo, number):
        return next(p for p in repo.pulls if p["number"] == number)

    def _pull_json(self, repo, pull):
        return {"number": pull["number"], "state": pull["state"],
                "html_url": f"https://github.com/{self.org}/{repo.name}/pull/{pull['number']}",
                "merged_at": "2026-11-01T00:00:00Z" if pull["merged"] else None,
                "user": {"login": pull["user"]},
                "head": {"ref": pull["head"],
                         "sha": repo.head(pull["head"]) if pull["head"] in repo.branches else None},
                "base": {"ref": pull["base"]}, "title": pull["title"], "body": pull["body"]}


# --- the app, for tests -------------------------------------------------------

_KEY = None


def key_pem():
    """Return a key made for the tests, as PEM text. Made once: it is slow to make."""
    global _KEY
    if _KEY is None:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        _KEY = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption()).decode()
    return _KEY


class FakeSecrets:
    """Secrets Manager, holding one secret."""

    def __init__(self, value):
        self.value = value
        self.reads = 0

    def get_secret_value(self, SecretId):
        self.reads += 1
        if self.value is None:
            raise RuntimeError("AccessDenied SECRET-ERROR-TEXT")
        return {"SecretString": self.value}


class Clock:
    """A clock the test moves. Sleeping moves it too."""

    def __init__(self, now=1_800_000_000.0):
        self.now = now
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def app_for(github, clock=None, secret=None):
    """Return the agent's app, talking to the stand-in."""
    from common.github import app as github_app

    clock = clock or Clock()
    secrets = FakeSecrets(key_pem() if secret is None else secret)
    return github_app.App(github.org, client_id="Iv23liCLIENTID", secret_id="arn:secret",
                          secrets=secrets, send=github.send, clock=clock, sleep=clock.sleep)
