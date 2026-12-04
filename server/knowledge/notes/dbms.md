# Databases

## Keys and normalisation

A primary key identifies each row and is unique and not null. A candidate key is any minimal set of columns that could be the primary key. A foreign key points to a key in another table, and the database rejects values that do not exist there. A composite key consists of several columns.

Normalisation removes duplicated facts so that a change happens in one place. First normal form: every column holds a single value. Second: every non-key column depends on the whole key, not on a part of it. Third: non-key columns do not depend on other non-key columns. Boyce-Codd normal form is stricter: whatever determines another column must be a candidate key.

Without normalisation you get anomalies. If each order row repeats the customer's address, changing the address means changing many rows (update anomaly), you cannot store a customer without an order (insert anomaly), and deleting the last order loses the customer (delete anomaly).

Denormalisation adds duplication on purpose to avoid expensive joins in read-heavy systems, for example storing a comment count on a post. The price is keeping the copies correct. Start normalised and denormalise only after measuring a problem.

## Indexes

An index is a separate, ordered structure that lets the database find rows without reading the whole table. The usual type is a B+ tree: a shallow tree whose leaves are sorted and linked, so it supports equality, ranges and sorting in O(log n) steps. A hash index supports only equality.

Indexes make reads faster and writes slower, because every insert, update or delete must also maintain them, and they use disk space. Index columns that are used in WHERE, JOIN and ORDER BY and that have many different values. An index on a column with two values rarely helps.

A composite index on (a, b) works for conditions on a, or on a and b, but generally not for b alone. This is the leftmost prefix rule. Put columns compared with equality before the column used for a range. A covering index contains all columns a query needs, so the table itself is not read. In a clustered index the table rows are stored in index order, so a table can have only one.

An index may not be used when the query applies a function to the column, starts a LIKE pattern with %, or returns a large part of the table. Check with EXPLAIN, which shows the chosen plan.

## Transactions and ACID

A transaction groups several operations into one unit. The classic example is a transfer: subtract from one account and add to another. Either both happen or neither does.

ACID stands for four guarantees. Atomicity: all or nothing; if one step fails, everything is rolled back. Consistency: constraints hold before and after the transaction. Isolation: concurrent transactions do not see each other's unfinished work, to the degree set by the isolation level. Durability: once committed, the data survives a crash.

Databases achieve atomicity and durability with a write-ahead log. Changes are written to the log on disk before the data files are updated. After a crash the database replays committed changes and ignores or undoes the unfinished ones.

Keep transactions short. Do not call an external service while a transaction is open, because its locks and its connection are held the whole time. If the operation must both change the database and send a message, store the message in an outbox table in the same transaction and send it afterwards.

## Isolation levels and locking

When transactions run at the same time, several anomalies can occur. A dirty read sees data that was not committed. A non-repeatable read gets different values when reading the same row twice. A phantom read gets additional rows when repeating the same query. A lost update happens when two transactions read a value, both change it, and one overwrites the other.

The SQL standard defines four levels. Read uncommitted allows dirty reads. Read committed prevents them and is the default in PostgreSQL. Repeatable read also prevents non-repeatable reads. Serializable behaves as if the transactions ran one after the other; some may be aborted and must be retried.

Pessimistic locking takes a lock before changing data, for example SELECT ... FOR UPDATE. It suits frequent conflicts. Optimistic locking keeps a version number and updates only if the version is unchanged; otherwise it retries. It suits rare conflicts.

With multiversion concurrency control, used by PostgreSQL and InnoDB, writers create new row versions and readers see a consistent snapshot, so reading does not block writing. A deadlock occurs when two transactions wait for each other's locks; the database ends one of them. Taking locks always in the same order avoids most deadlocks.

## SQL joins, grouping and window functions

An inner join returns only rows that match in both tables. A left join returns all rows of the left table and fills missing right values with NULL. A full outer join keeps unmatched rows of both sides. A cross join returns all combinations. A self join joins a table with itself, for example employees with their managers.

WHERE filters rows before grouping, HAVING filters groups after GROUP BY. The logical order is FROM, JOIN, WHERE, GROUP BY, HAVING, SELECT, ORDER BY, LIMIT. That is why an alias defined in SELECT can usually not be used in WHERE.

Window functions calculate over related rows without collapsing them. ROW_NUMBER gives unique numbers, RANK leaves gaps after ties, DENSE_RANK does not. To find the second highest salary per department, use DENSE_RANK partitioned by department and ordered by salary descending, then keep rank 2.

NULL means unknown. A comparison with NULL is neither true nor false, so use IS NULL. COUNT(*) counts rows, COUNT(column) counts only values that are not null. A condition on the right table in WHERE turns a left join into an inner join in effect; put it into the ON clause instead.

## SQL versus NoSQL

Relational databases store rows in tables with a fixed schema, support joins and strong transactions, and are a good default. NoSQL is a group of different models. Document stores such as MongoDB keep JSON-like documents. Key-value stores such as Redis map a key to a value. Wide-column stores such as Cassandra are built for very high write volumes over many machines. Graph databases such as Neo4j focus on relationships.

Choose by how the data is used. Many relationships, transactions over several entities and flexible queries point to SQL. Documents that are always read as a whole, very different structures per record or very large write volumes may point to NoSQL. PostgreSQL also stores and indexes JSON, so one flexible field is not a reason to change the database.

The CAP theorem says that during a network partition a distributed system must choose between consistency, where every read sees the latest write or fails, and availability, where every request gets an answer that may be old. Eventual consistency means that copies become equal once writes stop. It is fine for like counters and wrong for account balances.

## Scaling a database

First make single queries efficient: look at slow queries, add the right index, avoid N+1 queries, where one query per list item runs instead of a single join, and select only the needed columns. Use a connection pool, because opening connections is slow and each one costs memory on the server.

Vertical scaling means a larger machine. It is simple and goes a long way. Read replicas copy the data from the primary and answer read queries. Replication is usually asynchronous, so a replica can be slightly behind; a user who has just saved something should read it from the primary.

Partitioning splits one large table into parts inside the same database, for example one per month, so queries touch fewer rows and old data can be dropped quickly. Sharding distributes rows over several database servers by a shard key. It scales writes but makes joins and transactions across shards hard, and a badly chosen key creates a hot shard that gets most of the traffic.

Caching frequent reads, for example in Redis, takes load off the database, but you must decide when cached values expire or are deleted.
