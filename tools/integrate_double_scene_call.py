"""Control build: the corrected integration with a doubled scene call."""
import pathlib
import runpy
HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")
runpy.run_path(str(HERE / "break_integ_double_scene_call.py"), run_name="__main__")
