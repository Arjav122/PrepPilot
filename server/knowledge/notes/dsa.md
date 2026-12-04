# Data structures and algorithms

## Time and space complexity

Big O describes how the work grows when the input grows, ignoring constants and smaller terms. Common classes, from best to worst: O(1) constant, O(log n) such as binary search, O(n) one pass, O(n log n) good comparison sorts, O(n²) comparing all pairs, O(2ⁿ) trying all subsets, O(n!) trying all orders.

To analyse code, count how often the innermost step runs. Loops after each other add up, nested loops multiply. A recursive function costs the number of calls times the work per call. Space complexity counts extra memory, including the recursion stack: a recursion of depth n uses O(n) space even without any array.

Amortised cost is the average over many operations. Appending to a dynamic array is O(1) amortised: most appends are cheap, and an occasional resize copies everything.

In an interview, state time and space for your first idea before improving it, and say whether you mean the worst or the average case. As a rule of thumb, about 10⁸ simple steps run in roughly a second in a compiled language, so n = 10⁵ usually needs O(n log n) or better.

## Arrays and strings: two pointers and sliding window

An array stores elements next to each other, so reading index i is O(1), but inserting or deleting in the middle is O(n) because later elements shift.

Two pointers: use two indexes that move through the data instead of a nested loop. On a sorted array, start at both ends to find a pair with a target sum: if the sum is too small move the left pointer right, if too large move the right pointer left. This is O(n) instead of O(n²). Another form uses a slow and a fast pointer, for example to remove duplicates in place.

Sliding window: for questions about a contiguous subarray or substring, keep a window and grow it on the right. When it breaks the rule, shrink it from the left. Every element enters and leaves the window at most once, so the total is O(n). Example: the longest substring without repeating characters, keeping the characters of the window in a set or map.

Typical signals are the words "contiguous", "subarray", "substring", "pair in a sorted array" and "in place". Shrinking a window for a sum limit works only when the numbers are not negative; otherwise use prefix sums with a hash map.

## Hash maps and sets

A hash map stores key-value pairs. A hash function turns the key into a number that selects a bucket. Insert, lookup and delete are O(1) on average and O(n) in the worst case, when many keys land in the same bucket.

Collisions are handled by chaining, where each bucket holds a list or a small tree, or by open addressing, where the next free slot is used. When the load factor, the number of entries divided by the number of buckets, becomes too high, the table grows and all entries are placed again. Keys must not change while they are in the map, because their hash would change too, and equal keys must have equal hashes.

Use a map to trade memory for speed. The classic example is two sum: while walking through the array, check whether target minus the current number was already seen. This is one O(n) pass with O(n) memory instead of checking all pairs. Other uses are counting frequencies, grouping anagrams by their sorted letters, removing duplicates, and caching results.

A hash map does not keep keys sorted. If you need the smallest key or a range of keys, use a balanced search tree, where operations are O(log n).

## Linked lists, stacks and queues

A linked list stores nodes that point to the next node. Inserting or deleting at a known position is O(1), but reaching the k-th element is O(n), and the nodes are spread in memory, so it is often slower than an array in practice. Common techniques are a dummy head node, which removes special cases at the start, and slow and fast pointers: if the fast pointer moves two steps and meets the slow one, the list has a cycle.

A stack is last in, first out. Uses: matching brackets, undo, depth-first search, and the call stack itself. A monotonic stack keeps its elements in increasing or decreasing order and solves "next greater element" in O(n), because each element is pushed and popped at most once.

A queue is first in, first out. Uses: breadth-first search, task scheduling and buffers between a producer and a consumer. A deque allows adding and removing at both ends in O(1). In Python, use `collections.deque` as a queue, because removing the first element of a list is O(n).

## Trees, binary search trees and heaps

In a binary tree every node has at most two children. Depth-first traversals: preorder visits the node first, inorder visits it between its children, postorder visits it last. Level order uses a queue. All of them are O(n).

A binary search tree keeps smaller keys on the left and larger keys on the right, so an inorder traversal gives sorted order. Search, insert and delete cost O(h), where h is the height. That is O(log n) when the tree is balanced, but O(n) if sorted data is inserted into a plain tree. Self-balancing trees such as AVL and red-black trees keep the height at O(log n). To check whether a tree is a valid search tree, pass down the allowed range; comparing a node only with its direct children is a common mistake.

A heap is a complete binary tree stored in an array where every parent is smaller (min-heap) or larger (max-heap) than its children. Reading the top is O(1), push and pop are O(log n), and building a heap from n items is O(n). Use it for "top k" problems, merging k sorted lists and priority queues. The k largest elements need a min-heap of size k, which takes O(n log k).

## Graphs: BFS, DFS and shortest paths

A graph has vertices and edges, which may be directed and may have weights. An adjacency list uses O(V + E) memory and suits sparse graphs. An adjacency matrix uses O(V²) and answers "is there an edge" in O(1).

Breadth-first search uses a queue and visits vertices by distance, so it finds the shortest path when all edges cost the same. Depth-first search uses recursion or a stack and goes as deep as possible; it suits connected components, cycle detection and topological sorting. Both cost O(V + E). Always mark visited vertices, or a cycle makes the search endless. In a grid, each cell is a vertex and its neighbours are its edges.

For edges with different non-negative weights use Dijkstra's algorithm with a min-heap, about O((V + E) log V). It is wrong with negative edges; Bellman-Ford handles those in O(V · E) and detects negative cycles.

Topological sorting orders tasks so that each one comes after its dependencies. It exists only if a directed graph has no cycle. Union-find answers "are these two connected" almost in O(1) while edges are being added.

## Recursion, backtracking and dynamic programming

A recursive solution needs a base case that stops it and a step that makes the problem smaller. Backtracking explores choices, undoes the last one and tries the next: permutations, subsets, N-Queens. Cut off branches that can no longer succeed.

Dynamic programming applies when a problem has overlapping subproblems, meaning the same smaller problem is solved again and again, and optimal substructure, meaning the best answer is built from best answers to smaller problems. Solve it in steps: define what a state means in one sentence, write the recurrence, set the base cases, choose the order, then reduce memory if possible.

Top-down means recursion plus a cache, called memoisation. Bottom-up fills a table from small to large and avoids deep recursion. Plain recursive Fibonacci takes exponential time, with memoisation it is O(n), and keeping only the last two values needs O(1) space.

Greedy algorithms take the best choice at each step and never go back. They are simpler and faster but correct only if you can argue that the local choice is safe, as in interval scheduling by earliest end time. Coin change with arbitrary coins usually needs dynamic programming, because greedy can fail.

## Sorting and binary search

Merge sort splits the array, sorts both halves and merges them. It is always O(n log n) and stable, but needs O(n) extra memory. Quicksort partitions around a pivot. It is O(n log n) on average and sorts in place, but O(n²) with bad pivots, so the pivot is usually chosen at random. Heapsort is O(n log n) with O(1) extra memory but is not stable. Insertion sort is O(n²) in general but fast for small or nearly sorted input. Counting sort runs in O(n + k) when the values are integers from a small range of size k.

A stable sort keeps equal elements in their original order. This matters when you sort by one field and then by another.

Binary search finds a value in sorted data in O(log n) by halving the search range. Typical bugs are an endless loop because the range does not shrink, and off-by-one errors at the borders. Decide whether the right border is included and stay consistent.

Binary search also works on answers, not only on arrays. If a value works and every larger value works too, search for the smallest one that works, for example the minimum speed needed to finish in time.
