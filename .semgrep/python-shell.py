# Test cases for python-shell.yaml, run with semgrep --test (see tools/semgrep/run-semgrep.sh).
import os
import subprocess

folder = "fx-folder"

# ruleid: franca.python.subprocess-shell-true
subprocess.run(f"ls {folder}", shell=True, check=True)
# ruleid: franca.python.subprocess-shell-true
subprocess.check_output("ls " + folder, shell=True)
# ruleid: franca.python.subprocess-shell-true
os.system("ls " + folder)
# ruleid: franca.python.subprocess-shell-true
os.popen("ls")

# ok: franca.python.subprocess-shell-true
subprocess.run(["ls", folder], check=True)
# ok: franca.python.subprocess-shell-true
subprocess.run(["ls", folder], shell=False, check=True)
