#!/bin/bash
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

set -exo pipefail

BIN_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
source $BIN_DIR/set_git_env_vars.sh

FROM_DOCKER_REPOSITORY="$1"
IMG_TO_PUSH="$FROM_DOCKER_REPOSITORY:${GIT_COMMIT}"

if docker manifest inspect "$IMG_TO_PUSH" > /dev/null; then
    echo "image already exists, skipping the push"
else
    docker push "$IMG_TO_PUSH"
fi

# Tag on the registry side, so a release that reuses an existing image never
# has to download it.
add_tag() {
    docker buildx imagetools create --prefer-index=false --tag "$FROM_DOCKER_REPOSITORY:$1" "$IMG_TO_PUSH"
}

if [[ "$BRANCH_NAME" == "main" ]]; then
    add_tag latest
fi

if [[ "$GIT_TAG_DATE_BASED" == true ]]; then
    # production tag
    add_tag "$GIT_TAG"
    # used by services like sitemap-generator
    add_tag prod-latest
fi
