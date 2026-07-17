# Audit Service

## Overview

Audit Service is the Orion Platform component for recording immutable security events. It listens on TCP port 8087.

## Required configuration

The required environment variable is `AUDIT_SINK_URL`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 12 seconds. Downstream timeouts must be lower
than 12 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Storage Service.

## Error handling

`E-AUDIT-507` means audit sink capacity exhausted. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Audit Service to batch records by tenant.
