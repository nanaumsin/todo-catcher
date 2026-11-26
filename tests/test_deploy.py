"""Review D3/D4: deploy.py rollback decisions (pure parts, no docker needed)."""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("deploy", Path(__file__).resolve().parent.parent / "scripts" / "deploy.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


def test_health_must_be_ok_and_report_the_new_commit():
    assert deploy.health_ok({"status": "ok", "version": "abc"}, "abc")
    assert not deploy.health_ok({"status": "ok", "version": "old"}, "abc")
    assert not deploy.health_ok({"status": "error", "version": "abc"}, "abc")


def test_rollback_plan_restores_a_different_previous_image():
    assert deploy.rollback_plan(previous="u/app:old", new="u/app:new") == "restore"


def test_rollback_plan_stops_when_there_is_nothing_to_go_back_to():
    assert deploy.rollback_plan(previous="", new="u/app:new") == "stop"
    assert deploy.rollback_plan(previous="u/app:new", new="u/app:new") == "stop"


def test_run_prints_docker_output_so_failures_are_visible(capsys):
    # the message is built at runtime so it can only appear in output, not in the echoed command
    deploy.run([sys.executable, "-c", "import sys; print('pull ' + 'de' + 'nied', file=sys.stderr); sys.exit(1)"], check=False)
    assert "pull denied" in capsys.readouterr().out
