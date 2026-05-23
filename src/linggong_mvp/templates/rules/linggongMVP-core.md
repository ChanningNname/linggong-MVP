# linggongMVP Core Rules

- Before modifying code, use `search_code` to locate related entities.
- Before using a field, method, type, component, hook, or API shape, use `get_entity_detail`.
- If an entity cannot be found, do not assume it exists. Either use an existing entity or explicitly add a new one.
- If the code fact database may be stale, run `sync_codebase`.
- After major changes, run `sync_codebase` and re-query the changed entities.
