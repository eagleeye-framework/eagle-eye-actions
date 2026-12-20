"""Select a stable tag from the caller's checked-out, fully fetched history."""

import os
import re
import subprocess


STABLE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def select_tag(ref_type, ref_name, merged_tags, current_tags):
    if ref_type == "tag":
        if not STABLE.fullmatch(ref_name):
            raise ValueError("Expected a stable vMAJOR.MINOR.PATCH tag")
        return ref_name
    versions = {
        tag: tuple(map(int, match.groups()))
        for tag in merged_tags
        if (match := STABLE.fullmatch(tag))
    }
    current_versions = [versions[tag] for tag in current_tags if tag in versions]
    if current_versions:
        version = max(current_versions)
    elif versions:
        major, minor, patch = max(versions.values())
        version = major, minor, patch + 1
    else:
        version = 0, 1, 0
    return "v" + ".".join(map(str, version))


if __name__ == "__main__":
    def tags(*args):
        return subprocess.check_output(["git", "tag", *args], text=True).splitlines()

    print("tag=" + select_tag(
        os.environ["GITHUB_REF_TYPE"],
        os.environ["GITHUB_REF_NAME"],
        tags("--merged", "HEAD"),
        tags("--points-at", "HEAD"),
    ))
