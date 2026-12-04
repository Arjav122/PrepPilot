# System design basics

## How to approach a design question

Do not start drawing at once. First clarify the requirements. Functional: what can users do? Non-functional: how many users, which response time, how much data, how fresh must it be, what may fail? Agree on what you leave out.

Then estimate roughly. Example: 10 million daily users with 10 reads each are 100 million reads a day, about 1,200 per second on average, and perhaps three times as many at the peak. With 1 write per 100 reads, the system is read-heavy, which suggests caching. Estimate storage in the same way.

Next define the API and the data model, then draw a simple design that works: client, load balancer, application servers, database. Follow one request through the system aloud.

Only then improve it. Find the bottleneck at the estimated load and solve exactly that, for example with a cache, a queue or replicas. Discuss what happens when each part fails.

Name trade-offs for every decision: what you gain, what you pay, and when you would decide differently. Interviewers value this more than a perfect diagram. For entry-level roles, a clear simple design with good reasons is better than a list of famous technologies.

## Load balancing and horizontal scaling

Vertical scaling means a stronger machine: simple, but limited, and the machine remains a single point of failure. Horizontal scaling means more machines: practically unlimited and fault-tolerant, but more complex.

Horizontal scaling needs stateless application servers. Nothing important may be only in the memory or on the disk of one server. Put sessions in a shared store or a token, files in object storage, and data in the database. Then any server can answer any request.

A load balancer distributes requests. Round robin goes in turn, least connections prefers the least busy server, and hashing by client or key always sends the same key to the same server. Health checks take broken servers out of rotation. A load balancer on layer 4 decides by address and port, one on layer 7 understands HTTP and can route by path. It often also handles TLS. Run at least two so that it does not itself become the single point of failure.

Consistent hashing places servers and keys on a ring. If a server is added or removed, only a small part of the keys moves, which is important for caches and sharded data.

Autoscaling adds servers when a measured value such as the CPU load rises. New servers need time to start, so plan some reserve.

## Caching

A cache keeps frequently used data in a faster place. It can be in the browser, in a content delivery network close to the user, in the application's memory, or in a shared store such as Redis.

Cache-aside is the most common strategy: the application looks in the cache; on a miss it reads the database and stores the result. Write-through writes to cache and database together, so the cache is fresh but writes are slower. Write-behind writes to the cache first and to the database later, which is fast but can lose data.

The hard part is invalidation. Options are an expiry time, deleting the entry when the data changes, and versioned keys, where a new version number makes old entries irrelevant. Choose according to how old a value may be.

If the cache is full, entries are evicted, usually the least recently used ones.

Typical problems: a cache stampede occurs when a popular entry expires and many requests hit the database at once; a lock, refreshing early, or slightly random expiry times help. Never cache private data under a key that other users share. The application must also work, though more slowly, when the cache fails.

Measure the hit rate. A cache with a low hit rate only adds complexity.

## Message queues and asynchronous work

Not everything has to happen while the user waits. Sending an email, processing a video or updating statistics can go into a queue, and a worker handles it later. The user gets a quick answer, peaks are absorbed, and a failing email provider does not break the order.

Examples are RabbitMQ, Amazon SQS and Kafka. A classic queue deletes a message after processing. Kafka keeps an ordered log that several consumer groups read independently and can read again.

Most systems guarantee delivery at least once: if a worker crashes before confirming, the message comes again. So workers must be idempotent, meaning processing the same message twice has the same effect as once. Store the id of each processed message or use a unique constraint in the database.

Failed messages are retried with increasing delays. After several attempts they go to a dead letter queue, where a human can look at them, so that one broken message does not block the others.

Costs: results are visible only later, errors are harder to follow, and one more system must be operated. Order is usually guaranteed only within a partition or not at all. For a small application, a table in the database as a job queue is often enough.

## Rate limiting

Rate limiting restricts how many requests a client may send in a period. It protects against overload, password guessing, abuse and high costs from paid services, and it shares capacity fairly.

Fixed window: count requests per minute and reset the counter each minute. It is simple and needs little memory, but allows up to twice the limit around the change of the minute. Sliding window log: store the time of every request and count those of the last 60 seconds. It is exact but needs more memory. Sliding window counter: combine the counters of the current and previous window, a good compromise. Token bucket: a bucket is refilled steadily, and every request takes a token. This allows short bursts and limits the average. Leaky bucket: requests leave at a constant rate.

With several servers, the counters must be in a shared store such as Redis and must be changed atomically, because reading and then writing separately allows races.

Choose the key carefully: user id for logged-in users, IP address for public endpoints, although many people can share one address. Respond with status 429 and a Retry-After header. Decide what happens if the store fails: letting everything through keeps the service available, blocking everything is safer.

## Reliability: timeouts, retries and monitoring

In distributed systems something is always failing. Plan for it.

Every call to another service needs a timeout; otherwise slow requests pile up until the caller fails too. Retry only temporary errors and only idempotent operations. Wait longer after each attempt, which is called exponential backoff, and add a random part, the jitter, so that not all clients retry at the same moment. Limit the number of attempts.

A circuit breaker stops calling a service after many errors, answers immediately with an error or a fallback, and tests after a while whether the service works again. Graceful degradation means that a less important part may fail without taking down the rest: a shop without recommendations is still a shop.

An idempotency key lets a client safely repeat a payment request: the server recognises the key and returns the first result.

Replication and backups are not the same. A replica also copies an accidental deletion immediately. Test restoring backups.

Observability rests on logs, metrics and traces. Watch latency, traffic, errors and saturation. Look at percentiles such as p95 and p99, not only averages, because averages hide slow requests. A request id in all logs connects the steps of one request.

## Example: URL shortener

Requirements: create a short link for a long URL and redirect quickly. Reads are far more frequent than writes.

API: POST /links with the long URL returns the short code; GET /{code} answers with a redirect. Status 301 is permanent and is cached by browsers, which reduces load but hides later clicks. Status 302 is temporary, so each click reaches the server and can be counted.

Codes: seven characters from 62 letters and digits give about 3.5 trillion combinations. Option one: encode an increasing number in base 62. There are no collisions, but codes can be guessed, and the counter must be distributed, for example by giving each server a block of numbers. Option two: random codes with a unique constraint, and try again on a collision. Option three: hash the URL and shorten it, which also needs collision handling.

Data: a table with code as the primary key, the long URL, the owner, and creation and expiry time. A single database handles a lot here. Put a cache such as Redis in front of the reads, because a few links get most of the clicks.

Counting clicks should not slow down the redirect: send an event to a queue and add it up later.

Also think about abuse: limit creation, check for malicious targets, and allow deletion. Growth comes from read replicas first, then from sharding by code.
