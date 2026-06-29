import json
from hermes_plus.processes import init_planet_process
from hermes_plus.sensors import check_processes


def test_process_sensor_detects_missing_then_passes(tmp_path):
    root = tmp_path / "substrate"
    process = init_planet_process(root, sun_id="sun_hermes_agent", planet_id="planet_cron", process_id="daily", cadence="0 6 * * *", output="artifacts/cron/daily.json")
    first = check_processes(root)
    assert first["status"] == "fail"
    out = root / "suns" / "sun_hermes_agent" / "artifacts" / "cron" / "daily.json"
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps({"ok": True}))
    second = check_processes(root)
    assert second["status"] == "pass"
