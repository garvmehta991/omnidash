# 60-Day OS & Low-Level C++ Core Concepts Curriculum
**Focus Area**: Operating System Internals, Concurrency, Virtual Memory, and Low-Level C++ Architecture  
**Hardware Environment**: Bare-Metal Linux (Ubuntu 24.04 LTS, Intel Core i3 Tiger Lake AVX-512)

---

## 1. The Core Philosophy: What Does "Understanding an OS / C++ Concept" Mean?

In Tier-1 systems and quant interviews, interviewers **never** ask elementary syntax questions (e.g., *"how do you declare a vector"* or *"what is an interface"*).

Instead, they test your mental model of **how code executes on physical silicon and interacts with the Linux kernel**:
1. **The Cost of Abstractions**: What exact assembly instructions, CPU cache stalls, or memory fences does a language feature produce?
2. **The Memory Hierarchy**: How data moves from NVMe $\rightarrow$ RAM $\rightarrow$ L3 Cache $\rightarrow$ L2 Cache $\rightarrow$ L1 Cache $\rightarrow$ Registers.
3. **Kernel Boundaries**: When does an operation require an expensive context switch or system call (`syscall`), and how do high-performance systems avoid it?

---

## 2. The 4 Canonical Resources (The Systems Canon)

Follow these four books exclusively; do not waste time on random tutorials:

1. **Operating Systems: Three Easy Pieces (OSTEP)** — *Remzi & Andrea Arpaci-Dusseau* (Free at [ostep.org](https://pages.cs.wisc.edu/~remzi/OSTEP/))
   - *Crucial Chapters*: Virtualization (Chapters 13–24 on Address Translation, Paging, and TLBs); Concurrency (Chapters 26–32 on Locks, Condition Variables, Semaphores, and Concurrency Bugs).
2. **Computer Systems: A Programmer's Perspective (CS:APP)** — *Randal Bryant & David O'Hallaron*
   - *Crucial Chapters*: Chapter 6 (The Memory Hierarchy & Locality); Chapter 9 (Virtual Memory & Dynamic Storage Allocation); Chapter 3 (Machine-Level Representation of Programs).
3. **Effective Modern C++** — *Scott Meyers*
   - *Crucial Items*: Items 23–30 on Rvalue references, Move Semantics, and Perfect Forwarding; Items 18–22 on Smart Pointers and Custom Deleters; Items 35–40 on Concurrency and `std::atomic`.
4. **What Every Programmer Should Know About Memory** — *Ulrich Drepper (Red Hat Lead Architect)*
   - Explains CPU cache line structure (64 bytes), associative sets, cache coherence protocols (MESI/MOESI), false sharing, and NUMA.

---

## 3. The 60-Day Day-by-Day Syllabus

### Pillar 1: Modern C++ Object Model & Memory Layout (Days 1–10)
- **Day 1: Struct Padding & Memory Alignment**
  - *Concept*: CPU memory bus reads in 4 or 8-byte aligned words. Padding bytes are inserted to prevent unaligned access penalties.
  - *Experiment*: `sizeof(struct { char a; int b; char c; })` = 12 bytes vs `sizeof(struct { int b; char a; char c; })` = 8 bytes.
- **Day 2: The Virtual Method Table (vtable) Anatomy**
  - *Concept*: How dynamic dispatch works. The hidden 8-byte `_vptr` pointing to class type info and function pointers.
  - *Interview Trap*: Why `sizeof(EmptyClass)` is 1 byte, but `sizeof(EmptyWithVirtual)` is 8 bytes on x86-64.
- **Day 3: Destructors & Virtual Destructor Traps**
  - *Concept*: Deleting a derived object through a base pointer without `virtual ~Base()` produces undefined behavior (resource leakage, sliced destruction).
- **Day 4: Multiple Inheritance & Pointer Offsetting**
  - *Concept*: In `class C : public A, public B`, converting `C*` to `B*` adds an integer offset to the raw pointer address.
- **Day 5: Run-Time Type Information (RTTI) & `dynamic_cast` Cost**
  - *Concept*: `dynamic_cast` walks the class inheritance DAG at runtime, causing multiple pointer dereferences and cache misses. Why HFT systems disable RTTI (`-fno-rtti`).
- **Day 6: Object Slicing & Value Semantics**
  - *Concept*: Passing a derived object by value to a function expecting `Base` truncates derived member variables.
- **Day 7: Allocation on Stack vs Heap vs Memory Pool**
  - *Concept*: Stack allocation is a single CPU register increment (`sub rsp, N`). Heap allocation (`malloc`) enters kernel/glibc free-list locks.
- **Day 8: Placement `new` & Explicit Destructor Invocations**
  - *Concept*: Constructing an object at a pre-allocated memory buffer: `new (ptr) MyClass(args);` and manual destruction: `ptr->~MyClass();`. Zero allocation in critical paths.
- **Day 9: Copy Elision & Return Value Optimization (RVO / NRVO)**
  - *Concept*: C++17 guaranteed copy elision constructs return values directly in the caller's stack frame.
- **Day 10: Custom Allocators & Arena Allocation**
  - *Concept*: Writing a custom bump allocator (`Arena`) with $O(1)$ allocation and bulk deallocation.

---

### Pillar 2: Low-Level Concurrency & Atomic Memory Ordering (Days 11–20)
- **Day 11: Hardware Race Conditions vs Data Races**
  - *Concept*: A data race is UB in C++ memory model. Mutexes vs lock-free atomics.
- **Day 12: `std::atomic<T>` & Lock-Free Guarantees**
  - *Concept*: Testing `is_lock_free()` vs hardware CPU primitives (`LOCK CMPXCHG` on x86).
- **Day 13: Sequential Consistency (`memory_order_seq_cst`)**
  - *Concept*: The default atomic order. Guarantees a globally consistent total order across all CPU cores, but incurs hardware bus lock overhead.
- **Day 14: Acquire-Release Semantics (`memory_order_acquire` / `release`)**
  - *Concept*: Establishes a synchronized-with relationship between two threads without enforcing a total order on independent variables.
  - *Pattern*: `store(val, memory_order_release)` in producer, `load(memory_order_acquire)` in consumer.
- **Day 15: Relaxed Ordering (`memory_order_relaxed`)**
  - *Concept*: Guarantees atomicity of the single operation only; provides zero synchronization or ordering relative to other memory operations. Used for monotonic counters.
- **Day 16: CPU Memory Fences & Reordering**
  - *Concept*: Compilers and out-of-order CPUs reorder instructions. Hardware fences (`mfence`, `lfence`, `sfence`) prevent store-load reordering.
- **Day 17: Lock-Free Single-Producer Single-Consumer (SPSC) Ring Buffer**
  - *Concept*: Implementing a circular queue using atomic head and tail pointers with acquire-release semantics.
- **Day 18: False Sharing & Cache-Line Alignment (`alignas(64)`)**
  - *Concept*: Two threads modifying adjacent variables on the same 64-byte cache line cause the CPU cache coherence protocol (MESI) to bounce the cache line back and forth.
- **Day 19: Compare-And-Swap (CAS) Loops & The ABA Problem**
  - *Concept*: `compare_exchange_weak` vs `strong`. Why pointer tags / generation counters prevent ABA bugs in lock-free stacks.
- **Day 20: Futexes & Linux Kernel Locking Under the Hood**
  - *Concept*: Fast Userspace Mutex (`sys_futex`). Fast path executes purely in userspace with atomic CAS; slow path falls back to kernel sleep.

---

### Pillar 3: CPU Microarchitecture & Hardware Cache Locality (Days 21–30)
- **Day 21: CPU Cache Hierarchy (L1, L2, L3) & Latency Numbers**
  - *Latency Table*: L1 Cache (~1 ns), L2 Cache (~3–4 ns), L3 Cache (~10–12 ns), Main Memory RAM (~60–80 ns).
- **Day 22: Spatial Locality vs Temporal Locality**
  - *Concept*: Row-major array traversal (`matrix[i][j]`) vs column-major (`matrix[j][i]`). Demonstrating 10x performance difference with `perf stat`.
- **Day 23: Data Structure Memory Layout: `std::vector` vs `std::list`**
  - *Concept*: Why iterating through `std::vector` beats `std::list` by 20x even for insertions, due to continuous memory prefetching.
- **Day 24: Branch Prediction & Branchless Programming**
  - *Concept*: CPU pipeline stalls on branch mispredictions (~15–20 wasted cycles). Using arithmetic tricks and ternary expressions to eliminate branches.
- **Day 25: C++20 Branch Prediction Attributes (`[[likely]]` / `[[unlikely]]`)**
  - *Concept*: Guiding the compiler to place the cold error-handling path out-of-line to keep the instruction cache (I-cache) dense.
- **Day 26: SIMD Vectorization & AVX-512 on Intel Tiger Lake**
  - *Concept*: Single Instruction Multiple Data. Processing 16 floats or 8 doubles in a single CPU cycle using 512-bit ZMM registers.
- **Day 27: Cache Coherence Protocols (MESI & MOESI)**
  - *Concept*: States of a cache line: Modified, Exclusive, Shared, Invalid. How cache bus snooping works.
- **Day 28: Non-Temporal Memory Stores (`_mm_stream_si64`)**
  - *Concept*: Writing directly to RAM bypassing CPU cache when data will not be read again soon (avoids cache pollution).
- **Day 29: Memory Bandwidth vs Memory Latency**
  - *Concept*: Little's Law applied to CPU memory controllers and memory parallelism (Outstanding Memory Requests).
- **Day 30: Profiling with Linux `perf`**
  - *Command*: `perf stat -e L1-dcache-load-misses,branch-misses,cycles,instructions ./binary`.

---

### Pillar 4: Virtual Memory & Linux MMU (Days 31–40)
- **Day 31: Virtual to Physical Address Translation**
  - *Concept*: Why programs see an isolated 48-bit virtual address space.
- **Day 32: 4-Level Page Tables on x86-64**
  - *Concept*: PGD $\rightarrow$ P4D $\rightarrow$ PUD $\rightarrow$ PMD $\rightarrow$ PTE. Calculating 9 bits per level + 12-bit page offset (4KB page).
- **Day 33: Translation Lookaside Buffer (TLB) & TLB Shootdowns**
  - *Concept*: Hardware cache of page table translations. Inter-Processor Interrupts (IPI) required to invalidate remote core TLBs.
- **Day 34: Huge Pages (2 MB & 1 GB) in Low-Latency Systems**
  - *Concept*: Covering 2MB in a single TLB entry instead of 512 separate 4KB entries, eliminating TLB thrashing in trading books.
- **Day 35: Page Fault Mechanics (Minor vs Major)**
  - *Concept*: Minor page fault (page in RAM, just mapping page table); Major page fault (requires reading block from SSD).
- **Day 36: Demand Paging & Overcommit**
  - *Concept*: Why `malloc(10 GB)` succeeds on an 8 GB machine: physical memory is only assigned when pages are first written.
- **Day 37: Copy-on-Write (COW) Mechanics in `fork()`**
  - *Concept*: `fork()` duplicates page table entries with read-only permission; writes trigger page faults that duplicate the individual page.
- **Day 38: Memory Mapping (`mmap`) vs Traditional File I/O**
  - *Concept*: Mapping disk files directly into user virtual address space, eliminating `read()` buffer copy overhead.
- **Day 39: Memory Locking with `mlockall()`**
  - *Concept*: Pinning process memory in physical RAM to guarantee that pages are never swapped out to disk swap space.
- **Day 40: Process Memory Layout (Segments)**
  - *Concept*: Text (Code), Data, BSS, Heap (grows upwards), Memory Mapping Segment, Stack (grows downwards).

---

### Pillar 5: Linux Kernel, High-Throughput I/O & Networking (Days 41–50)
- **Day 41: System Calls & User-to-Kernel Transitions**
  - *Concept*: Cost of `syscall` instruction, register saving, and kernel stack switching (~50–100 ns).
- **Day 42: Linux `epoll` Internals**
  - *Concept*: Why `epoll` is $O(1)$: Kernel uses an in-memory Red-Black tree for monitored FDs and a ready-list linked list for active events.
- **Day 43: `epoll` Edge-Triggered (`EPOLLET`) vs Level-Triggered**
  - *Concept*: Edge-triggered notifies only on state transitions; requires non-blocking sockets and reading until `EAGAIN`/`EWOULDBLOCK`.
- **Day 44: Modern Linux `io_uring`**
  - *Concept*: Lock-free Submission Queue (SQ) and Completion Queue (CQ) ring buffers shared between kernel and userspace, enabling zero-syscall I/O.
- **Day 45: Zero-Copy Networking: `splice()` & `sendfile()`**
  - *Concept*: Transferring data directly between file descriptors via kernel pipes without copying to userspace memory buffers.
- **Day 46: TCP Socket Buffers (`SO_RCVBUF` / `SO_SNDBUF`)**
  - *Concept*: Tuning network buffer sizes to match the Bandwidth-Delay Product (BDP).
- **Day 47: TCP Low-Latency Flags (`TCP_NODELAY` & `TCP_QUICKACK`)**
  - *Concept*: Disabling Nagle's algorithm (`TCP_NODELAY`) to prevent 40 ms packet buffering delays on small trading orders.
- **Day 48: CPU Pinning & Core Isolation (`pthread_setaffinity_np`)**
  - *Concept*: Pinning latency-critical threads to dedicated CPU cores to eliminate OS scheduler migrations and preserve L1/L2 cache warmth.
- **Day 49: Context Switches (Voluntary vs Involuntary)**
  - *Concept*: Monitoring with `pidstat -w`. Cost of saving hardware registers and flushing CPU pipelines.
- **Day 50: Signals & Signal Safety**
  - *Concept*: Why you can only call async-signal-safe functions (e.g. `write`, not `printf` or `malloc`) inside signal handlers.

---

### Pillar 6: Move Semantics, Resource Management & Lifetime (Days 51–60)
- **Day 51: Value Categories: lvalue, prvalue, xvalue**
  - *Concept*: The C++ taxonomy of expressions: identity vs movable.
- **Day 52: `std::move` Deconstructed**
  - *Concept*: `std::move` generates 0 CPU instructions; it is merely an unconditional static cast to an rvalue reference (`static_cast<T&&>(var)`).
- **Day 53: Forwarding References & Universal Reference Collapsing**
  - *Concept*: `T&&` in a template deduction context. Reference collapsing rules: `& + & = &`, `& + && = &`, `&& + && = &&`.
- **Day 54: `std::forward` & Perfect Forwarding**
  - *Concept*: Preserving the original value category (lvalue or rvalue) when forwarding arguments through wrapper functions.
- **Day 55: Smart Pointer Internals: `std::unique_ptr` vs `std::shared_ptr`**
  - *Concept*: `unique_ptr` has zero overhead (same size as raw pointer). `shared_ptr` requires a dynamically allocated 16-byte control block with two atomic counters.
- **Day 56: Resource Acquisition Is Initialization (RAII)**
  - *Concept*: Deterministic resource management tied to stack frame unwind; exception-safe file handles and mutex guards.
- **Day 57: Type Erasure Mechanics (`std::function` vs Templates)**
  - *Concept*: Why `std::function` uses heap allocation and indirect function calls; when to use templated lambdas for zero-cost inlining.
- **Day 58: Rule of Zero, Three, and Five**
  - *Concept*: Destructor, Copy Constructor, Copy Assignment, Move Constructor, Move Assignment.
- **Day 59: `constexpr` & Compile-Time Computation**
  - *Concept*: Shifting computations, lookup tables, and validations from runtime to compile-time.
- **Day 60: Real-Time Interview Traps Comprehensive Drill**
  - *Review*: Rapid-fire mock defenses across all 6 pillars.

---

## 4. Top 5 Classic HFT Interview Trap Questions & Model Answers

### Q1: "Why not use `std::map<double, Order>` for an Order Book?"
- **The Trap Answer**: "Because `std::map` is ordered and handles search in $O(\log N)$."
- **The Senior/HFT Defense**:
  1. `std::map` is a node-based Red-Black tree. Each node is dynamically allocated on the heap, scattering memory across RAM and causing L1/L2 CPU cache misses on every traversal.
  2. `double` is vulnerable to IEEE 754 floating-point rounding errors (e.g. `0.1 + 0.2 != 0.3`). In trading engines, prices must be fixed-point integer ticks (`uint64_t`).
  3. The optimal design uses flat contiguous arrays indexed by price tick or an intrusive doubly linked list with pre-allocated memory pool chunks.

### Q2: "What happens when two threads increment independent variables on the same 64-byte boundary?"
- **The Defense**:
  - This is **False Sharing**. Although the program logic is correct and threads touch different variables, the CPU cache controller manages memory in 64-byte cache lines.
  - When Thread 1 writes, it sends an invalidation signal across the bus, invalidating the entire cache line in Thread 2's L1 cache. Thread 2 stalls waiting to reload from L3/RAM.
  - Solution: Separate the variables with `alignas(64)` or `std::hardware_destructive_interference_size`.

### Q3: "Does `std::move` move anything?"
- **The Defense**:
  - No. `std::move` produces zero machine code instructions at runtime. It is a compile-time static cast converting an expression into an rvalue reference (`T&&`), which enables the compiler to select the move constructor or move assignment operator instead of the copy constructor.

### Q4: "Why does `fork()` not immediately double RAM usage?"
- **The Defense**:
  - Linux uses **Copy-on-Write (COW)**. `fork()` duplicates the process's page tables and marks all pages as read-only. Both parent and child read the same physical memory pages. Physical RAM is only duplicated when either process writes to a page, triggering a minor page fault where the kernel allocates a new physical frame.

### Q5: "What is the difference between `memory_order_relaxed` and `memory_order_seq_cst`?"
- **The Defense**:
  - `memory_order_relaxed` guarantees only that the atomic operation itself is atomic; it provides no ordering guarantees relative to other memory accesses. Compilers and CPUs can reorder it freely.
  - `memory_order_seq_cst` enforces a single globally consistent total order visible across all CPU cores, requiring hardware memory barrier instructions (`LOCK` prefix or `mfence` on x86).
