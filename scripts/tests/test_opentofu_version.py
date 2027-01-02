# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import contextlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

# PyYAML: pre-commit depends on it, and test_inline_inventory needs it too.
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import opentofu_version
from opentofu_version import VERSIONS_TF, main, pinned_version

REPO = Path(__file__).resolve().parents[2]
INFRA = REPO / "infra"
SCRIPTS = REPO / "scripts"
WORKFLOWS = sorted((REPO / ".github" / "workflows").glob("*.y*ml"))
SETUP_ACTION = REPO / ".github" / "actions" / "setup-pinned-opentofu" / "action.yml"
SETUP_ACTION_REF = "./.github/actions/setup-pinned-opentofu"
# Files whose change must run every pull request check that uses OpenTofu.
PIN_FILES = (
    VERSIONS_TF.relative_to(REPO).as_posix(),
    SETUP_ACTION.relative_to(REPO).as_posix(),
    Path(opentofu_version.__file__).resolve().relative_to(REPO).as_posix(),
)
# Workflows that use the pinned OpenTofu but must not run on pull requests.
# They run with the release that the upgrade pull request's checks used.
NO_PULL_REQUEST_WORKFLOWS = {"tofu-apply.yml", "tofu-drift.yml"}
# The only conditions allowed on pull request jobs that run OpenTofu, and on
# the jobs they need. Tofu Plan skips forks; Renovate's branches are not forks.
JOB_CONDITIONS = {
    ("tofu-plan.yml", "plan"):
        "vars.GITOPS_ENABLED == 'true' && github.event.pull_request.head.repo.full_name == github.repository",
}
# The only conditions allowed on pull request steps that run OpenTofu. This
# step only prints a message that mentions pre-commit.
STEP_CONDITIONS = {
    ("pr-validation.yml", "pre-commit", "Job Summary on failure"): "failure()",
}
# dflook v3.1.3 reads these before the environment when required_version is
# not a published release. Some of them select HashiCorp Terraform.
DFLOOK_VERSION_FILES = (".tfswitchrc", ".opentofu-version", ".terraform-version", ".tool-versions")
# Ways to install or select OpenTofu other than the pinned action. Version
# managers such as asdf and mise, and HashiCorp's release site, are rejected
# even for other tools, because they can select OpenTofu or Terraform too.
OTHER_INSTALLERS = re.compile(
    r"(?im)^\s*tofu_version(_file)?\s*:|get\.opentofu\.org|install-opentofu\.sh"
    r"|github\.com/opentofu/opentofu/releases/download|ghcr\.io/opentofu/|releases\.hashicorp\.com"
    r"|\btofuenv\b|\btenv\b|\basdf\b|\bmise\b|hashicorp/setup-terraform"
)
# Package managers, `go install` and `gh release download` name the project in
# lowercase: `snap install opentofu`, `brew install opentofu`, `apt-get install tofu`.
RUN_INSTALLERS = re.compile(r"\bopentofu\b|\b(apt|apt-get|dnf|yum|apk|snap|brew)\b[^\n]*\btofu\b")
# `tofu-` and `tofu.` are file and workflow names such as tofu-drift.yml.
RUNS_OPENTOFU = re.compile(r"\btofu\b(?![-.])|\bpre-commit run\b|^\s*make\s", re.M)
VERSION_VARIABLES = re.compile(r"\b(OPENTOFU|TERRAFORM)_VERSION\b")
YAML_COMMENT = re.compile(r"(?m)^[ \t]*#.*$")
HCL_LINE_COMMENT = re.compile(r"(?m)^[ \t]*(#|//).*$")
HCL_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
VERSION_ATTRIBUTE = re.compile(r'\brequired_version\s*=|"required_version"\s*:')


def versions_tf(value):
    return f'terraform {{\n  required_version = "{value}"\n\n  required_providers {{}}\n}}\n'


def hcl_code(path):
    """An OpenTofu file without its comments."""
    return HCL_LINE_COMMENT.sub("", HCL_BLOCK_COMMENT.sub("", path.read_text(encoding="utf-8")))


def yaml_code(path):
    """A workflow or action file without its full-line comments."""
    return YAML_COMMENT.sub("", path.read_text(encoding="utf-8"))


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def label(path):
    return path.relative_to(REPO).as_posix()


def tracked_files():
    """Paths that Git tracks, or None outside a Git checkout."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return set(out.decode().split("\0")) - {""}


TRACKED = tracked_files()


def committed(path):
    """Whether CI sees this file: Git tracks it, or there is no Git checkout to ask."""
    return path.is_file() and (TRACKED is None or label(path) in TRACKED)


def triggers(workflow):
    """The workflow's events, each mapped to its filter settings."""
    on = workflow.get("on", workflow.get(True))  # PyYAML reads the key `on` as True.
    if isinstance(on, str):
        on = [on]
    if isinstance(on, list):
        return {event: {} for event in on}
    return {event: settings or {} for event, settings in on.items()}


def jobs(path):
    """The jobs of a workflow. A composite action's steps count as one job."""
    data = load_yaml(path)
    if "runs" in data:
        return {"runs": {"steps": data["runs"].get("steps") or []}}
    return data.get("jobs") or {}


def needed_jobs(all_jobs, name):
    """The jobs that `name` waits for, directly or through other jobs."""
    found, todo = set(), [name]
    while todo:
        needs = all_jobs[todo.pop()].get("needs") or []
        for need in [needs] if isinstance(needs, str) else needs:
            if need not in found:
                found.add(need)
                todo.append(need)
    return found


def local_action(ref):
    """The action file a local `uses: ./path` points to. Paths start at the repository root."""
    directory = REPO / ref.split("@")[0]
    found = sorted(directory.glob("action.y*ml")) if directory.is_dir() else []
    return found[0] if found else None


def local_actions():
    """Every action under .github/actions, plus any local action a workflow or action uses."""
    found = set((REPO / ".github" / "actions").rglob("action.y*ml"))
    todo = list(WORKFLOWS) + sorted(found)
    while todo:
        for job in jobs(todo.pop()).values():
            for step in job.get("steps") or []:
                action = local_action(step["uses"]) if step.get("uses", "").startswith("./") else None
                if action and action not in found:
                    found.add(action)
                    todo.append(action)
    return sorted(found)


OTHER_ACTIONS = [a for a in local_actions() if a != SETUP_ACTION]


def opentofu_scripts():
    """Repository scripts that run tofu: shell scripts, and Python directly or through an import.

    scripts/checks is left out: it reads `tofu output` only when infra/ is
    initialized, which cluster-checks never does, and falls back to CHECK_*.
    """
    direct = {p.stem for p in SCRIPTS.glob("*.py") if re.search(r"[\"']tofu[\"']", p.read_text(encoding="utf-8"))}
    imports = re.compile(r"\b(from|import)\s+(" + ("|".join(sorted(direct)) or "(?!)") + r")\b")
    users = {p for p in list(SCRIPTS.glob("*.py")) + list(SCRIPTS.glob("tests/*.py"))
             if p.stem in direct or imports.search(p.read_text(encoding="utf-8"))}
    users |= {p for p in SCRIPTS.glob("*.sh") if RUNS_OPENTOFU.search(YAML_COMMENT.sub("", p.read_text(encoding="utf-8")))}
    return sorted(p.relative_to(REPO).as_posix() for p in users)


SCRIPTS_RUNNING_OPENTOFU = opentofu_scripts()


def step_kind(step, seen=()):
    """"setup" for the pinned action, "tofu" for a step that can run OpenTofu, else None.

    A local composite action counts as whichever of the two its own steps do first.
    """
    uses = step.get("uses", "")
    if uses == SETUP_ACTION_REF:
        # A conditional setup can be skipped, and dflook then picks another release.
        return None if {"if", "continue-on-error"} & step.keys() else "setup"
    action = local_action(uses) if uses.startswith("./") else None
    if action and action not in seen and "steps" in (load_yaml(action).get("runs") or {}):
        kinds = [step_kind(s, seen + (action,)) for s in jobs(action)["runs"]["steps"]]
        return next((k for k in kinds if k), None)
    run = YAML_COMMENT.sub("", step.get("run", ""))
    if (uses.startswith(("dflook/", "pre-commit/action@")) or RUNS_OPENTOFU.search(run)
            or any(script in run for script in SCRIPTS_RUNNING_OPENTOFU)):
        return "tofu"
    return None


def uses_problem(uses):
    """Why a step's `uses:` may run an OpenTofu other than the pinned one, or None."""
    ref = uses.lower()
    if ref == SETUP_ACTION_REF:
        return None
    if ref.startswith("./"):
        action = local_action(uses)
        # Without an action file, GitHub runs the directory's Dockerfile.
        runs = (load_yaml(action).get("runs") or {}) if action else {"image": "Dockerfile"}
        if runs.get("using") == "composite":
            return None  # Its steps are checked like a workflow's.
        image = str(runs.get("image", ""))
        dockerfile = REPO / uses.split("@")[0] / image if image and not image.startswith("docker://") else None
        if dockerfile and dockerfile.is_file():
            text = dockerfile.read_text(encoding="utf-8")
        else:
            text = image if action and image else ref
        return "a local action that brings its own OpenTofu" if re.search(r"(?i)tofu|terraform", text) else None
    if ("tofu" in ref and not ref.startswith("dflook/tofu-")) or (ref.startswith("docker://") and "terraform" in ref):
        return "another OpenTofu action or image"
    return None


def pull_request_runs(path, seen=()):
    """(workflow, pull_request filters, conditions) for each way a pull request runs this workflow.

    The conditions are those of the jobs that call it, and of the jobs they need.
    """
    events = triggers(load_yaml(path))
    if "pull_request" in events:
        return [(path.name, events["pull_request"], [])]
    found = []
    if "workflow_call" in events:
        ref = "./" + label(path)
        for caller in WORKFLOWS:
            if caller in seen or caller.name in NO_PULL_REQUEST_WORKFLOWS:
                continue
            caller_jobs = jobs(caller)
            for name, job in caller_jobs.items():
                if str(job.get("uses", "")).split("@")[0] != ref:
                    continue
                conditions = [caller_jobs[n].get("if") for n in {name} | needed_jobs(caller_jobs, name)]
                found += [(workflow, trigger, outer + conditions)
                          for workflow, trigger, outer in pull_request_runs(caller, seen + (path,))]
    return found


class PinnedVersion(unittest.TestCase):
    def test_exact_version(self):
        self.assertEqual(pinned_version(versions_tf("1.13.14")), "1.13.14")

    def test_rejects_ranges_operators_and_prereleases(self):
        for value in (">= 1.10.0", "~> 1.13.14", "= 1.13.14", "1.13.x", "1.13", "v1.13.14",
                      "1.14.0-beta1", ">= 1.13.14, < 1.14.0", ""):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "exact version"):
                pinned_version(versions_tf(value))

    def test_requires_exactly_one_attribute(self):
        with self.assertRaisesRegex(ValueError, "found 0"):
            pinned_version("terraform {\n}\n")
        with self.assertRaisesRegex(ValueError, "found 2"):
            pinned_version(versions_tf("1.13.14") + versions_tf("1.13.13"))

    def test_ignores_commented_attributes(self):
        text = '# required_version = ">= 1.10.0"\n' + versions_tf("1.13.14")
        self.assertEqual(pinned_version(text), "1.13.14")

    def test_main_prints_version_or_fails(self):
        with tempfile.TemporaryDirectory() as work:
            good, bad = Path(work) / "good.tf", Path(work) / "bad.tf"
            good.write_text(versions_tf("1.13.14"))
            bad.write_text(versions_tf(">= 1.10.0"))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(main([str(good)]), 0)
                self.assertEqual(main([str(bad)]), 1)
                self.assertEqual(main([str(Path(work) / "missing.tf")]), 1)
            self.assertEqual(out.getvalue(), "1.13.14\n")
            self.assertIn("exact version", err.getvalue())


class RepositoryUsesOnePin(unittest.TestCase):
    """Every CI job must run the OpenTofu release that infra/versions.tf pins (#547)."""

    def test_production_root_pins_an_exact_version(self):
        self.assertEqual(VERSIONS_TF, INFRA / "versions.tf")
        pinned_version(VERSIONS_TF.read_text(encoding="utf-8"))
        # The script reads the attribute line by line; OpenTofu must see it too.
        self.assertEqual(len(VERSION_ATTRIBUTE.findall(hcl_code(VERSIONS_TF))), 1)

    def test_pin_is_the_only_version_source(self):
        # dflook uses the first required_version it finds in a top-level file
        # of `path`, and OpenTofu lets .tofu and override files replace it.
        # Only committed files reach CI, so a local untracked file is ignored.
        configs = [p for p in INFRA.iterdir()
                   if committed(p) and p.name.endswith((".tf", ".tf.json", ".tofu", ".tofu.json"))]
        self.assertEqual([p.name for p in configs if VERSION_ATTRIBUTE.search(hcl_code(p))],
                         ["versions.tf"])
        self.assertEqual([p.name for p in configs if p.name.endswith((".tofu", ".tofu.json"))
                          or re.search(r"(^|_)override\.tf(\.json)?$", p.name)], [])
        for directory in (INFRA, REPO):
            for name in DFLOOK_VERSION_FILES:
                path = directory / name
                if not committed(path):
                    continue
                tools = {line.split()[0] for line in path.read_text(encoding="utf-8").splitlines()
                         if line.strip() and not line.lstrip().startswith("#")}
                with self.subTest(file=label(path)):
                    # dflook reads only terraform lines from .tool-versions; other tools may stay.
                    self.assertFalse(name != ".tool-versions" or tools & {"terraform", "opentofu"},
                                     "a second OpenTofu version source: keep the version in infra/versions.tf only")

    def test_workflows_install_opentofu_only_through_the_pinned_action(self):
        self.assertTrue(WORKFLOWS)
        for path in WORKFLOWS + OTHER_ACTIONS:
            code = yaml_code(path)
            with self.subTest(file=label(path)):
                self.assertNotRegex(code, OTHER_INSTALLERS)
                self.assertNotRegex(code, VERSION_VARIABLES)
            for name, job in jobs(path).items():
                image = str(job.get("container") or "").lower()
                workflow = str(job.get("uses") or "").lower()
                with self.subTest(file=label(path), job=name):
                    self.assertNotRegex(image, r"tofu|terraform")
                    self.assertFalse("tofu" in workflow and not workflow.startswith("./"), workflow)
                for step in job.get("steps") or []:
                    with self.subTest(file=label(path), job=name, step=step.get("name") or step.get("uses")):
                        self.assertIsNone(uses_problem(step.get("uses", "")),
                                          f"install OpenTofu with {SETUP_ACTION_REF}")
                        self.assertNotRegex(YAML_COMMENT.sub("", step.get("run", "")), RUN_INSTALLERS)

    def test_jobs_set_up_the_pin_before_running_opentofu(self):
        self.assertIn("scripts/check_consumer_inputs.py", SCRIPTS_RUNNING_OPENTOFU)
        self.assertIn("scripts/extract_helm_releases.py", SCRIPTS_RUNNING_OPENTOFU)
        users = set()
        for path in WORKFLOWS + OTHER_ACTIONS:
            for name, job in jobs(path).items():
                for step in job.get("steps") or []:
                    # The action itself, or a local action that runs it first.
                    if step_kind({k: v for k, v in step.items() if k not in ("if", "continue-on-error")}) == "setup":
                        with self.subTest(file=label(path), job=name, step=step.get("name") or step.get("uses")):
                            self.assertFalse({"if", "continue-on-error"} & step.keys(),
                                             f"{SETUP_ACTION_REF}, and any local action that runs it, "
                                             "must always run and fail the job")
                if path not in WORKFLOWS:
                    continue  # Local actions are checked where a workflow uses them.
                kinds = [step_kind(s) for s in job.get("steps") or []]
                if "tofu" not in kinds:
                    continue
                users.add(path.name)
                with self.subTest(file=label(path), job=name):
                    self.assertIn("setup", kinds[:kinds.index("tofu")],
                                  f"call {SETUP_ACTION_REF} before the first step that runs OpenTofu, "
                                  "or reword a step that only mentions tofu in its text")
        self.assertLessEqual({"pr-validation.yml", "sbom.yml", "tofu-apply.yml", "tofu-drift.yml",
                              "tofu-plan.yml", "vm-cilium.yml"}, users,
                             "a workflow no longer counts as running OpenTofu; if it now runs OpenTofu "
                             "through a script, make opentofu_scripts() find that script")

    def test_dflook_reads_the_pin_from_infra(self):
        # dflook takes its version from required_version in the module at
        # `path`, and falls back silently when the pin is not a release.
        users = []
        for path in WORKFLOWS + OTHER_ACTIONS:
            steps = [s for job in jobs(path).values() for s in job.get("steps") or []
                     if s.get("uses", "").startswith("dflook/")]
            if steps and path in WORKFLOWS:
                users.append(path.name)
            for step in steps:
                with self.subTest(file=label(path), uses=step["uses"]):
                    self.assertTrue(step["uses"].startswith("dflook/tofu-"), "use dflook's OpenTofu actions")
                    self.assertEqual((step.get("with") or {}).get("path"), "infra")
        # Add a workflow here when it starts using dflook, after checking its path.
        self.assertEqual(users, ["tofu-apply.yml", "tofu-drift.yml", "tofu-plan.yml"])

    def test_upgrade_pull_requests_run_every_opentofu_job(self):
        checked = []
        for path in WORKFLOWS:
            all_jobs = jobs(path)
            kinds = {name: [step_kind(s) for s in job.get("steps") or []] for name, job in all_jobs.items()}
            if path.name in NO_PULL_REQUEST_WORKFLOWS or not any(any(k) for k in kinds.values()):
                continue
            checked.append(path.name)
            runs = pull_request_runs(path)
            with self.subTest(workflow=path.name):
                self.assertTrue(runs, "run on pull requests that change the pin, or add the workflow to "
                                      "NO_PULL_REQUEST_WORKFLOWS if it must not run on pull requests")
            for caller, trigger, conditions in runs:
                with self.subTest(workflow=path.name, trigger=caller):
                    self.assertIn("main", trigger.get("branches", ["main"]))
                    self.assertNotIn("main", trigger.get("branches-ignore", []))
                    self.assertLessEqual({"opened", "synchronize", "reopened"},
                                         set(trigger.get("types", ["opened", "synchronize", "reopened"])))
                    self.assertNotIn("paths-ignore", trigger)
                    paths = trigger.get("paths", list(PIN_FILES))
                    self.assertEqual([p for p in paths if str(p).startswith("!")], [])
                    # List the pin files literally: a glob that covers them is not checked.
                    for name in PIN_FILES:
                        self.assertIn(name, paths)
                    if caller in ("pr-validation.yml", "tofu-plan.yml"):
                        self.assertNotIn("paths", trigger)  # They run on every pull request.
                    self.assertEqual([c for c in conditions if c is not None], [],
                                     "a skipped calling job skips this workflow")
            for name, job_kinds in kinds.items():
                if not any(job_kinds):
                    continue
                # A skipped job also skips every job that needs it.
                for job_name in sorted({name} | needed_jobs(all_jobs, name)):
                    with self.subTest(workflow=path.name, job=job_name):
                        self.assertEqual(all_jobs[job_name].get("if"), JOB_CONDITIONS.get((path.name, job_name)))
                        self.assertNotIn("continue-on-error", all_jobs[job_name])
                for step, kind in zip(all_jobs[name]["steps"], job_kinds):
                    if kind == "tofu":
                        with self.subTest(workflow=path.name, job=name, step=step.get("name")):
                            self.assertEqual(step.get("if"), STEP_CONDITIONS.get((path.name, name, step.get("name"))))
                            self.assertNotIn("continue-on-error", step)
        for path in OTHER_ACTIONS:
            for step in jobs(path)["runs"]["steps"]:
                if step_kind(step) == "tofu":
                    with self.subTest(action=label(path), step=step.get("name")):
                        self.assertNotIn("if", step)
                        self.assertNotIn("continue-on-error", step)
        self.assertLessEqual({"pr-validation.yml", "sbom.yml", "tofu-plan.yml", "vm-cilium.yml"},
                             set(checked))

    def test_pinned_action_checks_installs_and_confirms_the_pin(self):
        text = SETUP_ACTION.read_text(encoding="utf-8")
        self.assertIn(f"scripts/{Path(opentofu_version.__file__).name}", text)
        self.assertIn("repos/opentofu/opentofu/releases/tags/v$VERSION", text)
        self.assertRegex(text, r"uses: opentofu/setup-opentofu@[0-9a-f]{40} ")
        self.assertIn("tofu_version: ${{ steps.pin.outputs.version }}", text)
        self.assertIn("tofu_wrapper: false", text)
        self.assertIn("tofu version -json", text)

    def test_renovate_proposes_opentofu_releases_for_the_pin(self):
        rules = json.loads((REPO / "renovate.json").read_text(encoding="utf-8"))["packageRules"]
        pin = VERSIONS_TF.relative_to(REPO).as_posix()
        matching = [i for i, r in enumerate(rules) if "required_version" in r.get("matchDepTypes", [])
                    and pin in r.get("matchFileNames", [])]
        self.assertEqual(len(matching), 1)
        rule = rules[matching[0]]
        # Renovate applies every matching rule in order, so a later rule could
        # override the settings below, such as enabled and automerge. Add new
        # rules above this one.
        self.assertEqual(matching[0], len(rules) - 1, "keep the OpenTofu rule last in packageRules")
        # Renovate applies overridePackageName before the lookup, when matchers
        # such as matchUpdateTypes cannot match yet. Keep exactly these.
        self.assertEqual(sorted(k for k in rule if k.startswith(("match", "exclude"))),
                         ["matchDepTypes", "matchFileNames", "matchManagers"])
        self.assertEqual(rule["matchManagers"], ["terraform"])
        self.assertEqual(rule["matchDepTypes"], ["required_version"])
        self.assertEqual(rule["matchFileNames"], [pin])
        self.assertEqual(rule.get("overridePackageName"), "opentofu/opentofu")
        # overrideDepName makes Renovate's branch update fail for this dependency.
        self.assertNotIn("overrideDepName", rule)
        self.assertIs(rule.get("enabled"), True)  # Overrides an earlier rule that disables it.
        self.assertIs(rule.get("automerge"), False)
        self.assertEqual(rule.get("minimumReleaseAge"), "3 days")
        self.assertNotIn(rule.get("rangeStrategy"), ("in-range-only",))


if __name__ == "__main__":
    unittest.main()
