# Config Service

## Overview

Config Service is the Orion Platform component for publishing versioned runtime configuration. It listens on TCP port 8086.

## Required configuration

The required environment variable is `CONFIG_MASTER_KEY`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 8 seconds. Downstream timeouts must be lower
than 8 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Audit Service.

## Error handling

`E-CONF-412` means stale configuration revision. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Config Service to publish monotonic revision IDs.
