"""Unit tests validating GitHub Actions workflows, security gates, notifiers, and repo configs."""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GITHUB_DIR = REPO_ROOT / ".github"
WORKFLOWS_DIR = GITHUB_DIR / "workflows"

UNTRUSTED_RUN_CONTEXTS = (
    "github.event.issue.title",
    "github.event.issue.body",
    "github.event.pull_request.title",
    "github.event.pull_request.body",
    "github.event.comment.body",
    "github.event.head_commit.message",
    "github.event.workflow_run.head_commit",
    "github.event.release.body",
    "github.event.release.name",
)


def _load_yaml(path: Path) -> dict:
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
        return data
    except ImportError:
        proc = subprocess.run(
            ["ruby", "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.safe_load(File.read(ARGV[0]), aliases: true))", str(path)],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        assert isinstance(data, dict)
        return data


def _workflow_on_block(wf: dict) -> dict:
    # YAML 1.1 parsers (PyYAML, Ruby Psych) parse bare `on:` as boolean True.
    if "on" in wf:
        return wf["on"]
    if True in wf:
        return wf[True]
    if "true" in wf:
        return wf["true"]
    raise KeyError("Workflow missing 'on' trigger block")


class GitHubWorkflowsTests(unittest.TestCase):
    def test_all_yaml_files_parse_and_workflows_have_guardrails(self) -> None:
        yaml_files = sorted(
            [
                *WORKFLOWS_DIR.glob("*.yml"),
                *(GITHUB_DIR / "ISSUE_TEMPLATE").glob("*.yml"),
                GITHUB_DIR / "dependabot.yml",
                GITHUB_DIR / "release.yml",
            ]
        )
        self.assertGreaterEqual(len(yaml_files), 10)
        for path in yaml_files:
            parsed = _load_yaml(path)
            self.assertIsInstance(parsed, dict, msg=f"Failed to parse YAML dict: {path}")

        for wf_path in sorted(WORKFLOWS_DIR.glob("*.yml")):
            wf = _load_yaml(wf_path)
            self.assertIn("permissions", wf, msg=f"{wf_path.name} missing top-level permissions")
            self.assertIn("concurrency", wf, msg=f"{wf_path.name} missing concurrency group")
            jobs = wf.get("jobs", {})
            self.assertTrue(jobs, msg=f"{wf_path.name} has no jobs")
            for job_id, job in jobs.items():
                if "uses" not in job:
                    # Reusable workflow caller jobs cannot declare timeout-minutes.
                    self.assertIn(
                        "timeout-minutes",
                        job,
                        msg=f"{wf_path.name}:{job_id} missing timeout-minutes",
                    )
                for idx, step in enumerate(job.get("steps", [])):
                    run_cmd = step.get("run")
                    if not isinstance(run_cmd, str):
                        continue
                    for expr in re.findall(r"\$\{\{\s*([^}]+?)\s*\}\}", run_cmd):
                        for bad in UNTRUSTED_RUN_CONTEXTS:
                            self.assertNotIn(
                                bad,
                                expr,
                                msg=f"Untrusted context {bad!r} interpolated directly in {wf_path.name}:{job_id} step {idx}",
                            )
                    # Syntax-check bash run steps that don't embed raw GitHub ${{ }} expressions
                    if "${{" not in run_cmd and step.get("shell", "bash") in ("bash", "sh"):
                        proc = subprocess.run(
                            ["bash", "-n"],
                            input=run_cmd,
                            text=True,
                            capture_output=True,
                        )
                        self.assertEqual(
                            proc.returncode,
                            0,
                            msg=f"Shell syntax error in {wf_path.name}:{job_id} step {idx}:\n{proc.stderr}",
                        )

    def test_validation_workflow_checks_lint_tests_validate_and_schedule(self) -> None:
        wf = _load_yaml(WORKFLOWS_DIR / "validate-external.yml")
        self.assertEqual(wf["name"], "CI - Validation")
        triggers = _workflow_on_block(wf)
        self.assertIn("push", triggers)
        self.assertIn("pull_request", triggers)
        self.assertIn("schedule", triggers)
        self.assertNotIn("paths-ignore", triggers["pull_request"])

        jobs = wf["jobs"]
        self.assertEqual(set(jobs.keys()), {"lint", "unit-tests", "build-arm64", "build-intel", "build"})
        self.assertEqual(jobs["build-arm64"]["runs-on"], "macos-15")
        self.assertEqual(jobs["build-intel"]["runs-on"], "macos-15-intel")
        self.assertEqual(jobs["build"]["runs-on"], "ubuntu-latest")
        lint_text = (WORKFLOWS_DIR / "validate-external.yml").read_text(encoding="utf-8")
        self.assertIn("ruff-action", lint_text)
        self.assertIn("actionlint", lint_text)
        self.assertIn("sha256sum", lint_text)
        self.assertIn("OpenCore-Patcher-GUI.command --validate", lint_text)
        self.assertIn("GenerateDiskImages", lint_text)

    def test_security_workflow_runs_codeql_and_pip_audit(self) -> None:
        wf = _load_yaml(WORKFLOWS_DIR / "security.yml")
        self.assertEqual(wf["name"], "CI - Security")
        triggers = _workflow_on_block(wf)
        self.assertIn("push", triggers)
        self.assertIn("pull_request", triggers)
        self.assertIn("schedule", triggers)
        self.assertNotIn("paths-ignore", triggers["pull_request"])

        jobs = wf["jobs"]
        self.assertEqual(set(jobs.keys()), {"codeql", "pip-audit-arm64", "pip-audit-intel", "pip-audit"})
        self.assertEqual(jobs["codeql"]["strategy"]["matrix"]["language"], ["python", "actions"])
        self.assertEqual(jobs["pip-audit-arm64"]["runs-on"], "macos-15")
        self.assertEqual(jobs["pip-audit-intel"]["runs-on"], "macos-15-intel")
        self.assertEqual(jobs["pip-audit"]["runs-on"], "ubuntu-latest")
        sec_text = (WORKFLOWS_DIR / "security.yml").read_text(encoding="utf-8")
        self.assertIn("github/codeql-action/init@v4", sec_text)
        self.assertIn("github/codeql-action/analyze@v4", sec_text)
        self.assertIn("pip-audit", sec_text)
        self.assertIn("--no-deps", sec_text)
        self.assertIn("--disable-pip", sec_text)

    def test_release_notifications_trigger_on_published_release_and_support_discord(self) -> None:
        wf = _load_yaml(WORKFLOWS_DIR / "notify-patchcraft-site.yml")
        self.assertEqual(wf["name"], "Release Notifications")
        triggers = _workflow_on_block(wf)
        self.assertIn("release", triggers)
        self.assertEqual(triggers["release"]["types"], ["published"])
        self.assertNotIn("workflow_run", triggers)
        self.assertIn("workflow_dispatch", triggers)

        raw = (WORKFLOWS_DIR / "notify-patchcraft-site.yml").read_text(encoding="utf-8")
        self.assertIn("diagnostics-", raw)
        self.assertIn("t2oclp.patchcraft.dev,patchcraft.dev", raw)
        self.assertIn("DISCORD_RELEASE_WEBHOOK_URL", raw)
        self.assertIn("DISCORD_CI_WEBHOOK_URL", raw)

    def test_ci_failure_notifier_monitors_main_tracks_issue_and_discord(self) -> None:
        self.assertFalse((WORKFLOWS_DIR / "build-app-wxpython.yml").exists())
        wf = _load_yaml(WORKFLOWS_DIR / "ci-notifier.yml")
        self.assertEqual(wf["name"], "CI - Failure Notifier")
        triggers = _workflow_on_block(wf)
        self.assertEqual(
            set(triggers["workflow_run"]["workflows"]),
            {"CI - Validation", "CI - Security"},
        )
        raw = (WORKFLOWS_DIR / "ci-notifier.yml").read_text(encoding="utf-8")
        self.assertIn("head_branch == 'main'", raw)
        self.assertNotIn("event == 'pull_request'", raw)
        self.assertNotIn("build-app-wxpython.yml", raw)
        self.assertIn("<!-- oclp-t2-ci-failure-tracker -->", raw)
        self.assertIn("ci-failure", raw)
        self.assertIn("DISCORD_CI_WEBHOOK_URL", raw)
        self.assertIn("gh issue close", raw)

    def test_dependabot_automerge_covers_all_pr_workflows_and_targets_main(self) -> None:
        wf = _load_yaml(WORKFLOWS_DIR / "dependabot-automerge.yml")
        triggers = _workflow_on_block(wf)
        self.assertEqual(
            set(triggers["workflow_run"]["workflows"]),
            {"CI - Validation", "CI - Security"},
        )

        dep = _load_yaml(GITHUB_DIR / "dependabot.yml")
        for entry in dep["updates"]:
            self.assertEqual(entry.get("target-branch"), "main")

    def test_update_t2_assets_skips_previously_closed_version_on_schedule(self) -> None:
        wf = _load_yaml(WORKFLOWS_DIR / "update-t2-assets.yml")
        triggers = _workflow_on_block(wf)
        self.assertIn("schedule", triggers)
        self.assertIn("workflow_dispatch", triggers)

        raw = (WORKFLOWS_DIR / "update-t2-assets.yml").read_text(encoding="utf-8")
        self.assertIn("EVENT_NAME: ${{ github.event_name }}", raw)
        self.assertIn("--state closed", raw)
        self.assertLess(
            raw.index("--state closed"),
            raw.index('git push --force "$REMOTE"'),
            msg="Closed-PR check must run before pushing the bot branch",
        )

    def test_release_notes_pr_template_and_ruff_config_exist(self) -> None:
        rel = _load_yaml(GITHUB_DIR / "release.yml")
        self.assertIn("changelog", rel)
        self.assertTrue(rel["changelog"]["categories"])
        self.assertTrue((GITHUB_DIR / "PULL_REQUEST_TEMPLATE.md").is_file())
        self.assertTrue((REPO_ROOT / "ruff.toml").is_file())


if __name__ == "__main__":
    unittest.main()
