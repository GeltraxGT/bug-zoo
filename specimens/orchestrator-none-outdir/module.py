# Minimal recreation: run_show(out_dir=None) - the default when the
# caller omits the output directory - crashes instead of using a
# default location.
from pathlib import Path


def run_show(show_name="demo", out_dir=None):
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    report = out_path / f"{show_name}.txt"
    report.write_text(f"show: {show_name}\n", encoding="utf-8")
    return report
