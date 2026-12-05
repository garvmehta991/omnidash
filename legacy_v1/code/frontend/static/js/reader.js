/**
 * OmniReader: High-Performance, Distraction-Free PDF & Document Engine for OmniDash.
 * Built on Mozilla PDF.js v3.11 with Virtualized Rendering, Night Mode Inversion,
 * Multi-Layout Support (Continuous/Single/Spread), and Outline Navigation.
 */

(function () {
  'use strict';

  // Initialize PDF.js worker
  if (window.pdfjsLib) {
    window.pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
  }

  const OmniReader = {
    pdfDoc: null,
    totalCount: 0,
    currentPage: 1,
    zoomScale: 'fit-width',
    currentScale: 1.0,
    rotation: 0,
    layoutMode: 'continuous', // 'continuous' | 'single' | 'spread'
    themeMode: 'night', // 'night' | 'original' | 'sepia'
    isZenMode: false,
    isSidebarOpen: false,
    activeSidebarTab: 'outline',
    rawUrl: '',
    fileName: '',
    filePath: '',
    pageAspectRatios: {},
    pageRenderTasks: {},
    pageTextContents: {},
    renderedPages: new Set(),
    intersectionObserver: null,
    scrollDebounceTimer: null,
    searchMatches: [],
    currentMatchIndex: -1,
    isSearching: false,
    keyHandlerBound: null,

    /**
     * Opens the reader for a specified PDF URL and path.
     */
    async open(url, title, path) {
      this.rawUrl = url;
      this.fileName = title || path.split('/').pop() || 'Document.pdf';
      this.filePath = path || '';
      this.currentPage = 1;
      this.rotation = 0;
      this.renderedPages.clear();
      this.pageAspectRatios = {};
      this.pageRenderTasks = {};
      this.searchMatches = [];
      this.currentMatchIndex = -1;

      const modal = document.getElementById('omniReaderModal');
      const container = document.getElementById('omniReaderContainer');
      const titleEl = document.getElementById('readerDocTitle');
      const downloadLink = document.getElementById('readerDownloadLink');
      const stage = document.getElementById('omniReaderStage');

      if (titleEl) {
        titleEl.textContent = this.fileName;
        titleEl.title = this.filePath;
      }
      if (downloadLink) {
        downloadLink.href = this.rawUrl;
        downloadLink.setAttribute('download', this.fileName);
      }

      // Reset UI Theme & Layout classes
      if (container) {
        container.className = `omni-reader-container theme-${this.themeMode} layout-${this.layoutMode}`;
      }
      this.updateThemeButton();
      this.updateLayoutButtons();

      if (modal) modal.style.display = 'flex';

      // Update URL query state for shareability
      try {
        const newUrl = new URL(window.location);
        newUrl.searchParams.set('file', path);
        window.history.pushState({ file: path }, '', newUrl);
      } catch (e) {}

      // Mount keyboard handler and push scope
      if (window.keyRegistry && typeof window.keyRegistry.pushScope === 'function') {
        window.keyRegistry.pushScope('reader');
      }
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        window.OmniStore.dispatch('READER_OPEN', {
          file: this.filePath,
          currentPage: this.currentPage,
          totalPages: this.totalCount || 1,
          isZen: this.isZenMode,
        });
      }
      this.bindKeyHandlers();

      // Show loader
      if (stage) {
        stage.innerHTML = `
          <div class="reader-loading" id="readerLoading">
            <div class="reader-spinner"></div>
            <span>Loading ${escapeHtml(this.fileName)}...</span>
          </div>
        `;
      }

      try {
        if (!window.pdfjsLib) {
          throw new Error('PDF.js engine runtime not loaded');
        }

        const loadingTask = window.pdfjsLib.getDocument({
          url: this.rawUrl,
          cMapUrl: 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/cmaps/',
          cMapPacked: true,
        });

        this.pdfDoc = await loadingTask.promise;
        this.totalCount = this.pdfDoc.numPages;

        const totalEl = document.getElementById('readerPageTotal');
        const inputEl = document.getElementById('readerPageInput');
        const sideCountEl = document.getElementById('readerSidebarPageCount');
        if (totalEl) totalEl.textContent = this.totalCount;
        if (inputEl) {
          inputEl.value = 1;
          inputEl.max = this.totalCount;
        }
        if (sideCountEl) sideCountEl.textContent = this.totalCount;

        // Load document outline (Table of Contents)
        await this.loadOutline();

        // Calculate initial zoom and initialize layout
        await this.calculateScale();
        this.renderLayout();

        // Focus viewport so arrow keys work immediately
        const viewport = document.getElementById('omniReaderViewport');
        if (viewport) viewport.focus();

      } catch (err) {
        console.error('OmniReader failed to open document:', err);
        if (stage) {
          stage.innerHTML = `
            <div class="reader-loading" style="color: var(--red, #ef4444);">
              <span>Failed to load PDF document.</span>
              <p style="font-size: 11px; color: var(--text-dim); margin-top: 6px;">${escapeHtml(err.message || 'Unknown error')}</p>
              <a href="${this.rawUrl}" target="_blank" rel="noopener noreferrer" class="od-btn od-btn--primary" style="margin-top: 12px; text-decoration: none;">⬇ Download File Directly</a>
            </div>
          `;
        }
      }
    },

    /**
     * Closes the reader and cleans up memory and listeners.
     */
    close() {
      const modal = document.getElementById('omniReaderModal');
      if (modal) modal.style.display = 'none';

      // Cancel running render tasks
      Object.values(this.pageRenderTasks).forEach(task => {
        try { if (task && task.cancel) task.cancel(); } catch (e) {}
      });
      this.pageRenderTasks = {};

      if (this.intersectionObserver) {
        this.intersectionObserver.disconnect();
        this.intersectionObserver = null;
      }

      this.unbindKeyHandlers();
      if (window.keyRegistry && typeof window.keyRegistry.popScope === 'function') {
        window.keyRegistry.popScope('reader');
      }
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        window.OmniStore.dispatch('READER_CLOSE');
      }

      const stage = document.getElementById('omniReaderStage');
      if (stage) stage.innerHTML = '';

      if (this.pdfDoc) {
        try { this.pdfDoc.destroy(); } catch (e) {}
        this.pdfDoc = null;
      }

      // Exit Zen mode if active
      if (this.isZenMode) this.toggleZen(false);

      // Restore URL
      try {
        const newUrl = new URL(window.location);
        newUrl.searchParams.delete('file');
        window.history.pushState({}, '', newUrl);
      } catch (e) {}
    },

    /**
     * Computes the numeric scale based on zoom preset (fit-width, fit-page, or fixed number).
     */
    async calculateScale() {
      if (!this.pdfDoc) return;
      try {
        const firstPage = await this.pdfDoc.getPage(1);
        const unscaledViewport = firstPage.getViewport({ scale: 1.0, rotation: this.rotation });
        const viewportEl = document.getElementById('omniReaderViewport');
        const availableWidth = (viewportEl ? viewportEl.clientWidth : window.innerWidth) - 56;
        const availableHeight = (viewportEl ? viewportEl.clientHeight : window.innerHeight) - 64;

        if (this.zoomScale === 'fit-width') {
          this.currentScale = Math.max(0.4, Math.min(3.5, availableWidth / unscaledViewport.width));
        } else if (this.zoomScale === 'fit-page') {
          const scaleW = availableWidth / unscaledViewport.width;
          const scaleH = availableHeight / unscaledViewport.height;
          this.currentScale = Math.max(0.4, Math.min(3.5, Math.min(scaleW, scaleH)));
        } else {
          this.currentScale = parseFloat(this.zoomScale) || 1.0;
        }

        const select = document.getElementById('readerZoomSelect');
        if (select) select.value = this.zoomScale;
        const zenZoom = document.getElementById('readerZenZoom');
        if (zenZoom) zenZoom.textContent = `${Math.round(this.currentScale * 100)}%`;
      } catch (e) {
        this.currentScale = 1.0;
      }
    },

    /**
     * Renders page containers and initiates virtualized rendering.
     */
    renderLayout() {
      const stage = document.getElementById('omniReaderStage');
      if (!stage || !this.pdfDoc) return;

      // Disconnect prior observer
      if (this.intersectionObserver) {
        this.intersectionObserver.disconnect();
      }

      stage.innerHTML = '';
      this.renderedPages.clear();

      if (this.layoutMode === 'continuous') {
        this.setupContinuousLayout(stage);
      } else if (this.layoutMode === 'single') {
        this.setupSingleLayout(stage);
      } else if (this.layoutMode === 'spread') {
        this.setupSpreadLayout(stage);
      }
    },

    /**
     * Continuous vertical scroll: renders placeholders for all pages and observes intersections.
     */
    setupContinuousLayout(stage) {
      for (let p = 1; p <= this.totalCount; p++) {
        const wrapper = document.createElement('div');
        wrapper.className = 'reader-page-wrapper';
        wrapper.id = `reader-page-${p}`;
        wrapper.dataset.pageNumber = p;

        // Placeholder sizing based on default A4 or cached aspect ratio
        const ratio = this.pageAspectRatios[p] || 1.414;
        const estimatedWidth = 800 * this.currentScale;
        const estimatedHeight = estimatedWidth * ratio;
        wrapper.style.width = `${Math.round(estimatedWidth)}px`;
        wrapper.style.minHeight = `${Math.round(estimatedHeight)}px`;

        wrapper.innerHTML = `
          <div class="reader-page-canvas-wrap">
            <canvas id="reader-canvas-${p}"></canvas>
            <div class="textLayer" id="reader-text-${p}"></div>
          </div>
        `;

        stage.appendChild(wrapper);
      }

      // Setup IntersectionObserver for virtualized rendering & current page detection
      const viewportEl = document.getElementById('omniReaderViewport');
      this.intersectionObserver = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          const pageNum = parseInt(entry.target.dataset.pageNumber, 10);
          if (entry.isIntersecting) {
            this.renderPage(pageNum);
          }
        });
        this.detectCurrentVisiblePage();
      }, {
        root: viewportEl,
        rootMargin: '600px 0px 600px 0px',
        threshold: [0, 0.25, 0.5, 0.75, 1.0]
      });

      stage.querySelectorAll('.reader-page-wrapper').forEach((el) => {
        this.intersectionObserver.observe(el);
      });

      // Render initial page immediately
      this.renderPage(this.currentPage);
    },

    /**
     * Single page view: only renders current page.
     */
    setupSingleLayout(stage) {
      const p = this.currentPage;
      const wrapper = document.createElement('div');
      wrapper.className = 'reader-page-wrapper';
      wrapper.id = `reader-page-${p}`;
      wrapper.dataset.pageNumber = p;

      wrapper.innerHTML = `
        <div class="reader-page-canvas-wrap">
          <canvas id="reader-canvas-${p}"></canvas>
          <div class="textLayer" id="reader-text-${p}"></div>
        </div>
      `;

      stage.appendChild(wrapper);
      this.renderPage(p);
      this.updatePageInputs(p);
    },

    /**
     * Dual-page book spread: renders two pages side-by-side.
     */
    setupSpreadLayout(stage) {
      const startPage = this.currentPage % 2 === 0 ? this.currentPage - 1 : this.currentPage;
      const endPage = Math.min(startPage + 1, this.totalCount);

      for (let p = startPage; p <= endPage; p++) {
        const wrapper = document.createElement('div');
        wrapper.className = 'reader-page-wrapper';
        wrapper.id = `reader-page-${p}`;
        wrapper.dataset.pageNumber = p;

        wrapper.innerHTML = `
          <div class="reader-page-canvas-wrap">
            <canvas id="reader-canvas-${p}"></canvas>
            <div class="textLayer" id="reader-text-${p}"></div>
          </div>
        `;

        stage.appendChild(wrapper);
        this.renderPage(p);
      }
      this.updatePageInputs(startPage);
    },

    /**
     * Renders a specific page canvas and text selection layer.
     */
    async renderPage(pageNumber) {
      if (!this.pdfDoc || pageNumber < 1 || pageNumber > this.totalCount) return;
      if (this.renderedPages.has(pageNumber)) return;

      const canvas = document.getElementById(`reader-canvas-${pageNumber}`);
      const textContainer = document.getElementById(`reader-text-${pageNumber}`);
      const wrapper = document.getElementById(`reader-page-${pageNumber}`);
      if (!canvas || !wrapper) return;

      // Cancel previous task if any
      if (this.pageRenderTasks[pageNumber]) {
        try { this.pageRenderTasks[pageNumber].cancel(); } catch (e) {}
      }

      this.renderedPages.add(pageNumber);

      try {
        const page = await this.pdfDoc.getPage(pageNumber);
        const viewport = page.getViewport({ scale: this.currentScale, rotation: this.rotation });
        const pixelRatio = window.devicePixelRatio || 1;

        // Cache aspect ratio
        this.pageAspectRatios[pageNumber] = viewport.height / viewport.width;

        // Set wrapper and canvas dimensions
        wrapper.style.width = `${Math.floor(viewport.width)}px`;
        wrapper.style.height = `${Math.floor(viewport.height)}px`;
        wrapper.style.minHeight = 'auto';

        canvas.width = Math.floor(viewport.width * pixelRatio);
        canvas.height = Math.floor(viewport.height * pixelRatio);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;

        const ctx = canvas.getContext('2d');
        ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);

        const renderContext = {
          canvasContext: ctx,
          viewport: viewport,
        };

        const renderTask = page.render(renderContext);
        this.pageRenderTasks[pageNumber] = renderTask;
        await renderTask.promise;

        // Render selectable HTML text layer
        if (textContainer && window.pdfjsLib && window.pdfjsLib.renderTextLayer) {
          textContainer.innerHTML = '';
          textContainer.style.width = `${Math.floor(viewport.width)}px`;
          textContainer.style.height = `${Math.floor(viewport.height)}px`;

          const textContent = await page.getTextContent();
          this.pageTextContents[pageNumber] = textContent;

          await window.pdfjsLib.renderTextLayer({
            textContentSource: textContent,
            container: textContainer,
            viewport: viewport,
            textDivs: [],
          }).promise;

          if (this.isSearching && this.searchTerm) {
            this.highlightSearchMatchesOnPage(pageNumber);
          }
        }

      } catch (err) {
        if (err.name !== 'RenderingCancelledException') {
          console.warn(`Render error on page ${pageNumber}:`, err);
        }
      }
    },

    /**
     * Detects which page is currently in the center of the viewport to update page counter.
     */
    detectCurrentVisiblePage() {
      if (this.scrollDebounceTimer) return;
      this.scrollDebounceTimer = setTimeout(() => {
        this.scrollDebounceTimer = null;
        const viewport = document.getElementById('omniReaderViewport');
        if (!viewport) return;

        const viewportCenter = viewport.scrollTop + viewport.clientHeight / 2;
        const wrappers = document.querySelectorAll('.reader-page-wrapper');
        let closestPage = this.currentPage;
        let minDiff = Infinity;

        wrappers.forEach((wrap) => {
          const wrapCenter = wrap.offsetTop + wrap.offsetHeight / 2;
          const diff = Math.abs(wrapCenter - viewportCenter);
          if (diff < minDiff) {
            minDiff = diff;
            closestPage = parseInt(wrap.dataset.pageNumber, 10);
          }
        });

        if (closestPage !== this.currentPage && closestPage >= 1 && closestPage <= this.totalCount) {
          this.currentPage = closestPage;
          this.updatePageInputs(closestPage);
        }
      }, 80);
    },

    /**
     * Updates page input and Zen HUD text.
     */
    updatePageInputs(pageNumber) {
      const input = document.getElementById('readerPageInput');
      if (input && document.activeElement !== input) {
        input.value = pageNumber;
      }
      const zenPage = document.getElementById('readerZenPage');
      if (zenPage) {
        zenPage.textContent = `Page ${pageNumber} / ${this.totalCount}`;
      }
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        window.OmniStore.dispatch('READER_PAGE_CHANGE', {
          currentPage: pageNumber,
          totalPages: this.totalCount || 1,
        });
      }
    },

    /**
     * Jumps to a specific page number.
     */
    goToPage(pageNum) {
      const target = Math.max(1, Math.min(this.totalCount, parseInt(pageNum, 10) || 1));
      this.currentPage = target;
      this.updatePageInputs(target);

      if (this.layoutMode === 'continuous') {
        const pageEl = document.getElementById(`reader-page-${target}`);
        if (pageEl) {
          pageEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      } else {
        this.renderLayout();
      }
    },

    nextPage() {
      if (this.layoutMode === 'spread') {
        this.goToPage(this.currentPage + 2);
      } else {
        this.goToPage(this.currentPage + 1);
      }
    },

    prevPage() {
      if (this.layoutMode === 'spread') {
        this.goToPage(this.currentPage - 2);
      } else {
        this.goToPage(this.currentPage - 1);
      }
    },

    onPageInputChange(value) {
      this.goToPage(value);
    },

    /**
     * Zoom In, Out, and Select handler.
     */
    async zoomIn() {
      const scales = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5];
      let nextScale = 1.25;
      for (const s of scales) {
        if (s > this.currentScale + 0.05) {
          nextScale = s;
          break;
        }
      }
      this.zoomScale = String(nextScale);
      await this.calculateScale();
      this.renderLayout();
    },

    async zoomOut() {
      const scales = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5];
      let prevScale = 0.75;
      for (let i = scales.length - 1; i >= 0; i--) {
        if (scales[i] < this.currentScale - 0.05) {
          prevScale = scales[i];
          break;
        }
      }
      this.zoomScale = String(prevScale);
      await this.calculateScale();
      this.renderLayout();
    },

    async onZoomSelectChange(val) {
      this.zoomScale = val;
      await this.calculateScale();
      this.renderLayout();
    },

    /**
     * 90° Clockwise Rotation.
     */
    rotateClockwise() {
      this.rotation = (this.rotation + 90) % 360;
      this.renderLayout();
    },

    /**
     * Layout Mode Switcher.
     */
    setLayout(mode) {
      if (!['continuous', 'single', 'spread'].includes(mode)) return;
      this.layoutMode = mode;
      const container = document.getElementById('omniReaderContainer');
      if (container) {
        container.classList.remove('layout-continuous', 'layout-single', 'layout-spread');
        container.classList.add(`layout-${mode}`);
      }
      this.updateLayoutButtons();
      this.renderLayout();
    },

    updateLayoutButtons() {
      document.querySelectorAll('#readerLayoutToggle .reader-mode-btn').forEach((btn) => {
        if (btn.dataset.layout === this.layoutMode) {
          btn.classList.add('active');
        } else {
          btn.classList.remove('active');
        }
      });
    },

    /**
     * Theme Switcher: Night Inversion / Sepia / Original Day.
     */
    cycleTheme() {
      const themes = ['night', 'original', 'sepia'];
      const nextIdx = (themes.indexOf(this.themeMode) + 1) % themes.length;
      this.themeMode = themes[nextIdx];

      const container = document.getElementById('omniReaderContainer');
      if (container) {
        container.classList.remove('theme-night', 'theme-original', 'theme-sepia');
        container.classList.add(`theme-${this.themeMode}`);
      }
      this.updateThemeButton();
    },

    updateThemeButton() {
      const iconEl = document.getElementById('readerThemeIcon');
      const labelEl = document.getElementById('readerThemeLabel');
      if (!iconEl || !labelEl) return;

      if (this.themeMode === 'night') {
        iconEl.textContent = '🌙';
        labelEl.textContent = 'Night';
      } else if (this.themeMode === 'sepia') {
        iconEl.textContent = '📜';
        labelEl.textContent = 'Sepia';
      } else {
        iconEl.textContent = '☀️';
        labelEl.textContent = 'Day';
      }
    },

    /**
     * Zen Fullscreen Mode Toggle.
     */
    toggleZen(force) {
      this.isZenMode = typeof force === 'boolean' ? force : !this.isZenMode;
      const container = document.getElementById('omniReaderContainer');
      if (container) {
        if (this.isZenMode) {
          container.classList.add('zen-mode');
        } else {
          container.classList.remove('zen-mode');
        }
      }
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        window.OmniStore.dispatch('READER_ZEN_TOGGLE', this.isZenMode);
      }
    },

    /**
     * Sidebar (Outline & Thumbnails) Toggle.
     */
    toggleSidebar() {
      this.isSidebarOpen = !this.isSidebarOpen;
      const sidebar = document.getElementById('omniReaderSidebar');
      if (sidebar) {
        sidebar.style.display = this.isSidebarOpen ? 'flex' : 'none';
        if (this.isSidebarOpen && this.activeSidebarTab === 'thumbnails') {
          this.loadThumbnails();
        }
      }
    },

    setSidebarTab(tab) {
      this.activeSidebarTab = tab;
      const outlineTab = document.getElementById('readerTabOutline');
      const thumbsTab = document.getElementById('readerTabThumbs');
      const outlineView = document.getElementById('readerOutlineView');
      const thumbsView = document.getElementById('readerThumbsView');

      if (tab === 'outline') {
        if (outlineTab) outlineTab.classList.add('active');
        if (thumbsTab) thumbsTab.classList.remove('active');
        if (outlineView) outlineView.style.display = 'block';
        if (thumbsView) thumbsView.style.display = 'none';
      } else {
        if (thumbsTab) thumbsTab.classList.add('active');
        if (outlineTab) outlineTab.classList.remove('active');
        if (thumbsView) thumbsView.style.display = 'block';
        if (outlineView) outlineView.style.display = 'none';
        this.loadThumbnails();
      }
    },

    /**
     * Extracts and renders Document Outline (TOC) bookmarks.
     */
    async loadOutline() {
      const outlineContainer = document.getElementById('readerOutlineView');
      if (!outlineContainer || !this.pdfDoc) return;

      try {
        const outline = await this.pdfDoc.getOutline();
        if (!outline || outline.length === 0) {
          outlineContainer.innerHTML = `
            <div style="padding: 24px 8px; text-align: center; color: var(--text-dim); font-size: 11px;">
              No table of contents bookmarks in this document.
            </div>
          `;
          return;
        }

        const buildTree = (items) => {
          const ul = document.createElement('ul');
          ul.className = 'reader-outline-tree';
          items.forEach((item) => {
            const li = document.createElement('li');
            li.className = 'reader-outline-item';
            const a = document.createElement('a');
            a.className = 'reader-outline-link';
            a.textContent = item.title;
            a.title = item.title;
            a.onclick = async (e) => {
              e.preventDefault();
              let dest = item.dest;
              if (typeof dest === 'string') {
                dest = await this.pdfDoc.getDestination(dest);
              }
              if (Array.isArray(dest)) {
                const pageIndex = await this.pdfDoc.getPageIndex(dest[0]);
                this.goToPage(pageIndex + 1);
              }
            };
            li.appendChild(a);
            if (item.items && item.items.length > 0) {
              li.appendChild(buildTree(item.items));
            }
            ul.appendChild(li);
          });
          return ul;
        };

        outlineContainer.innerHTML = '';
        outlineContainer.appendChild(buildTree(outline));
      } catch (e) {
        outlineContainer.innerHTML = `<div style="padding: 16px; color: var(--text-dim); font-size: 11px;">Outline not available.</div>`;
      }
    },

    /**
     * Lazily renders page thumbnail cards.
     */
    async loadThumbnails() {
      const thumbsContainer = document.getElementById('readerThumbsView');
      if (!thumbsContainer || !this.pdfDoc) return;
      if (thumbsContainer.children.length > 0) return; // Already built

      const grid = document.createElement('div');
      grid.className = 'reader-thumbs-grid';

      for (let p = 1; p <= this.totalCount; p++) {
        const card = document.createElement('div');
        card.className = `reader-thumb-card ${p === this.currentPage ? 'active' : ''}`;
        card.id = `reader-thumb-${p}`;
        card.onclick = () => this.goToPage(p);

        card.innerHTML = `
          <canvas id="reader-thumb-canvas-${p}" width="140" height="198"></canvas>
          <span>Page ${p}</span>
        `;
        grid.appendChild(card);
      }
      thumbsContainer.appendChild(grid);

      // Render thumbnail canvases in background
      for (let p = 1; p <= Math.min(this.totalCount, 30); p++) {
        try {
          const page = await this.pdfDoc.getPage(p);
          const thumbCanvas = document.getElementById(`reader-thumb-canvas-${p}`);
          if (!thumbCanvas) continue;

          const thumbViewport = page.getViewport({ scale: 140 / page.getViewport({ scale: 1 }).width });
          thumbCanvas.width = thumbViewport.width;
          thumbCanvas.height = thumbViewport.height;

          const ctx = thumbCanvas.getContext('2d');
          await page.render({ canvasContext: ctx, viewport: thumbViewport }).promise;
        } catch (e) {}
      }
    },

    /**
     * In-Document Search.
     */
    toggleSearch() {
      const searchBar = document.getElementById('readerSearchBar');
      if (!searchBar) return;
      const isOpen = searchBar.style.display === 'flex';
      if (isOpen) {
        this.closeSearch();
      } else {
        searchBar.style.display = 'flex';
        const input = document.getElementById('readerSearchInput');
        if (input) {
          input.focus();
          input.select();
        }
      }
    },

    closeSearch() {
      const searchBar = document.getElementById('readerSearchBar');
      if (searchBar) searchBar.style.display = 'none';
      this.isSearching = false;
      this.clearSearchHighlights();
    },

    async onSearchKeyDown(e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (e.shiftKey) {
          this.prevSearchMatch();
        } else {
          this.executeSearch();
        }
      } else if (e.key === 'Escape') {
        this.closeSearch();
      }
    },

    async executeSearch() {
      const input = document.getElementById('readerSearchInput');
      const countEl = document.getElementById('readerSearchCount');
      if (!input || !this.pdfDoc) return;

      const query = input.value.trim().toLowerCase();
      if (!query) {
        this.clearSearchHighlights();
        if (countEl) countEl.textContent = '0 matches';
        return;
      }

      this.searchTerm = query;
      this.isSearching = true;
      this.searchMatches = [];

      if (countEl) countEl.textContent = 'Searching...';

      for (let p = 1; p <= this.totalCount; p++) {
        let textContent = this.pageTextContents[p];
        if (!textContent) {
          try {
            const page = await this.pdfDoc.getPage(p);
            textContent = await page.getTextContent();
            this.pageTextContents[p] = textContent;
          } catch (e) {
            continue;
          }
        }

        const fullPageText = textContent.items.map(item => item.str).join(' ').toLowerCase();
        let matchIndex = fullPageText.indexOf(query);
        while (matchIndex !== -1) {
          this.searchMatches.push({ pageNumber: p, charIndex: matchIndex });
          matchIndex = fullPageText.indexOf(query, matchIndex + query.length);
        }
      }

      if (countEl) {
        countEl.textContent = `${this.searchMatches.length} match${this.searchMatches.length === 1 ? '' : 'es'}`;
      }

      if (this.searchMatches.length > 0) {
        this.currentMatchIndex = 0;
        this.jumpToMatch(0);
      }
    },

    nextSearchMatch() {
      if (this.searchMatches.length === 0) return;
      this.currentMatchIndex = (this.currentMatchIndex + 1) % this.searchMatches.length;
      this.jumpToMatch(this.currentMatchIndex);
    },

    prevSearchMatch() {
      if (this.searchMatches.length === 0) return;
      this.currentMatchIndex = (this.currentMatchIndex - 1 + this.searchMatches.length) % this.searchMatches.length;
      this.jumpToMatch(this.currentMatchIndex);
    },

    jumpToMatch(index) {
      if (index < 0 || index >= this.searchMatches.length) return;
      const match = this.searchMatches[index];
      const countEl = document.getElementById('readerSearchCount');
      if (countEl) {
        countEl.textContent = `${index + 1} / ${this.searchMatches.length}`;
      }
      this.goToPage(match.pageNumber);
    },

    clearSearchHighlights() {
      document.querySelectorAll('.textLayer .highlight').forEach(el => {
        el.classList.remove('highlight', 'selected');
      });
    },

    highlightSearchMatchesOnPage(pageNum) {
      // Highlights search query text divs inside page's text layer
      const textContainer = document.getElementById(`reader-text-${pageNum}`);
      if (!textContainer || !this.searchTerm) return;

      const spans = textContainer.querySelectorAll('span');
      spans.forEach(span => {
        const text = span.textContent;
        const lower = text.toLowerCase();
        if (lower.includes(this.searchTerm)) {
          span.classList.add('highlight');
        }
      });
    },

    /**
     * Zen Mode Interactive Page Jump Logic
     */
    startZenPageEdit() {
      const btn = document.getElementById('readerZenPageBtn');
      const input = document.getElementById('readerZenPageInput');
      if (!input) return;
      if (btn) btn.style.display = 'none';
      input.style.display = 'inline-block';
      input.value = this.currentPage;
      input.max = this.totalCount || 1;
      setTimeout(() => {
        input.focus();
        input.select();
      }, 30);
    },

    commitZenPageEdit() {
      const btn = document.getElementById('readerZenPageBtn');
      const input = document.getElementById('readerZenPageInput');
      if (!input) return;
      const targetPage = parseInt(input.value, 10);
      if (!isNaN(targetPage) && targetPage >= 1 && targetPage <= (this.totalCount || 1)) {
        this.goToPage(targetPage);
      }
      input.style.display = 'none';
      if (btn) btn.style.display = 'inline-block';
    },

    handleZenPageInputKey(e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        this.commitZenPageEdit();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        const btn = document.getElementById('readerZenPageBtn');
        const input = document.getElementById('readerZenPageInput');
        if (input) input.style.display = 'none';
        if (btn) btn.style.display = 'inline-block';
      }
    },

    /**
     * Keyboard Navigation Bindings.
     */
    bindKeyHandlers() {
      this.unbindKeyHandlers();

      this.keyHandlerBound = (e) => {
        const modal = document.getElementById('omniReaderModal');
        if (!modal || modal.style.display !== 'flex') return;

        // Scoped Trap: Prevent document-level navigation shortcuts (Alt+1..4, etc.) from firing
        e.stopPropagation();

        // Skip if typing in an input
        const activeTag = document.activeElement ? document.activeElement.tagName : '';
        if (['INPUT', 'TEXTAREA', 'SELECT'].includes(activeTag)) {
          if (e.key === 'Escape') {
            document.activeElement.blur();
            if (this.isSearching) this.closeSearch();
          }
          return;
        }

        const key = e.key.toLowerCase();

        if (key === 'escape') {
          e.preventDefault();
          if (this.isSearching) {
            this.closeSearch();
          } else if (this.isZenMode) {
            this.toggleZen(false);
          } else {
            this.close();
          }
        } else if (key === 'j' || key === 'arrowdown') {
          e.preventDefault();
          const vp = document.getElementById('omniReaderViewport');
          if (this.layoutMode === 'continuous' && vp) {
            vp.scrollBy({ top: 120, behavior: 'smooth' });
          } else {
            this.nextPage();
          }
        } else if (key === 'k' || key === 'arrowup') {
          e.preventDefault();
          const vp = document.getElementById('omniReaderViewport');
          if (this.layoutMode === 'continuous' && vp) {
            vp.scrollBy({ top: -120, behavior: 'smooth' });
          } else {
            this.prevPage();
          }
        } else if (key === 'n' || key === ']' || (key === ' ' && !e.shiftKey)) {
          e.preventDefault();
          this.nextPage();
        } else if (key === 'p' || key === '[' || (key === ' ' && e.shiftKey)) {
          e.preventDefault();
          this.prevPage();
        } else if (key === 'g') {
          e.preventDefault();
          if (this.isZenMode) {
            this.startZenPageEdit();
          } else {
            const input = document.getElementById('readerPageInput');
            if (input) {
              input.focus();
              input.select();
            }
          }
        } else if (key === 'w') {
          e.preventDefault();
          this.onZoomSelectChange('fit-width');
        } else if (key === 'd') {
          e.preventDefault();
          this.cycleTheme();
        } else if (key === 'z') {
          e.preventDefault();
          this.toggleZen();
        } else if (key === 'r') {
          e.preventDefault();
          this.rotateClockwise();
        } else if (key === 't') {
          e.preventDefault();
          this.toggleSidebar();
        } else if (key === 'f' && (e.ctrlKey || e.metaKey)) {
          e.preventDefault();
          this.toggleSearch();
        } else if (key === '/') {
          e.preventDefault();
          this.toggleSearch();
        } else if (key === '+' || key === '=') {
          e.preventDefault();
          this.zoomIn();
        } else if (key === '-') {
          e.preventDefault();
          this.zoomOut();
        }
      };

      window.addEventListener('keydown', this.keyHandlerBound, true);
    },

    unbindKeyHandlers() {
      if (this.keyHandlerBound) {
        window.removeEventListener('keydown', this.keyHandlerBound, true);
        this.keyHandlerBound = null;
      }
    }
  };

  // Helper escape
  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  // Expose to window
  window.OmniReader = OmniReader;
})();
