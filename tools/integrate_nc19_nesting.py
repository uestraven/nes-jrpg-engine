"""NC19 control A build: the integration plus a prohibited nested far call."""
import pathlib
import runpy
HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")
runpy.run_path(str(HERE / "break_integ_far_nesting.py"), run_name="__main__")
