// --- Typing Engine ---
(function () {
    const escapeHtml = window.escapeHtml || (s => (s == null ? '' : String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))));
    const TYPE_STORAGE_V2 = 'garv_arena_type_v2';

    let typeStats = {
      bestWpm: 0,
      totalWpmSum: 0,
      runs: 0,
      totalCorrectKeys: 0,
      totalKeysTyped: 0,
      snippetPbs: {}, // { [snippetId]: wpm }
      completedIds: [],
      lastSnippetId: ''
    };

    function mergeTypingStats(remote) {
      if (!remote || typeof remote !== 'object') return;
      const mergedPbs = Object.assign({}, remote.snippetPbs || {}, typeStats.snippetPbs || {});
      for (const [k, v] of Object.entries(remote.snippetPbs || {})) {
        if ((v || 0) > (mergedPbs[k] || 0)) mergedPbs[k] = v;
      }
      const mergedCompleted = Array.from(new Set([
        ...(Array.isArray(remote.completedIds) ? remote.completedIds : []),
        ...(Array.isArray(typeStats.completedIds) ? typeStats.completedIds : [])
      ]));
      const remoteHasMoreRuns = (remote.runs || 0) > (typeStats.runs || 0);
      typeStats = {
        bestWpm: Math.max(typeStats.bestWpm || 0, remote.bestWpm || 0),
        totalWpmSum: remoteHasMoreRuns ? (remote.totalWpmSum || 0) : Math.max(typeStats.totalWpmSum || 0, remote.totalWpmSum || 0),
        runs: Math.max(typeStats.runs || 0, remote.runs || 0),
        totalCorrectKeys: remoteHasMoreRuns ? (remote.totalCorrectKeys || 0) : Math.max(typeStats.totalCorrectKeys || 0, remote.totalCorrectKeys || 0),
        totalKeysTyped: remoteHasMoreRuns ? (remote.totalKeysTyped || 0) : Math.max(typeStats.totalKeysTyped || 0, remote.totalKeysTyped || 0),
        snippetPbs: mergedPbs,
        completedIds: mergedCompleted,
        lastSnippetId: typeStats.lastSnippetId || remote.lastSnippetId || ''
      };
      try {
        if (window.storage) window.storage.set(TYPE_STORAGE_V2, typeStats);
        else localStorage.setItem(TYPE_STORAGE_V2, JSON.stringify(typeStats));
      } catch (e) {}
    }

    function loadTypingStorage() {
      try {
        const parsed = window.storage ? window.storage.get(TYPE_STORAGE_V2) : JSON.parse(localStorage.getItem(TYPE_STORAGE_V2) || 'null');
        if (parsed) {
          typeStats = Object.assign({
            bestWpm: 0,
            totalWpmSum: 0,
            runs: 0,
            totalCorrectKeys: 0,
            totalKeysTyped: 0,
            snippetPbs: {},
            completedIds: [],
            lastSnippetId: ''
          }, parsed);
          if (!Array.isArray(typeStats.completedIds)) typeStats.completedIds = [];
        }
      } catch (e) {}
      renderTypingProfileStats();
    }

    function saveTypingStorage() {
      try {
        if (window.storage) window.storage.set(TYPE_STORAGE_V2, typeStats);
        else localStorage.setItem(TYPE_STORAGE_V2, JSON.stringify(typeStats));
      } catch (e) {}
      fetch('/api/v1/typing/stats', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(typeStats)
      }).catch(() => {});
    }

    function setTileEmptyState(el, isEmpty, tooltip) {
      if (!el) return;
      el.classList.toggle('is-empty', !!isEmpty);
      const box = el.closest('.arena-stat-box');
      if (box) {
        box.classList.toggle('is-empty-box', !!isEmpty);
        if (isEmpty && tooltip) {
          box.setAttribute('title', tooltip);
        } else {
          box.removeAttribute('title');
        }
      }
    }



    function renderTypingProfileStats() {
      const topWpm = document.getElementById('typeTopWpmVal');
      const avgWpm = document.getElementById('typeAvgWpmVal');
      const overallAcc = document.getElementById('typeOverallAccVal');
      const runs = document.getElementById('typeRunsVal');

      const hasTopWpm = typeStats.bestWpm > 0;
      if (topWpm) topWpm.textContent = hasTopWpm ? `${typeStats.bestWpm} WPM` : '-- WPM';
      setTileEmptyState(topWpm, !hasTopWpm, 'Not tested yet — complete an algorithm snippet to calibrate top speed');

      if (runs) runs.textContent = typeStats.runs;
      setTileEmptyState(runs, typeStats.runs <= 0, 'No snippets completed yet — select an algorithm to begin');

      if (typeStats.runs > 0) {
        const avg = Math.round(typeStats.totalWpmSum / typeStats.runs);
        if (avgWpm) avgWpm.textContent = `${avg} WPM`;
        setTileEmptyState(avgWpm, false);
      } else {
        if (avgWpm) avgWpm.textContent = '-- WPM';
        setTileEmptyState(avgWpm, true, 'Not tested yet — velocity requires completed runs');
      }

      if (typeStats.totalKeysTyped > 0) {
        const acc = Math.round((typeStats.totalCorrectKeys / typeStats.totalKeysTyped) * 100);
        if (overallAcc) overallAcc.textContent = `${acc}%`;
        setTileEmptyState(overallAcc, false);
      } else {
        if (overallAcc) overallAcc.textContent = '--%';
        setTileEmptyState(overallAcc, true, 'Not tested yet — keystroke accuracy calculates on input');
      }
    }

    // Comprehensive CP-Algorithms C++ Practice Library
    const cpAlgorithmsLibrary = [
      // Algebra & Number Theory
      {
        id: 'binpow',
        category: 'algebra',
        title: 'Binary Exponentiation (binpow)',
        categoryLabel: 'Algebra',
        code: `long long binpow(long long a, long long b, long long m) {\n  a %= m;\n  long long res = 1;\n  while (b > 0) {\n    if (b & 1) res = (res * a) % m;\n    a = (a * a) % m;\n    b >>= 1;\n  }\n  return res;\n}`
      },
      {
        id: 'extgcd',
        category: 'algebra',
        title: 'Extended Euclidean Algorithm',
        categoryLabel: 'Algebra',
        code: `long long extgcd(long long a, long long b, long long &x, long long &y) {\n  if (b == 0) {\n    x = 1;\n    y = 0;\n    return a;\n  }\n  long long x1, y1;\n  long long d = extgcd(b, a % b, x1, y1);\n  x = y1;\n  y = x1 - y1 * (a / b);\n  return d;\n}`
      },
      {
        id: 'linear_sieve',
        category: 'algebra',
        title: 'Linear Sieve (Smallest Prime Factor)',
        categoryLabel: 'Algebra',
        code: `vector<int> lp(N + 1, 0), primes;\nfor (int i = 2; i <= N; ++i) {\n  if (lp[i] == 0) {\n    lp[i] = i;\n    primes.push_back(i);\n  }\n  for (int p : primes) {\n    if (p > lp[i] || i * p > N) break;\n    lp[i * p] = p;\n  }\n}`
      },
      {
        id: 'mod_inverse',
        category: 'algebra',
        title: 'Modular Inverse (Linear Range)',
        categoryLabel: 'Algebra',
        code: `vector<long long> inv(n + 1, 1);\nfor (int i = 2; i <= n; ++i) {\n  inv[i] = (m - (m / i) * inv[m % i] % m) % m;\n}`
      },
      {
        id: 'matrix_exp',
        category: 'algebra',
        title: 'Matrix Multiplication & Exponentiation',
        categoryLabel: 'Algebra',
        code: `struct Matrix {\n  vector<vector<long long>> mat;\n  Matrix(int n, int m) : mat(n, vector<long long>(m, 0)) {}\n  static Matrix identity(int n) {\n    Matrix res(n, n);\n    for (int i = 0; i < n; i++) res.mat[i][i] = 1;\n    return res;\n  }\n};`
      },

      // Data Structures
      {
        id: 'dsu',
        category: 'data_structures',
        title: 'Disjoint Set Union (DSU with Rank)',
        categoryLabel: 'Data Structures',
        code: `struct DSU {\n  vector<int> parent, rnk;\n  DSU(int n) : parent(n + 1), rnk(n + 1, 0) {\n    iota(parent.begin(), parent.end(), 0);\n  }\n  int find(int i) {\n    return parent[i] == i ? i : parent[i] = find(parent[i]);\n  }\n  bool unite(int i, int j) {\n    int root_i = find(i), root_j = find(j);\n    if (root_i == root_j) return false;\n    if (rnk[root_i] < rnk[root_j]) swap(root_i, root_j);\n    parent[root_j] = root_i;\n    if (rnk[root_i] == rnk[root_j]) rnk[root_i]++;\n    return true;\n  }\n};`
      },
      {
        id: 'fenwick',
        category: 'data_structures',
        title: 'Fenwick Tree (Binary Indexed Tree)',
        categoryLabel: 'Data Structures',
        code: `struct FenwickTree {\n  int n;\n  vector<long long> tree;\n  FenwickTree(int n) : n(n), tree(n + 1, 0) {}\n  void add(int idx, long long delta) {\n    for (; idx <= n; idx += idx & -idx) tree[idx] += delta;\n  }\n  long long query(int idx) {\n    long long sum = 0;\n    for (; idx > 0; idx -= idx & -idx) sum += tree[idx];\n    return sum;\n  }\n};`
      },
      {
        id: 'sparse_table',
        category: 'data_structures',
        title: 'Sparse Table (Static RMQ)',
        categoryLabel: 'Data Structures',
        code: `vector<vector<int>> st(K + 1, vector<int>(N));\ncopy(a.begin(), a.end(), st[0].begin());\nfor (int i = 1; i <= K; i++) {\n  for (int j = 0; j + (1 << i) <= N; j++) {\n    st[i][j] = min(st[i - 1][j], st[i - 1][j + (1 << (i - 1))]);\n  }\n}\nint query(int L, int R) {\n  int i = 31 - __builtin_clz(R - L + 1);\n  return min(st[i][L], st[i][R - (1 << i) + 1]);\n}`
      },
      {
        id: 'segment_tree',
        category: 'data_structures',
        title: 'Segment Tree (Point Update, Range Sum)',
        categoryLabel: 'Data Structures',
        code: `void build(int node, int start, int end) {\n  if (start == end) {\n    tree[node] = a[start];\n    return;\n  }\n  int mid = start + (end - start) / 2;\n  build(2 * node, start, mid);\n  build(2 * node + 1, mid + 1, end);\n  tree[node] = tree[2 * node] + tree[2 * node + 1];\n}`
      },
      {
        id: 'min_stack',
        category: 'data_structures',
        title: 'Minimum Stack (O(1) GetMin)',
        categoryLabel: 'Data Structures',
        code: `struct MinStack {\n  stack<pair<int, int>> st;\n  void push(int x) {\n    int cur_min = st.empty() ? x : min(x, st.top().second);\n    st.push({x, cur_min});\n  }\n  void pop() { st.pop(); }\n  int top() { return st.top().first; }\n  int get_min() { return st.top().second; }\n};`
      },

      // Graph Algorithms
      {
        id: 'dijkstra',
        category: 'graphs',
        title: 'Dijkstra\'s Shortest Path',
        categoryLabel: 'Graphs',
        code: `vector<long long> dist(n + 1, INF);\npriority_queue<pair<long long, int>, vector<pair<long long, int>>, greater<>> pq;\ndist[src] = 0;\npq.push({0, src});\nwhile (!pq.empty()) {\n  auto [d, u] = pq.top();\n  pq.pop();\n  if (d > dist[u]) continue;\n  for (auto [v, w] : adj[u]) {\n    if (dist[u] + w < dist[v]) {\n      dist[v] = dist[u] + w;\n      pq.push({dist[v], v});\n    }\n  }\n}`
      },
      {
        id: 'bfs01',
        category: 'graphs',
        title: '0-1 Breadth-First Search (Deque)',
        categoryLabel: 'Graphs',
        code: `vector<int> dist(n + 1, INF);\ndeque<int> q;\ndist[s] = 0;\nq.push_back(s);\nwhile (!q.empty()) {\n  int v = q.front();\n  q.pop_front();\n  for (auto [to, w] : adj[v]) {\n    if (dist[v] + w < dist[to]) {\n      dist[to] = dist[v] + w;\n      if (w == 1) q.push_back(to);\n      else q.push_front(to);\n    }\n  }\n}`
      },
      {
        id: 'kruskal',
        category: 'graphs',
        title: 'Kruskal\'s Minimum Spanning Tree',
        categoryLabel: 'Graphs',
        code: `sort(edges.begin(), edges.end());\nDSU dsu(n);\nlong long cost = 0;\nfor (auto [w, u, v] : edges) {\n  if (dsu.unite(u, v)) {\n    cost += w;\n  }\n}`
      },
      {
        id: 'tarjan_bridges',
        category: 'graphs',
        title: 'Tarjan\'s Bridge-Finding Algorithm',
        categoryLabel: 'Graphs',
        code: `void dfs(int v, int p = -1) {\n  visited[v] = true;\n  tin[v] = low[v] = timer++;\n  for (int to : adj[v]) {\n    if (to == p) continue;\n    if (visited[to]) {\n      low[v] = min(low[v], tin[to]);\n    } else {\n      dfs(to, v);\n      low[v] = min(low[v], low[to]);\n      if (low[to] > tin[v]) {\n        bridges.push_back({v, to});\n      }\n    }\n  }\n}`
      },
      {
        id: 'binary_lifting_lca',
        category: 'graphs',
        title: 'Lowest Common Ancestor (Binary Lifting)',
        categoryLabel: 'Graphs',
        code: `int lca(int u, int v) {\n  if (depth[u] < depth[v]) swap(u, v);\n  for (int i = LOG - 1; i >= 0; i--) {\n    if (depth[u] - (1 << i) >= depth[v]) u = up[u][i];\n  }\n  if (u == v) return u;\n  for (int i = LOG - 1; i >= 0; i--) {\n    if (up[u][i] != up[v][i]) {\n      u = up[u][i];\n      v = up[v][i];\n    }\n  }\n  return up[u][0];\n}`
      },
      {
        id: 'topological_sort',
        category: 'graphs',
        title: 'Kahn\'s Algorithm (Topological Sort)',
        categoryLabel: 'Graphs',
        code: `queue<int> q;\nfor (int i = 1; i <= n; i++) {\n  if (in_degree[i] == 0) q.push(i);\n}\nvector<int> order;\nwhile (!q.empty()) {\n  int u = q.front();\n  q.pop();\n  order.push_back(u);\n  for (int v : adj[u]) {\n    if (--in_degree[v] == 0) q.push(v);\n  }\n}`
      },

      // Dynamic Programming
      {
        id: 'lis',
        category: 'dp',
        title: 'Longest Increasing Subsequence (O(N log N))',
        categoryLabel: 'Dynamic Programming',
        code: `vector<int> tails;\nfor (int x : a) {\n  auto it = lower_bound(tails.begin(), tails.end(), x);\n  if (it == tails.end()) tails.push_back(x);\n  else *it = x;\n}\nint lis_length = tails.size();`
      },
      {
        id: 'knapsack',
        category: 'dp',
        title: '0-1 Knapsack (Space-Optimized)',
        categoryLabel: 'Dynamic Programming',
        code: `vector<long long> dp(W + 1, 0);\nfor (int i = 0; i < n; i++) {\n  for (int w = W; w >= weight[i]; w--) {\n    dp[w] = max(dp[w], dp[w - weight[i]] + value[i]);\n  }\n}`
      },
      {
        id: 'kadane',
        category: 'dp',
        title: 'Kadane\'s Maximum Subarray Sum',
        categoryLabel: 'Dynamic Programming',
        code: `long long max_so_far = a[0], max_ending_here = a[0];\nfor (size_t i = 1; i < a.size(); i++) {\n  max_ending_here = max((long long)a[i], max_ending_here + a[i]);\n  max_so_far = max(max_so_far, max_ending_here);\n}`
      },

      // String Processing
      {
        id: 'string_hash',
        category: 'strings',
        title: 'Polynomial Rolling String Hash',
        categoryLabel: 'Strings',
        code: `long long compute_hash(const string& s) {\n  const int p = 31, m = 1e9 + 9;\n  long long hash_value = 0, p_pow = 1;\n  for (char c : s) {\n    hash_value = (hash_value + (c - 'a' + 1) * p_pow) % m;\n    p_pow = (p_pow * p) % m;\n  }\n  return hash_value;\n}`
      },
      {
        id: 'kmp',
        category: 'strings',
        title: 'KMP Prefix Function',
        categoryLabel: 'Strings',
        code: `vector<int> prefix_function(const string& s) {\n  int n = s.length();\n  vector<int> pi(n, 0);\n  for (int i = 1; i < n; i++) {\n    int j = pi[i - 1];\n    while (j > 0 && s[i] != s[j]) j = pi[j - 1];\n    if (s[i] == s[j]) j++;\n    pi[i] = j;\n  }\n  return pi;\n}`
      },
      {
        id: 'z_func',
        category: 'strings',
        title: 'Linear Z-Function',
        categoryLabel: 'Strings',
        code: `vector<int> z_function(const string& s) {\n  int n = s.length();\n  vector<int> z(n, 0);\n  for (int i = 1, l = 0, r = 0; i < n; ++i) {\n    if (i <= r) z[i] = min(r - i + 1, z[i - l]);\n    while (i + z[i] < n && s[z[i]] == s[i + z[i]]) ++z[i];\n    if (i + z[i] - 1 > r) l = i, r = i + z[i] - 1;\n  }\n  return z;\n}`
      },

      // Geometry & Combinatorics
      {
        id: 'point2d',
        category: 'geometry',
        title: 'Point2D & Vector Cross Product',
        categoryLabel: 'Geometry & Math',
        code: `struct Point {\n  long long x, y;\n  Point operator-(const Point& p) const { return {x - p.x, y - p.y}; }\n  long long cross(const Point& p) const { return x * p.y - y * p.x; }\n};\nlong long cross_product(Point a, Point b, Point c) {\n  return (b - a).cross(c - a);\n}`
      },
      {
        id: 'convex_hull',
        category: 'geometry',
        title: 'Andrew\'s Monotone Chain Convex Hull',
        categoryLabel: 'Geometry & Math',
        code: `sort(pts.begin(), pts.end(), [](Point a, Point b) {\n  return a.x < b.x || (a.x == b.x && a.y < b.y);\n});\nvector<Point> hull;\nfor (const auto& p : pts) {\n  while (hull.size() >= 2 && cross_product(hull[hull.size()-2], hull.back(), p) <= 0)\n    hull.pop_back();\n  hull.push_back(p);\n}`
      },
      {
        id: 'nCr_mod_p',
        category: 'geometry',
        title: 'Binomial Coefficients (nCr % P)',
        categoryLabel: 'Geometry & Math',
        code: `long long nCr(int n, int r) {\n  if (r < 0 || r > n) return 0;\n  return fact[n] * invFact[r] % MOD * invFact[n - r] % MOD;\n}`
      }
    ];

    let currentCategory = 'all';
    let currentSnippet = cpAlgorithmsLibrary[0];
    let targetCode = '';
    let typedCode = '';
    let typeStartTime = null;
    let typeTimerInterval = null;
    let unsubscribeTypeTicker = null;

    // Monkeytype keystroke accuracy metrics
    let totalKeysTypedInSnippet = 0;
    let correctKeysInSnippet = 0;

    const typeCodeRender = document.getElementById('typeCodeRender');
    const typeHiddenInput = document.getElementById('typeHiddenInput');
    const typeSnippetTitle = document.getElementById('typeSnippetTitle');
    const typeSnippetCat = document.getElementById('typeSnippetCat');
    const typeWpm = document.getElementById('typeWpm');
    const typeAccuracy = document.getElementById('typeAccuracy');
    const typeTime = document.getElementById('typeTime');
    const typeRefreshBtn = document.getElementById('typeRefreshBtn');
    const typingDisplayBox = document.getElementById('typingDisplayBox');
    const typeAlgoSelect = document.getElementById('typeAlgoSelect');

    function getFilteredSnippets() {
      if (currentCategory === 'all') return cpAlgorithmsLibrary;
      if (currentCategory === 'algorithms') {
        return cpAlgorithmsLibrary.filter(s => 
          ['algebra', 'data_structures', 'graphs', 'dp', 'strings', 'geometry', 'combinatorics', 'numerical', 'algorithms'].includes(s.category)
        );
      }
      return cpAlgorithmsLibrary.filter(s => s.category === currentCategory);
    }

    function selectFirstUncompletedSnippet() {
      const filtered = getFilteredSnippets();
      if (filtered.length === 0) return;
      const completedSet = new Set(Array.isArray(typeStats.completedIds) ? typeStats.completedIds : []);
      let nextUncompleted = filtered.find(s => !completedSet.has(s.id));
      if (!nextUncompleted) {
        // If every snippet in the library has been completed, reset cycle and pick next after lastSnippetId
        if (currentCategory === 'all' && cpAlgorithmsLibrary.every(s => completedSet.has(s.id))) {
          typeStats.completedIds = [];
          saveTypingStorage();
        }
        const lastIdx = filtered.findIndex(s => s.id === typeStats.lastSnippetId);
        nextUncompleted = filtered[(lastIdx + 1) % filtered.length] || filtered[0];
      }
      currentSnippet = nextUncompleted;
    }

    function populateAlgoDropdown() {
      const filtered = getFilteredSnippets();

      if (typeAlgoSelect) {
        typeAlgoSelect.innerHTML = filtered.map(s => 
          `<option value="${s.id}" ${s.id === currentSnippet.id ? 'selected' : ''}>${s.title}</option>`
        ).join('');
        if (typeAlgoSelect._syncCustomPill) {
          typeAlgoSelect._syncCustomPill();
        }
      }

      const algoTabs = document.getElementById('typeAlgoTabs');
      if (algoTabs) {
        algoTabs.innerHTML = filtered.map(s => `
          <button type="button" class="type-algo-pill-btn ${s.id === currentSnippet.id ? 'active' : ''}" data-id="${s.id}">
            ${escapeHtml(s.title)}
          </button>
        `).join('');

        algoTabs.querySelectorAll('.type-algo-pill-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            const sid = btn.getAttribute('data-id');
            setSnippetById(sid);
          });
        });
      }
    }

    function setSnippetById(id) {
      const found = cpAlgorithmsLibrary.find(s => s.id === id);
      if (found) {
        currentSnippet = found;
        if (typeAlgoSelect) {
          typeAlgoSelect.value = id;
          if (typeAlgoSelect._syncCustomPill) typeAlgoSelect._syncCustomPill();
        }
        const algoTabs = document.getElementById('typeAlgoTabs');
        if (algoTabs) {
          algoTabs.querySelectorAll('.type-algo-pill-btn').forEach(b => {
            b.classList.toggle('active', b.getAttribute('data-id') === id);
          });
        }
        loadSnippet();
      }
    }

    let pendingIndentSpaces = 0;

    function loadSnippet() {
      targetCode = currentSnippet.code;
      typedCode = '';
      typeStartTime = null;
      totalKeysTypedInSnippet = 0;
      correctKeysInSnippet = 0;
      pendingIndentSpaces = 0;
      if (unsubscribeTypeTicker) {
        unsubscribeTypeTicker();
        unsubscribeTypeTicker = null;
      }
      if (typeTimerInterval) clearInterval(typeTimerInterval);

      if (typeSnippetTitle) typeSnippetTitle.textContent = currentSnippet.title;
      if (typeSnippetCat) typeSnippetCat.textContent = currentSnippet.categoryLabel;
      if (typeHiddenInput) {
        typeHiddenInput.value = '';
        typeHiddenInput.disabled = false;
        typeHiddenInput.focus();
      }
      if (typeWpm) typeWpm.textContent = '0';
      if (typeAccuracy) typeAccuracy.textContent = '100%';
      if (typeTime) typeTime.textContent = '0s';

      const resultsModal = document.getElementById('typingResultsModal');
      if (resultsModal) resultsModal.style.display = 'none';

      if (typeCodeRender) typeCodeRender.scrollTop = 0;

      populateAlgoDropdown();
      buildTypingSpans();
      renderTyping();
    }

    let charSpanNodes = [];

    function buildTypingSpans() {
      if (!typeCodeRender) return;
      typeCodeRender.textContent = '';
      charSpanNodes = [];
      const frag = document.createDocumentFragment();
      for (let i = 0; i < targetCode.length; i++) {
        const char = targetCode[i];
        const span = document.createElement('span');
        span.className = i === 0 ? 'char-cursor' : 'char-pending';
        span.textContent = char === '\n' ? '↵\n' : char;
        frag.appendChild(span);
        charSpanNodes.push(span);
      }
      typeCodeRender.appendChild(frag);
    }

    function renderTyping() {
      if (!typeCodeRender) return;
      if (charSpanNodes.length !== targetCode.length) {
        buildTypingSpans();
      }
      const typedLen = typedCode.length;
      for (let i = 0; i < charSpanNodes.length; i++) {
        const span = charSpanNodes[i];
        const targetChar = targetCode[i];
        let cls = 'char-pending';
        if (i < typedLen) {
          cls = typedCode[i] === targetChar ? 'char-correct' : 'char-error';
        } else if (i === typedLen) {
          cls = 'char-cursor';
        }
        if (span.className !== cls) {
          span.className = cls;
        }
      }

      if (charSpanNodes[typedLen] && typeCodeRender) {
        const cursorSpan = charSpanNodes[typedLen];
        const spanTop = cursorSpan.offsetTop;
        const lineHeight = parseFloat(getComputedStyle(typeCodeRender).lineHeight) || 32;
        const targetScroll = Math.max(0, spanTop - lineHeight);
        if (Math.abs(typeCodeRender.scrollTop - targetScroll) > 4) {
          typeCodeRender.scrollTop = targetScroll;
        }
      }
    }

    function triggerErrorFlash() {
      if (typingDisplayBox) {
        typingDisplayBox.classList.remove('has-error');
        void typingDisplayBox.offsetWidth; // Force CSS reflow
        typingDisplayBox.classList.add('has-error');
        setTimeout(() => {
          typingDisplayBox.classList.remove('has-error');
        }, 220);
      }
      playBeep(220, 0.04, 'sawtooth', 0.08); // Subtle error thud
    }

    if (typeHiddenInput) {
      typeHiddenInput.addEventListener('keydown', (e) => {
        // Intercept Tab to restart
        if (e.key === 'Tab') {
          e.preventDefault();
          loadSnippet();
          return;
        }
        // Auto-indent leading spaces on Enter when at a newline in targetCode
        if (e.key === 'Enter' && targetCode[typedCode.length] === '\n') {
          e.preventDefault();
          let insertStr = '\n';
          let lookIdx = typedCode.length + 1;
          let autoSpaces = 0;
          while (lookIdx < targetCode.length && targetCode[lookIdx] === ' ') {
            insertStr += ' ';
            lookIdx++;
            autoSpaces++;
          }
          pendingIndentSpaces = autoSpaces;
          typeHiddenInput.value = typedCode + insertStr;
          typeHiddenInput.dispatchEvent(new Event('input', { bubbles: true }));
          return;
        }
        // Ignore redundant manual spaces right after auto-indentation
        if (e.key === ' ' && pendingIndentSpaces > 0 && targetCode[typedCode.length] !== ' ') {
          e.preventDefault();
          pendingIndentSpaces--;
          return;
        }
        if (e.key.length === 1 && e.key !== ' ') {
          pendingIndentSpaces = 0;
        }
      });

      typeHiddenInput.addEventListener('input', (e) => {
        const prevLength = typedCode.length;
        const newText = typeHiddenInput.value;

        // Check if new character(s) were added (not backspaced)
        if (newText.length > prevLength) {
          const delta = newText.length - prevLength;
          totalKeysTypedInSnippet += delta;
          let allMatch = true;
          for (let idx = prevLength; idx < newText.length; idx++) {
            if (newText[idx] === targetCode[idx]) {
              correctKeysInSnippet++;
            } else {
              allMatch = false;
            }
          }
          if (!allMatch) {
            triggerErrorFlash();
          }
        }

        if (!typeStartTime && newText.length > 0) {
          typeStartTime = Date.now();
          if (unsubscribeTypeTicker) {
            unsubscribeTypeTicker();
            unsubscribeTypeTicker = null;
          }
          let lastTimeSecs = -1;
          let lastNetWpm = -1;

          const tickTyping = () => {
            const elapsedSecs = Math.max(0.1, (Date.now() - typeStartTime) / 1000);
            const curSecs = Math.floor(elapsedSecs);
            if (typeTime && curSecs !== lastTimeSecs) {
              typeTime.textContent = `${curSecs}s`;
              lastTimeSecs = curSecs;
            }

            if (elapsedSecs > 0) {
              const words = typedCode.length / 5;
              const mins = elapsedSecs / 60;
              let errors = 0;
              for (let i = 0; i < typedCode.length; i++) {
                if (typedCode[i] !== targetCode[i]) errors++;
              }
              const netWpm = Math.max(0, Math.round((words - errors) / mins));
              if (typeWpm && netWpm !== lastNetWpm) {
                typeWpm.textContent = netWpm;
                lastNetWpm = netWpm;
              }
            }
          };

          if (window.ticker) {
            unsubscribeTypeTicker = window.ticker.subscribe(tickTyping, 250);
          } else {
            typeTimerInterval = setInterval(tickTyping, 250);
          }
        }

        typedCode = newText;
        renderTyping();

        // Monkeytype accuracy calculation
        if (totalKeysTypedInSnippet > 0) {
          const acc = Math.max(0, Math.min(100, Math.round((correctKeysInSnippet / totalKeysTypedInSnippet) * 100)));
          if (typeAccuracy) typeAccuracy.textContent = `${acc}%`;
        }

        // Check Snippet Completion (triggers when reaching end of snippet even if minor typos occurred)
        if (targetCode.length > 0 && typedCode.length >= targetCode.length) {
          if (unsubscribeTypeTicker) {
            unsubscribeTypeTicker();
            unsubscribeTypeTicker = null;
          }
          if (typeTimerInterval) clearInterval(typeTimerInterval);
          playAlertChime();

          const totalTimeSecs = Math.max(0.2, (Date.now() - (typeStartTime || Date.now())) / 1000);
          const words = targetCode.length / 5;
          const mins = totalTimeSecs / 60;
          let errors = 0;
          for (let i = 0; i < targetCode.length; i++) {
            if (typedCode[i] !== targetCode[i]) errors++;
          }
          const finalNetWpm = Math.max(0, Math.round((words - errors) / mins));
          const finalAcc = totalKeysTypedInSnippet > 0 
            ? Math.max(0, Math.min(100, Math.round((correctKeysInSnippet / totalKeysTypedInSnippet) * 100)))
            : 100;

          // Update storage stats & mark snippet completed
          typeStats.runs++;
          typeStats.totalWpmSum += finalNetWpm;
          typeStats.totalCorrectKeys += correctKeysInSnippet;
          typeStats.totalKeysTyped += totalKeysTypedInSnippet;
          typeStats.lastSnippetId = currentSnippet.id;
          if (!Array.isArray(typeStats.completedIds)) typeStats.completedIds = [];
          if (!typeStats.completedIds.includes(currentSnippet.id)) {
            typeStats.completedIds.push(currentSnippet.id);
          }

          if (finalNetWpm > typeStats.bestWpm) {
            typeStats.bestWpm = finalNetWpm;
          }

          const prevPb = typeStats.snippetPbs[currentSnippet.id] || 0;
          const isSnippetPb = finalNetWpm > prevPb;
          if (isSnippetPb) {
            typeStats.snippetPbs[currentSnippet.id] = finalNetWpm;
          }

          saveTypingStorage();
          renderTypingProfileStats();

          // Show Completion Results Card
          showCompletionCard(finalNetWpm, finalAcc, totalTimeSecs, prevPb, isSnippetPb);
        }
      });
    }

    function showCompletionCard(wpm, acc, timeSecs, prevPb, isPb) {
      const modal = document.getElementById('typingResultsModal');
      const algoTitle = document.getElementById('resultsAlgoTitle');
      const rWpm = document.getElementById('resultsWpm');
      const rAcc = document.getElementById('resultsAccuracy');
      const rTime = document.getElementById('resultsTime');
      const rPb = document.getElementById('resultsPbComparison');
      const badge = document.getElementById('resultsBadge');

      if (algoTitle) algoTitle.textContent = currentSnippet.title;
      if (rWpm) rWpm.textContent = wpm;
      if (rAcc) rAcc.textContent = `${acc}%`;
      if (rTime) rTime.textContent = `${timeSecs.toFixed(1)}s`;

      if (rPb) {
        if (isPb) {
          rPb.textContent = `New Record! (${wpm} WPM)`;
          if (badge) badge.textContent = 'NEW PERSONAL RECORD!';
        } else if (prevPb > 0) {
          rPb.textContent = `Record: ${prevPb} WPM`;
          if (badge) badge.textContent = 'SNIPPET COMPLETED';
        } else {
          rPb.textContent = `${wpm} WPM`;
          if (badge) badge.textContent = 'SNIPPET COMPLETED';
        }
      }

      if (modal) modal.style.display = 'flex';
      if (typeHiddenInput) typeHiddenInput.disabled = true;
    }

    function nextSnippet() {
      const filtered = getFilteredSnippets();
      if (filtered.length === 0) return;

      const completedSet = new Set(Array.isArray(typeStats.completedIds) ? typeStats.completedIds : []);
      const curIdx = filtered.findIndex(s => s.id === currentSnippet.id);
      let chosen = null;

      for (let offset = 1; offset < filtered.length; offset++) {
        const candidate = filtered[(curIdx + offset) % filtered.length];
        if (!completedSet.has(candidate.id)) {
          chosen = candidate;
          break;
        }
      }

      if (!chosen) {
        const nextIdx = (curIdx + 1) % filtered.length;
        chosen = filtered[nextIdx];
      }
      currentSnippet = chosen;
      loadSnippet();
    }

    const resultsNextBtn = document.getElementById('resultsNextBtn');
    const resultsRetryBtn = document.getElementById('resultsRetryBtn');
    if (resultsNextBtn) resultsNextBtn.addEventListener('click', nextSnippet);
    if (resultsRetryBtn) resultsRetryBtn.addEventListener('click', loadSnippet);

    if (typingDisplayBox) {
      typingDisplayBox.addEventListener('click', () => {
        if (typeHiddenInput) typeHiddenInput.focus();
      });
    }

    // Category Tabs
    document.querySelectorAll('#typeCategoryTabs .type-preset-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('#typeCategoryTabs .type-preset-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentCategory = btn.dataset.cat;
        selectFirstUncompletedSnippet();
        populateAlgoDropdown();
        loadSnippet();
      });
    });

    if (typeAlgoSelect) {
      typeAlgoSelect.addEventListener('change', (e) => {
        setSnippetById(e.target.value);
      });
    }

    if (typeRefreshBtn) {
      typeRefreshBtn.addEventListener('click', nextSnippet);
    }

    // Lazy load extensible typing database & persistent stats from /api/v1/typing
    let typingDbLoaded = false;
    async function fetchTypingDatabase(force = false) {
      if (typingDbLoaded && !force) return;
      try {
        const res = await fetch('/api/v1/typing');
        if (!res.ok) return;
        const data = await res.json();
        if (data && data.stats) {
          const prevServerRuns = data.stats.runs || 0;
          mergeTypingStats(data.stats);
          renderTypingProfileStats();
          if (typeStats.runs > prevServerRuns) {
            saveTypingStorage();
          }
        }
        if (data && Array.isArray(data.snippets) && data.snippets.length > 0) {
          cpAlgorithmsLibrary.length = 0;
          data.snippets.forEach(s => cpAlgorithmsLibrary.push(s));
          typingDbLoaded = true;
          if (!typeStartTime) {
            selectFirstUncompletedSnippet();
            loadSnippet();
          } else {
            populateAlgoDropdown();
          }
        }
      } catch (e) {}
    }

    // Load lazily when Typing tab is clicked, or if already on #typing
    const tabBtnTyping = document.getElementById('tabBtnTyping');
    if (tabBtnTyping) {
      tabBtnTyping.addEventListener('click', () => {
        if (!typingDbLoaded) {
          fetchTypingDatabase(false);
        } else if (!typeStartTime) {
          selectFirstUncompletedSnippet();
          loadSnippet();
        }
      });
    }
    if (window.location.hash === '#typing') {
      fetchTypingDatabase(false);
    } else {
      setTimeout(() => fetchTypingDatabase(false), 200);
    }

    // Admin Modal for Appending New Typing Snippets
    const typeAddSnippetBtn = document.getElementById('typeAddSnippetBtn');
    const typingAdminModal = document.getElementById('typingAdminModal');
    const typeAdminCloseBtn = document.getElementById('typeAdminCloseBtn');
    const typeAdminCancelBtn = document.getElementById('typeAdminCancelBtn');
    const typingAdminForm = document.getElementById('typingAdminForm');
    const typeAdminStatusMsg = document.getElementById('typeAdminStatusMsg');

    function closeTypingAdminModal() {
      if (typingAdminModal) {
        typingAdminModal.style.display = 'none';
        typingAdminModal.classList.remove('active');
      }
      if (typeAdminStatusMsg) {
        typeAdminStatusMsg.style.display = 'none';
        typeAdminStatusMsg.textContent = '';
      }
    }

    if (typeAddSnippetBtn && typingAdminModal) {
      typeAddSnippetBtn.addEventListener('click', () => {
        typingAdminModal.style.display = 'flex';
        typingAdminModal.classList.add('active');
        const titleInput = document.getElementById('typeAdminTitle');
        if (titleInput) setTimeout(() => titleInput.focus(), 50);
      });
    }
    if (typeAdminCloseBtn) typeAdminCloseBtn.addEventListener('click', closeTypingAdminModal);
    if (typeAdminCancelBtn) typeAdminCancelBtn.addEventListener('click', closeTypingAdminModal);

    if (typingAdminForm) {
      typingAdminForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const title = document.getElementById('typeAdminTitle')?.value.trim() || '';
        const category = document.getElementById('typeAdminCategory')?.value || 'algebra';
        const code = document.getElementById('typeAdminCode')?.value || '';
        const password = document.getElementById('typeAdminPassword')?.value || '';

        if (typeAdminStatusMsg) {
          typeAdminStatusMsg.style.display = 'none';
        }

        try {
          const res = await fetch('/api/v1/typing', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title, category, code, password })
          });
          const data = await res.json();
          if (!res.ok || data.status !== 'ok') {
            if (typeAdminStatusMsg) {
              typeAdminStatusMsg.textContent = data.message || 'Failed to save snippet';
              typeAdminStatusMsg.style.display = 'block';
            }
            return;
          }
          await fetchTypingDatabase(true);
          if (data.snippet && data.snippet.id) {
            currentCategory = 'all';
            document.querySelectorAll('#typeCategoryTabs .type-preset-btn').forEach(b => {
              b.classList.toggle('active', b.dataset.cat === 'all');
            });
            setSnippetById(data.snippet.id);
          }
          typingAdminForm.reset();
          closeTypingAdminModal();
        } catch (err) {
          if (typeAdminStatusMsg) {
            typeAdminStatusMsg.textContent = 'Network error while saving snippet';
            typeAdminStatusMsg.style.display = 'block';
          }
        }
      });
    }

    // Auto-load initial uncompleted snippet on page mount
    loadTypingStorage();
    selectFirstUncompletedSnippet();
    populateAlgoDropdown();
    loadSnippet();

    window.loadSnippet = loadSnippet;
    window.nextSnippet = nextSnippet;
    window.selectFirstUncompletedSnippet = selectFirstUncompletedSnippet;
    window.populateAlgoDropdown = populateAlgoDropdown;
    window.loadTypingStorage = loadTypingStorage;
    window.fetchTypingDatabase = fetchTypingDatabase;
    window.setSnippetById = setSnippetById;
  })();