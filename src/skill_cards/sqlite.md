SQLite
- "with connection" in Python ends the transaction. It does not close the connection.
- A read followed by a write that depends on it needs BEGIN IMMEDIATE: a deferred transaction can fail or lose an update at the write.
- Changes that must hold together are in one transaction, and a file or a message that depends on them comes after its commit. executescript usually commits what was open.
- foreign_keys is off by default, and is set on each connection. The wait on a lock is per connection too.
- Values are bound with parameters. A table or column name cannot be: take it from a fixed list.
- A migration runs once, in a transaction with its version, and is tested on a database that the previous version wrote, with rows.
- In WAL mode a copy of the .db file alone can miss commits: use the backup API.
- Rows have no order without ORDER BY, ended by a unique column.
