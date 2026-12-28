#!/bin/sh
# Publishes an image that was built: docker/publish.sh <image> <version>. Only for CI, on main.
#
# The image stays private. A package that a workflow of a public repository creates is public, though, and GitHub never lets
# it be private again. So this one was created by hand, and nothing is uploaded unless it is there and private.
set -eu
built=$1 version=$2
name=$(echo "$GITHUB_REPOSITORY" | tr '[:upper:]' '[:lower:]')
registry=${REGISTRY:-https://ghcr.io}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
scope="$registry/token?service=ghcr.io&scope=repository:$name:pull"

# Without a sign-in, only a public package gets a token.
status=$(curl -sS --retry 3 -o "$work/open" -w '%{http_code}' "$scope")
case $status in
  200) echo "::error::$name is public. Nothing was uploaded."; exit 1;;
  401|403) ;;
  *) echo "::error::ghcr.io answered $status, so it isn't clear whether $name is private. Nothing was uploaded."; exit 1;;
esac
token=$(curl -sS --retry 3 -u "$GITHUB_ACTOR:$TOKEN" "$scope" | jq -r '.token // empty')
status=$(curl -sS --retry 3 -o "$work/tags" -w '%{http_code}' -H "Authorization: Bearer $token" "$registry/v2/$name/tags/list")
if [ "$status" != 200 ]; then
  echo "::error::$name isn't there yet, or this repository may not write to it ($status). Create it by hand, and give this repository the role Write in its settings, under Manage Actions access. Then run this again. Nothing was uploaded."
  exit 1
fi

# An upload can hang until ghcr.io no longer accepts the sign-in. A new try goes on with the parts that are missing.
push() {
  for try in 1 2 3 4; do
    echo "$TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin && timeout 480 docker push --quiet "$1" && return
    echo "Try $try failed"
    sleep 10
  done
  return 1
}
for tag in "$version" latest; do
  docker tag "$built" "ghcr.io/$name:$tag"
  push "ghcr.io/$name:$tag"
done
