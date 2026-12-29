#!/bin/bash
# run.sh <group> — the versions of nvm.sh, the shells, and the checks of one CI job
OUT="$RUNNER_TEMP/out"
mkdir -p "$OUT"

version() { # name, git ref: nvm.sh and nvm-exec of that version
  mkdir -p "$RUNNER_TEMP/$1"
  git fetch -q --depth=1 https://github.com/nvm-sh/nvm.git "$2"
  for f in nvm.sh nvm-exec; do git show "FETCH_HEAD:$f" > "$RUNNER_TEMP/$1/$f"; done
  chmod +x "$RUNNER_TEMP/$1/nvm-exec"
}
run() { # version, checks, label, shell...
  local v="$1" checks="$2" label="$3"
  shift 3
  { CHECKS="$checks" python3 lab/ctrl_c.py "$label $v" "$RUNNER_TEMP/$v/nvm.sh" "$NODE_VERSION" "$@" || echo "$label $v: the check itself failed"; } \
    > "$OUT/$label-$v-${checks%% *}.txt" 2>&1 &
}
both() { for v in base fix; do run $v 'prompt script closed waiting random suspended' "$@"; done; }

version base "$(cat lab/BASE)"
mkdir -p "$RUNNER_TEMP/fix"
cp nvm.sh nvm-exec "$RUNNER_TEMP/fix/"
BASH_ARGS='--norc --noprofile'

case "$1" in
  bash) both bash bash $BASH_ARGS ;;
  zsh) both zsh zsh -f ;;
  dash) both dash dash ;;
  busybox) both busybox busybox ash ;;
  ksh93) both ksh93 ksh ;;
  mksh) both mksh mksh ;;
  mac-bash) both bash3.2 /bin/bash $BASH_ARGS ;;
  mac-zsh) both zsh /bin/zsh -f ;;
  releases)
    for v in v0.40.6 v0.40.7 v0.42.0; do
      version $v "refs/tags/$v"
      run $v prompt bash bash $BASH_ARGS
    done
  ;;
  exit130)
    # the same fix, but the subshell exits instead of dying of SIGINT
    mkdir -p "$RUNNER_TEMP/exit130"
    cp nvm-exec "$RUNNER_TEMP/exit130/"
    sed "s/; exec sh -c .* INT\$/; exit 130' INT/" nvm.sh > "$RUNNER_TEMP/exit130/nvm.sh"
    diff nvm.sh "$RUNNER_TEMP/exit130/nvm.sh"
    run exit130 'prompt script' bash bash $BASH_ARGS
    run exit130 'prompt script' zsh zsh -f
    run exit130 'prompt script' dash dash
  ;;
  source)
    run base source bash bash $BASH_ARGS
    run fix source bash bash $BASH_ARGS
  ;;
  source-zsh) run fix source zsh zsh -f ;;
esac
wait
for f in "$OUT"/*.txt; do echo; cat "$f"; done
