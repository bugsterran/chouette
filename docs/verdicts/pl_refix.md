# pl_refix

## Meaning
The share of this pipeline's runs whose committed lines a bug-fix run changed or removed within 7 days rose against the 30 days before by more than chance explains: at least 5 points, and at least twice the spread expected from the two windows' run counts (fewer runs need a bigger rise). Only runs whose 7 days have passed are compared, read from the run ledger. A run whose lines could not be checked is left out.

## Why it matters
More finished work needs a fix soon after, so the gates pass changes that do not hold.

## Who acts
ai

## Next step
Hand the commits marked as fixed again in the weekly report to a session to find what the fixes had in common and add a test or gate that catches it before the pass.

## Safe to ignore when
The fixes were planned follow-ups of an unfinished change, not defects the gates missed.
