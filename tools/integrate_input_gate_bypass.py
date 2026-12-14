"""Control build: the corrected integration with the input gate bypassed."""
import pathlib
import runpy
HERE = pathlib.Path(__file__).resolve().parent
runpy.run_path(str(HERE / "integrate_sched_e1g.py"), run_name="__main__")
runpy.run_path(str(HERE / "break_integ_input_gate.py"), run_name="__main__")
