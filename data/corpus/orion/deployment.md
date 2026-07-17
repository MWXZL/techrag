# Deployment Controller

## Overview

Deployment Controller is the Orion Platform component for coordinating service rollouts. It listens on TCP port 8091.

## Required configuration

The required environment variable is `CLUSTER_CONTEXT`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 90 seconds. Downstream timeouts must be lower
than 90 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Config Service.

## Error handling

`E-DEPLOY-409` means deployment generation conflict. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Deployment Controller to record automatic rollback reasons.
