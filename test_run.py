"""Offline launcher checks: python -m unittest test_run. No live server or socket needed."""
import io
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch

import run


class LauncherTests(unittest.TestCase):
    def test_node_prerequisites(self):
        with patch.object(run.shutil, "which", return_value="npm"), \
                patch.object(run.subprocess, "check_output", return_value="20.9.0") as version:
            run.check_runtime()
            version.return_value = "20.8.9"
            with self.assertRaisesRegex(SystemExit, "20.9"):
                run.check_runtime()

    def test_port_conflict_stops_before_install(self):
        with patch.object(run, "check_runtime"), patch.object(run.socket, "socket") as socket, \
                patch.object(run, "ensure_backend_deps") as install, \
                patch.object(run, "_managed") as manage, patch("sys.stdout", io.StringIO()):
            socket.return_value.__enter__.return_value.bind.side_effect = OSError("busy")
            with self.assertRaises(SystemExit):
                run.cmd_start()
            install.assert_not_called()
            manage.assert_not_called()

    def test_stale_pid_and_other_checkout_are_not_terminated(self):
        psutil = Mock()
        process = psutil.Process.return_value
        with patch.dict(sys.modules, {"psutil": psutil}):
            for tag in [None, "other:backend", run._service_tag("frontend")]:
                process.environ.return_value = {"VISOS_MANAGED_SERVICE": tag}
                self.assertEqual(run._service("123", "backend", "stop"), 1)
                process.terminate.assert_not_called()
                process.children.assert_not_called()

    def test_stops_only_the_tagged_process_and_its_children(self):
        psutil = Mock()
        process = psutil.Process.return_value
        child = Mock()
        process.environ.return_value = {"VISOS_MANAGED_SERVICE": run._service_tag("backend")}
        process.children.return_value = [child]
        psutil.wait_procs.return_value = ([process], [child])
        with patch.dict(sys.modules, {"psutil": psutil}):
            self.assertEqual(run._service("123", "backend", "stop"), 0)
        process.terminate.assert_called_once()
        child.terminate.assert_called_once()
        child.kill.assert_called_once()
        process.kill.assert_not_called()

    def test_noninteractive_dependency_install(self):
        with patch.object(run, "_Spinner"), patch.object(run, "_venv_healthy", return_value=False), \
                patch.object(run.subprocess, "run", return_value=Mock(returncode=0)) as create, \
                patch.object(run.subprocess, "Popen") as popen, patch("sys.stdout", io.StringIO()):
            popen.return_value.stdout = io.StringIO("")
            popen.return_value.returncode = 0
            python_bin = run.ensure_backend_deps()
            self.assertEqual(create.call_args.args[0][:3], [sys.executable, "-m", "venv"])
            self.assertEqual(popen.call_args.args[0][:4], [str(python_bin), "-m", "pip", "install"])

    def test_npm_failure_exits(self):
        with patch.object(run, "NEXT_CLI", MagicMock()) as next_cli, \
                patch.object(run, "_Spinner"), patch.object(run.subprocess, "Popen") as popen, \
                patch.object(run.shutil, "which", return_value="npm"), patch("sys.stdout", io.StringIO()):
            next_cli.is_file.return_value = False
            popen.return_value.stdout = io.StringIO("error\n")
            popen.return_value.returncode = 1
            with self.assertRaises(SystemExit):
                run.ensure_frontend_deps()
            self.assertEqual(popen.call_args.args[0][:2], ["npm", "ci"])

    def test_loopback_and_explicit_ports(self):
        with patch.object(run, "launch") as launch:
            run.start_frontend()
            self.assertEqual(launch.call_args.args[1][-4:], ["--hostname", "127.0.0.1", "--port", "3000"])
            run.start_backend(run._venv_paths()[1])
            self.assertIn("127.0.0.1", launch.call_args.args[1])
            self.assertIn("8000", launch.call_args.args[1])

    def test_unhealthy_child_never_claims_readiness(self):
        child = Mock()
        child.poll.return_value = 1
        with patch.object(run.urllib.request, "build_opener") as network, self.assertRaises(SystemExit):
            run.wait_ready("backend", child)
        network.return_value.open.assert_not_called()


if __name__ == "__main__":
    unittest.main()
