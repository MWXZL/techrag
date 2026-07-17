# Webhook Service

## Overview

Webhook Service is the Orion Platform component for delivering signed outbound callbacks. It listens on TCP port 8089.

## Required configuration

The required environment variable is `WEBHOOK_SECRET`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 18 seconds. Downstream timeouts must be lower
than 18 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Gateway.

## Error handling

`E-HOOK-422` means signature verification failure. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Webhook Service to support dual webhook secrets.
