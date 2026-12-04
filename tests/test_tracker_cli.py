

def test_tracker_cli_accepts_data_dir_alias(tmp_path):
    import subprocess, sys
    from pathlib import Path
    script = Path(__file__).parents[1] / "scripts" / "tracker.py"
    r = subprocess.run([sys.executable, str(script), "--data-dir", str(tmp_path), "list"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
