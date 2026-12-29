"""Where `nvm install` can run, and what an interrupt does there.

contexts.py <label> <nvm.sh> <node version> <shell> [shell arguments...]
"""
import glob
import os
import re
import signal
import subprocess
import sys
import time

os.environ["CHECKS"] = ""
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctrl_c as c  # noqa: E402  (reads the same arguments)

V = c.VERSION
LOAD = '. "$NVM_DIR/nvm.sh"'


def new_home(name, seen=[]):
    seen.append(name)
    return c.new_home(f"{len(seen)}-" + re.sub(r"\W+", "-", name))


def show(name, value):
    print(f"{c.LABEL:<14} {name:<44} {value}", flush=True)


def words(text):
    """The markers that the commands printed, in order, without their echo at the prompt."""
    return " ".join(re.findall(r"(?m)^\W*((?:IN|AFTER|USER|CONTINUED|FAILED|RC)[A-Z0-9-]*)\s*$", c.clean_text(text).replace("^C", "\n"))) or "-"


def state(home):
    lock = "lock left" if c.locks(home) else "no lock"
    return lock + (", installed" if glob.glob(f"{home}/.nvm/versions/node/v{V}/bin/node") else "")


def at_prompt(name, setup, command, after=1.0, wait_prompt=True):
    home = new_home("p-" + name)
    os.makedirs(home + "/project")
    with open(home + "/project/.nvmrc", "w") as f:
        f.write(V + "\n")
    t = c.Terminal(c.INTERACTIVE, c.SLOW, home)
    t.wait("READY> ", 5)
    for line in setup:
        t.send(line + "\n")
        t.wait("READY> ", 5)
        t.read(0.2)
    t.send(command + "\n")
    c.wait_for_download(home, t)
    t.send("\x03")
    back = t.wait("READY> ", 6)
    t.read(0.3)
    text = t.output
    end = time.time() + after
    while time.time() < end:
        t.read(0.1)
    show("prompt, Ctrl-C: " + name, f"{'back' if back is not None else 'STUCK'}; printed: {words(text)}; {state(home)}")
    t.close()


def write_script(home, body):
    path = home + "/script.sh"
    with open(path, "w") as f:
        f.write(body + "\n")
    return path


def in_script(name, body):
    home = new_home("s-" + name)
    t = c.Terminal(c.SHELL + [write_script(home, body)], c.SLOW, home)
    c.wait_for_download(home, t)
    t.send("\x03")
    end = time.time() + 2
    while time.time() < end:
        if not t.read(0.1):
            break
    text = t.output
    left = state(home)
    status = t.close()
    ended = f"signal {os.WTERMSIG(status)}" if os.WIFSIGNALED(status) else f"exit {os.WEXITSTATUS(status)}"
    show("script, Ctrl-C: " + name, f"{ended}; printed: {words(text)}; {left}")


def environment(home, mirror):
    return {"PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm", "HOME": home, "NVM_DIR": home + "/.nvm",
            "NVM_NODEJS_ORG_MIRROR": mirror, "ENV": "", "LC_ALL": "C", "NVM_INSTALL_LOCK_TIMEOUT": "20"}


def start(home, body, mirror, prefix=()):
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    return subprocess.Popen([*prefix, *c.SHELL, write_script(home, body)], cwd=home, env=environment(home, mirror), stdin=subprocess.DEVNULL,
                            stdout=open(home + "/out", "w"), stderr=subprocess.STDOUT, start_new_session=True, restore_signals=True)


def wait_download(home):
    end = time.time() + 20
    while time.time() < end:
        for path in glob.glob(home + "/.nvm/.cache/bin/*/*.unverified.*/*"):
            if os.path.isfile(path) and os.path.getsize(path):
                return
        time.sleep(0.05)
    raise SystemExit(f"{c.LABEL}: no download: " + open(home + "/out").read()[-300:])


def without_terminal(name, sig, group, prefix=(), mirror=None, later=0.0, before=""):
    home = new_home("n-" + name)
    p = start(home, f"{before}\n{LOAD}\nnvm install --no-progress {V}\necho CONTINUED-$?", mirror or c.SLOW, prefix)
    wait_download(home)
    (os.killpg if group else os.kill)(p.pid, sig)
    time.sleep(1.5)
    code = p.poll()
    first = state(home)
    alive = subprocess.run(["ps", "-o", "args=", "-s", str(p.pid)], capture_output=True, text=True).stdout.strip().split("\n")
    alive = len([a for a in alive if a])
    if later:
        end = time.time() + later
        while time.time() < end and subprocess.run(["ps", "-o", "pid=", "-s", str(p.pid)], capture_output=True, text=True).stdout.strip():
            time.sleep(0.2)
        code = p.poll()
        first += f"; {state(home)} after its processes ended"
    text = open(home + "/out").read()
    show("no terminal, " + name, f"status {code}; printed: {words(text)} ({len(text.splitlines())} lines); {first}; processes left: {alive}")
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    p.wait()


def finished(name, command, mirror=None):
    """Nothing is interrupted: the status, traps, options and variables."""
    home = new_home("f-" + name)
    p = start(home, f"""{LOAD}
trap 'echo USER-EXIT' EXIT
trap 'echo USER-INT' INT
trap > "$HOME/traps1"; set +o > "$HOME/options1"
{command}
echo RC-$?
trap > "$HOME/traps2"; set +o > "$HOME/options2"
set | sed -n 's/^\\(NVM_[A-Za-z_]*\\)=.*/\\1/p' | sort | tr '\\n' ' ' > "$HOME/variables"
""", mirror or c.FAST)
    p.wait(60)
    read = lambda f: open(f"{home}/{f}").read()
    same = read("traps1") == read("traps2"), read("options1") == read("options2")
    show("not interrupted: " + name, f"printed: {words(read('out'))}; {state(home)}; traps same: {same[0]}; options same: {same[1]}; variables: {read('variables').strip()}")


def two_installs():
    # both wait for nothing but each other
    home = c.new_home("two")
    body = f"{LOAD}\nnvm install {V}\necho RC-$?"
    fast = "http://127.0.0.1:47003"
    a = start(home, body, fast)
    wait_download(home)
    os.rename(home + "/out", home + "/out-a")
    b = start(home, body, fast)
    a.wait(60), b.wait(60)
    show("two installs at once", f"{words(open(home + '/out-a').read())} {words(open(home + '/out').read())}; {state(home)}")

    home = c.new_home("two-waiter")
    a = start(home, body, fast)
    wait_download(home)
    os.rename(home + "/out", home + "/out-a")
    b = start(home, body, fast)
    end = time.time() + 10
    while "Waiting for" not in open(home + "/out").read() and time.time() < end:
        time.sleep(0.05)
    os.killpg(b.pid, signal.SIGINT)
    b.wait(10)
    held = state(home)
    a.wait(60)
    show("two installs, the waiting one is interrupted", f"then: {held}; the other: {words(open(home + '/out-a').read())}; {state(home)}")

    home = c.new_home("two-holder")
    a = start(home, body, c.SLOW)
    wait_download(home)
    os.rename(home + "/out", home + "/out-a")
    b = start(home, body, c.FAST)
    end = time.time() + 10
    while "Waiting for" not in open(home + "/out").read() and time.time() < end:
        time.sleep(0.05)
    os.killpg(a.pid, signal.SIGINT)
    a.wait(10)
    began = time.time()
    b.wait(60)
    show("two installs, the first one is interrupted", f"the waiting one: {words(open(home + '/out').read())} after {time.time() - began:.0f} s; {state(home)}")


CD = "builtin cd" if "zsh" in c.SHELL[0] else "command cd"
def history():
    """Is the history of an interactive bash written twice?"""
    home = new_home("history")
    t = c.Terminal(c.INTERACTIVE, c.SLOW, home, HISTFILE=home + "/history")
    t.wait("READY> ", 5)
    t.send(LOAD + "\n")
    t.wait("READY> ", 5)
    t.read(0.2)
    t.send(f"nvm install {V}\n")
    c.wait_for_download(home, t)
    t.send("\x03")
    t.wait("READY> ", 6)
    t.read(0.5)
    lines = lambda: len(open(home + "/history").read().splitlines()) if os.path.exists(home + "/history") else 0
    first = lines()
    t.send("exit\n")
    t.read(1)
    t.close()
    show("prompt, Ctrl-C: the history file", f"{first} lines after Ctrl-C, {lines()} after exit")


HOOK = f"hook() {{ {CD} \"$@\" && nvm install; echo IN-HOOK; }}"
PROMPT = [
    ("a subshell", [LOAD], f"(nvm install {V}; echo IN-SUBSHELL); echo AFTER"),
    ("a function", [LOAD, f"f() {{ nvm install {V}; echo IN-FUNCTION; }}"], "f; echo AFTER"),
    ("a cd hook with .nvmrc", [LOAD, HOOK], "hook project; echo AFTER"),
    ("nvm.sh sourced in a function", [f"load() {{ {LOAD}; }}", "load"], f"nvm install {V}; echo AFTER"),
    ("the user traps INT", [LOAD, "trap 'echo USER-INT' INT"], f"nvm install {V}; echo AFTER"),
    ("&& after it", [LOAD], f"nvm install {V} && echo AFTER"),
    ("|| after it", [LOAD], f"nvm install {V} || echo AFTER"),
]
SCRIPTS = [
    ("set -e", f"set -e\n{LOAD}\nnvm install {V}\necho CONTINUED"),
    ("set -m", f"set -m\n{LOAD}\nnvm install {V}\necho CONTINUED"),
    ("set -u", f"set -u\n{LOAD}\nnvm install {V}\necho CONTINUED"),
    ("EXIT trap", f"trap 'echo USER-EXIT' EXIT\n{LOAD}\nnvm install {V}\necho CONTINUED"),
    ("INT trap that returns", f"trap 'echo USER-INT' INT\n{LOAD}\nnvm install {V}\necho CONTINUED-$?"),
    ("INT trap that exits", f"trap 'echo USER-INT; exit 3' INT\n{LOAD}\nnvm install {V}\necho CONTINUED"),
    ("command substitution", f"{LOAD}\nX=\"$(nvm install {V} 2>&1)\"\necho CONTINUED"),
    ("if ! nvm install", f"{LOAD}\nif ! nvm install {V}; then echo FAILED; fi\necho CONTINUED"),
    ("in the background, wait", f"{LOAD}\nnvm install {V} &\nwait\necho CONTINUED"),
]


def attempt(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except (Exception, SystemExit) as error:
        show(f"{function.__name__} {args[0] if args else ''}"[:44], f"CHECK FAILED: {str(error)[:150]!r}")


for item in PROMPT:
    attempt(at_prompt, *item)
for item in SCRIPTS:
    attempt(in_script, *item)
attempt(without_terminal, "SIGINT to the group", signal.SIGINT, True)
attempt(without_terminal, "SIGTERM to the group", signal.SIGTERM, True)
attempt(without_terminal, "SIGHUP to the group", signal.SIGHUP, True)
attempt(without_terminal, "SIGTERM to the script only", signal.SIGTERM, False, mirror="http://127.0.0.1:47003", later=25)
attempt(without_terminal, "SIGINT to the script only", signal.SIGINT, False, mirror="http://127.0.0.1:47003", later=25)
attempt(without_terminal, "nohup, SIGHUP to the group", signal.SIGHUP, True, prefix=("nohup",), mirror="http://127.0.0.1:47003", later=25)
for S in "INT", "HUP", "TERM":
    attempt(without_terminal, f"SIG{S} to the group, the caller ignores it", getattr(signal, "SIG" + S), True, mirror="http://127.0.0.1:47003", later=25, before=f"trap '' {S}")
    attempt(without_terminal, f"SIG{S} to the group, the caller traps it", getattr(signal, "SIG" + S), True, mirror="http://127.0.0.1:47003", later=25, before=f"trap 'echo USER-{S}' {S}")
if "bash" in c.SHELL:
    attempt(history)
attempt(finished, "a binary", f"nvm install {V}")
attempt(finished, "already installed", f"nvm install {V} >/dev/null 2>&1; nvm install {V}")
attempt(finished, "-b, no such file", "nvm install -b 20.0.0")
attempt(finished, "no file, no source", "nvm install 20.0.0")
attempt(two_installs)
c.shutil.rmtree(c.WORK, ignore_errors=True)
