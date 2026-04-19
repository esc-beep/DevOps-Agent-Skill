import os
import tempfile
import unittest
from pathlib import Path

from scripts import mcp_preflight


class McpPreflightTests(unittest.TestCase):
    def _write(self, root: Path, relative_path: str, content: str) -> None:
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def _fake_repo(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)

        self._write(root, ".mcp.json", "{}")
        self._write(
            root,
            ".mcp.json",
            """
{
  "mcpServers": {
    "devops-backend": {
      "command": "uv",
      "args": ["run", "--project", "devops-backend-mcp", "fastmcp", "run"]
    },
    "cloudwatch": {
      "command": "uvx",
      "args": ["awslabs.cloudwatch-mcp-server@latest"],
      "env": {
        "AWS_PROFILE": "${AWS_PROFILE:-default}",
        "AWS_REGION": "${AWS_REGION:-ap-northeast-2}",
        "FASTMCP_LOG_LEVEL": "ERROR"
      }
    },
    "github": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN", "-e", "GITHUB_READ_ONLY", "-e", "GITHUB_TOOLSETS", "ghcr.io/github/github-mcp-server"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_PERSONAL_ACCESS_TOKEN}",
        "GITHUB_READ_ONLY": "1",
        "GITHUB_TOOLSETS": "default,actions"
      }
    }
  }
}
""".strip(),
        )
        self._write(
            root,
            ".codex/config.toml",
            """
[mcp_servers.devops-backend]
command = "uv"
args = ["run"]

[mcp_servers.cloudwatch]
command = "uvx"
args = ["awslabs.cloudwatch-mcp-server@latest"]
startup_timeout_sec = 60

[mcp_servers.github]
command = "docker"
args = ["run"]

[mcp_servers.github.env]
GITHUB_READ_ONLY = "1"
GITHUB_TOOLSETS = "default,actions"
""".strip(),
        )
        self._write(root, "AGENTS.md", "# Repo\n")
        self._write(root, "skill/devops-agent/SKILL.md", "---\nname: devops-agent\n---\n")
        skill_link = root / ".agents" / "skills"
        skill_link.mkdir(parents=True, exist_ok=True)
        os.symlink("../../skill/devops-agent", skill_link / "devops-agent")
        claude_skill_link = root / ".claude" / "skills"
        claude_skill_link.mkdir(parents=True, exist_ok=True)
        os.symlink("../../skill/devops-agent", claude_skill_link / "devops-agent")
        return root

    def test_report_detects_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report = mcp_preflight.build_report(Path(temp_dir), env={})

        self.assertEqual(report["summary"]["status"], "error")
        codes = {check["code"] for check in report["checks"]}
        self.assertIn("required_file_missing", codes)
        self.assertIn("repo_skill_missing", codes)
        self.assertIn("claude_skill_missing", codes)

    def test_report_accepts_complete_fake_repo(self) -> None:
        repo_root = self._fake_repo()
        report = mcp_preflight.build_report(
            repo_root,
            env={
                "AWS_PROFILE": "default",
                "AWS_REGION": "ap-northeast-2",
                "GITHUB_PERSONAL_ACCESS_TOKEN": "token",
            },
        )

        self.assertNotEqual(report["summary"]["status"], "error")
        codes = {check["code"] for check in report["checks"]}
        self.assertIn("repo_skill_ok", codes)
        self.assertIn("claude_skill_ok", codes)
        self.assertIn("cloudwatch_timeout_ok", codes)
        self.assertIn("github_token_present", codes)
        self.assertIn("shared_server_ok", codes)
        self.assertIn("github_read_only_ok", codes)

    def test_report_warns_when_claude_skill_link_is_missing(self) -> None:
        repo_root = self._fake_repo()
        (repo_root / ".claude" / "skills" / "devops-agent").unlink()

        report = mcp_preflight.build_report(repo_root, env={})

        codes = {check["code"] for check in report["checks"]}
        self.assertIn("claude_skill_missing", codes)

    def test_report_warns_when_shared_server_is_missing_from_codex_config(self) -> None:
        repo_root = self._fake_repo()
        self._write(
            repo_root,
            ".codex/config.toml",
            """
[mcp_servers.devops-backend]
command = "uv"
args = ["run"]

[mcp_servers.cloudwatch]
command = "uvx"
args = ["awslabs.cloudwatch-mcp-server@latest"]
startup_timeout_sec = 60
""".strip(),
        )

        report = mcp_preflight.build_report(repo_root, env={})

        codes = {check["code"] for check in report["checks"]}
        self.assertIn("shared_server_missing", codes)

    def test_report_warns_when_cloudwatch_timeout_is_low(self) -> None:
        repo_root = self._fake_repo()
        self._write(
            repo_root,
            ".codex/config.toml",
            """
[mcp_servers.devops-backend]
command = "uv"
args = ["run"]

[mcp_servers.cloudwatch]
command = "uvx"
args = ["awslabs.cloudwatch-mcp-server@latest"]
startup_timeout_sec = 20
""".strip(),
        )

        report = mcp_preflight.build_report(repo_root, env={})

        codes = {check["code"] for check in report["checks"]}
        self.assertIn("cloudwatch_timeout_low", codes)

    def test_report_warns_when_github_is_not_read_only(self) -> None:
        repo_root = self._fake_repo()
        self._write(
            repo_root,
            ".mcp.json",
            """
{
  "mcpServers": {
    "devops-backend": {
      "command": "uv",
      "args": ["run", "--project", "devops-backend-mcp", "fastmcp", "run"]
    },
    "cloudwatch": {
      "command": "uvx",
      "args": ["awslabs.cloudwatch-mcp-server@latest"],
      "env": {
        "AWS_PROFILE": "${AWS_PROFILE:-default}",
        "AWS_REGION": "${AWS_REGION:-ap-northeast-2}",
        "FASTMCP_LOG_LEVEL": "ERROR"
      }
    },
    "github": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "-e", "GITHUB_PERSONAL_ACCESS_TOKEN", "ghcr.io/github/github-mcp-server"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_PERSONAL_ACCESS_TOKEN}",
        "GITHUB_READ_ONLY": "0",
        "GITHUB_TOOLSETS": "default"
      }
    }
  }
}
""".strip(),
        )

        report = mcp_preflight.build_report(repo_root, env={})

        codes = {check["code"] for check in report["checks"]}
        self.assertIn("github_read_only_mismatch", codes)


if __name__ == "__main__":
    unittest.main()
