import unittest
from unittest import mock

from devops_backend import server


class FakeServer:
    def __init__(self, name: str) -> None:
        self.name = name
        self.registered_tools: list[dict[str, object]] = []

    def tool(self, fn=None, *, name=None, description=None, annotations=None):
        if fn is None:
            def decorator(inner):
                self.registered_tools.append(
                    {
                        "name": name or inner.__name__,
                        "description": description,
                        "annotations": annotations or {},
                    }
                )
                return inner

            return decorator

        self.registered_tools.append(
            {
                "name": name or fn.__name__,
                "description": description,
                "annotations": annotations or {},
            }
        )
        return fn


class ServerSkeletonTests(unittest.TestCase):
    def test_create_server_registers_expected_tool_names(self) -> None:
        mcp_server = server.create_server(server_factory=FakeServer)

        tool_names = {tool["name"] for tool in mcp_server.registered_tools}

        self.assertEqual(mcp_server.name, "devops-backend-mcp")
        self.assertIn("health_check", tool_names)
        self.assertIn("collect_runtime_incident_snapshot", tool_names)
        self.assertIn("resolve_service_identity", tool_names)
        self.assertIn("investigate_high_cpu_pods", tool_names)
        self.assertIn("investigate_deployment_rollout", tool_names)
        self.assertIn("plan_scale_deployment", tool_names)
        self.assertIn("execute_scale_deployment", tool_names)
        self.assertIn("plan_rollout_undo", tool_names)
        self.assertIn("execute_rollout_undo", tool_names)

    def test_create_server_without_fastmcp_dependency_raises_helpful_error(self) -> None:
        with mock.patch.object(server, "FastMCP", None):
            with self.assertRaises(RuntimeError) as exc:
                server.create_server()

        self.assertIn("fastmcp", str(exc.exception).lower())

    def test_create_server_with_real_fastmcp_dependency_builds_server(self) -> None:
        if server.FastMCP is None:
            self.skipTest("fastmcp is not installed in this environment")

        mcp_server = server.create_server()

        self.assertEqual(mcp_server.name, "devops-backend-mcp")


if __name__ == "__main__":
    unittest.main()
