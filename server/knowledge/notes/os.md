# Operating systems

## Processes and threads

A process is a running program with its own memory, open files and at least one thread. A thread is a path of execution inside a process. Threads of one process share the heap, global variables and open files, but each has its own stack, registers and program counter.

Creating a process and switching between processes costs more, mainly because the address space changes. Threads are cheaper and communicate easily through shared memory, but that sharing causes race conditions, and one crashing thread can take down the whole process. Processes are isolated: a crash stays contained, and they communicate through pipes, sockets, message queues or explicitly shared memory.

Use several processes for isolation, or for CPU-heavy work in languages where threads cannot run in parallel. Use threads for tasks that share much data or wait for input and output.

A process goes through the states new, ready, running, waiting and terminated. A context switch saves the registers and program counter of one thread and loads those of another. It is pure overhead, so too many runnable threads slow a system down. On Unix, fork creates a copy of the process and exec replaces its program. A zombie is a finished process whose parent has not yet read its exit status.

## CPU scheduling

The scheduler decides which ready thread runs next. Goals conflict: high throughput, short waiting time, fast response and fairness. Turnaround time is the time from arrival to completion; waiting time is the time spent in the ready queue.

First come, first served is simple, but one long job delays all short ones behind it, which is called the convoy effect. Shortest job first gives the lowest average waiting time, but the length is not known in advance and long jobs may starve. Round robin gives each thread a short time slice in turn and responds well. If the slice is too short, context switches dominate; if it is too long, it behaves like first come, first served. Priority scheduling runs important threads first; ageing slowly raises the priority of waiting threads so that they do not starve.

Preemptive scheduling can interrupt a running thread, non-preemptive scheduling waits until it finishes or blocks. Modern systems are preemptive. Multilevel feedback queues combine these ideas: interactive threads that use little CPU time stay at a high priority, and CPU-heavy ones move down.

## Synchronisation: race conditions, mutexes and semaphores

A race condition exists when the result depends on the timing of threads. Example: counter = counter + 1 is a read, an addition and a write. Two threads can read the same old value, and one increment is lost. The code that touches shared data is the critical section, and only one thread at a time should be inside.

A mutex is a lock with an owner: the thread that locked it must unlock it. A semaphore is a counter with two operations, wait, which decreases it or blocks at zero, and signal, which increases it. A semaphore with value n allows n threads at once, for example to limit connections, and any thread may signal it. A condition variable lets a thread sleep until another one reports that something changed; always check the condition again in a loop after waking up. A spinlock keeps trying instead of sleeping, which makes sense only for very short waits.

In the producer-consumer problem, a bounded buffer is protected by a mutex, one semaphore counts free slots and another one counts filled slots.

Often the best solution is to avoid shared state: use immutable data, atomic operations, or a queue through which threads hand over work.

## Deadlocks

A deadlock is a situation in which threads wait for each other forever. Example: thread A holds lock 1 and wants lock 2, while thread B holds lock 2 and wants lock 1.

Four conditions must all hold. Mutual exclusion: a resource is used by only one thread at a time. Hold and wait: a thread keeps what it has while it waits for more. No preemption: a resource cannot be taken away. Circular wait: there is a cycle of threads, each waiting for the next.

Prevention breaks one condition. The most practical way is to take locks always in the same global order, so no cycle can form. Others are taking all locks at once, or using a timeout and releasing everything on failure. Avoidance, for example with the banker's algorithm, grants a request only if the system stays in a safe state, but it needs to know the maximum demand in advance. Detection lets deadlocks happen, finds cycles in the wait-for graph and ends one participant, as databases do.

In a livelock, threads keep reacting to each other but make no progress. In starvation, one thread never gets its turn although the others progress.

## Virtual memory and paging

Virtual memory gives every process its own address space. The processor's memory management unit translates virtual addresses to physical ones with a page table. This isolates processes from each other, lets programs use more memory than physically exists, and avoids the need for one contiguous block.

Memory is divided into pages, often 4 KB, and physical memory into frames of the same size. The translation lookaside buffer, or TLB, caches recent translations, because reading the page table for each access would be slow.

A page fault happens when a page is not in memory. The operating system loads it from disk and then repeats the instruction. If memory is full, a page must be evicted first. Least recently used, or LRU, works well but is costly to track exactly, so systems approximate it. First in, first out is simple, but can even cause more faults with more memory, which is called Belady's anomaly.

Thrashing means the system spends most of its time moving pages in and out because the active processes need more memory than is available. The remedy is fewer processes or more memory. Paging causes internal fragmentation, unused space inside a page. Segmentation with variable sizes causes external fragmentation, free space in pieces that are too small.

## Memory layout: stack and heap

A process's memory holds the program code, global variables, the heap and the stacks.

The stack stores function calls: parameters, local variables and return addresses. Allocation only moves a pointer, so it is very fast, and memory is released automatically when the function returns. Its size is limited, so recursion that goes too deep causes a stack overflow. Each thread has its own stack.

The heap stores objects whose size or lifetime is not known in advance. Allocation is slower because the allocator must find a free block. The memory is released explicitly, as in C, or by a garbage collector, as in Java, Python or JavaScript. All threads share the heap, so access must be synchronised.

A memory leak is memory that is no longer needed but never released. In languages with garbage collection, it happens when something still refers to old objects, such as a global list or a cache without a limit. Other typical errors in languages with manual management are using memory after freeing it, freeing it twice, and writing past the end of a buffer.

## System calls, blocking and asynchronous I/O

Programs run in user mode with limited rights. To open a file, send data or create a process, they ask the kernel through a system call, which switches the processor to kernel mode and back. This switch costs time, which is why programs read and write in larger buffers.

With blocking I/O, the thread sleeps until the data has arrived. One thread per connection is easy to understand, but thousands of threads need a lot of memory and cause many context switches. With non-blocking I/O, the call returns immediately, and the program asks the kernel which of many connections are ready, for example with epoll on Linux. An event loop, as used in Node.js, nginx and Python's asyncio, serves many connections with a single thread this way.

An event loop suits work that mostly waits, such as web APIs calling databases. It does not speed up calculations: one long computation blocks all other tasks, so CPU-heavy work belongs in a separate thread or process. Concurrency means dealing with many tasks in overlapping periods. Parallelism means that tasks really run at the same moment on several cores.
