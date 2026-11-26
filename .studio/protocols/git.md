# Git and concurrency

The director starts from the integrated commit on the authorized branch. Each worker receives an isolated worktree created by Orca and a defined set of write paths. Keep active write paths disjoint, including directories and supporting files. Give scenes, prefabs, maps, Blueprints, Blender models, and global settings only one owner at a time. When introducing large binary files, agree on LFS and the patterns in `.gitattributes`, confirm that all contributors have LFS available, and test the checkout before migrating existing files.

Make one commit per coherent deliverable, with an imperative subject that identifies the scope. Include the hash, files, verification, and limitations in the handoff. The director uses `git show --stat`, `git diff <base>...<deliverable>`, and `git status`. If changes overlap, review the affected content with the authors. Verify that the deliverable derives from the agreed base and apply the commit on the authorized integration branch with a clean worktree. Run tests on the integrated result. Update the project status with the review and final commit.

Preserve other people's changes, source binaries, and branches with pending work. Never run a destructive reset, force-push, or remove a worktree with pending changes or commits. Releasing a worker closes its execution resource. Inspect its worktree and commits separately.
