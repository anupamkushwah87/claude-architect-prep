# Architecture

Request -> `app/api` handler (validation) -> `app/services` (rules) -> repository -> PostgreSQL.
Events are published after commit via the outbox table.
