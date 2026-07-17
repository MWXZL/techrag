# Metrics Service

## Overview

Metrics Service is the Orion Platform component for aggregating tenant metrics. It listens on TCP port 8090.

## Required configuration

The required environment variable is `METRICS_TENANT`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 6 seconds. Downstream timeouts must be lower
than 6 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Event Bus.

## Error handling

`E-METRIC-429` means label cardinality limit. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Metrics Service to drop unapproved dynamic labels.
