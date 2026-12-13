#!/bin/bash
# Makes the repository to publish: the tree of the current commit, without the working notes
# (internal/), what the local ignore list names and anything git does not track, in a new folder
# with a fresh git that has exactly one commit, so that no private history is published. The
# private repository is only read: nothing is pushed, no ref and no commit of it changes.
#
# Usage: build/publish-tree.sh --author "Name <address>" [--message "Text"] [--trial] <new folder>
#   --author   author and committer of the one commit. There is no default: the name is the one
#              to be published, the address one that reaches nobody (for example
#              <id>+<login>@users.noreply.github.com of GitHub, tests/static/history.py lists
#              what counts as neutral)
#   --message  the message of the commit (default: "Aludra")
#   --trial    make the repository even while points of the notes are open, to try it out.
#              Such a repository is not to be published
#
# While the notes are there, their list of points to do before publishing has to be closed
# (internal/tests/open_points.py), unless --trial is given.
#
# The date of the commit is that of the current commit, so the same tree and author give the same
# commit. At the end the history check of ./check --release runs in the new repository. The rest
# of ./check --release (placeholders, notes) is run there by hand.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
project=$(dirname "$here")
# Left out besides everything git does not track: the working notes stay in the private copy.
LEFT_OUT=(internal)
# Exits 1 unless its argument is a neutral address, by the rule of the history check.
NEUTRAL='import sys; from tests.static.history import NEUTRAL_ADDRESS as A
sys.exit(not A.match(sys.argv[1]))'

die() {
    echo "publish-tree: $*" >&2
    exit 1
}

usage() {
    sed -n '7,14p' "$0" | sed 's/^# \{0,1\}//' >&2
    exit 2
}

# check_author <text>: "Name <address>" with a name and a neutral address
check_author() {
    [[ $1 =~ ^([^\<\>]*[^\<\>[:space:]])\ \<([^\<\>[:space:]]+)\>$ ]] ||
        die "--author has to be \"Name <address>\", not: $1"
}

# git_clean ...: git without the settings, hooks and templates of the person running it
git_clean() {
    GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 git -c commit.gpgsign=false \
        -c core.hooksPath=/dev/null "$@"
}

author="" message="Aludra" target="" trial=""
while (($#)); do
    case $1 in
        --author) (($# >= 2)) || usage; author=$2; shift 2 ;;
        --message) (($# >= 2)) || usage; message=$2; shift 2 ;;
        --trial) trial=1; shift ;;
        -h | --help) usage ;;
        -*) die "unknown option: $1" ;;
        *) [[ -z $target ]] || usage; target=$1; shift ;;
    esac
done
[[ -n $author && -n $target ]] || usage
check_author "$author"
name=${BASH_REMATCH[1]} address=${BASH_REMATCH[2]}
(cd "$project" && python3 -B -c "$NEUTRAL" "$address") ||
    die "$address is not a neutral address (tests/static/history.py, NEUTRAL_ADDRESS)"
[[ ! -e $target ]] || die "$target exists already. Name a new folder"
[[ -z $(git -C "$project" status --porcelain) ]] ||
    die "the working copy has changes. Commit them first (the tree is that of the commit)"
if [[ -f $project/internal/tests/open_points.py ]]; then
    if ! (cd "$project" && python3 -B -m internal.tests.open_points); then
        [[ -n $trial ]] || die "points are open before publishing (see above)"
        echo "publish-tree: a trial, points are open. Do not publish this repository" >&2
    fi
fi

date=$(git -C "$project" log -1 --format=%cI HEAD)
exclude=()
for path in "${LEFT_OUT[@]}"; do
    exclude+=(":(exclude)$path")
done
# Tracked files that the local ignore list names (.git/info/exclude: the folders of the tools of
# one developer, never published).
local_ignore=$(cd "$project" && git rev-parse --path-format=absolute --git-path info/exclude)
if [[ -f $local_ignore ]]; then
    while IFS= read -r path; do
        exclude+=(":(exclude)$path")
    done < <(git -C "$project" ls-files --cached --ignored --exclude-from="$local_ignore")
fi

mkdir -p "$target"
target=$(cd "$target" && pwd)
git -C "$project" archive --format=tar HEAD -- . "${exclude[@]}" | tar -x -C "$target"
git_clean -C "$target" init --quiet --initial-branch=main --template=
git_clean -C "$target" add --all --force
GIT_AUTHOR_NAME=$name GIT_AUTHOR_EMAIL=$address GIT_AUTHOR_DATE=$date \
    GIT_COMMITTER_NAME=$name GIT_COMMITTER_EMAIL=$address GIT_COMMITTER_DATE=$date \
    git_clean -C "$target" commit --quiet --no-verify --message "$message"

echo "publish-tree: $(git -C "$target" ls-files | wc -l | tr -d ' ') files in one commit in $target"
(cd "$target" && python3 -B -m tests.static.history) ||
    die "the new repository is not ready, see above (it stays in $target to look at)"
echo "publish-tree: next, in $target: ./check --release"
