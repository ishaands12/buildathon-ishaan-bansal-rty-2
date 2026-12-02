# Drizzy for QM

This directory provides additions for a QM deployment layer. Put the tool and
skill directories under that deployment's sandbox directory. Provide Python 3
in the sandbox and set DRIZZY_BASE_URL to the authenticated Drizzy web origin.
If the reverse proxy requires a bearer token, route DRIZZY_ACCESS_TOKEN as a
secret to trusted tool instances.

The tool implements runs, replay, chat, and say. Example:

```text
drizzy runs
drizzy replay <run-id>
drizzy chat <run-id>
drizzy say <run-id> "The verifier rejected the move." <event-id>
```

The browser performs Player, Verifier, and Coach summaries locally as run
events arrive. QM participants can use the included skill to read the same
history and add replies as collaborators. Use one QM room per shared game
project if you want room-level identity and memory within QM.

The command's HTTP bridge is tested against the actual Drizzy API. Validate the
layer and session permissions in your own QM instance before publishing it.

[QM deployment contract](https://github.com/yc-software/qm/blob/main/docs/deploy-directory.md)
