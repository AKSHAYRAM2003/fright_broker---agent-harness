import subprocess
import sys

from harness.settings import ROOT


def run(*args):
    return subprocess.run([sys.executable, "-m", "harness.cli", *args], cwd=ROOT, capture_output=True, text=True,
                          env={"PATH": "", "PYTHONIOENCODING": "utf-8", "OPENROUTER_API_KEY": "", "EXPERIENTIAL_API_KEY": "", "MODEL_NAME": ""})


def test_demo_books():
    r = run()
    assert r.returncode == 0 and "BOOKED. Trip TRIP1 saved, margin ₹6,000" in r.stdout


def test_demo_reject_books_nothing():
    r = run("--reject")
    assert r.returncode == 0 and "Nothing booked" in r.stdout and "Shall I keep looking" in r.stdout


def test_live_without_a_key_explains():
    r = run("--live")
    assert r.returncode == 2 and "OPENROUTER_API_KEY" in r.stderr
