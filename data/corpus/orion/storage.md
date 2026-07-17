# Storage Service

## Overview

Storage Service is the Orion Platform component for persisting artifacts and metadata. It listens on TCP port 8084.

## Required configuration

The required environment variable is `OBJECT_STORE_URL`. Startup fails before accepting
traffic when it is absent.

## Timeout model

The default request timeout is 20 seconds. Downstream timeouts must be lower
than 20 seconds.

## Health and dependencies

`GET /health/ready` reports readiness. The primary runtime dependency is Config Service.

## Error handling

`E-STOR-507` means object checksum mismatch. Resolve it by checking the request ID, dependency
health, and module configuration before retrying.

## Version 2.1 changes

Version 2.1 changes Storage Service to verify checksums during multipart upload.
