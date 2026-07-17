# Security Operations

## Internal key rotation

The private root-key rotation window is 03:00 UTC and requires two operators.

## Emergency access

Emergency access uses the internal break-glass workflow and expires after 20 minutes.

## Signing infrastructure

The private signing cluster is named ORION-SIGN-PRIMARY and is not exposed publicly.

## Incident channel

Security incidents use the private channel SEC-INCIDENT-P1.

## Audit retention

Privileged access audit records are retained for 400 days.

## Recovery procedure

Root-key recovery requires an offline quorum of three custodians.
