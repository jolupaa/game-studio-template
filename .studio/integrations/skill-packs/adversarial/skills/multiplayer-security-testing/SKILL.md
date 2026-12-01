---
name: multiplayer-security-testing
description: >
  Defensive review and tests of server authority in your own multiplayer game: reviews
  RPC and replication code and config for ownership, authority, input validation, rate
  limits and server-derived rewards, and writes unit assertions that call the server's
  intent handlers on synthetic local game-state records. Covers Godot high-level
  multiplayer, Unity Netcode for GameObjects and Unreal replication. Use when adding RPCs
  or replicated fields, reviewing a netcode change, or before an online playtest. Not for
  probing, scanning or sending crafted traffic to any server, reproducing vulnerabilities
  in other games, or writing cheats.
---

# Multiplayer Security Testing (defensive)

This skill checks one thing: the authoritative side of *your* game decides outcomes and
rejects intents it should not accept. It works by reading code and config, and by unit
tests that call the server-side handler as a function with synthetic records. Nothing is
sent over a network.

## Standalone use

Run `python3 scripts/authority_checks.py --demo` from this skill’s directory for the standalone fixture.
Named engine and design skills are optional, separate installs. The fixture runs with Python alone.

## Authority rules to check

| Rule | The server must |
| --- | --- |
| Ownership | accept actions on an entity only from its owner (or from itself) |
| Bounds | clamp or reject moves beyond speed x elapsed time and into solid space |
| Rate | enforce cooldowns, fire rates and request rates on its own clock |
| Derivation | compute damage, rewards, loot and scores itself; ignore amounts sent by clients |
| Write scope | never let clients write server-owned fields (HP, currency, inventory, owner) |
| Visibility | replicate private state (other players' hands, hidden units) only to its owner |

## Procedure

1. **Inventory the surface:** every RPC or command the client can call and every replicated
   field, with who may call or write it. Generate the list from code where possible.
2. **Review each entry** against the table above. For each RPC write down the sender check,
   the validation and what the server recomputes. Missing answers are findings.
3. **Write handler tests on synthetic records:** build a world record in memory, call the
   server handler with (sender, intent), and assert the accept or reject result *and* that a
   rejected intent leaves the world unchanged. Cover each rule with at least one intent a
   confused or outdated client could send through the normal API.
4. **Review config:** authority modes on RPCs, write permissions on replicated variables,
   replication conditions for private data, and that debug or cheat commands are compiled
   out of shipping builds.
5. **Fix and rerun.** `scripts/authority_checks.py` is a runnable reference: eight cases on a
   synthetic world; a handler that trusts the intent fails six, a validating one passes all.
6. **Keep the tests in CI** and add a case with every new RPC.

## Engine tools

- **Godot:** prefer `@rpc("authority")` for server-to-client calls; in `@rpc("any_peer")`
  handlers check `multiplayer.get_remote_sender_id()` against the entity's
  `get_multiplayer_authority()`; spawn and sync with `MultiplayerSpawner` /
  `MultiplayerSynchronizer` from the server. See `godot-multiplayer`.
- **Unity (Netcode for GameObjects):** server RPCs keep ownership required (the default
  `RequireOwnership = true` on `[ServerRpc]`, or the invoke permission on `[Rpc]`); read the
  sender from the RPC params; `NetworkVariable` with
  `NetworkVariableWritePermission.Server`; check `IsServer` / `IsOwner` in handlers.
- **Unreal:** `UFUNCTION(Server, Reliable, WithValidation)` with a real `_Validate`; guard
  with `HasAuthority()` or `GetLocalRole() == ROLE_Authority`; private data with
  `DOREPLIFETIME_CONDITION(..., COND_OwnerOnly)`; GAS abilities with server-only net
  execution policies for rewards. See `unreal-cpp-gameplay`.
- **Tests:** call the handler directly in the engine's unit test runner with a fake sender
  ID and a synthetic world record in memory.

## Verification

Every RPC and replicated field has a reviewed entry, every rule has at least one handler
test, the tests fail against a handler with the check removed, and pass on the target build.

## Failure patterns

| Pattern | Fix |
| --- | --- |
| Client sends "I picked up 500 gold" | Send the intent ("pick up coin c1"); server derives the amount |
| Any peer can call a gameplay RPC | Check the sender against the entity's owner |
| Cooldown only enforced in the client UI | Track last-use tick on the server |
| Whole game state replicated to everyone | Owner-only conditions for private state |
| Rejected intent half-applied | Validate everything before mutating the world |

## Limits

This is a design and code review with unit tests, not a penetration test. It does not test
transport security, server hosting, accounts or anti-tamper; those need specialists and
explicit authorization. It only examines code you own.

## Done when

The RPC and replication inventory is complete and reviewed, each rule is covered by handler
tests on synthetic records, all findings are fixed or accepted in writing by the owner, and
the tests run in CI.
