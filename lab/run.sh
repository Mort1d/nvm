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
  CHECK_PIDS="${CHECK_PIDS} $!"
}
both_source() { for v in base fix; do run $v 'source source-suspended' "$@"; done; }
often() { # version, label, shell...: signals that come more than once, many times
  local v="$1" label="$2"
  shift 2
  for n in 0 1 2 3 4 5; do
    OFTEN=$n python3 lab/often.py "$label $v" "$RUNNER_TEMP/$v/nvm.sh" "$NODE_VERSION" "$@" > "$OUT/$label-$v-often-$n.txt" 2>&1 &
    CHECK_PIDS="${CHECK_PIDS} $!"
  done
}
both() { for v in base fix; do run $v 'plain prompt script closed waiting random suspended' "$@"; often $v "$@"; done; }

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
  mac) # one shell after another, since the runners for macOS are few
    for shell in "macOS-bash-3.2 /bin/bash $BASH_ARGS" 'macOS-zsh /bin/zsh -f' 'macOS-dash /bin/dash'; do
      both $shell
      for pid in $CHECK_PIDS; do wait "$pid"; done
      CHECK_PIDS=''
    done
  ;;
  ctx-bash-*)
    TAG="${1#ctx-bash-}"
    docker run --rm -e TAG="$TAG" -v "$PWD/lab:/lab" -v "$RUNNER_TEMP:/tmp/runner" "bash:$TAG" sh -c '
      apk add --no-cache python3 curl xz tar libstdc++ procps >/dev/null || exit 1
      python3 /lab/mirror.py 47001 /tmp/runner/dist 0 & python3 /lab/mirror.py 47002 /tmp/runner/dist 1000000 & python3 /lab/mirror.py 47003 /tmp/runner/dist 6000000 &
      sleep 2
      for v in base fix; do
        python3 /lab/contexts.py "$v bash-$TAG" "/tmp/runner/$v/nvm.sh" "$1" bash --norc --noprofile > "/tmp/runner/out/bash-$TAG-$v.txt" 2>&1 &
        PIDS="$PIDS $!"
      done; wait $PIDS' sh "$MUSL_VERSION"
  ;;
  ctx-*)
    case "$1" in
      ctx-bash) set -- bash bash $BASH_ARGS ;;
      ctx-zsh) set -- zsh zsh -f ;;
      ctx-ksh93) set -- ksh93 ksh ;;
      ctx-busybox) set -- busybox busybox ash ;;
      *) set -- "${1#ctx-}" "${1#ctx-}" ;;
    esac
    label="$1"; shift
    for v in base fix; do
      python3 lab/contexts.py "$v $label" "$RUNNER_TEMP/$v/nvm.sh" "$NODE_VERSION" "$@" > "$OUT/$label-$v.txt" 2>&1 &
      CHECK_PIDS="${CHECK_PIDS} $!"
    done
  ;;
  releases)
    # older versions only accept a mirror without a port
    sudo nohup python3 lab/mirror.py 80 "$RUNNER_TEMP/dist" 1000000 127.0.0.1 >/dev/null 2>&1 &
    sudo nohup python3 lab/mirror.py 80 "$RUNNER_TEMP/dist" 0 127.0.0.2 >/dev/null 2>&1 &
    sleep 2
    export SLOW=http://127.0.0.1 FAST=http://127.0.0.2
    for v in v0.40.6 v0.40.7 v0.42.0; do
      version $v "refs/tags/$v"
      run $v prompt bash bash $BASH_ARGS
    done
  ;;
  exit130)
    # the same fix, but the subshell exits instead of dying of SIGINT
    mkdir -p "$RUNNER_TEMP/exit130"
    cp nvm-exec "$RUNNER_TEMP/exit130/"
    sed -e 's/^          if \[ -z "\${BASH_VERSION-}" \] && ! trap .*; then$/          if true; then/' -e "s/^            trap 'trap .* HUP INT TERM; nvm_release_install_lock; trap - INT; .*/            trap 'exit 130' INT/" nvm.sh > "$RUNNER_TEMP/exit130/nvm.sh"
    [ "$(diff nvm.sh "$RUNNER_TEMP/exit130/nvm.sh" | grep -c '^>')" = 2 ] || { echo 'the variant was not made'; exit 1; }
    diff nvm.sh "$RUNNER_TEMP/exit130/nvm.sh"
    run exit130 'prompt script' bash bash $BASH_ARGS
    run exit130 'prompt script' zsh zsh -f
    run exit130 'prompt script' dash dash
  ;;
  bash-*)
    # other versions of bash, in the images of the Docker library, with musl binaries of node
    TAG="${1#bash-}"
    docker run --rm -e TAG="$TAG" -v "$PWD/lab:/lab" -v "$RUNNER_TEMP:/tmp/runner" "bash:$TAG" sh -c '
      apk add --no-cache python3 curl xz tar libstdc++ procps >/dev/null || exit 1
      python3 /lab/mirror.py 47001 /tmp/runner/dist 0 & python3 /lab/mirror.py 47002 /tmp/runner/dist 1000000 & python3 /lab/mirror.py 47003 /tmp/runner/dist 6000000 &
      sleep 2; bash --version | head -1
      for v in base fix; do
        CHECKS="plain prompt script closed waiting random suspended" python3 /lab/ctrl_c.py "bash-$TAG $v" "/tmp/runner/$v/nvm.sh" "$1" bash --norc --noprofile > "/tmp/runner/out/bash-$TAG-$v-prompt.txt" 2>&1 &
        PIDS="$PIDS $!"
        for n in 0 1 2 3 4 5; do
          OFTEN=$n python3 /lab/often.py "bash-$TAG $v" "/tmp/runner/$v/nvm.sh" "$1" bash --norc --noprofile > "/tmp/runner/out/bash-$TAG-$v-often-$n.txt" 2>&1 &
          PIDS="$PIDS $!"
        done
      done; wait $PIDS' sh "$MUSL_VERSION"
  ;;
  source*)
    NODE_VERSION="$SOURCE_VERSION"
    case "$1" in
      source) both_source bash bash $BASH_ARGS ;;
      source-zsh) both_source zsh zsh -f ;;
      source-dash) both_source dash dash ;;
    esac
  ;;
esac
for pid in $CHECK_PIDS; do wait "$pid"; done
for f in "$OUT"/*.txt; do echo; cat "$f"; done
