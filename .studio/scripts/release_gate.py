"""Operational release gate: native Orca provenance plus committed review evidence.

The gate only reads. It trusts Git objects, native Orca records and the artifact bytes; it never
infers an outcome from prose. Contract and file formats: docs/RELEASE_GATE.md.
"""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

import orchestration

ROLES = ("qa", "adversarial")
PREFIXES = {"qa": "QA-", "adversarial": "ADV-"}
SEVERITIES = ("critical", "high", "medium", "low")
PRIORITIES = ("blocker", "high", "medium", "low")
REVIEW_SCHEMA = "studio-review/1"
RELEASE_SCHEMA = "studio-release/1"
SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
LFS = b"version https://git-lfs"
ROOT = Path(__file__).resolve().parents[2]


class ReleaseError(ValueError):
    pass


# --- Report schema -----------------------------------------------------------

def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _texts(value):
    return isinstance(value, list) and bool(value) and all(_text(v) for v in value)


def _matches(pattern, value):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def _records(value):
    return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _references(value):
    return (_records(value) and bool(value)
            and all(_text(v.get("path")) and _matches(SHA256, v.get("sha256")) for v in value))


FINDING_FIELDS = {
    "title": _text, "description": _text, "severity": SEVERITIES.__contains__,
    "priority": PRIORITIES.__contains__, "revision": lambda v: _matches(SHA1, v), "version": _text,
    "environment": lambda v: _text(v) or isinstance(v, dict) and bool(v), "preconditions": _texts,
    "steps": _texts, "expected": _text, "actual": _text, "frequency": _text, "evidence": _references,
    "impact": _text,
    "regression": lambda v: (isinstance(v, dict) and isinstance(v.get("is_regression"), bool)
                             and _text(v.get("check"))),
    "status": ("open", "fixed", "resolved").__contains__,
    "retest": lambda v: isinstance(v, dict) and v.get("status") in ("not_run", "passed", "failed"),
}
NOTES = {"hypotheses": ("id", "description", "how_to_test"), "untested": ("area", "reason", "risk"),
         "risks": ("description", "severity")}


def validate_report(report):
    """Return every schema violation of one review report. Pure: no Git or Orca access."""
    if not isinstance(report, dict):
        return ["report must be a JSON object"]
    errors = []

    def need(condition, message):
        if not condition:
            errors.append(message)
        return condition

    need(report.get("schema") == REVIEW_SCHEMA, f"schema must be {REVIEW_SCHEMA}")
    need(report.get("role") in ROLES, "role must be qa or adversarial")
    for key in ("task", "dispatch"):
        need(_text(report.get(key)), f"{key} is required")
    candidate = report.get("candidate")
    need(isinstance(candidate, dict) and _matches(SHA1, candidate.get("revision"))
         and _matches(SHA256, candidate.get("artifact_sha256")) and _text(candidate.get("version")),
         "candidate needs revision, artifact_sha256 and version")
    need(isinstance(report.get("environment"), dict) and bool(report.get("environment")),
         "environment must be a non-empty object")
    need(report.get("verdict") in ("pass", "fail"), "verdict must be pass or fail")

    findings = report.get("findings")
    if not need(_records(findings), "findings must be a list of objects"):
        findings = []
    known = {}
    for finding in findings:
        key = finding.get("id")
        if not need(_text(key), "every finding needs an id"):
            continue
        need(key not in known, f"finding {key}: duplicate id")
        known[key] = finding
        origin = finding.get("origin")
        need(origin in ROLES and key.startswith(PREFIXES[origin]),
             f"finding {key}: origin must be qa or adversarial and match the id prefix QA- or ADV-")
        for field, valid in FINDING_FIELDS.items():
            need(field in finding and valid(finding[field]), f"finding {key}: invalid or missing {field}")

    checks = report.get("checks")
    if not need(_records(checks) and bool(checks), "checks must be a non-empty list of objects"):
        checks = []
    by_id, passed, skipped = {}, 0, False
    for check in checks:
        key = check.get("id")
        if not need(_text(key) and key not in by_id, "every check needs a unique id"):
            continue
        by_id[key] = check
        kind, result, linked = check.get("kind"), check.get("result"), check.get("finding_ids")
        need(kind in ("executed", "static"), f"check {key}: kind must be executed or static")
        need(result in ("pass", "fail", "not_run"), f"check {key}: result must be pass, fail or not_run")
        need(_text(check.get("description")), f"check {key}: description is required")
        if not need(isinstance(linked, list) and all(isinstance(v, str) and v in known for v in linked),
                    f"check {key}: finding_ids must list findings of this report"):
            linked = []
        skipped = skipped or result == "not_run"
        need(result != "fail" or bool(linked), f"check {key} failed without a linked finding")
        if kind != "executed" or result == "not_run":
            continue
        command = _text(check.get("command")) and type(check.get("exit_code")) is int
        need(command or _texts(check.get("steps")),
             f"check {key}: executed checks need a command with exit_code, or steps")
        for field in ("expected", "actual"):
            need(_text(check.get(field)), f"check {key}: {field} is required")
        need(_references(check.get("evidence")), f"check {key}: evidence needs path and sha256")
        passed += result == "pass"
    need(passed > 0, "at least one executed check must pass; static or unrun checks are not execution")

    for key, finding in known.items():
        status = finding.get("status")
        if status not in ("fixed", "resolved"):
            continue
        if status == "fixed":
            need(_matches(SHA1, finding.get("fix_revision")), f"finding {key}: fixed needs a fix_revision")
        else:
            need(_text(finding.get("resolution")),
                 f"finding {key}: resolved needs a resolution explaining why no production change is required")
        retest = finding.get("retest") if isinstance(finding.get("retest"), dict) else {}
        check_id = retest.get("check_id")
        check = by_id.get(check_id, {}) if isinstance(check_id, str) else {}
        linked = check.get("finding_ids")
        need(retest.get("status") == "passed" and check.get("kind") == "executed"
             and check.get("result") == "pass" and isinstance(linked, list) and key in linked,
             f"finding {key}: {status} without a passing retest backed by an executed check that lists it")
        need(not any(c.get("result") == "fail" and isinstance(c.get("finding_ids"), list)
                     and key in c["finding_ids"] for c in checks),
             f"finding {key}: marked {status} but a retest or check still fails")

    for field, keys in NOTES.items():
        value = report.get(field)
        need(_records(value) and all(_text(v.get(k)) for v in value for k in keys),
             f"{field} must be an explicit list (may be empty) of objects with {', '.join(keys)}")
    need(not skipped or bool(report.get("untested")), "checks that were not run must appear in untested")
    return errors


# --- Git and files -----------------------------------------------------------

def _git(root, *args):
    proc = subprocess.run(["git", "--literal-pathspecs", *args], cwd=root, capture_output=True)
    if proc.returncode:
        raise ReleaseError(f"git {args[0]} failed: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def _ancestor(root, older, newer):
    return not subprocess.run(["git", "merge-base", "--is-ancestor", older, newer],
                              cwd=root, capture_output=True).returncode


def _relative(path, folder):
    """A canonical repository path inside folder. URLs, absolute and traversing paths are refused."""
    if (not _text(path) or "://" in path or "\\" in path or "\0" in path or path.startswith("/")
            or str(PurePosixPath(path)) != path or ".." in PurePosixPath(path).parts
            or not path.startswith(folder + "/")):
        raise ReleaseError(f"{path!r} is not a repository path under {folder}/")
    return path


def _entry(root, revision, path):
    raw = _git(root, "ls-tree", "-z", "--full-tree", revision, "--", path).split(b"\0")[0]
    if not raw:
        raise ReleaseError(f"{path} is not committed in {revision[:12]}")
    mode, kind, blob = raw.split(b"\t", 1)[0].decode().split()
    if kind != "blob" or mode not in ("100644", "100755"):
        raise ReleaseError(f"{path} must be a regular file, not a link, directory or submodule")
    return blob


def _content(root, revision, path):
    data = _git(root, "cat-file", "blob", _entry(root, revision, path))
    if not data:
        raise ReleaseError(f"{path} is empty")
    if data.startswith(LFS):
        raise ReleaseError(f"{path} is a Git LFS pointer; the evidence itself is not committed")
    return data


def _json(data, name):
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ReleaseError(f"{name} is not valid UTF-8 JSON") from None


def _artifact_digest(root, path):
    if not _text(path) or Path(path).is_absolute() or ".." in PurePosixPath(path).parts:
        raise ReleaseError("candidate artifact must be a relative path inside the project")
    target = root / path
    if not target.is_file() or target.resolve() != target or not target.stat().st_size:
        raise ReleaseError(f"candidate artifact {path} must be a non-empty regular file, without links")
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        while chunk := stream.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


# --- Native records ----------------------------------------------------------

class _Native:
    def __init__(self, root, run, call):
        self.root, self.run, self.call = root, run, call
        self.tasks = {t["id"]: t for t in self.read("task-list", "--run", run, "--full")["tasks"]}
        self.workers, cursor = [], []
        while True:
            result = self.read("worker-list", "--run", run, "--limit", "100", *cursor, "--full")
            self.workers.extend(result["workers"])
            following = (result.get("page") or {}).get("nextCursor") or result.get("nextCursor")
            if not following:
                break
            cursor = ["--cursor", following]
        messages = self.read("inbox", "--run", run, "--limit", "100000", "--full")["messages"]
        self.messages = {m["id"]: m for m in messages}

    def read(self, *args):
        return self.call(self.root, "orchestration", *args)

    def role(self, task):
        if not str(task.get("spec", "")).startswith(orchestration.PREFIX):
            return None, {}
        job = orchestration.native_job(task)
        return job.get("role"), job

    def done(self, task):
        """The worker_done that natively completed this task: (result, message, payload)."""
        result = json.loads(task.get("result") or "{}")
        if (task.get("status") != "completed" or result.get("provenance") != "worker_report"
                or result.get("outcome") != "succeeded"):
            raise ReleaseError(f"task {task['id']} was not completed by a successful worker_done")
        message = self.messages.get(result.get("messageId"))
        if not message or message.get("type") != "worker_done" or message.get("run_id") != self.run:
            raise ReleaseError(f"task {task['id']} has no worker_done message in this Run")
        payload = json.loads(message.get("payload") or "{}")
        if payload.get("taskId") != task["id"] or payload.get("outcome") != "succeeded":
            raise ReleaseError(f"worker_done of task {task['id']} does not match it")
        return result, message, payload


def _delivered_commits(message):
    return set(SHA1.findall(f"{message.get('subject') or ''} {message.get('body') or ''}"))


def _named_files(payload):
    files = payload.get("filesModified")
    named = [*(files if isinstance(files, list) else []), payload.get("reportPath")]
    return [v for v in named if isinstance(v, str)]


# --- One role ----------------------------------------------------------------

def _review(root, project, native, role, entry, candidate):
    """Validate one role's native dispatch, delivery commit and report."""
    if not isinstance(entry, dict):
        raise ReleaseError("the manifest has no review for this role")
    task_id, dispatch_id = entry.get("task"), entry.get("dispatch")
    commit, report_path = entry.get("commit"), entry.get("report")
    if not _matches(SHA1, commit):
        raise ReleaseError("review commit must be a full commit SHA")
    _relative(report_path, f"{project}/reviews")

    task = native.tasks.get(task_id)
    if not task or task.get("run_id") != native.run:
        raise ReleaseError(f"task {task_id} does not belong to Run {native.run}")
    actual_role, job = native.role(task)
    if actual_role != role:
        raise ReleaseError(f"task {task_id} has role {actual_role!r}, expected {role!r}")
    if role == "adversarial":
        playtest = job.get("playtest")
        expected = (candidate["revision"], candidate["artifact"], candidate["artifact_sha256"])
        if not isinstance(playtest, dict) or expected != tuple(
                playtest.get(k) for k in ("candidate", "artifact", "artifact_sha256")):
            raise ReleaseError("the task's playtest object is missing or targets another candidate")
    attempts = [w for w in native.workers if w.get("taskId") == task_id]
    if not attempts or attempts[0].get("dispatchId") != dispatch_id:
        raise ReleaseError(f"{dispatch_id} is not the latest dispatch of task {task_id}")

    detail = native.read("worker-show", "--dispatch", dispatch_id, "--full")
    dispatch = detail["dispatch"]
    if (dispatch.get("runId") != native.run or dispatch.get("taskId") != task_id
            or dispatch.get("id") != dispatch_id):
        raise ReleaseError(f"{dispatch_id} belongs to another Run or task")
    states = (dispatch.get("status"), detail["worker"].get("state"), detail["projection"].get("outcome"))
    if states != ("completed", "succeeded", "succeeded"):
        raise ReleaseError(f"{dispatch_id} did not succeed natively: {states}")
    result, message, payload = native.done(task)
    handle = dispatch.get("assigneeHandle")
    if not handle or payload.get("dispatchId") != dispatch_id or not (
            handle == message.get("from_handle") == result.get("reportedBy")):
        raise ReleaseError("worker_done was not sent by this dispatch's worker")
    if commit not in _delivered_commits(message):
        raise ReleaseError("the worker_done body must name the full delivery commit SHA")
    if not any(v == report_path or v.endswith("/" + report_path) for v in _named_files(payload)):
        raise ReleaseError("the worker_done does not name this report")

    if len(_git(root, "rev-list", "--parents", "-n", "1", commit).split()) != 2:
        raise ReleaseError("the delivery commit must have exactly one parent")
    if commit == candidate["revision"] or not _ancestor(root, candidate["revision"], commit):
        raise ReleaseError("the delivery commit must descend from the candidate revision")
    delivered = {p.decode() for p in _git(
        root, "diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", commit).split(b"\0") if p}
    writes = [PurePosixPath(w) for w in job.get("writes", [])]
    outside = sorted(p for p in delivered
                     if not any(w == PurePosixPath(p) or w in PurePosixPath(p).parents for w in writes))
    if outside:
        raise ReleaseError(f"the delivery commit leaves the task write scope: {', '.join(outside)}")

    def produced(path):
        data = _content(root, "HEAD", path)
        if path not in delivered:
            raise ReleaseError(f"{path} was not produced by the delivery commit")
        if _entry(root, commit, path) != _entry(root, "HEAD", path):
            raise ReleaseError(f"{path} changed after delivery")
        return data

    report = _json(produced(report_path), report_path)
    errors = validate_report(report)
    if errors:
        raise ReleaseError("; ".join(errors))
    if (report["role"], report["task"], report["dispatch"]) != (role, task_id, dispatch_id):
        raise ReleaseError("the report's role, task or dispatch differ from the native records")
    for key in ("revision", "artifact_sha256", "version"):
        if report["candidate"][key] != candidate[key]:
            raise ReleaseError(f"the report reviewed another candidate: {key} differs")

    def verify(reference, data):
        if hashlib.sha256(data).hexdigest() != reference["sha256"]:
            raise ReleaseError(f"{reference['path']}: SHA-256 differs from the committed file")

    executed = set()
    for check in report["checks"]:
        run_check = check["kind"] == "executed" and check["result"] != "not_run"
        names_artifact = False
        for reference in check.get("evidence") or []:
            path = _relative(reference.get("path"), project)
            data = produced(path) if run_check else _content(root, "HEAD", path)
            verify(reference, data)
            if run_check:
                executed.add(reference["sha256"])
                names_artifact = names_artifact or candidate["artifact_sha256"].encode() in data
        if run_check and not names_artifact:
            raise ReleaseError(f"check {check['id']}: no evidence file records the artifact SHA-256")
    for finding in report["findings"]:
        for reference in finding["evidence"]:
            verify(reference, _content(root, "HEAD", _relative(reference["path"], project)))
        if finding["status"] == "fixed":
            found, fix = finding["revision"], finding["fix_revision"]
            if (found == fix or not _ancestor(root, found, fix)
                    or not _ancestor(root, fix, candidate["revision"])):
                raise ReleaseError(f"finding {finding['id']}: fix_revision must come after the found "
                                   "revision and be part of the candidate")
    summary = {"task": task_id, "dispatch": dispatch_id, "commit": commit, "report": report_path}
    identity = (handle, dispatch.get("processIncarnation"))
    return report, summary, identity, executed, _entry(root, "HEAD", report_path)


# --- Earlier reviews ---------------------------------------------------------

ERRORS = (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)


def _history(root, revision, folder):
    """(commit, blob, path) for every version of a JSON file ever committed on the way to revision."""
    log = _git(root, "log", revision, "-m", "--raw", "--no-abbrev", "--no-renames", "--format=%x00commit %H",
               "-z", "--", folder).split(b"\0")
    commit = None
    for position, field in enumerate(log):
        field = field.strip()
        if field.startswith(b"commit "):
            commit = field.split()[1].decode()
        elif field.startswith(b":") and log[position + 1].endswith(b".json"):
            blob = field.split()[3].decode()
            if set(blob) != {"0"}:
                yield commit, blob, log[position + 1].decode(errors="replace")


def _reports(root, revision, project):
    """Report versions integrated on the way to revision. Deleting a file erases nothing."""
    reports = {}
    for _, blob, _ in _history(root, revision, f"{project}/reviews"):
        if blob in reports:
            continue
        try:
            data = json.loads(_git(root, "cat-file", "blob", blob).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            continue
        if isinstance(data, dict) and data.get("schema") == REVIEW_SCHEMA:
            reports[blob] = data
    return reports


def _reviewed(report):
    value = report.get("candidate")
    return value if isinstance(value, dict) else {}


def _in_lineage(root, report, revision):
    reviewed = _reviewed(report).get("revision")
    return _matches(SHA1, reviewed) and _ancestor(root, reviewed, revision)


def _other_reviews(root, project, native, selected, failures, untracked):
    """Other review tasks of this Run, including deliveries that were never integrated."""
    reports = {}
    marker = f"{project}/reviews/"
    for task_id, task in native.tasks.items():
        if task_id in selected:
            continue
        try:
            role, _ = native.role(task)
            if role not in ROLES:
                continue
            if task.get("status") == "dispatched":
                raise ReleaseError("is still running")
            if task.get("status") != "completed":
                continue
            _, message, payload = native.done(task)
            paths = {v[v.index(marker):] for v in _named_files(payload) if marker in v and v.endswith(".json")}
            if not paths:
                untracked.append(task_id)
                continue
            found = 0
            for commit in _delivered_commits(message):
                for path in paths:
                    try:
                        blob = _entry(root, commit, path)
                        data = _json(_content(root, commit, path), path)
                    except ReleaseError:
                        continue
                    if isinstance(data, dict) and data.get("schema") == REVIEW_SCHEMA:
                        reports[blob] = data
                        found += 1
            if not found:
                raise ReleaseError("has an unreadable report; its blockers cannot be tracked")
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f"prior review {task_id}: {exc}")
    return reports


def _findings(report):
    value = report.get("findings")
    return [f for f in value if isinstance(f, dict) and _text(f.get("id"))] if isinstance(value, list) else []


def _blocking(finding):
    """Unknown severity or priority counts as blocking."""
    severity, priority = finding.get("severity"), finding.get("priority")
    return (severity == "critical" or priority == "blocker"
            or severity not in SEVERITIES or priority not in PRIORITIES)


def _contradictions(listed):
    return [key for key, entries in sorted(listed.items())
            if any(f["status"] != "open" for f in entries)
            and any(f["retest"]["status"] == "failed" for f in entries)]


def _listed(reports):
    listed = {}
    for report in reports:
        for finding in _findings(report):
            listed.setdefault(finding["id"], []).append(finding)
    return listed


# --- Earlier releases --------------------------------------------------------

def _release(root, project, data):
    """The shape shared by the current manifest and earlier release records."""
    if not isinstance(data, dict) or data.get("schema") != RELEASE_SCHEMA:
        raise ReleaseError(f"manifest schema must be {RELEASE_SCHEMA}")
    candidate, reviews = data.get("candidate"), data.get("reviews")
    if not (isinstance(candidate, dict) and _matches(SHA1, candidate.get("revision"))
            and _matches(SHA256, candidate.get("artifact_sha256")) and _text(candidate.get("version"))
            and _text(candidate.get("artifact")) and isinstance(reviews, dict) and _text(data.get("run"))):
        raise ReleaseError("manifest needs run, reviews and candidate revision, version, artifact, artifact_sha256")
    return data["run"], candidate, reviews


def _pair(root, project, native, reviews, candidate, failures):
    """Verify both roles independently and their separation. Returns {role: (blob, report, summary)}."""
    verified, identities, evidence = {}, [], []
    for role in ROLES:
        try:
            report, summary, identity, executed, blob = _review(
                root, project, native, role, reviews.get(role), candidate)
        except ERRORS as exc:
            failures.append(f"{role}: {exc}")
            continue
        verified[role] = (blob, report, summary)
        identities.append(identity)
        evidence.append(executed)
        if report["verdict"] != "pass":
            failures.append(f"{role}: the review verdict is fail")
    entries = [reviews[r] for r in ROLES if isinstance(reviews.get(r), dict)]
    shared = len(entries) == 2 and any(entries[0].get(k) == entries[1].get(k)
                                       for k in ("task", "dispatch", "commit", "report"))
    # Some hosts report no process incarnation; only a value that is present can show a shared process.
    if shared or len(identities) == 2 and any(a and a == b for a, b in zip(*identities)):
        failures.append("qa and adversarial need separate tasks, dispatches, workers, commits and reports")
    if len(evidence) == 2 and evidence[0] & evidence[1]:
        failures.append("qa and adversarial submitted the same executed evidence")
    return verified


def _closures(root, project, revision, current_path, natives, call):
    """Blockers closed by earlier releases that still verify against Git and native records.

    A release closes an id only for the report versions that already existed when it was recorded,
    so a defect recorded afterwards reopens it.
    """
    covered, unverified, seen = {}, [], set()
    current = _entry(root, "HEAD", current_path)
    for commit, blob, path in _history(root, "HEAD", f"{project}/releases"):
        if blob == current or blob in seen:
            continue
        seen.add(blob)
        try:
            run, candidate, reviews = _release(
                root, project, _json(_git(root, "cat-file", "blob", blob), path))
            if not _ancestor(root, candidate["revision"], revision):
                continue
            if run not in natives:
                natives[run] = _Native(root, run, call)
            problems = []
            verified = _pair(root, project, natives[run], reviews, candidate, problems)
            listed = _listed(report for _, report, _ in verified.values())
            problems += [f"{key} is open" for key, entries in listed.items()
                         if any(f["status"] == "open" and _blocking(f) for f in entries)]
            problems += [f"{key} has a failed retest" for key in _contradictions(listed)]
            if problems or len(verified) < 2:
                raise ReleaseError("; ".join(problems) or "both reviews are required")
        except ERRORS as exc:
            unverified.append(f"{path} at {commit[:12]}: {exc}")
            continue
        known = set(_reports(root, commit, project)) | {b for b, _, _ in verified.values()}
        for key, entries in listed.items():
            if all(f["status"] != "open" for f in entries):
                covered.setdefault(key, set()).update(known)
    return covered, unverified


def _judge(current, earlier, covered, candidate, result):
    """Combine both current reports with relevant earlier ones. current/earlier map blob -> report."""
    failures = result["failures"]
    listed = _listed(current.values())
    blockers, revisions, closed = set(), {}, set()
    for blob, report in earlier.items():
        if blob in current:
            continue
        same = (report.get("verdict") == "fail"
                and all(_reviewed(report).get(k) == candidate[k] for k in ("revision", "artifact_sha256")))
        unaddressed = []
        for finding in _findings(report):
            key = finding["id"]
            revisions.setdefault(key, set()).add(str(finding.get("revision")))
            if blob in covered.get(key, ()):
                if _blocking(finding):
                    closed.add(key)
                continue
            if _blocking(finding):
                blockers.add(key)
            if same and key not in listed:
                unaddressed.append(key)
        if same:
            result["superseded_failed_reviews"].append(str(report.get("task")))
        if unaddressed:
            failures.append(f"{', '.join(unaddressed)}: a review failed this same candidate; "
                            "list and retest its findings in a current report")
    blockers.update(key for key, entries in listed.items() if any(_blocking(f) for f in entries))
    for key, entries in sorted(listed.items()):
        if key in revisions and any(f["revision"] not in revisions[key] for f in entries):
            failures.append(f"{key}: the found revision differs from earlier records; ids are permanent")
    failures.extend(f"{key}: the reviews disagree; a retest failed" for key in _contradictions(listed))
    for key in sorted(blockers):
        entries = listed.get(key)
        if not entries:
            failures.append(f"{key} was recorded as a blocker earlier and no verified release has closed it")
        elif any(f["status"] == "open" for f in entries):
            failures.append(f"{key} is an open blocker")
    result["closed_by_earlier_releases"] = sorted(closed - blockers)
    result["open_findings"] = [
        {"id": key, "severity": entries[0]["severity"], "priority": entries[0]["priority"],
         "title": entries[0]["title"]}
        for key, entries in sorted(listed.items()) if any(f["status"] == "open" for f in entries)]


# --- Working tree ------------------------------------------------------------

def _uncommitted(root, project, artifact):
    """Production paths that differ from HEAD. Ignored files and local studio state do not count."""
    local = (f"{project}/", ".studio/local/", ".studio/state/")
    entries = _git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames").split(b"\0")
    paths = [e[3:].decode(errors="replace") for e in entries if e]
    return [p for p in paths if p != artifact and not p.startswith(local)
            and not (p.startswith(".studio/") and "/__pycache__/" in p)]


# --- Public API --------------------------------------------------------------

def evaluate(root, manifest, run=None, call=None, project_dir="studio-project"):
    """Evaluate a release manifest without changing anything. Never raises for a failed gate."""
    result = {"passed": False, "run": None, "candidate": None, "reviews": {}, "failures": [],
              "open_findings": [], "hypotheses": [], "untested": [], "risks": [], "untracked_reviews": [],
              "resolved_without_change": [], "closed_by_earlier_releases": [],
              "superseded_failed_reviews": [], "unverified_records": []}
    try:
        _evaluate(Path(root).resolve(), manifest, run, call or orchestration.call, project_dir, result)
    except ERRORS as exc:
        result["failures"].append(str(exc) or type(exc).__name__)
    result["passed"] = not result["failures"]
    return result


def _evaluate(root, manifest, run, call, project_dir, result):
    failures = result["failures"]
    path = Path(manifest)
    path = path if path.is_absolute() else root / path
    if not path.is_file() or path.resolve() != path or not path.is_relative_to(root / project_dir):
        raise ReleaseError(f"the manifest must be a regular file under {project_dir}/")
    relative = path.relative_to(root).as_posix()
    committed = _content(root, "HEAD", relative)
    if committed.replace(b"\r\n", b"\n") != path.read_bytes().replace(b"\r\n", b"\n"):
        raise ReleaseError("the manifest differs from its committed version")
    run_id, candidate, reviews = _release(root, project_dir, _json(committed, "manifest"))
    if run and run != run_id:
        raise ReleaseError(f"the manifest names Run {run_id}, not the identified Run {run}")
    result["run"], result["candidate"] = run_id, candidate

    revision = candidate["revision"]
    if not _ancestor(root, revision, "HEAD"):
        failures.append("the candidate revision is not part of the current branch")
    else:
        later = _git(root, "diff", "--name-only", "--no-renames", "-z", revision, "HEAD").split(b"\0")
        changed = [p.decode() for p in later if p and not p.startswith(f"{project_dir}/".encode())]
        if changed:
            failures.append(f"files changed after the candidate: {', '.join(changed[:10])}")
    dirty = _uncommitted(root, project_dir, candidate["artifact"])
    if dirty:
        failures.append(f"uncommitted changes outside {project_dir}/: {', '.join(dirty[:10])}")
    if _artifact_digest(root, candidate["artifact"]) != candidate["artifact_sha256"]:
        failures.append("the artifact on disk does not match candidate artifact_sha256")

    natives = {run_id: _Native(root, run_id, call)}
    verified = _pair(root, project_dir, natives[run_id], reviews, candidate, failures)
    current = {}
    for role, (blob, report, summary) in verified.items():
        current[blob] = report
        result["reviews"][role] = summary
        for field in ("hypotheses", "untested", "risks"):
            result[field].extend({**item, "role": role} for item in report[field])
        result["resolved_without_change"].extend(
            {"id": f["id"], "resolution": f["resolution"], "role": role}
            for f in report["findings"] if f["status"] == "resolved")

    selected = {e.get("task") for e in reviews.values() if isinstance(e, dict)}
    earlier = {blob: report for blob, report in _reports(root, "HEAD", project_dir).items()
               if _in_lineage(root, report, revision)}
    earlier.update(_other_reviews(root, project_dir, natives[run_id], selected, failures,
                                  result["untracked_reviews"]))
    covered, result["unverified_records"] = _closures(root, project_dir, revision, relative, natives, call)
    _judge(current, earlier, covered, candidate, result)
    if len(current) < 2:
        failures.append("a release needs a verified qa review and a verified adversarial review")


def require(root, manifest, run=None, call=None, project_dir="studio-project"):
    """Gate for `finish --release`: return the evaluation or raise ReleaseError."""
    result = evaluate(root, manifest, run=run, call=call, project_dir=project_dir)
    if not result["passed"]:
        raise ReleaseError("Release gate failed:\n- " + "\n- ".join(result["failures"]))
    return result


def _command(args, root=ROOT, call=None):
    project = "studio-project"
    if (root / ".studio/settings.yaml").is_file():
        from configuration import load_config
        project = load_config(root)[1]["project_dir"]
    result = evaluate(root, args.manifest, run=args.run, call=call, project_dir=project)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


def register(subparsers):
    parser = subparsers.add_parser(
        "release-check", help="Verify QA and adversarial release evidence (read-only)")
    parser.add_argument("manifest", type=Path, help="Committed release manifest under the project directory")
    parser.add_argument("--run", help="Require the manifest to name this Run")
    parser.set_defaults(handler=_command)
