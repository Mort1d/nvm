"""Signals that come more than once while `nvm install` releases its lock, many times.

often.py <label> <nvm.sh> <node version> <shell> [shell arguments...]
"""
import collections
import os
import signal
import subprocess
import sys
import time

os.environ["CHECKS"] = ""
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctrl_c as c  # noqa: E402  (reads the same arguments)

ROUNDS = int(os.environ.get("ROUNDS", "20"))
count = 0


def settle(home, seconds=1.2):
    """Whether the lock is gone within some seconds."""
    end = time.time() + seconds
    while c.locks(home) and time.time() < end:
        time.sleep(0.02)
    return "LEFT" if c.locks(home) else "released"


def terminal(argv, first=None):
    global count
    count += 1
    home = c.new_home(f"o{count}")
    with open(home + "/script.sh", "w") as f:
        f.write(f'. "$NVM_DIR/nvm.sh"\nnvm install {c.VERSION}\necho SCRIPT-CONTINUED\n')
    t = c.Terminal([a.replace("HOME", home) for a in argv], c.SLOW, home)
    if first:
        t.wait("READY> ", 5)
        t.send(first)
    c.wait_for_download(home, t)
    return home, t


def reap(t):
    for close in (lambda: os.close(t.fd), lambda: os.kill(t.pid, signal.SIGKILL), lambda: os.waitpid(t.pid, 0)):
        try:
            close()
        except OSError:
            pass


PROMPT = f'. "$NVM_DIR/nvm.sh"; nvm install {c.VERSION}; echo NEXT-COMMAND-RAN\n'


def prompt_closed():
    home, t = terminal(c.INTERACTIVE, PROMPT)
    os.close(t.fd)
    result = settle(home)
    reap(t)
    return result


def script_closed():
    home, t = terminal(c.SHELL + ["HOME/script.sh"])
    os.close(t.fd)
    result = settle(home)
    reap(t)
    return result


def ctrl_c_three_times(argv, first=None):
    home, t = terminal(argv, first)
    t.output = ""
    for _ in range(3):
        os.write(t.fd, b"\x03")
        time.sleep(0.004)
    t.read(0.1)
    result = settle(home)
    end = time.time() + 0.4
    while time.time() < end and t.read(0.05):
        pass
    if "CONTINUED" in t.output or "NEXT-COMMAND-RAN" in t.output:
        result += ", went on"
    reap(t)
    return result


def stopped_by_timeout(twice=False):
    """What GNU `timeout` does: SIGTERM to the script, then to its group. Or: to the group, twice within a millisecond."""
    global count
    count += 1
    home = c.new_home(f"o{count}")
    with open(home + "/script.sh", "w") as f:
        f.write(f'. "$NVM_DIR/nvm.sh"\nnvm install {c.VERSION}\necho SCRIPT-CONTINUED\n')
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": home, "NVM_DIR": home + "/.nvm", "NVM_NODEJS_ORG_MIRROR": c.SLOW, "LC_ALL": "C"}
    p = subprocess.Popen(c.SHELL + [home + "/script.sh"], cwd=home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + 20
    while time.time() < end and not any(os.path.isfile(f) and os.path.getsize(f) for f in c.glob.glob(home + "/.nvm/.cache/bin/*/*.unverified.*/*")):
        time.sleep(0.05)
    if twice:
        os.killpg(p.pid, signal.SIGTERM)
        time.sleep(0.001)
    else:
        os.kill(p.pid, signal.SIGTERM)
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except OSError:
        pass
    result = settle(home)
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    p.wait()
    return result


CHECKS = {
    "terminal closed at a prompt": prompt_closed,
    "terminal closed, script": script_closed,
    "three Ctrl-C at a prompt": lambda: ctrl_c_three_times(c.INTERACTIVE, PROMPT),
    "three Ctrl-C, script": lambda: ctrl_c_three_times(c.SHELL + ["HOME/script.sh"]),
    "SIGTERM like `timeout` does": stopped_by_timeout,
    "SIGTERM twice within 1 ms": lambda: stopped_by_timeout(twice=True),
}
# all of them, or only one of them, by its number
only = os.environ.get("OFTEN")
for name, check in list(CHECKS.items())[int(only) if only else 0:int(only) + 1 if only else None]:
    results = collections.Counter()
    for _ in range(ROUNDS):
        try:
            results[check()] += 1
        except (Exception, SystemExit) as error:
            results[f"CHECK FAILED {str(error)[:80]!r}"] += 1
    print(f"{c.LABEL:<24} {name:<30} " + "; ".join(f"{n}x {r}" for r, n in sorted(results.items())), flush=True)
c.shutil.rmtree(c.WORK, ignore_errors=True)
