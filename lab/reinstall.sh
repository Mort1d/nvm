#!/bin/bash
# reinstall.sh <directory of this repository> <output file>
# Which global packages `nvm reinstall-packages` moves on Windows, with nvm.sh of v0.42.0, of master and of this branch.
SRC="$1"
OUT="$2"
W="$(cygpath -u "${RUNNER_TEMP}")/reinstall"
mkdir -p "$W/home" "$W/linked-example" "$W/moved"
export HOME="$W/home" NVM_DIR="$W/nvm"
mkdir -p "$NVM_DIR"
unset npm_config_prefix NPM_CONFIG_PREFIX PREFIX NVM_BIN NVM_INC NVM_CD_FLAGS
cp "$SRC/nvm-exec" "$SRC/bash_completion" "$NVM_DIR/"
cp "$SRC/lab/v0.42.0.sh" "$SRC/lab/master.sh" "$W/"
cp "$SRC/nvm.sh" "$W/this-pr.sh"
printf '{ "name": "linked-example", "version": "1.0.0" }\n' > "$W/linked-example/package.json"

exec > "$OUT" 2>&1
uname -a
bash --version | head -1
. "$W/v0.42.0.sh" --no-use
for v in 22.21.1 24.12.0; do nvm install --no-progress "$v" 2>&1 | tail -2; done
nvm use 22.21.1 > /dev/null
npm install -g --quiet is-number@7.0.0 semver@7.6.3
(cd "$W/linked-example" && npm link --quiet)
echo '== global packages of v22.21.1'
npm ls -g --depth=0

report() { # exit status
  local MOVED
  MOVED="$(npm ls -g --depth=0 2>&1 | grep -o -E '(is-number|semver|linked-example)@[0-9.]+' | tr '\n' ' ')"
  echo "exit status: $1"
  echo "in v24.12.0 now: ${MOVED:-none of them}"
  echo "| $NAME | $TITLE | ${MOVED:-nothing} | $1 |" >> "$OUT.table"
}

move() { # version of nvm.sh, title
  NAME="$1" TITLE="$2"
  (
    . "$W/$1.sh" --no-use
    nvm use 24.12.0 > /dev/null
    npm uninstall -g is-number semver linked-example > /dev/null 2>&1
    echo
    echo "=== $1, $2"
    nvm reinstall-packages 22 | grep -v '^$'
    report "${PIPESTATUS[0]}"
  )
}

install_from() { # version of nvm.sh
  NAME="$1" TITLE='`nvm install 24.12.0 --reinstall-packages-from=22`'
  (
    . "$W/$1.sh" --no-use
    nvm deactivate > /dev/null 2>&1
    nvm uninstall 24.12.0 > /dev/null
    echo
    echo "=== $1, $TITLE"
    nvm install --no-progress 24.12.0 --reinstall-packages-from=22 > "$W/install.txt" 2>&1
    STATUS=$?
    grep -v '^$' "$W/install.txt"
    nvm use 24.12.0 > /dev/null
    report "$STATUS"
  )
}

VERSIONS='v0.42.0 master this-pr'
for v in $VERSIONS; do move "$v" '`nvm reinstall-packages 22`'; done
for v in $VERSIONS; do install_from "$v"; done
# the case of b36163d: the npm of the source version was uninstalled, so another one lists its packages
B="$NVM_DIR/versions/node/v22.21.1/bin"
mv "$B/npm" "$B/npm.cmd" "$B/npm.ps1" "$W/moved/"
mv "$B/node_modules/npm" "$W/moved/npm-package"
echo
echo "== removed the npm of v22.21.1; its global packages: $(ls "$B/node_modules" | tr '\n' ' ')"
echo "== another npm on the PATH: $(nvm deactivate > /dev/null 2>&1; command -v npm)"
for v in $VERSIONS; do move "$v" '`nvm reinstall-packages 22`, without the npm of v22.21.1'; done
echo
echo '| nvm.sh | command | moved | exit code |'
echo '| --- | --- | --- | --- |'
cat "$OUT.table"
