"""NC19 control B build: the integration plus excessive scene-level far calls."""
import pathlib
import runpy
HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")
runpy.run_path(str(HERE / "break_integ_far_excess.py"), run_name="__main__")
