#!/usr/bin/env bash
# Usage: wait-review.sh <pr> [timeout-seconds]
# Waits until CodeRabbit's check on the PR's head commit completes, then prints
# the head SHA, the check result and every unresolved CodeRabbit thread as JSON.
# Exit 0 = review finished, 2 = timed out, 3 = PR closed or merged.
set -euo pipefail
pr="$1"; timeout="${2:-1800}"
repo=$(gh repo view --json nameWithOwner -q .nameWithOwner)
owner=${repo%/*}; name=${repo#*/}
deadline=$(( $(date +%s) + timeout ))

while :; do
  state=$(gh pr view "$pr" --json state -q .state)
  [ "$state" = OPEN ] || { echo "PR_STATE=$state"; exit 3; }
  rabbit=$(gh pr view "$pr" --json statusCheckRollup \
    -q '[.statusCheckRollup[] | select(.name=="CodeRabbit" or .context=="CodeRabbit")][0] | "\(.status // .state)|\(.conclusion // "")"')
  case "$rabbit" in
    COMPLETED*|SUCCESS*|FAILURE*|ERROR*) break ;;
  esac
  [ "$(date +%s)" -ge "$deadline" ] && { echo "TIMEOUT rabbit=$rabbit"; exit 2; }
  sleep 45
done

head=$(gh pr view "$pr" --json headRefOid -q .headRefOid)
echo "HEAD=$head"
echo "CODERABBIT=$rabbit"
gh api graphql -F owner="$owner" -F name="$name" -F pr="$pr" -f query='
query($owner:String!,$name:String!,$pr:Int!){
  repository(owner:$owner,name:$name){ pullRequest(number:$pr){
    reviewThreads(first:100){ nodes{
      id isResolved isOutdated path line
      comments(first:20){ nodes{ databaseId author{login} body createdAt } }
    }}
  }}
}' --jq '[.data.repository.pullRequest.reviewThreads.nodes[]
  | select(.isResolved|not)
  | select(.comments.nodes[0].author.login=="coderabbitai")
  | {threadId:.id, commentId:.comments.nodes[0].databaseId, path, line, outdated:.isOutdated,
     replied:([.comments.nodes[1:][] | select(.author.login!="coderabbitai")] | length > 0),
     body:.comments.nodes[0].body}]'
