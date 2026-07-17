# Scheduler Service

## Overview

Scheduler Service is the Orion Platform component for dispatching scheduled jobs. It listens on TCP port 8083.

## Required configuration

The required environment variable is `SCHEDULER_DB_URL`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 60 seconds. Downstream timeouts must be lower
than 60 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Storage Service.

## Error handling

`E-SCHED-409` means lease ownership conflict. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Scheduler Service to renew distributed leases early.
