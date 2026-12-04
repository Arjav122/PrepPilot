# Python

## Data types and mutability

Lists, dictionaries and sets are mutable: they can change after creation. Numbers, strings, tuples and frozensets are immutable: each "change" creates a new object. Only hashable objects can be dictionary keys or set members, which is true for immutable values but not for lists. A tuple that contains a list is not hashable either.

Variables are names that refer to objects. Assigning b = a does not copy; both names refer to the same list, and a change through one is visible through the other. list(a) and a[:] make a shallow copy, which copies only the outer container. copy.deepcopy also copies the nested objects.

Arguments are passed as references to objects. A function that appends to a list parameter changes the caller's list. Assigning a new value to the parameter does not.

A default argument is created once, when the function is defined. With def add(x, items=[]), all calls share the same list. Use None as the default and create the list inside the function.

== compares values, is compares identity. Use is only for None and similar single objects. Lists keep order and allow duplicates, sets have fast membership tests, and dictionaries keep the insertion order since Python 3.7.

## Iterators, generators and comprehensions

An iterable is an object you can loop over. An iterator delivers the next value with __next__ and raises StopIteration at the end. A for loop calls iter once and then next again and again.

A generator is a function with yield. Calling it does not run the body but returns an iterator. Each next call continues until the following yield and keeps the local variables in between. This creates values only when they are needed, so a file with millions of lines can be processed with little memory, and even endless sequences are possible. A generator can be used only once.

A list comprehension such as [x * x for x in numbers if x > 0] builds the whole list. With round brackets it becomes a generator expression, which produces one value at a time. For sum or any, the generator is enough: sum(x * x for x in numbers).

Use a list when you need the values several times, the length, or access by index. Use a generator for large or streamed data that you walk through once. The itertools module offers building blocks such as chain, islice and groupby; groupby only groups neighbouring equal elements, so sort first.

## Decorators and context managers

Functions are objects: they can be passed, returned and stored. A closure is an inner function that remembers variables of the surrounding function.

A decorator takes a function and returns a new one, usually to add behaviour before and after it. Writing @timer above a function is the same as function = timer(function). Typical uses are logging, measuring time, caching, access checks and registering routes in web frameworks. Use functools.wraps inside the decorator, otherwise the name and documentation of the original function are lost. A decorator with parameters needs one more level: a function that returns the decorator.

functools.lru_cache is a ready-made decorator that stores results by argument. It suits functions without side effects whose arguments are hashable. On methods it also keeps the objects alive, which can cause a memory leak.

A context manager controls setup and cleanup with the with statement. with open(path) as file closes the file even if an error occurs. A class needs __enter__ and __exit__. A simpler way is contextlib.contextmanager with a generator: the code before yield is the setup, the code after it in a finally block is the cleanup. Database transactions and locks are further examples.

## The GIL, threads, processes and asyncio

The global interpreter lock, or GIL, allows only one thread at a time to execute Python bytecode in the standard CPython build. It simplifies memory management with reference counting. The consequence: threads do not make CPU-heavy pure Python code faster.

While a thread waits for a network or disk, it releases the GIL, so threads help with input and output. Libraries such as NumPy can also release it during large calculations. Newer Python versions offer a separate free-threaded build without the GIL, but the standard build still has it.

For CPU-heavy work use multiprocessing or ProcessPoolExecutor: each process has its own interpreter and its own GIL. The price is start-up time and the copying of data between processes.

asyncio runs many tasks in one thread with an event loop. A coroutine is defined with async def and gives control back at each await while it waits. This is very efficient for thousands of open connections. A blocking call such as time.sleep or a synchronous database driver stops the entire loop, so use asynchronous libraries or asyncio.to_thread.

In short: many slow network calls, asyncio or threads; heavy calculations, processes.

## Memory management and garbage collection

CPython counts the references to each object. When the count drops to zero, the memory is released immediately. References arise through variables, list entries, attributes and function arguments.

Reference counting alone cannot release cycles, for example two objects that refer to each other. An additional garbage collector searches for such groups. It works in generations: new objects are checked more often, because most objects live only briefly.

Memory can still grow if references remain: global lists, caches without a limit, or closures that hold large objects. A weak reference from the weakref module refers to an object without keeping it alive, which suits caches. The tracemalloc module shows where memory was allocated.

del removes a name, not necessarily the object. Small integers and some strings are reused by the interpreter, so comparing them with is may accidentally give True; never rely on it.

By default every object has a dictionary for its attributes. With __slots__, a class fixes its attributes and needs less memory, which is worthwhile with millions of small objects.

## Functions, classes and error handling

*args collects additional positional arguments in a tuple and **kwargs collects keyword arguments in a dictionary. In a call, the same symbols unpack a list or dictionary.

An instance method receives the object as self. A class method receives the class and is often used as an alternative constructor, such as from_json. A static method receives neither and is simply a function inside the class. Special methods such as __init__, __repr__, __eq__ and __len__ connect a class to the language. Anyone who defines __eq__ must also think about __hash__. Dataclasses generate these methods from type annotations.

Names are looked up in the order local, enclosing, global, built-in. To assign to an outer variable, global or nonlocal is needed.

Catch only errors you can handle, and catch them specifically. A bare except also swallows KeyboardInterrupt and hides real bugs. else runs when no error occurred, finally always runs. With raise NewError() from error, the original cause remains visible.

Type hints are not checked at runtime, but tools such as mypy find errors before the program runs, and libraries such as Pydantic use them to validate data. Virtual environments keep the packages of each project separate.
