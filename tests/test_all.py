import subprocess, sys, pathlib
HERE=pathlib.Path(__file__).parent
def run(name):
    r=subprocess.run([sys.executable,str(HERE/name)],capture_output=True,text=True)
    assert r.returncode==0, r.stdout+r.stderr
def test_claim_store(): run("test_claim_store.py")
def test_aggregation(): run("test_ch12_aggregation.py")
def test_operation_ids(): run("test_ch12_operation_ids.py")
def test_experiments(): run("check_experiments.py")
