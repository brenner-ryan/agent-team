#!/bin/bash
# A fake lane that is out of quota: prints what a refused free-tier call looks like, changes nothing.
echo "error: statusCode=402 payment required (free-models-per-day limit)"
exit 1
