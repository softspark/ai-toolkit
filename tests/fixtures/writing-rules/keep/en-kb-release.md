`scripts/release.sh` is the only supported way to create a release tag. A tag made by hand skipped the gates, and nothing on GitHub will catch that.

On a busy workstation, set `AI_TOOLKIT_RELEASE_TEST_JOBS=1` before running the same release command. This runs the complete host and Linux Bats suites serially; it does not skip any gate.
