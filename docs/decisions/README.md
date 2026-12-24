# Architecture decision records

Short records of decisions that shape the code, in the format *context,
decision, consequences*. Status is "accepted" unless noted.

| # | Decision |
|---|---|
| [0001](0001-use-pyvo.md) | Use PyVO for all VO protocol access |
| [0002](0002-astropy-tables.md) | Astropy `Table` is the scientific data model |
| [0003](0003-independent-package.md) | The Python package is independent of the API and frontend |
| [0004](0004-service-failures.md) | Service failures are reported, never masked |
| [0005](0005-completeness-representation.md) | How result completeness is represented |
| [0006](0006-metadata-preservation.md) | How scientific metadata is preserved on export |
| [0007](0007-async-queries.md) | How asynchronous TAP queries are managed |
