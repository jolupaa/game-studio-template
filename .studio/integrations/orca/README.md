# Local Orca

This integration was tested with version 1.4.277. `orca status --environment local --json` must report `ok` and `runtime.reachable`. Check provider availability with `orca agent installed --environment local --json`. The director retains receipts and uses only identifiers issued by Orca.

The native `orca.yaml` file uses `scripts.setup`, `setupAgentStartupPolicy: wait-for-setup`, and a terminal tab titled `Estudio`. Setup validates the checkout with Python and then exits. Starting a director requires an explicit action. The hook shell must resolve `python` to Python 3.10 or later. The project can use `python3` instead. Each worktree has its own local directories. Team rules live in the studio configuration.

`python .studio/scripts/studio.py setup` checks the configuration and prepares the configured provider's official skills. The CLI runs without a background scheduling service. To check the exact contract for the installed version, use `orca skills get orchestration --full`, `orca skills get orca-cli --full`, and the subcommand help. The role interface is portable across machines that verify those operations. Application preferences determine whether workers use chat or a terminal. The template defines the roles and their limits.

[Orca documentation](https://orca.dev/docs) · [Orchestration](https://orca.dev/docs/cli/orchestration) · [Official source code](https://github.com/stablyai/orca)
