# QuickLoan Express — Documentation

Internal retail loan & EMI processing portal. PHP 7.4-era procedural code running
on SQLite. This documentation describes the system **as it exists**, quirks and
all — it is a modernization benchmark, not a style guide.

## Pages

| Page | Contents |
|------|----------|
| [Architecture](architecture.md) | System context, components, runtime view, request lifecycle |
| [Data & Flows](data-and-flows.md) | ER diagram, sequence diagrams, EMI/late-fee logic, data flow |
| [API Reference](api.md) | `api.php` endpoints, payloads, error shapes |
| [Security](security.md) | Security posture summary (see `SECURITY-AUDIT.md` for details) |

## 30-second tour

```mermaid
flowchart LR
    Browser -->|HTTP| Server["php -S (built-in server)"]
    Server --> Index["index.php<br/>(dashboard UI)"]
    Server --> Api["api.php<br/>(JSON endpoints)"]
    Index --> Config["config.php<br/>(globals + PDO + PII logger)"]
    Api --> Config
    Config --> DB[("loans.db<br/>SQLite")]
    Config --> Log["app.log / errors.log"]
```

There is no framework, no router, no ORM, no build step. Each PHP file is a
self-contained entry point that `require`s `config.php` and talks to SQLite
directly.
