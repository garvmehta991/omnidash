/**
 * OmniDash Drive & Storage Client Application
 */
// State
    let vaultTree = [];
    let currentFolder = ''; // '' = root
    let selectedPaths = new Set();
    let moveTargetPaths = [];
    let selectedMoveDestination = '';
    let contextItem = null;
    let currentViewMode = (window.storage && window.storage.get('kiosk_drive_view_mode')) || localStorage.getItem('kiosk_drive_view_mode') || 'grid'; // 'grid' | 'list'

    // Drive offline state handler
    function setDriveOfflineState(isOffline) {
      const banner = document.getElementById('driveOfflineBanner');
      if (banner) {
        banner.style.display = isOffline ? 'flex' : 'none';
      }
      const uploadBtn = document.querySelector('.drive-actions-group .drive-btn-primary');
      const newFolderBtn = document.querySelector('.drive-actions-group button[onclick="promptNewFolder()"]');
      if (uploadBtn) uploadBtn.disabled = isOffline;
      if (newFolderBtn) newFolderBtn.disabled = isOffline;

      if (isOffline) {
        const emptyState = document.getElementById('driveEmptyState');
        if (emptyState) {
          emptyState.style.display = 'block';
          const title = emptyState.querySelector('.empty-state-text');
          const sub = emptyState.querySelector('.empty-state-sub');
          if (title) title.textContent = 'Drive Offline';
          if (sub) sub.textContent = 'The external vault drive is unmounted or unreachable. Connect and unlock your drive to access vault files.';
        }
        const foldersSection = document.getElementById('foldersSection');
        const filesSection = document.getElementById('filesSection');
        if (foldersSection) foldersSection.style.display = 'none';
        if (filesSection) filesSection.style.display = 'none';
      }
    }

    window.checkDriveMount = async function() {
      try {
        const res = await fetch('/api/vault/status');
        const data = await res.json();
        if (data.mounted) {
          setDriveOfflineState(false);
          await loadVault();
        } else {
          setDriveOfflineState(true);
        }
      } catch (e) {
        setDriveOfflineState(true);
      }
    };

    // Fetch Vault Data
    async function loadVault() {
      try {
        const res = await fetch('/api/vault/tree');
        if (res.status === 503) {
          setDriveOfflineState(true);
          return;
        }
        const data = await res.json();
        if (data.error === 'drive_offline') {
          setDriveOfflineState(true);
          return;
        }
        setDriveOfflineState(false);
        vaultTree = data.tree || [];
        updateVaultTelemetry(vaultTree);
        updateViewToggleUI();

        // Check if URL specifies a folder
        const urlParams = new URLSearchParams(window.location.search);
        const folderParam = urlParams.get('folder');
        if (folderParam) {
          currentFolder = folderParam;
        }

        renderCurrentView();

        // Check if URL specifies a file to preview
        const fileParam = urlParams.get('file');
        if (fileParam) {
          openFilePreview(fileParam);
        }
      } catch (e) {
        console.error('Failed to load vault tree', e);
      }
    }

    // Update Vault Storage & Usage Telemetry
    function updateVaultTelemetry(tree) {
      let totalFiles = 0;
      let totalBytes = 0;
      let notesCount = 0;
      let pdfsCount = 0;

      function traverse(items) {
        if (!items || !Array.isArray(items)) return;
        for (const item of items) {
          if (item.type === 'file') {
            totalFiles++;
            totalBytes += (item.size || 0);
            const ext = (item.name || '').split('.').pop().toLowerCase();
            if (ext === 'md' || ext === 'markdown') notesCount++;
            else if (ext === 'pdf') pdfsCount++;
          } else if (item.type === 'folder' && item.children) {
            traverse(item.children);
          }
        }
      }

      traverse(tree);

      const elTotal = document.getElementById('vaultStatTotalFiles');
      const elStorage = document.getElementById('vaultStatStorage');
      const elNotes = document.getElementById('vaultStatNotes');
      const elPdfs = document.getElementById('vaultStatPdfs');

      if (elTotal) elTotal.textContent = totalFiles;
      if (elNotes) elNotes.textContent = notesCount;
      if (elPdfs) elPdfs.textContent = pdfsCount;
      if (elStorage) {
        if (totalBytes < 1024) {
          elStorage.textContent = totalBytes + ' B';
        } else if (totalBytes < 1024 * 1024) {
          elStorage.textContent = (totalBytes / 1024).toFixed(1) + ' KB';
        } else {
          elStorage.textContent = (totalBytes / (1024 * 1024)).toFixed(1) + ' MB';
        }
      }
    }

    // View Mode Toggle (Grid vs List)
    function toggleDriveViewMode() {
      currentViewMode = currentViewMode === 'grid' ? 'list' : 'grid';
      if (window.storage) window.storage.set('kiosk_drive_view_mode', currentViewMode);
      else localStorage.setItem('kiosk_drive_view_mode', currentViewMode);
      updateViewToggleUI();
      renderCurrentView();
    }

    function updateViewToggleUI() {
      const btn = document.getElementById('driveViewToggleBtn');
      const icon = document.getElementById('viewIconMode');
      const label = document.getElementById('viewModeLabel');

      if (currentViewMode === 'grid') {
        label.textContent = 'List View';
        icon.innerHTML = `<line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line>`;
      } else {
        label.textContent = 'Grid View';
        icon.innerHTML = `<rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect>`;
      }
    }

    // Helper: Traverse tree to find folder node
    function findFolderNode(tree, path) {
      if (!path) return { name: 'Vault', path: '', children: tree };
      const parts = path.split('/');
      let curr = { children: tree };
      for (const part of parts) {
        if (!curr.children) return null;
        curr = curr.children.find(c => c.type === 'folder' && c.name === part);
        if (!curr) return null;
      }
      return curr;
    }

    let lastFtsQuery = '';
    function fetchAndRenderFts(q) {
      const ftsSec = document.getElementById('driveFtsSection');
      const ftsGrid = document.getElementById('driveFtsGrid');
      if (!ftsSec || !ftsGrid) return;

      if (!q || q.length < 2) {
        ftsSec.style.display = 'none';
        ftsGrid.innerHTML = '';
        lastFtsQuery = '';
        return;
      }

      if (q === lastFtsQuery) return;
      lastFtsQuery = q;

      fetch('/api/search?q=' + encodeURIComponent(q) + '&scope=vault&limit=15')
        .then(r => r.json())
        .then(data => {
          if (!data || !data.results || data.results.length === 0) {
            ftsSec.style.display = 'none';
            ftsGrid.innerHTML = '';
            return;
          }
          ftsGrid.innerHTML = '';
          ftsSec.style.display = 'block';

          data.results.forEach(res => {
            const card = document.createElement('div');
            card.className = 'fts-result-card';
            card.innerHTML = `
              <div class="fts-result-top">
                <span class="fts-result-title">${escapeHtml(res.title || res.path)}</span>
                <span class="fts-result-path">${escapeHtml(res.path)}</span>
              </div>
              <div class="fts-result-snippet">${res.snippet || ''}</div>
            `;
            card.addEventListener('click', () => {
              openFileViewer(res.path);
            });
            ftsGrid.appendChild(card);
          });
        })
        .catch(() => {
          ftsSec.style.display = 'none';
        });
    }

    // Render Current Directory
    function renderCurrentView() {
      const node = findFolderNode(vaultTree, currentFolder);
      const items = (node && node.children) ? node.children : [];
      const searchQuery = document.getElementById('driveSearchInput').value.toLowerCase().trim();

      renderBreadcrumbs();
      fetchAndRenderFts(searchQuery);

      let folders = items.filter(i => i.type === 'folder');
      let files = items.filter(i => i.type === 'file');

      if (searchQuery) {
        folders = folders.filter(f => f.name.toLowerCase().includes(searchQuery));
        files = files.filter(f => f.name.toLowerCase().includes(searchQuery));
      }

      const gridWrap = document.getElementById('driveGridViewWrap');
      const listWrap = document.getElementById('driveListViewWrap');
      const emptySec = document.getElementById('driveEmptyState');

      const foldersSec = document.getElementById('foldersSection');
      const filesSec = document.getElementById('filesSection');
      const foldersGrid = document.getElementById('foldersGrid');
      const filesGrid = document.getElementById('filesGrid');
      const listTable = document.getElementById('driveListTable');

      foldersGrid.innerHTML = '';
      filesGrid.innerHTML = '';
      listTable.innerHTML = '';

      if (folders.length === 0 && files.length === 0) {
        gridWrap.style.display = 'none';
        listWrap.style.display = 'none';
        emptySec.style.display = 'flex';
        updateSelectionDock();
        return;
      }

      emptySec.style.display = 'none';

      if (currentViewMode === 'grid') {
        gridWrap.style.display = 'block';
        listWrap.style.display = 'none';

        if (folders.length > 0) {
          foldersSec.style.display = 'flex';
          folders.forEach(folder => {
            foldersGrid.appendChild(createFolderCard(folder));
          });
        } else {
          foldersSec.style.display = 'none';
        }

        if (files.length > 0) {
          filesSec.style.display = 'flex';
          filesGrid.classList.toggle('few-files', files.length < 8);
          files.forEach(file => {
            filesGrid.appendChild(createFileCard(file));
          });
        } else {
          filesSec.style.display = 'none';
        }
      } else {
        gridWrap.style.display = 'none';
        listWrap.style.display = 'block';

        renderListView(folders, files, listTable);
      }

      updateSelectionDock();
    }

    // Render List View Table
    function renderListView(folders, files, container) {
      const allSelected = (folders.length + files.length > 0) &&
                          (folders.every(f => selectedPaths.has(f.path)) && files.every(f => selectedPaths.has(f.path)));

      container.innerHTML = `
        <div class="drive-list-header">
          <div class="item-checkbox ${allSelected ? 'checked' : ''}" onclick="toggleSelectAll()">
            ${allSelected ? '✓' : ''}
          </div>
          <div>Name</div>
          <div class="hide-mobile">Size</div>
          <div class="hide-mobile">Type</div>
          <div class="hide-mobile">Modified</div>
          <div style="text-align: right;">Options</div>
        </div>
      `;

      // Render Folders in List
      folders.forEach(folder => {
        const row = document.createElement('div');
        row.className = 'drive-list-row' + (selectedPaths.has(folder.path) ? ' selected' : '');
        row.dataset.path = folder.path;

        const childCount = (folder.children || []).length;
        const countStr = `${childCount} item${childCount === 1 ? '' : 's'}`;

        row.innerHTML = `
          <div class="item-checkbox ${selectedPaths.has(folder.path) ? 'checked' : ''}">
            ${selectedPaths.has(folder.path) ? '✓' : ''}
          </div>
          <div class="list-name-cell">
            <svg class="folder-svg-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#facc15" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"></path></svg>
            <div class="list-name-col">
              <span class="list-name-text">${escapeHtml(folder.name)}</span>
              <span class="list-mobile-meta od-meta"><span>${countStr}</span></span>
            </div>
          </div>
          <div class="list-meta-cell hide-mobile">—</div>
          <div class="hide-mobile"><span class="file-type-badge od-tag od-tag--pending">Folder</span></div>
          <div class="list-meta-cell hide-mobile">${countStr}</div>
          <div class="list-actions-cell">
            <button class="file-menu-btn od-btn od-btn--ghost" title="Options">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="2"></circle><circle cx="12" cy="5" r="2"></circle><circle cx="12" cy="19" r="2"></circle></svg>
            </button>
          </div>
        `;

        const chk = row.querySelector('.item-checkbox');
        if (chk) {
          chk.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleSelectItem(folder.path);
          });
        }

        const menuBtn = row.querySelector('.file-menu-btn');
        menuBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          openContextMenu(e, folder);
        });

        // Click on folder name or double-click row opens folder
        const nameCell = row.querySelector('.list-name-cell');
        nameCell.style.cursor = 'pointer';
        nameCell.addEventListener('click', (e) => {
          e.stopPropagation();
          navigateToFolder(folder.path);
        });

        row.addEventListener('dblclick', (e) => {
          e.preventDefault();
          e.stopPropagation();
          navigateToFolder(folder.path);
        });

        row.addEventListener('click', (e) => {
          if (e.target.closest('.item-checkbox') || e.target.closest('.file-menu-btn') || e.target.closest('.list-name-cell')) return;
          toggleSelectItem(folder.path);
        });

        row.addEventListener('dragover', (e) => { e.preventDefault(); row.classList.add('drag-over'); });
        row.addEventListener('dragleave', () => { row.classList.remove('drag-over'); });
        row.addEventListener('drop', async (e) => {
          e.preventDefault();
          row.classList.remove('drag-over');
          const draggedPath = e.dataTransfer.getData('text/plain');
          if (draggedPath && draggedPath !== folder.path) {
            await executeMove([draggedPath], folder.path);
          }
        });

        row.addEventListener('contextmenu', (e) => {
          e.preventDefault();
          openContextMenu(e, folder);
        });

        container.appendChild(row);
      });

      // Render Files in List
      files.forEach(file => {
        const row = document.createElement('div');
        row.className = 'drive-list-row' + (selectedPaths.has(file.path) ? ' selected' : '');
        row.dataset.path = file.path;
        row.draggable = true;

        const { badgeClass, badgeLabel, iconSvg } = getFileBadgeMeta(file);

        row.innerHTML = `
          <div class="item-checkbox ${selectedPaths.has(file.path) ? 'checked' : ''}">
            ${selectedPaths.has(file.path) ? '✓' : ''}
          </div>
          <div class="list-name-cell">
            ${iconSvg}
            <div class="list-name-col">
              <span class="list-name-text">${escapeHtml(file.name)}</span>
              <div class="list-mobile-meta od-meta"><span>${escapeHtml(file.size_str)}</span><span>${escapeHtml(file.mtime || '—')}</span></div>
            </div>
          </div>
          <div class="list-meta-cell hide-mobile">${escapeHtml(file.size_str)}</div>
          <div class="hide-mobile"><span class="file-type-badge ${badgeClass}">${badgeLabel}</span></div>
          <div class="list-meta-cell hide-mobile">${escapeHtml(file.mtime || '—')}</div>
          <div class="list-actions-cell">
            <button class="file-preview-btn od-btn od-btn--ghost" title="Preview">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
            </button>
            <button class="file-menu-btn od-btn od-btn--ghost" title="Options">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="2"></circle><circle cx="12" cy="5" r="2"></circle><circle cx="12" cy="19" r="2"></circle></svg>
            </button>
          </div>
        `;

        const fileChk = row.querySelector('.item-checkbox');
        if (fileChk) {
          fileChk.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleSelectItem(file.path);
          });
        }

        row.querySelector('.file-preview-btn').addEventListener('click', (e) => {
          e.stopPropagation();
          openFilePreview(file.path);
        });

        const menuBtn = row.querySelector('.file-menu-btn');
        menuBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          openContextMenu(e, file);
        });

        // Click file name or double click row opens preview!
        const nameCell = row.querySelector('.list-name-cell');
        nameCell.style.cursor = 'pointer';
        nameCell.title = 'Click or Double-click to preview';
        nameCell.addEventListener('click', (e) => {
          e.stopPropagation();
          openFilePreview(file.path);
        });

        row.addEventListener('dblclick', (e) => {
          e.preventDefault();
          e.stopPropagation();
          openFilePreview(file.path);
        });

        row.addEventListener('click', (e) => {
          if (e.target.closest('.file-preview-btn') || e.target.closest('.file-menu-btn') || e.target.closest('.list-name-cell')) return;
          toggleSelectItem(file.path);
        });

        row.addEventListener('dragstart', (e) => {
          e.dataTransfer.setData('text/plain', file.path);
        });

        row.addEventListener('contextmenu', (e) => {
          e.preventDefault();
          openContextMenu(e, file);
        });

        container.appendChild(row);
      });
    }

    // Breadcrumbs rendering
    function renderBreadcrumbs() {
      const container = document.getElementById('driveBreadcrumbs');
      container.innerHTML = '';

      // If inside a folder, show a clear back button
      if (currentFolder) {
        const backBtn = document.createElement('button');
        backBtn.className = 'drive-btn';
        backBtn.style.padding = '4px 9px';
        backBtn.style.marginRight = '6px';
        backBtn.style.fontSize = '0.78rem';
        backBtn.title = 'Back to parent folder (Backspace)';
        backBtn.innerHTML = `
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
          <span>Back</span>
        `;
        backBtn.onclick = () => navigateUpFolder();
        container.appendChild(backBtn);
      }

      const rootCrumb = document.createElement('span');
      rootCrumb.className = 'crumb-item' + (currentFolder === '' ? ' active' : '');
      rootCrumb.innerHTML = `
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>
        <span>Vault</span>
      `;
      rootCrumb.onclick = () => navigateToFolder('');
      container.appendChild(rootCrumb);

      if (!currentFolder) return;

      const parts = currentFolder.split('/');
      let builtPath = '';

      parts.forEach((part, index) => {
        builtPath = builtPath ? builtPath + '/' + part : part;
        const isLast = index === parts.length - 1;

        const sep = document.createElement('span');
        sep.className = 'crumb-sep';
        sep.textContent = '/';
        container.appendChild(sep);

        const crumb = document.createElement('span');
        crumb.className = 'crumb-item' + (isLast ? ' active' : '');
        crumb.textContent = part;
        const targetPath = builtPath;
        if (!isLast) {
          crumb.onclick = () => navigateToFolder(targetPath);
        }
        container.appendChild(crumb);
      });
    }

    function navigateToFolder(path, pushHistory = true) {
      currentFolder = path;
      selectedPaths.clear();
      if (pushHistory) {
        const newUrl = new URL(window.location);
        if (path) {
          newUrl.searchParams.set('folder', path);
        } else {
          newUrl.searchParams.delete('folder');
        }
        window.history.pushState({ folder: path }, '', newUrl);
      }
      renderCurrentView();
    }

    function navigateUpFolder() {
      if (!currentFolder) return;
      if (currentFolder.includes('/')) {
        const parent = currentFolder.substring(0, currentFolder.lastIndexOf('/'));
        navigateToFolder(parent);
      } else {
        navigateToFolder('');
      }
    }

    // Create Folder Card (Grid)
    function createFolderCard(folder) {
      const card = document.createElement('div');
      card.className = 'folder-card' + (selectedPaths.has(folder.path) ? ' selected' : '');
      card.dataset.path = folder.path;

      const childCount = (folder.children || []).length;
      const countStr = `${childCount} item${childCount === 1 ? '' : 's'}`;

      card.innerHTML = `
        <div class="folder-main">
          <div class="item-checkbox ${selectedPaths.has(folder.path) ? 'checked' : ''}" data-path="${folder.path}">
            ${selectedPaths.has(folder.path) ? '✓' : ''}
          </div>
          <div class="folder-icon-wrap">
            <svg class="folder-svg-icon" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#facc15" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"></path>
              <line x1="2" y1="10" x2="22" y2="10" stroke="#facc15" stroke-width="1.2" opacity="0.4"></line>
            </svg>
          </div>
          <div class="folder-info">
            <span class="folder-name">${escapeHtml(folder.name)}</span>
            <span class="folder-count">${countStr}</span>
          </div>
        </div>
        <button class="file-menu-btn od-btn od-btn--ghost" title="Options">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="2"></circle><circle cx="12" cy="5" r="2"></circle><circle cx="12" cy="19" r="2"></circle></svg>
        </button>
      `;

      card.querySelector('.item-checkbox').addEventListener('click', (e) => {
        e.stopPropagation();
        toggleSelectItem(folder.path);
      });

      const menuBtn = card.querySelector('.file-menu-btn');
      menuBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        openContextMenu(e, folder);
      });

      card.addEventListener('click', (e) => {
        if (e.target.closest('.item-checkbox') || e.target.closest('.file-menu-btn')) return;
        navigateToFolder(folder.path);
      });

      card.addEventListener('dragover', (e) => {
        e.preventDefault();
        card.classList.add('drag-over');
      });
      card.addEventListener('dragleave', () => {
        card.classList.remove('drag-over');
      });
      card.addEventListener('drop', async (e) => {
        e.preventDefault();
        card.classList.remove('drag-over');
        const draggedPath = e.dataTransfer.getData('text/plain');
        if (draggedPath && draggedPath !== folder.path) {
          await executeMove([draggedPath], folder.path);
        }
      });

      card.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        openContextMenu(e, folder);
      });

      return card;
    }

    function getFileBadgeMeta(file) {
      let badgeClass = 'file-badge-default';
      let badgeLabel = (file.ext || 'file').toUpperCase();
      let iconSvg = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>`;

      if (file.is_md) {
        badgeClass = 'file-badge-md od-tag od-tag--info';
        badgeLabel = 'DOC';
        iconSvg = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>`;
      } else if (file.is_pdf) {
        badgeClass = 'file-badge-pdf od-tag od-tag--critical';
        badgeLabel = 'PDF';
        iconSvg = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#f87171" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>`;
      } else if (file.is_image || ['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'].includes(file.ext)) {
        badgeClass = 'file-badge-img od-tag od-tag--live';
        badgeLabel = 'IMG';
        iconSvg = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--ok)" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><circle cx="8.5" cy="8.5" r="1.5"></circle><polyline points="21 15 16 10 5 21"></polyline></svg>`;
      } else if (['cpp', 'c', 'h', 'hpp', 'py', 'js', 'json', 'sh'].includes(file.ext)) {
        badgeClass = 'file-badge-code od-tag od-tag--info';
        badgeLabel = file.ext.toUpperCase();
      }
      return { badgeClass, badgeLabel, iconSvg };
    }

    function findFileNode(items, targetPath) {
      if (!items || !Array.isArray(items)) return null;
      for (const item of items) {
        if (item.type === 'file' && item.path === targetPath) return item;
        if (item.type === 'folder' && item.children) {
          const found = findFileNode(item.children, targetPath);
          if (found) return found;
        }
      }
      return null;
    }

    // Create File Card (Grid)
    function createFileCard(file) {
      const card = document.createElement('div');
      card.className = 'file-card' + (selectedPaths.has(file.path) ? ' selected' : '');
      card.dataset.path = file.path;
      card.draggable = true;

      const { badgeClass, badgeLabel } = getFileBadgeMeta(file);

      card.innerHTML = `
        <div class="file-card-top">
          <div class="item-checkbox ${selectedPaths.has(file.path) ? 'checked' : ''}" data-path="${file.path}">
            ${selectedPaths.has(file.path) ? '✓' : ''}
          </div>
          <span class="file-type-badge ${badgeClass}">${badgeLabel}</span>
        </div>

        <div class="file-card-body">
          <div class="file-title" title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</div>
          <div class="file-meta-row od-meta">
            <span>${escapeHtml(file.size_str)}</span>
            <span>${escapeHtml(file.mtime || '')}</span>
          </div>
        </div>

        <div class="file-card-footer">
          <button class="file-preview-btn od-btn od-btn--ghost" title="Preview document (Double-click)">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>
            <span>Preview</span>
          </button>
          <div style="display: flex; gap: 4px;">
            <a href="${file.download_url}" target="_blank" download class="file-menu-btn od-btn od-btn--ghost" title="Download">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
            </a>
            <button class="file-menu-btn item-more-btn od-btn od-btn--ghost" title="Options">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="2"></circle><circle cx="12" cy="5" r="2"></circle><circle cx="12" cy="19" r="2"></circle></svg>
            </button>
          </div>
        </div>
      `;

      card.querySelector('.item-checkbox').addEventListener('click', (e) => {
        e.stopPropagation();
        toggleSelectItem(file.path);
      });

      card.querySelector('.file-preview-btn').addEventListener('click', (e) => {
        e.stopPropagation();
        openFilePreview(file.path);
      });

      // Click title to preview immediately
      const titleEl = card.querySelector('.file-title');
      if (titleEl) {
        titleEl.style.cursor = 'pointer';
        titleEl.title = 'Click to preview';
        titleEl.addEventListener('click', (e) => {
          e.stopPropagation();
          openFilePreview(file.path);
        });
      }

      const moreBtn = card.querySelector('.item-more-btn');
      moreBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        openContextMenu(e, file);
      });

      card.addEventListener('dblclick', (e) => {
        e.preventDefault();
        e.stopPropagation();
        openFilePreview(file.path);
      });

      card.addEventListener('click', (e) => {
        if (e.target.closest('.file-preview-btn') || e.target.closest('a') || e.target.closest('.item-more-btn') || e.target.closest('.file-title')) return;
        toggleSelectItem(file.path);
      });

      card.addEventListener('dragstart', (e) => {
        e.dataTransfer.setData('text/plain', file.path);
      });

      card.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        openContextMenu(e, file);
      });

      return card;
    }

    // Selection Handling
    function toggleSelectItem(path) {
      if (selectedPaths.has(path)) {
        selectedPaths.delete(path);
      } else {
        selectedPaths.add(path);
      }
      renderCurrentView();
    }

    function toggleSelectAll() {
      const node = findFolderNode(vaultTree, currentFolder);
      const items = (node && node.children) ? node.children : [];
      if (selectedPaths.size >= items.length && items.length > 0) {
        selectedPaths.clear();
      } else {
        items.forEach(i => selectedPaths.add(i.path));
      }
      renderCurrentView();
    }

    function clearSelection() {
      selectedPaths.clear();
      renderCurrentView();
    }

    function getSelectedPaths() {
      return Array.from(selectedPaths);
    }

    function updateSelectionDock() {
      const dock = document.getElementById('selectionDock');
      const badge = document.getElementById('dockCountBadge');
      const count = selectedPaths.size;

      if (count > 0) {
        badge.textContent = `${count} selected`;
        dock.classList.add('active');
      } else {
        dock.classList.remove('active');
      }
    }

    // File Preview Modal Handling (PDF / Image / Markdown / Code)
    async function openFilePreview(path) {
      const modal = document.getElementById('previewModal');
      const filenameEl = document.getElementById('previewFilename');
      const fileSizeEl = document.getElementById('previewFileSize');
      const wrapEl = document.getElementById('previewContentWrap');
      const dlBtn = document.getElementById('previewDownloadBtn');

      const fileName = path.split('/').pop();
      const ext = fileName.includes('.') ? fileName.split('.').pop().toLowerCase() : '';
      const fileNode = findFileNode(vaultTree, path);
      const rawUrl = '/vault/' + path.split('/').map(encodeURIComponent).join('/');

      if (filenameEl) filenameEl.textContent = fileName;
      if (fileSizeEl) fileSizeEl.textContent = fileNode && fileNode.size_str ? `(${fileNode.size_str})` : '';
      if (dlBtn) dlBtn.onclick = () => window.open(rawUrl, '_blank');

      wrapEl.innerHTML = '<div style="padding: 40px; text-align: center; color: var(--text-dim);">Loading preview...</div>';
      modal.style.display = 'flex';

      const newUrl = new URL(window.location);
      newUrl.searchParams.set('file', path);
      window.history.pushState({ file: path }, '', newUrl);

      // 1. PDF Preview
      if (ext === 'pdf') {
        if (window.OmniReader) {
          modal.style.display = 'none';
          window.OmniReader.open(rawUrl, fileName, path);
          return;
        }
        wrapEl.innerHTML = `
          <div class="preview-pdf-stage" style="width: 100%; height: 100%; display: flex; flex-direction: column;">
            <iframe src="${rawUrl}" class="preview-pdf-frame" width="100%" height="100%" style="border: none; flex: 1;" title="${escapeHtml(fileName)}">
              <div style="padding: 40px; text-align: center; color: var(--text-dim);">
                Unable to display PDF directly. <a href="${rawUrl}" target="_blank" rel="noopener noreferrer" style="color: var(--accent); text-decoration: underline;">Click here to download or open ${escapeHtml(fileName)}</a>.
              </div>
            </iframe>
          </div>
        `;
        return;
      }

      // 2. Image Preview
      if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp', 'ico'].includes(ext)) {
        wrapEl.innerHTML = `
          <div class="preview-image-stage" style="width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; padding: 20px; overflow: auto;">
            <img src="${rawUrl}" alt="${escapeHtml(fileName)}" class="preview-image-el" style="max-width: 100%; max-height: 82vh; object-fit: contain; border: 1px solid var(--line);" loading="lazy">
          </div>
        `;
        return;
      }

      // 3. Markdown / Text / Code Preview
      try {
        const res = await fetch(rawUrl);
        if (!res.ok) throw new Error('File not found');
        const text = await res.text();

        wrapEl.innerHTML = '<article class="preview-markdown-area notion-prose-content" id="previewDocContent"></article>';
        const newContentEl = document.getElementById('previewDocContent');

        if (ext === 'md' || ext === 'markdown' || ext === 'txt') {
          const rawParsed = marked.parse(text);
          const safeHtml = (typeof DOMPurify !== 'undefined' && DOMPurify.sanitize)
            ? DOMPurify.sanitize(rawParsed)
            : (window.dom && window.dom.sanitizeHtml ? window.dom.sanitizeHtml(rawParsed) : (window.sanitizeHtml ? window.sanitizeHtml(rawParsed) : escapeHtml(rawParsed)));
          newContentEl.innerHTML = text.trim() ? safeHtml : '<div style="color: var(--text-dim); text-align: center; padding: 60px; font-style: italic;">This document is empty.</div>';

          newContentEl.querySelectorAll('pre code').forEach(block => {
            hljs.highlightElement(block);
          });

          if (window.dom && window.dom.renderMath) {
            window.dom.renderMath(newContentEl);
          } else if (window.renderMathInElement) {
            renderMathInElement(newContentEl);
          }
        } else {
          newContentEl.innerHTML = text.trim() ? `<pre><code>${escapeHtml(text)}</code></pre>` : '<div style="color: var(--text-dim); text-align: center; padding: 60px; font-style: italic;">This file is empty.</div>';
          if (text.trim()) hljs.highlightElement(newContentEl.querySelector('code'));
        }
      } catch (e) {
        wrapEl.innerHTML = `<div style="padding: 40px; text-align: center; color: #ef4444;">Error loading document: ${escapeHtml(e.message)}</div>`;
      }
    }

    function closeFilePreview() {
      if (window.OmniReader) {
        const readerModal = document.getElementById('omniReaderModal');
        if (readerModal && readerModal.style.display === 'flex') {
          window.OmniReader.close();
        }
      }
      const modal = document.getElementById('previewModal');
      modal.style.display = 'none';

      const newUrl = new URL(window.location);
      newUrl.searchParams.delete('file');
      window.history.pushState({}, '', newUrl);
    }

    if (window.keyRegistry) {
        window.keyRegistry.register({
          combo: 'escape',
          priority: 65,
          scope: 'vault',
          category: 'User Vault & Storage',
          description: 'Close Preview / Back to Folder',
          displayKey: 'Esc',
          when: () => window.location.pathname.startsWith('/vault') || window.location.pathname.startsWith('/drive'),
          handler: () => {
            const readerModal = document.getElementById('omniReaderModal');
            if (readerModal && readerModal.style.display === 'flex') {
              if (window.OmniReader) window.OmniReader.close();
              return true;
            }
            const modal = document.getElementById('previewModal');
            const isPreviewOpen = modal && modal.style.display === 'flex';
            if (isPreviewOpen) {
              closeFilePreview();
              return true;
            }
            closeMoveModal();
            hideContextMenu();
            if (currentFolder) {
              navigateUpFolder();
              return true;
            }
            return false;
          }
        });

        window.keyRegistry.register({
          keys: ['backspace', 'alt+arrowleft'],
          priority: 20,
          scope: 'vault',
          category: 'User Vault & Storage',
          description: 'Navigate to Parent Folder',
          displayKey: 'Backspace',
          when: () => (window.location.pathname.startsWith('/vault') || window.location.pathname.startsWith('/drive')) && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName),
          handler: () => {
            const modal = document.getElementById('previewModal');
            const isPreviewOpen = modal && modal.style.display === 'flex';
            if (!isPreviewOpen && currentFolder) {
              navigateUpFolder();
              return true;
            }
            return false;
          }
        });
      } else {
        window.addEventListener('keydown', (e) => {
          if (['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
          const readerModal = document.getElementById('omniReaderModal');
          if (readerModal && readerModal.style.display === 'flex') {
            if (e.key === 'Escape' && window.OmniReader) {
              window.OmniReader.close();
            }
            return;
          }
          const modal = document.getElementById('previewModal');
          const isPreviewOpen = modal && modal.style.display === 'flex';
          if (e.key === 'Escape') {
            if (isPreviewOpen) {
              closeFilePreview();
            } else {
              closeMoveModal();
              hideContextMenu();
              if (currentFolder) {
                navigateUpFolder();
              }
            }
            return;
          }
          if (e.key === 'Backspace' || (e.altKey && e.key === 'ArrowLeft')) {
            if (!isPreviewOpen && currentFolder) {
              e.preventDefault();
              navigateUpFolder();
            }
          }
        });
      }

    // Browser back/forward button integration
    window.addEventListener('popstate', (e) => {
      const folder = (e.state && e.state.folder) ? e.state.folder : '';
      navigateToFolder(folder, false);
    });

    // Move Modal & Execution
    function openMoveModal(paths) {
      if (!paths || paths.length === 0) return;
      moveTargetPaths = paths;
      selectedMoveDestination = '';

      const modal = document.getElementById('moveModal');
      const title = document.getElementById('moveModalTitle');
      title.textContent = `Move ${paths.length} item${paths.length === 1 ? '' : 's'} to...`;

      const treeContainer = document.getElementById('moveFolderTree');
      treeContainer.innerHTML = '';

      const allFolders = [{ name: 'Vault (Root)', path: '' }];
      function collect(folders, prefix) {
        folders.forEach(f => {
          allFolders.push({ name: prefix + f.name, path: f.path });
          if (f.children) collect(f.children.filter(c => c.type === 'folder'), prefix + '— ');
        });
      }
      collect(vaultTree.filter(c => c.type === 'folder'), '');

      allFolders.forEach(f => {
        const item = document.createElement('div');
        item.className = 'move-target-item';
        item.innerHTML = `
          <svg class="folder-svg-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#facc15" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2Z"></path></svg>
          <span>${escapeHtml(f.name)}</span>
        `;
        item.onclick = () => {
          document.querySelectorAll('.move-target-item').forEach(i => i.classList.remove('selected'));
          item.classList.add('selected');
          selectedMoveDestination = f.path;
        };
        treeContainer.appendChild(item);
      });

      if (treeContainer.firstChild) treeContainer.firstChild.classList.add('selected');

      document.getElementById('confirmMoveBtn').onclick = async () => {
        await executeMove(moveTargetPaths, selectedMoveDestination);
        closeMoveModal();
      };

      modal.style.display = 'flex';
    }

    function closeMoveModal() {
      document.getElementById('moveModal').style.display = 'none';
    }

    async function executeMove(sources, targetFolder) {
      try {
        const res = await fetch('/api/vault/move', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source_paths: sources, target_folder: targetFolder })
        });
        const data = await res.json();
        if (data.status === 'ok') {
          selectedPaths.clear();
          await loadVault();
        } else {
          alert('Move failed: ' + (data.message || 'Unknown error'));
        }
      } catch (e) {
        console.error('Failed to move files', e);
      }
    }

    // Batch Delete
    async function batchDeleteSelected() {
      const paths = getSelectedPaths();
      if (paths.length === 0) return;
      if (!confirm(`Are you sure you want to permanently delete ${paths.length} selected item(s)?`)) return;

      try {
        const res = await fetch('/api/vault/batch-delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ paths })
        });
        const data = await res.json();
        if (data.status === 'ok') {
          selectedPaths.clear();
          await loadVault();
        }
      } catch (e) {
        console.error('Failed to delete files', e);
      }
    }

    // New Folder
    async function promptNewFolder() {
      const name = prompt('Enter new folder name:');
      if (!name) return;
      const clean = name.trim().replace(/[\\\/]/g, '_');
      const targetPath = currentFolder ? currentFolder + '/' + clean : clean;

      try {
        const res = await fetch('/api/vault/mkdir', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ path: targetPath })
        });
        if (res.ok) {
          await loadVault();
        }
      } catch (e) {}
    }

    // Upload File
    async function handleFileUpload(e) {
      const file = e.target.files[0];
      if (!file) return;

      const formData = new FormData();
      formData.append('file', file);
      if (currentFolder) {
        formData.append('path', currentFolder);
      }

      try {
        const res = await fetch('/api/vault/upload', {
          method: 'POST',
          body: formData
        });
        if (res.ok) {
          await loadVault();
        } else {
          let errData;
          try { errData = await res.json(); } catch(_) {}
          alert('Upload failed: ' + (errData && errData.message ? errData.message : res.statusText));
        }
      } catch (e) {
        console.error('Failed to upload file', e);
        alert('Upload failed: network error');
      }
      e.target.value = '';
    }

    // Context Menu Handling (Precisely Anchored to Button or Cursor)
    const ctxMenu = document.getElementById('driveContextMenu');

    function openContextMenu(e, item) {
      contextItem = item;
      ctxMenu.style.display = 'flex';

      const btn = e.currentTarget;
      const isButton = btn && (btn.classList.contains('file-menu-btn') || btn.classList.contains('item-more-btn'));

      if (isButton) {
        const rect = btn.getBoundingClientRect();
        let top = rect.bottom + 6;
        let left = rect.right - 170;
        if (left < 10) left = 10;
        if (top + 200 > window.innerHeight) {
          top = rect.top - 200;
        }
        ctxMenu.style.top = Math.max(10, top) + 'px';
        ctxMenu.style.left = left + 'px';
      } else {
        let top = e.clientY + 4;
        let left = e.clientX + 4;
        if (left + 175 > window.innerWidth) left = window.innerWidth - 180;
        if (top + 200 > window.innerHeight) top = window.innerHeight - 210;
        ctxMenu.style.top = Math.max(10, top) + 'px';
        ctxMenu.style.left = Math.max(10, left) + 'px';
      }

      document.getElementById('cxPreview').style.display = item.type === 'file' ? 'flex' : 'none';
      document.getElementById('cxDownload').style.display = item.type === 'file' ? 'flex' : 'none';
    }

    function hideContextMenu() {
      if (ctxMenu) ctxMenu.style.display = 'none';
    }

    document.addEventListener('click', hideContextMenu);

    document.getElementById('cxPreview').onclick = () => {
      if (contextItem && contextItem.type === 'file') {
        openFilePreview(contextItem.path);
      }
    };

    document.getElementById('cxDownload').onclick = () => {
      if (contextItem && contextItem.type === 'file') {
        window.open('/vault/' + contextItem.path, '_blank');
      }
    };

    document.getElementById('cxMove').onclick = () => {
      if (contextItem) {
        openMoveModal([contextItem.path]);
      }
    };

    document.getElementById('cxRename').onclick = async () => {
      if (!contextItem) return;
      const newName = prompt('Rename to:', contextItem.name);
      if (!newName || newName === contextItem.name) return;

      const dir = contextItem.path.includes('/') ? contextItem.path.substring(0, contextItem.path.lastIndexOf('/')) : '';
      const newPath = dir ? dir + '/' + newName : newName;

      try {
        const res = await fetch('/api/vault/rename', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ old_path: contextItem.path, new_path: newPath })
        });
        if (res.ok) {
          await loadVault();
        }
      } catch (e) {}
    };

    document.getElementById('cxDelete').onclick = async () => {
      if (!contextItem) return;
      if (!confirm(`Delete "${contextItem.name}"?`)) return;

      try {
        const res = await fetch('/api/vault/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ path: contextItem.path })
        });
        if (res.ok) {
          await loadVault();
        }
      } catch (e) {}
    };

    // Filter search input
    // Filter search input with 150ms debounce
    let searchDebounceTimeout = null;
    const searchInputElem = document.getElementById('driveSearchInput');
    if (searchInputElem) {
      searchInputElem.addEventListener('input', () => {
        clearTimeout(searchDebounceTimeout);
        searchDebounceTimeout = setTimeout(() => {
          renderCurrentView();
        }, 150);
      });
    }



    // Google Drive Sync handler
    let isGdriveSyncing = false;
    let gdriveSyncPollInterval = null;

    async function checkGoogleDriveSyncStatus() {
      try {
        const res = await fetch('/api/vault/sync-gdrive/status');
        if (!res.ok) return;
        const data = await res.json();
        const syncBtn = document.getElementById('driveSyncGdriveBtn');
        const syncLabel = document.getElementById('gdriveSyncLabel');
        const syncIcon = document.getElementById('gdriveSyncIcon');

        if (!syncBtn || !syncLabel || !syncIcon) return;

        if (data.running) {
          isGdriveSyncing = true;
          syncBtn.disabled = true;
          syncLabel.textContent = 'Syncing...';
          syncIcon.classList.add('drive-spinning');
          if (!gdriveSyncPollInterval) {
            gdriveSyncPollInterval = setInterval(checkGoogleDriveSyncStatus, 2500);
          }
        } else {
          if (isGdriveSyncing) {
            isGdriveSyncing = false;
            if (gdriveSyncPollInterval) {
              clearInterval(gdriveSyncPollInterval);
              gdriveSyncPollInterval = null;
            }
            syncIcon.classList.remove('drive-spinning');
            syncBtn.disabled = false;
            if (data.last_result && data.last_result.status === 'ok') {
              syncLabel.textContent = 'Synced!';
              await loadVault();
              setTimeout(() => {
                if (syncLabel.textContent === 'Synced!') syncLabel.textContent = 'Sync Drive';
              }, 3000);
            } else if (data.last_result && data.last_result.status === 'error') {
              syncLabel.textContent = 'Sync Error';
              console.error('GDrive sync error:', data.last_result.message);
              setTimeout(() => {
                if (syncLabel.textContent === 'Sync Error') syncLabel.textContent = 'Sync Drive';
              }, 4000);
            } else {
              syncLabel.textContent = 'Sync Drive';
              await loadVault();
            }
          }
        }
      } catch (err) {
        console.warn('GDrive sync status check failed:', err);
      }
    }

    window.syncGoogleDrive = async function() {
      const syncBtn = document.getElementById('driveSyncGdriveBtn');
      const syncLabel = document.getElementById('gdriveSyncLabel');
      const syncIcon = document.getElementById('gdriveSyncIcon');

      if (!syncBtn || isGdriveSyncing) return;

      try {
        syncBtn.disabled = true;
        if (syncLabel) syncLabel.textContent = 'Starting...';
        if (syncIcon) syncIcon.classList.add('drive-spinning');

        const res = await fetch('/api/vault/sync-gdrive', { method: 'POST' });
        const data = await res.json();

        if (res.status === 409 || data.status === 'started' || data.status === 'running') {
          isGdriveSyncing = true;
          if (syncLabel) syncLabel.textContent = 'Syncing...';
          if (!gdriveSyncPollInterval) {
            gdriveSyncPollInterval = setInterval(checkGoogleDriveSyncStatus, 2500);
          }
        } else if (!res.ok) {
          syncBtn.disabled = false;
          if (syncIcon) syncIcon.classList.remove('drive-spinning');
          if (syncLabel) syncLabel.textContent = 'Sync Failed';
          alert('Failed to start Google Drive sync: ' + (data.message || res.statusText));
          setTimeout(() => {
            if (syncLabel) syncLabel.textContent = 'Sync Drive';
          }, 3000);
        }
      } catch (err) {
        console.error('Failed to trigger Google Drive sync:', err);
        syncBtn.disabled = false;
        if (syncIcon) syncIcon.classList.remove('drive-spinning');
        if (syncLabel) syncLabel.textContent = 'Sync Drive';
        alert('Network error connecting to sync service');
      }
    };

    // Initial Load
    window.addEventListener('DOMContentLoaded', () => {
      loadVault();
      checkGoogleDriveSyncStatus();
    });
