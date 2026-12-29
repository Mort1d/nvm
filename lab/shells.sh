#!/bin/bash
# shells.sh: the new unit test, and all others about the same functions, with nvm.sh of master and of this branch, in several shells
NEW='nvm_npm_global_modules lists the packages next to node.exe on Windows'
W="$(mktemp -d)"
FAILED=0
for v in master this-pr; do
  for s in sh bash dash zsh ksh mksh busybox; do
    mkdir -p "$W/$v-$s/test"
    cp -r test/common.sh test/fast "$W/$v-$s/test/"
    cp nvm-exec bash_completion "$W/$v-$s/"
    if [ "$v" = master ]; then cp lab/master.sh "$W/$v-$s/nvm.sh"; else cp nvm.sh "$W/$v-$s/nvm.sh"; fi
  done
done
check() { # version, shell
  local COMMAND="$2" STATUS N=0
  [ "$2" != busybox ] || COMMAND='busybox sh'
  cd "$W/$1-$2/test/fast/Unit tests" || return
  timeout 100 $COMMAND "./$NEW" > "$W/$1-$2.new" 2>&1; echo "exit $?" >> "$W/$1-$2.new"
  : > "$W/$1-$2.failed"
  for T in nvm_npm_global_modules* nvm*reinstall*packages*; do
    [ "$T" != "$NEW" ] || continue
    N=$((N + 1))
    timeout 100 $COMMAND "./$T" > "$W/$1-$2.out" 2>&1 || echo "$T" >> "$W/$1-$2.failed"
  done
  echo "$N" > "$W/$1-$2.count"
}
for s in sh bash dash zsh ksh mksh busybox; do
  check master "$s" &
  check this-pr "$s" &
  wait
  echo "$s, new test: master: $(tail -2 "$W/master-$s.new" | tr '\n' ' '); this PR: $(tail -2 "$W/this-pr-$s.new" | tr '\n' ' ')"
  echo "$s, the other $(cat "$W/this-pr-$s.count") tests about these functions: $(wc -l < "$W/master-$s.failed") fail on master, $(wc -l < "$W/this-pr-$s.failed") with this PR"
  cmp -s "$W/master-$s.failed" "$W/this-pr-$s.failed" || { FAILED=1; diff "$W/master-$s.failed" "$W/this-pr-$s.failed"; }
  case "$s" in
    sh | bash | dash | zsh) [ ! -s "$W/this-pr-$s.failed" ] && grep -q '^exit 0' "$W/this-pr-$s.new" && ! grep -q '^exit 0' "$W/master-$s.new" || FAILED=1 ;;
  esac
done
exit "$FAILED"
