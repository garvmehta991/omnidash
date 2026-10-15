# High-Performance Systems & Low-Latency Architecture Roadmap: ₹30L PIO & ₹80-90L PPO Vault
**Target Firms**: Quadeye, Rubrik, Tower Research, Graviton, NK Securities  
**Role Profiles**: Quantitative Software Developer (QSD / Low-Latency Systems), Core Systems / Distributed Infrastructure Engineer  
**Hardware Environment**: ASUS VivoBook 11th Gen Intel Core i3-1115G4 (Tiger Lake, 2C/4T @ 4.10GHz, AVX-512, VT-x), 8 GB RAM, 256 GB NVMe SSD, Ubuntu 24.04 LTS (Bare-Metal Linux).

---

## Strategic Overview: Why Build Systems on This Laptop?

For elite firms offering **₹30 Lakhs stipend/PIO** and **₹80-90 Lakhs PPO**, standard web development or generic full-stack projects are immediately filtered out. These firms evaluate candidates on two deep technical pillars:

1. **Quadeye / Tower / Graviton / NK Securities (Low-Latency C++)**:
   - Understand hardware cache hierarchy (L1/L2/L3), memory alignment (`alignas(64)`), and false sharing.
   - Lock-free concurrency, memory ordering (`std::memory_order_relaxed` vs `acquire-release` vs `seq_cst`).
   - Zero-allocation runtime architectures, custom memory arenas, and hardware profiling via Linux `perf`.
2. **Rubrik / Nutanix / Databricks (Core Systems & Storage)**:
   - Write-Ahead Logging (WAL) and crash-consistent storage engines.
   - File system internals, POSIX `fsync` semantics, LSM-Trees (Log-Structured Merge-Trees) on NVMe.
   - Distributed consensus protocols (Raft) handling network partitions and split-brain scenarios.

Your secondary laptop is a **dedicated bare-metal x86-64 Linux node with NVMe storage**. We will build the following 5 production-grade systems on it step by step.

---

## The 5 Systems Projects

```
+--------------------------------------------------------------------------------------------------+
|                                    HFT & SYSTEMS ARSENAL                                         |
+--------------------------------------------------------------------------------------------------+
| 1. Ultra-Low-Latency Order Matching Engine (C++20, Lock-Free SPSC, Sub-Microsecond, Linux perf)  |
| 2. Mini-RocksDB: LSM-Tree Storage Engine with WAL on NVMe (C++20, MemTable, SSTables, Bloom)     |
| 3. Distributed Raft Consensus Engine (Multi-Node Cluster with Linux 'ip netns' & 'tc' partition) |
| 4. Asynchronous High-Throughput Gateway (Linux epoll & io_uring with SBE Binary Protocol)       |
| 5. Distributed CP Differential Fuzzer & Stress-Tester Daemon (Parallel C++ Checker Daemon)       |
+--------------------------------------------------------------------------------------------------+
```

---

### Project 1: Ultra-Low-Latency Limit Order Book & Matching Engine (C++20)
*Primary Target: Quadeye, Tower Research, Graviton, NK Securities*

#### Architecture & Design
- **Price-Time Priority (FIFO)** matching algorithm.
- **Data Structure Hierarchy**:
  - `Bids` (Max Heap / Price Ladder array) and `Asks` (Min Heap / Price Ladder array).
  - Fixed-size memory pool allocator for `Order` nodes: zero dynamic heap allocation (`malloc`/`new`) in the critical trading path.
  - Intrusive doubly linked lists for $O(1)$ order cancellation and modification.
- **Inter-Thread Communication**:
  - Lock-Free Single-Producer Single-Consumer (SPSC) Ring Buffer utilizing atomic read/write pointers and cacheline padding (`alignas(64)` / `std::hardware_destructive_interference_size`) to completely eliminate false sharing between matching and ingestion threads.
- **Profiling & Hardware Optimization**:
  - Profiled with `perf stat -e L1-dcache-load-misses,branch-misses,instructions,cycles`.
  - Optimization via branch prediction hints (`[[likely]]` / `[[unlikely]]`), SIMD vectorization where applicable, and flat array-based price levels.

#### Implementation Phases
1. **Phase 1: Pure Core Engine**: Implement `Order`, `LimitLevel`, and `OrderBook` using pre-allocated flat arrays. Target matching latency $< 250\text{ ns}$ per order.
2. **Phase 2: Lock-Free SPSC Ring Buffer**: Implement the circular queue with atomic acquire-release semantics for thread decoupling.
3. **Phase 3: Hardware Profiling**: Use Linux `perf` and Google Benchmark on this machine to measure and minimize cache misses.

#### Interview Talking Points & Traps
- *Trap*: "Why not use `std::map<double, std::list<Order>>`?"  
  *Answer*: `std::map` is a red-black tree with node-based pointer chasing causing L1/L2 cache misses on every lookup. Floating-point prices introduce rounding hazards; use fixed-point integer ticks (`uint64_t`).
- *Talking Point*: How you avoided false sharing on Intel Tiger Lake by aligning ring buffer write and read indices to separate 64-byte cache lines.

---

### Project 2: LSM-Tree Key-Value Storage Engine (C++20)
*Primary Target: Rubrik, Nutanix, Databricks*

#### Architecture & Design
- **MemTable**: In-memory concurrent SkipList or Red-Black Tree buffering incoming writes.
- **Write-Ahead Log (WAL)**: Append-only log on the NVMe SSD (`/dev/nvme0n1p2`) ensuring zero data loss on sudden power loss or process kill (`kill -9`).
- **SSTables (Sorted String Tables)**: Immutable disk files containing:
  - Block-based key-value pairs sorted lexicographically.
  - Sparse Index in file footer for fast binary search.
  - Counting Bloom Filter to skip disk reads for non-existent keys ($< 1\%$ false positive rate).
- **Multi-Level Compaction**: Background worker thread merging Level-$L$ SSTables into Level-$(L+1)$ to bound read amplification and reclaim deleted space (tombstones).

#### Implementation Phases
1. **Phase 1: MemTable + Append-Only WAL**: Basic `put(k, v)` and `get(k)` with crash recovery.
2. **Phase 2: SSTable Serialization & Bloom Filter**: Serialize memory tables to disk on freeze, add MurmurHash3 / XXHash Bloom filters.
3. **Phase 3: Compaction & NVMe Benchmarking**: Implement Size-Tiered or Leveled compaction, benchmark IOPS with `fio` vs your engine.

#### Interview Talking Points & Traps
- *Trap*: "What happens to deletes in an LSM-tree?"  
  *Answer*: Deletions are appended as 'Tombstone' markers. They cannot be immediately pruned because older SSTable levels still contain previous versions of the key. Compaction is responsible for final garbage collection.
- *Talking Point*: Quantifying write amplification vs read amplification and configuring POSIX `fdatasync()` vs `fsync()` on Linux NVMe.

---

### Project 3: Distributed Raft Consensus Cluster (Linux Netns)
*Primary Target: Rubrik, Distributed Systems & Cloud Infra*

#### Architecture & Design
- Implementation of the full Raft Consensus Algorithm:
  - **Leader Election**: Randomized heartbeat election timeouts ($150\text{ms} - 300\text{ms}$) to prevent split votes.
  - **Log Replication**: Two-phase commit replication with commit index and leader match indices.
  - **Safety Invariants**: Election safety, leader append-only, log matching, and state machine safety.
- **Network Simulation on This Laptop**:
  - Instead of running on separate physical machines, use **Linux Network Namespaces (`ip netns`)** and **virtual ethernet pairs (`veth`)**.
  - Inject simulated packet drops, network partitions, and latency jitter using Linux `tc` (Traffic Control with `netem` qdisc).
  - Demonstrate a 5-node cluster surviving a 2-node partition and re-syncing logs upon partition healing.

#### Implementation Phases
1. **Phase 1: State Machine & RPC Protocol**: gRPC or raw TCP RPC serialization for `RequestVote` and `AppendEntries`.
2. **Phase 2: Election & Replication Core**: Implement Raft finite state machine (Follower, Candidate, Leader).
3. **Phase 3: Automated Partition Chaos Tests**: Bash/Python orchestrator bringing `veth` interfaces up/down to prove log consistency.

---

### Project 4: High-Throughput Linux Asynchronous Gateway (`epoll` & `io_uring`)
*Primary Target: HFT Connectivity & Distributed Networking*

#### Architecture & Design
- Compare non-blocking `epoll` (edge-triggered `EPOLLET`) against modern Linux kernel `io_uring` for submission/completion ring buffer processing.
- Zero-copy buffer ring, avoiding kernel-to-userspace memory copies with `SPLICE` or fixed buffer registrations.
- High-speed binary protocol encoder/decoder (Simple Binary Encoding - SBE).
- Benchmark throughput (messages/sec) and $p99$ tail latency under 50,000 concurrent client connections using `wrk` and synthetic traffic generators.

---

### Project 5: Automated CP Differential Fuzzer & Stress-Tester Daemon
*Primary Target: Personal Competitive Programming Weapon & Tooling*

#### Architecture & Design
- Always-on background daemon running on the secondary laptop.
- Takes a problem folder with:
  - `solution.cpp` (Optimal solution, e.g. $O(N \log N)$ or advanced DP)
  - `brute.cpp` (Guaranteed correct $O(N^2)$ / $O(2^N)$ generator)
  - `gen.py` (Randomized graph / tree / array generator with edge cases: empty, single element, duplicates, maximum bounds)
- Runs automated multi-threaded parallel execution across the 4 CPU threads.
- Immediately isolates minimal counterexamples when `diff(solution, brute) != 0` and sends a notification/dashboard alert.

---

## Machine Build Setup & Compiler Flags

For maximum performance on this Tiger Lake Intel Core i3:
```bash
# Recommended C++20 release flags targeting this specific CPU microarchitecture
g++ -O3 -std=c++20 -march=tigerlake -mtune=tigerlake -mavx512f -mavx512dq -mavx512bw \
    -pthread -Wall -Wextra -Wpedantic -DNDEBUG main.cpp -o engine

# Hardware profiling command
perf stat -d ./engine
```

---

## Target Milestones Leading to Day-1 (August 1, 2027)

- **Autumn 2026 (Now - Dec 2026)**:
  - Project 1: Ultra-Low-Latency Order Matching Engine (Core + SPSC Queue + Profiling).
  - Daily CP streak: Push Codeforces rating towards 1800-1900+ (Candidate Master track).
  - Daily Probability: Master all 12 classic quant interview puzzle patterns.
- **Spring 2027 (Jan 2027 - April 2027)**:
  - Project 2: LSM-Tree Storage Engine with WAL on NVMe.
  - Project 3: Raft Consensus Cluster with `ip netns` chaos testing.
  - Deep OS concepts: Linux page tables, virtual memory layout, atomic memory ordering.
- **Summer 2027 (May 2027 - July 2027)**:
  - Project 4 or Project 5 polish + resume integration.
  - Mock interview rounds: Low-latency systems design, live C++ debugging, and speed math.
  - **Day-1 Execution (August 1, 2027)**: Convert ₹30L PIO $\rightarrow$ secure ₹80-90L PPO.
