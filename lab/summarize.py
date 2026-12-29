"""summarize.py <directory>: every check, by version of nvm.sh and result, with the shells that gave it"""
import collections
import glob
import os
import re
import sys

NAMES = {"base": "master", "fix": "this fix", "exit130": "exit 130"}
table, problems = collections.OrderedDict(), []
for path in sorted(glob.glob(sys.argv[1] + "/**/*.txt", recursive=True)):
    job = os.path.basename(os.path.dirname(path))
    for line in open(path, encoding="utf-8"):
        match = re.match(r"^(\S+) (\S+)\s+(.+?)\s{2,}(.*)$", line.rstrip("\n"))
        if not match:
            problems.append(f"{os.path.basename(path)}: {line.rstrip()[:200]}")
            continue
        shell, version, check, value = match.groups()
        value = re.sub(r"[0-9.]+ s, ", "", value)
        # locks, as a list of versions
        value = re.sub(r"\['v[0-9.]+'\]", "yes", value).replace("[]", "no")
        if check == "second install: exit status, seconds":
            check, value = "second install: exit status", value.split(",")[0]
        if "random moments" in check:
            check, value = "Ctrl-C at random moments: locks left", value.split(",")[0]
        shell = {"mac-bash": "macOS bash 3.2", "mac-zsh": "macOS zsh", "mac-dash": "macOS dash"}.get(job, shell)
        table.setdefault(check, collections.OrderedDict()).setdefault((NAMES.get(version, version), value.strip()), []).append(shell)
print("| check | version | result | shells |\n| --- | --- | --- | --- |")
for check, rows in table.items():
    if check in ("Ctrl-C: prompt is back after", "second install: output"):
        continue
    for (version, value), shells in sorted(rows.items()):
        print(f"| {check} | {version} | {value or '-'} | {', '.join(shells)} |")
if problems:
    print("\nProblems of the check itself:\n\n" + "\n".join("- " + p for p in problems))
