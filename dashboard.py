import os
import runpy

_TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitoring", "dashboard.py")
runpy.run_path(_TARGET, run_name="__main__")
