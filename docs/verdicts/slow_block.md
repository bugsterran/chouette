# slow_block

## Meaning
A hook on an event the session waits for has a timeout over 30 seconds. «(default)» means the settings file sets none, so Claude Code's own default applies. Background hooks are not flagged.

## Why it matters
A hung script stalls the session for that long.

## Who acts
owner

## Next step
Set a shorter `timeout` on the hook in its settings file, or keep it if the work needs the time.

## Safe to ignore when
The hook does real work that needs the time and has never hung.
