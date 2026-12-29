"""Press Ctrl-C in a real terminal while `nvm install` runs, then install again.

ctrl_c.py <label> <nvm.sh> <node version> <shell> [shell arguments...]
"""
import glob
import os
import pty
import random
import re
import select
import shutil
import signal
import sys
import tempfile
import time

LABEL, NVM_SH, VERSION = sys.argv[1:4]
SHELL = sys.argv[4:]
SLOW, FAST = "http://127.0.0.1:47002", "http://127.0.0.1:47001"
WORK = tempfile.mkdtemp(prefix="ctrlc-")
INTERACTIVE = SHELL + ["-i"]


class Terminal:
    """A shell in a pseudo terminal."""

    def __init__(self, argv, mirror, home, **env):
        self.output = ""
        full = {
            "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm", "HOME": home, "NVM_DIR": home + "/.nvm",
            "NVM_NODEJS_ORG_MIRROR": mirror, "PS1": "READY> ", "PROMPT": "READY> ", "ENV": "", "LC_ALL": "C", **env}
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            # a background job of a script starts with these ignored
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            signal.signal(signal.SIGQUIT, signal.SIG_DFL)
            os.chdir(home)
            os.execvpe(argv[0], argv, full)

    def read(self, seconds):
        ready, _, _ = select.select([self.fd], [], [], seconds)
        if ready:
            try:
                data = os.read(self.fd, 65536).decode("utf-8", "replace")
            except OSError:
                return False
            self.output += data
            return bool(data)
        return True

    def wait(self, pattern, seconds):
        """Seconds until the pattern shows up in the output since the last `send`, or None."""
        start = time.time()
        while time.time() - start < seconds:
            if re.search(pattern, self.output):
                return time.time() - start
            if not self.read(0.05):
                break
        return time.time() - start if re.search(pattern, self.output) else None

    def send(self, text):
        self.output = ""
        os.write(self.fd, text.encode())

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass
        for _ in range(50):
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                return status
            time.sleep(0.05)
        os.kill(self.pid, signal.SIGKILL)
        return os.waitpid(self.pid, 0)[1]


def new_home(name):
    home = os.path.join(WORK, name)
    os.makedirs(home + "/.nvm")
    shutil.copy(NVM_SH, home + "/.nvm/nvm.sh")
    shutil.copy(os.path.join(os.path.dirname(NVM_SH), "nvm-exec"), home + "/.nvm/nvm-exec")
    return home


def locks(home):
    return sorted(os.path.basename(p) for p in glob.glob(home + "/.nvm/.cache/locks/*"))


def wait_for_download(home, terminal, seconds=20):
    start = time.time()
    while time.time() - start < seconds:
        terminal.read(0.05)
        if any(os.path.getsize(p) for p in glob.glob(home + "/.nvm/.cache/bin/*/*.unverified.*/*") if os.path.exists(p)):
            return
    raise SystemExit(f"{LABEL}: the download did not start: {terminal.output!r}")


def clean(text):
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]|\r", "", text)
    return [line.strip() for line in text.split("\n") if line.strip() and not re.match(r"^[#=O\s.0-9%-]*$", line)]


def found(pattern, text):
    match = re.search(pattern, text)
    return match.group(1) if match else "unknown"


def report(name, value):
    print(f"{LABEL:<24} {name:<52} {value}", flush=True)


def prompt_after_ctrl_c():
    home = new_home("prompt")
    t = Terminal(INTERACTIVE, SLOW, home)
    t.wait("READY> ", 5)
    t.send('. "$NVM_DIR/nvm.sh"; trap "echo mine" USR1; echo SOURCED-$?\n')
    if t.wait(r"SOURCED-\d+\s", 10) is None:
        raise SystemExit(f"{LABEL}: nvm.sh was not sourced: {t.output!r}")
    t.send("trap; echo TRAPS-END\n")
    t.wait(r"TRAPS-END\s*\n.*READY> ", 5)
    traps = [l for l in clean(t.output) if "mine" in l or "nvm" in l]

    t.send(f"nvm install {VERSION}; echo NEXT-COMMAND-RAN\n")
    wait_for_download(home, t)
    report("lock while downloading", locks(home))
    t.send("\x03")
    seconds = t.wait("READY> ", 15)
    report("Ctrl-C: prompt is back after", "never" if seconds is None else f"{seconds:.1f} s")
    report("Ctrl-C: the next command on that line ran", "NEXT-COMMAND-RAN" in t.output)
    time.sleep(0.3)
    report("Ctrl-C: lock left behind", locks(home))
    t.send("echo STATUS-$?\n")
    t.wait(r"STATUS-\d+\s", 5)
    report("Ctrl-C: exit status", found(r"STATUS-([0-9]+)", t.output))
    t.send("trap; echo TRAPS-END\n")
    t.wait(r"TRAPS-END\s*\n.*READY> ", 5)
    report("Ctrl-C: the shell's traps are unchanged", [l for l in clean(t.output) if "mine" in l or "nvm" in l] == traps)

    t.send(f"NVM_INSTALL_LOCK_TIMEOUT=8; NVM_NODEJS_ORG_MIRROR={FAST}; nvm install {VERSION}; echo SECOND-$?\n")
    seconds = t.wait(r"SECOND-\d+\s", 60)
    report("second install: exit status, seconds", f"{found(r'SECOND-([0-9]+)', t.output)}, {seconds and round(seconds, 1)}")
    report("second install: output", " | ".join(l for l in clean(t.output) if re.search("Waiting|Timed out|Now using", l)))
    t.close()


def script_after_ctrl_c():
    home = new_home("script")
    script = home + "/script.sh"
    with open(script, "w") as f:
        f.write(f'. "$NVM_DIR/nvm.sh"\nnvm install {VERSION}\necho SCRIPT-CONTINUED\n')
    t = Terminal(SHELL + [script], SLOW, home)
    wait_for_download(home, t)
    t.send("\x03")
    time.sleep(1.5)
    t.read(0.2)
    report("script: went on after Ctrl-C", "SCRIPT-CONTINUED" in t.output)
    status = t.close()
    report("script: ended by", f"signal {os.WTERMSIG(status)}" if os.WIFSIGNALED(status) else f"exit {os.WEXITSTATUS(status)}")
    report("script: lock left behind", locks(home))


def terminal_closed():
    home = new_home("closed")
    t = Terminal(INTERACTIVE, SLOW, home)
    t.wait("READY> ", 5)
    t.send(f'. "$NVM_DIR/nvm.sh"; nvm install {VERSION}\n')
    wait_for_download(home, t)
    t.close()
    time.sleep(1)
    report("terminal closed: lock left behind", locks(home))


def waiting_for_another_install():
    home = new_home("waiting")
    os.makedirs(f"{home}/.nvm/.cache/locks/v{VERSION}")
    t = Terminal(INTERACTIVE, FAST, home)
    t.wait("READY> ", 5)
    t.send(f'. "$NVM_DIR/nvm.sh"; nvm install {VERSION}\n')
    t.wait("Waiting for another install", 15)
    time.sleep(0.5)
    t.send("\x03")
    t.wait("READY> ", 10)
    report("Ctrl-C while waiting: the other install's lock", locks(home))
    t.close()


def random_moments(count):
    """Ctrl-C at random moments of a fast install, in one shell."""
    home = new_home("random")
    t = Terminal(INTERACTIVE, FAST, home)
    t.wait("READY> ", 5)
    t.send('. "$NVM_DIR/nvm.sh"; echo SOURCED-$?\n')
    t.wait(r"SOURCED-\d+\s", 10)
    left = finished = stuck = 0
    rng = random.Random(1)
    for i in range(count):
        t.send(f"nvm deactivate >/dev/null 2>&1; rm -rf $NVM_DIR/versions; echo CLEAN-{i}\n")
        t.wait(rf"CLEAN-{i}\s*\n.*READY> ", 10)
        t.send(f"nvm install --no-progress {VERSION} && echo FINISHED-{i}\n")
        deadline = time.time() + rng.uniform(0.3, 3.0)
        while time.time() < deadline:
            t.read(0.02)
        t.send("\x03")
        if t.wait("READY> ", 15) is None:
            stuck += 1
        t.read(0.2)
        finished += bool(glob.glob(f"{home}/.nvm/versions/node/v{VERSION}/bin/node"))
        if locks(home):
            left += 1
            shutil.rmtree(f"{home}/.nvm/.cache/locks")
    report(f"{count} Ctrl-C at random moments: locks left, stuck", f"{left}, {stuck} (binary in place {finished} times)")
    t.close()


try:
    prompt_after_ctrl_c()
    script_after_ctrl_c()
    terminal_closed()
    waiting_for_another_install()
    if os.environ.get("RANDOM_ROUNDS"):
        random_moments(int(os.environ["RANDOM_ROUNDS"]))
finally:
    shutil.rmtree(WORK, ignore_errors=True)
