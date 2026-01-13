/**
 * SentinelSight - Main Application JavaScript
 * Handles API calls, UI updates, and user interactions
 */

class SentinelSightApp {
    constructor() {
        this.apiBase = '/api';
        this.cameras = [];
        this.events = [];
        this.currentPage = 1;
        this.pageSize = 20;
        this.refreshInterval = null;

        this.init();
    }

    async init() {
        console.log('🎯 SentinelSight initializing...');

        // Setup navigation
        this.setupNavigation();

        // Setup event listeners
        this.setupEventListeners();

        // Load initial data
        await this.loadDashboardData();

        // Start auto-refresh
        this.startAutoRefresh();

        console.log('✅ SentinelSight initialized');
    }

    // ==================== Navigation ====================

    setupNavigation() {
        const tabs = document.querySelectorAll('.nav-tab');
        tabs.forEach(tab => {
            tab.addEventListener('click', () => {
                const viewId = tab.dataset.view;
                this.switchView(viewId);

                // Update active tab
                tabs.forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
            });
        });
    }

    switchView(viewId) {
        // Hide all views
        document.querySelectorAll('.view').forEach(view => {
            view.classList.remove('active');
        });

        // Show selected view
        const targetView = document.getElementById(`view-${viewId}`);
        if (targetView) {
            targetView.classList.add('active');
        }

        // Load view-specific data
        switch (viewId) {
            case 'dashboard':
                this.loadDashboardData();
                break;
            case 'cameras':
                this.loadCamerasTable();
                break;
            case 'events':
                this.loadEventsGrid();
                break;
            case 'zones':
                this.loadZonesView();
                break;
            case 'analytics':
                this.loadAnalyticsView();
                break;
            case 'settings':
                this.loadSettingsView();
                break;
        }
    }

    // ==================== Event Listeners ====================

    setupEventListeners() {
        // Add camera buttons
        document.getElementById('add-camera-btn')?.addEventListener('click', () => {
            this.openModal('add-camera-modal');
        });
        document.getElementById('add-camera-btn-2')?.addEventListener('click', () => {
            this.openModal('add-camera-modal');
        });
        document.getElementById('add-first-camera-btn')?.addEventListener('click', () => {
            this.openModal('add-camera-modal');
        });

        // Zone rule type change
        document.getElementById('zone-rule')?.addEventListener('change', (e) => {
            const loiterParams = document.getElementById('loiter-params');
            loiterParams.style.display = e.target.value === 'loitering' ? 'block' : 'none';
        });

        // Zone camera select
        document.getElementById('zone-camera-select')?.addEventListener('change', (e) => {
            this.onZoneCameraSelect(e.target.value);
        });

        // Heatmap camera select
        document.getElementById('heatmap-camera-select')?.addEventListener('change', (e) => {
            this.onHeatmapCameraSelect(e.target.value);
        });
    }

    // ==================== API Calls ====================

    async fetchApi(endpoint, options = {}) {
        try {
            const response = await fetch(`${this.apiBase}${endpoint}`, {
                headers: {
                    'Content-Type': 'application/json',
                    ...options.headers
                },
                ...options
            });

            if (!response.ok) {
                throw new Error(`API error: ${response.status}`);
            }

            // Handle 204 No Content
            if (response.status === 204) {
                return null;
            }

            return await response.json();
        } catch (error) {
            console.error('API Error:', error);
            throw error;
        }
    }

    // ==================== Dashboard ====================

    async loadDashboardData() {
        try {
            // Load cameras
            const camerasData = await this.fetchApi('/cameras');
            this.cameras = camerasData.cameras || [];
            this.renderCameraGrid();

            // Load recent events
            await this.loadEvents();

            // Update stats
            await this.updateStats();

        } catch (error) {
            console.error('Failed to load dashboard:', error);
            this.showToast('Failed to load dashboard data', 'error');
        }
    }

    async updateStats() {
        try {
            const health = await this.fetchApi('/health');

            document.getElementById('stat-cameras-online').textContent = health.cameras_online || 0;

            // Update system status
            const statusDot = document.querySelector('.system-status .status-dot');
            const statusText = document.querySelector('.system-status .status-text');

            if (health.status === 'healthy') {
                statusDot.className = 'status-dot online';
                statusText.textContent = 'System Online';
            } else {
                statusDot.className = 'status-dot offline';
                statusText.textContent = 'System Degraded';
            }

            // Get event stats
            const statsData = await this.fetchApi('/events/stats/summary?hours=24');
            document.getElementById('stat-events-today').textContent = statsData.total_events || 0;
            document.getElementById('stat-intrusions').textContent = statsData.by_rule_type?.intrusion || 0;

            // Calculate average FPS
            const avgFps = this.cameras.reduce((sum, c) => sum + (c.fps || 0), 0) / (this.cameras.length || 1);
            document.getElementById('stat-avg-fps').textContent = avgFps.toFixed(1);

        } catch (error) {
            console.error('Failed to update stats:', error);
        }
    }

    renderCameraGrid() {
        const grid = document.getElementById('camera-grid');

        if (this.cameras.length === 0) {
            grid.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📷</span>
                    <p>No cameras configured</p>
                    <button class="btn btn-primary" onclick="app.openModal('add-camera-modal')">Add Your First Camera</button>
                </div>
            `;
            return;
        }

        grid.innerHTML = this.cameras.map(camera => `
            <div class="camera-card" data-camera-id="${camera.id}">
                <div class="camera-preview">
                    <img src="/cameras/${camera.id}/frame" 
                         onerror="this.style.display='none'; this.parentElement.querySelector('.placeholder').style.display='block';"
                         alt="${camera.name}">
                    <span class="placeholder" style="display: none;">📹</span>
                    <span class="camera-status-badge ${camera.status}">${camera.status}</span>
                </div>
                <div class="camera-info">
                    <div class="camera-name">${camera.name}</div>
                    <div class="camera-location">${camera.location || 'No location'}</div>
                    <div class="camera-meta">
                        <span>${camera.fps?.toFixed(1) || 0} FPS</span>
                        <span>${camera.zones?.length || 0} zones</span>
                    </div>
                </div>
            </div>
        `).join('');

        // Refresh frames periodically
        this.refreshCameraFrames();
    }

    refreshCameraFrames() {
        this.cameras.forEach(camera => {
            const img = document.querySelector(`.camera-card[data-camera-id="${camera.id}"] img`);
            if (img && camera.status === 'online') {
                img.src = `/cameras/${camera.id}/frame?t=${Date.now()}`;
            }
        });
    }

    // ==================== Events ====================

    async loadEvents(filters = {}) {
        try {
            let queryParams = new URLSearchParams({
                page: this.currentPage,
                page_size: this.pageSize
            });

            if (filters.camera_id) queryParams.append('camera_id', filters.camera_id);
            if (filters.rule_type) queryParams.append('rule_type', filters.rule_type);
            if (filters.from) queryParams.append('from', filters.from);
            if (filters.to) queryParams.append('to', filters.to);

            const data = await this.fetchApi(`/events?${queryParams}`);
            this.events = data.events || [];

            this.renderEventFeed();

        } catch (error) {
            console.error('Failed to load events:', error);
        }
    }

    renderEventFeed() {
        const feed = document.getElementById('event-feed');

        if (this.events.length === 0) {
            feed.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">✨</span>
                    <p>No events yet</p>
                </div>
            `;
            return;
        }

        feed.innerHTML = this.events.slice(0, 10).map(event => `
            <div class="event-item" onclick="app.showEventDetail(${event.id})">
                <div class="event-thumbnail">
                    ${event.snapshot_path ?
                `<img src="${event.snapshot_path}" alt="Event snapshot">` :
                '<span style="display: flex; align-items: center; justify-content: center; height: 100%; color: var(--text-muted);">📷</span>'
            }
                </div>
                <div class="event-details">
                    <span class="event-type ${event.rule_type}">
                        ${event.rule_type === 'intrusion' ? '🚨' : '⏱️'} ${event.rule_type}
                    </span>
                    <div class="event-camera">${event.camera_name || `Camera ${event.camera_id}`}</div>
                    <div class="event-time">${this.formatTime(event.timestamp)}</div>
                </div>
            </div>
        `).join('');
    }

    async loadEventsGrid() {
        await this.loadEvents();
        this.renderEventsGrid();
        this.updateCameraFilter();
    }

    renderEventsGrid() {
        const grid = document.getElementById('events-grid');

        if (this.events.length === 0) {
            grid.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📋</span>
                    <p>No events found</p>
                </div>
            `;
            return;
        }

        grid.innerHTML = this.events.map(event => `
            <div class="event-card" onclick="app.showEventDetail(${event.id})">
                <div class="event-card-image">
                    ${event.snapshot_path ?
                `<img src="${event.snapshot_path}" alt="Event snapshot">` :
                '<div style="display: flex; align-items: center; justify-content: center; height: 100%; background: var(--bg-secondary); color: var(--text-muted); font-size: 48px;">📷</div>'
            }
                </div>
                <div class="event-card-body">
                    <span class="event-type ${event.rule_type}">
                        ${event.rule_type === 'intrusion' ? '🚨' : '⏱️'} ${event.rule_type}
                    </span>
                    <div class="event-camera">${event.camera_name || `Camera ${event.camera_id}`}</div>
                    <div class="event-time">${this.formatTime(event.timestamp)}</div>
                    <div style="margin-top: 8px; font-size: 12px; color: var(--text-muted);">
                        ${event.object_type} • ${(event.confidence * 100).toFixed(0)}% confidence
                    </div>
                </div>
            </div>
        `).join('');
    }

    updateCameraFilter() {
        const select = document.getElementById('filter-camera');
        select.innerHTML = '<option value="">All Cameras</option>' +
            this.cameras.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
    }

    applyEventFilters() {
        const filters = {
            camera_id: document.getElementById('filter-camera').value,
            rule_type: document.getElementById('filter-rule').value,
            from: document.getElementById('filter-from').value,
            to: document.getElementById('filter-to').value
        };

        this.currentPage = 1;
        this.loadEvents(filters);
        this.renderEventsGrid();
    }

    async showEventDetail(eventId) {
        try {
            const event = await this.fetchApi(`/events/${eventId}`);

            const content = document.getElementById('event-detail-content');
            content.innerHTML = `
                <div class="event-detail">
                    <div class="event-detail-image">
                        ${event.snapshot_path ?
                    `<img src="${event.snapshot_path}" alt="Event snapshot">` :
                    '<div style="aspect-ratio: 16/9; background: var(--bg-secondary); display: flex; align-items: center; justify-content: center; font-size: 64px;">📷</div>'
                }
                    </div>
                    <div class="event-detail-meta">
                        <div class="meta-item">
                            <span class="meta-label">Event Type</span>
                            <span class="meta-value">
                                <span class="event-type ${event.rule_type}">
                                    ${event.rule_type === 'intrusion' ? '🚨' : '⏱️'} ${event.rule_type}
                                </span>
                            </span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Camera</span>
                            <span class="meta-value">${event.camera_name || `Camera ${event.camera_id}`}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Timestamp</span>
                            <span class="meta-value">${this.formatTime(event.timestamp)}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Object Type</span>
                            <span class="meta-value">${event.object_type}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Confidence</span>
                            <span class="meta-value">${(event.confidence * 100).toFixed(1)}%</span>
                        </div>
                        ${event.zone_name ? `
                        <div class="meta-item">
                            <span class="meta-label">Zone</span>
                            <span class="meta-value">${event.zone_name}</span>
                        </div>
                        ` : ''}
                        ${event.duration ? `
                        <div class="meta-item">
                            <span class="meta-label">Duration</span>
                            <span class="meta-value">${event.duration.toFixed(1)} seconds</span>
                        </div>
                        ` : ''}
                    </div>
                </div>
            `;

            this.openModal('event-detail-modal');

        } catch (error) {
            console.error('Failed to load event:', error);
            this.showToast('Failed to load event details', 'error');
        }
    }

    // ==================== Cameras ====================

    async loadCamerasTable() {
        try {
            const data = await this.fetchApi('/cameras');
            this.cameras = data.cameras || [];

            const tbody = document.getElementById('cameras-table-body');

            if (this.cameras.length === 0) {
                tbody.innerHTML = `
                    <tr>
                        <td colspan="7" style="text-align: center; padding: 40px;">
                            No cameras configured. Click "Add Camera" to get started.
                        </td>
                    </tr>
                `;
                return;
            }

            tbody.innerHTML = this.cameras.map(camera => `
                <tr>
                    <td>
                        <span class="camera-status-badge ${camera.status}" style="position: static;">
                            ${camera.status}
                        </span>
                    </td>
                    <td><strong>${camera.name}</strong></td>
                    <td>${camera.location || '-'}</td>
                    <td style="font-family: monospace; font-size: 12px; max-width: 200px; overflow: hidden; text-overflow: ellipsis;">
                        ${camera.rtsp_url}
                    </td>
                    <td>${camera.fps?.toFixed(1) || 0}</td>
                    <td>${camera.zones?.length || 0}</td>
                    <td>
                        <button class="btn btn-ghost btn-sm" onclick="app.deleteCamera(${camera.id})">Delete</button>
                    </td>
                </tr>
            `).join('');

        } catch (error) {
            console.error('Failed to load cameras:', error);
        }
    }

    async saveCamera() {
        const name = document.getElementById('camera-name').value.trim();
        const location = document.getElementById('camera-location').value.trim();
        const rtspUrl = document.getElementById('camera-rtsp').value.trim();
        const maxFps = parseInt(document.getElementById('camera-fps').value) || 10;

        if (!name || !rtspUrl) {
            this.showToast('Please fill in required fields', 'error');
            return;
        }

        try {
            await this.fetchApi('/cameras', {
                method: 'POST',
                body: JSON.stringify({
                    name,
                    location,
                    rtsp_url: rtspUrl,
                    max_fps: maxFps,
                    enabled: true
                })
            });

            this.closeModal('add-camera-modal');
            this.showToast('Camera added successfully', 'success');

            // Clear form
            document.getElementById('camera-name').value = '';
            document.getElementById('camera-location').value = '';
            document.getElementById('camera-rtsp').value = '';
            document.getElementById('camera-fps').value = '10';

            // Reload data
            await this.loadDashboardData();

        } catch (error) {
            console.error('Failed to add camera:', error);
            this.showToast('Failed to add camera', 'error');
        }
    }

    async deleteCamera(cameraId) {
        if (!confirm('Are you sure you want to delete this camera?')) {
            return;
        }

        try {
            await this.fetchApi(`/cameras/${cameraId}`, {
                method: 'DELETE'
            });

            this.showToast('Camera deleted', 'success');
            await this.loadDashboardData();
            await this.loadCamerasTable();

        } catch (error) {
            console.error('Failed to delete camera:', error);
            this.showToast('Failed to delete camera', 'error');
        }
    }

    // ==================== Zones ====================

    async loadZonesView() {
        // Load cameras for dropdown
        try {
            const data = await this.fetchApi('/cameras');
            this.cameras = data.cameras || [];

            const select = document.getElementById('zone-camera-select');
            select.innerHTML = '<option value="">-- Select Camera --</option>' +
                this.cameras.map(c => `<option value="${c.id}">${c.name}</option>`).join('');

        } catch (error) {
            console.error('Failed to load cameras for zones:', error);
        }
    }

    async onZoneCameraSelect(cameraId) {
        const zoneForm = document.getElementById('zone-form');
        const zonesList = document.getElementById('zones-list');
        const preview = document.getElementById('zone-preview');

        if (!cameraId) {
            zoneForm.style.display = 'none';
            zonesList.innerHTML = '';
            preview.innerHTML = '<div class="empty-state"><p>Select a camera to preview zones</p></div>';
            return;
        }

        zoneForm.style.display = 'block';

        // Load camera zones
        try {
            const zones = await this.fetchApi(`/cameras/${cameraId}/zones`);

            zonesList.innerHTML = zones.length ? zones.map(zone => `
                <div class="zone-item">
                    <div style="display: flex; align-items: center;">
                        <span class="zone-color-dot" style="background: ${zone.color}"></span>
                        <span>${zone.name}</span>
                        <span style="margin-left: 8px; font-size: 12px; color: var(--text-muted);">(${zone.rule_type})</span>
                    </div>
                    <button class="btn btn-ghost btn-sm" onclick="app.deleteZone(${cameraId}, ${zone.id})">×</button>
                </div>
            `).join('') : '<p style="color: var(--text-muted); text-align: center;">No zones defined</p>';

            // Update preview
            preview.innerHTML = `<img src="/cameras/${cameraId}/frame?zones=true&t=${Date.now()}" alt="Camera preview" onerror="this.parentElement.innerHTML='<div class=\\'empty-state\\'><p>Camera offline</p></div>'">`;

        } catch (error) {
            console.error('Failed to load zones:', error);
        }
    }

    async saveZone() {
        const cameraId = document.getElementById('zone-camera-select').value;
        if (!cameraId) {
            this.showToast('Please select a camera', 'error');
            return;
        }

        const name = document.getElementById('zone-name').value.trim();
        const ruleType = document.getElementById('zone-rule').value;
        const color = document.getElementById('zone-color').value;
        const coordsText = document.getElementById('zone-coordinates').value.trim();

        if (!name || !coordsText) {
            this.showToast('Please fill in zone name and coordinates', 'error');
            return;
        }

        let coordinates;
        try {
            coordinates = JSON.parse(coordsText);
            if (!Array.isArray(coordinates) || coordinates.length < 3) {
                throw new Error('Need at least 3 points');
            }
        } catch (e) {
            this.showToast('Invalid coordinates format. Use [[x1,y1], [x2,y2], ...]', 'error');
            return;
        }

        const ruleParams = {};
        if (ruleType === 'loitering') {
            ruleParams.loiter_seconds = parseInt(document.getElementById('zone-loiter-seconds').value) || 10;
        }

        try {
            await this.fetchApi(`/cameras/${cameraId}/zones`, {
                method: 'POST',
                body: JSON.stringify({
                    name,
                    zone_type: 'polygon',
                    coordinates,
                    rule_type: ruleType,
                    rule_params: ruleParams,
                    color,
                    opacity: 0.3,
                    enabled: true
                })
            });

            this.showToast('Zone created successfully', 'success');

            // Clear form
            document.getElementById('zone-name').value = '';
            document.getElementById('zone-coordinates').value = '';

            // Reload zones
            this.onZoneCameraSelect(cameraId);

        } catch (error) {
            console.error('Failed to create zone:', error);
            this.showToast('Failed to create zone', 'error');
        }
    }

    async deleteZone(cameraId, zoneId) {
        if (!confirm('Delete this zone?')) return;

        try {
            await this.fetchApi(`/cameras/${cameraId}/zones/${zoneId}`, {
                method: 'DELETE'
            });

            this.showToast('Zone deleted', 'success');
            this.onZoneCameraSelect(cameraId);

        } catch (error) {
            console.error('Failed to delete zone:', error);
            this.showToast('Failed to delete zone', 'error');
        }
    }

    // ==================== Analytics (Heatmaps) ====================

    async loadAnalyticsView() {
        try {
            const data = await this.fetchApi('/cameras');
            this.cameras = data.cameras || [];

            const select = document.getElementById('heatmap-camera-select');
            select.innerHTML = '<option value="">-- Select Camera --</option>' +
                this.cameras.map(c => `<option value="${c.id}">${c.name}</option>`).join('');

        } catch (error) {
            console.error('Failed to load cameras for analytics:', error);
        }
    }

    async onHeatmapCameraSelect(cameraId) {
        const statsDiv = document.getElementById('heatmap-stats');
        const preview = document.getElementById('heatmap-preview');

        if (!cameraId) {
            statsDiv.style.display = 'none';
            preview.innerHTML = '<div class="empty-state"><p>Select a camera to view heatmap</p></div>';
            return;
        }

        this.currentHeatmapCameraId = cameraId;
        statsDiv.style.display = 'block';

        // Load heatmap image
        preview.innerHTML = `<img src="/api/analytics/heatmaps/${cameraId}?t=${Date.now()}" 
            alt="Heatmap" 
            onerror="this.parentElement.innerHTML='<div class=\\'empty-state\\'><p>No heatmap data available yet</p></div>'">`;

        // Load stats
        try {
            const stats = await this.fetchApi(`/analytics/heatmaps/${cameraId}/stats`);
            document.getElementById('heatmap-total').textContent = stats.total_detections || 0;
            document.getElementById('heatmap-duration').textContent =
                stats.duration_hours ? `${stats.duration_hours.toFixed(1)} hours` : '-';
        } catch (error) {
            console.log('No heatmap stats yet');
        }
    }

    async saveHeatmap() {
        if (!this.currentHeatmapCameraId) return;

        try {
            const result = await this.fetchApi(`/analytics/heatmaps/${this.currentHeatmapCameraId}/save`, {
                method: 'POST'
            });
            this.showToast('Heatmap saved: ' + result.filepath, 'success');
        } catch (error) {
            this.showToast('Failed to save heatmap', 'error');
        }
    }

    async resetHeatmap() {
        if (!this.currentHeatmapCameraId) return;
        if (!confirm('Reset heatmap data? This cannot be undone.')) return;

        try {
            await this.fetchApi(`/analytics/heatmaps/${this.currentHeatmapCameraId}/reset`, {
                method: 'POST'
            });
            this.showToast('Heatmap reset', 'success');
            this.onHeatmapCameraSelect(this.currentHeatmapCameraId);
        } catch (error) {
            this.showToast('Failed to reset heatmap', 'error');
        }
    }

    // ==================== Settings (Webhooks/MQTT) ====================

    async loadSettingsView() {
        // Load webhooks
        try {
            const data = await this.fetchApi('/analytics/webhooks');
            const list = document.getElementById('webhooks-list');

            if (data.webhooks && data.webhooks.length > 0) {
                list.innerHTML = data.webhooks.map(w => `
                    <div class="zone-item">
                        <div>
                            <strong>${w.id}</strong>
                            <div style="font-size: 12px; color: var(--text-muted);">${w.url}</div>
                        </div>
                        <button class="btn btn-ghost btn-sm" onclick="app.removeWebhook('${w.id}')">×</button>
                    </div>
                `).join('');
            } else {
                list.innerHTML = '<p style="color: var(--text-muted);">No webhooks configured</p>';
            }
        } catch (error) {
            console.log('Could not load webhooks');
        }

        // Load MQTT status
        try {
            const status = await this.fetchApi('/analytics/mqtt/status');
            document.getElementById('mqtt-status-text').textContent =
                status.connected ? 'Connected' : (status.configured ? 'Configured (not connected)' : 'Not configured');
        } catch (error) {
            console.log('Could not load MQTT status');
        }
    }

    async addWebhook() {
        const id = document.getElementById('webhook-id').value.trim();
        const url = document.getElementById('webhook-url').value.trim();
        const events = document.getElementById('webhook-events').value.trim().split(',').map(e => e.trim());

        if (!id || !url) {
            this.showToast('Please fill in webhook ID and URL', 'error');
            return;
        }

        try {
            await this.fetchApi('/analytics/webhooks', {
                method: 'POST',
                body: JSON.stringify({ id, url, events })
            });

            this.showToast('Webhook added', 'success');
            document.getElementById('webhook-id').value = '';
            document.getElementById('webhook-url').value = '';
            this.loadSettingsView();
        } catch (error) {
            this.showToast('Failed to add webhook', 'error');
        }
    }

    async removeWebhook(webhookId) {
        if (!confirm('Remove this webhook?')) return;

        try {
            await this.fetchApi(`/analytics/webhooks/${webhookId}`, { method: 'DELETE' });
            this.showToast('Webhook removed', 'success');
            this.loadSettingsView();
        } catch (error) {
            this.showToast('Failed to remove webhook', 'error');
        }
    }

    async configureMqtt() {
        const broker = document.getElementById('mqtt-broker').value.trim();
        const port = parseInt(document.getElementById('mqtt-port').value) || 1883;
        const topic_prefix = document.getElementById('mqtt-topic').value.trim();
        const username = document.getElementById('mqtt-username').value.trim() || null;
        const password = document.getElementById('mqtt-password').value.trim() || null;

        if (!broker) {
            this.showToast('Please enter broker address', 'error');
            return;
        }

        try {
            await this.fetchApi('/analytics/mqtt/configure', {
                method: 'POST',
                body: JSON.stringify({ broker, port, topic_prefix, username, password, enabled: true })
            });

            this.showToast('MQTT configured', 'success');
            this.loadSettingsView();
        } catch (error) {
            this.showToast('Failed to configure MQTT', 'error');
        }
    }

    // ==================== Modals ====================

    openModal(modalId) {
        document.getElementById(modalId)?.classList.add('active');
    }

    closeModal(modalId) {
        document.getElementById(modalId)?.classList.remove('active');
    }

    // ==================== Toast Notifications ====================

    showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.innerHTML = `
            <span>${type === 'success' ? '✓' : type === 'error' ? '✗' : 'ℹ'}</span>
            <span>${message}</span>
        `;
        container.appendChild(toast);

        setTimeout(() => {
            toast.style.opacity = '0';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // ==================== Utilities ====================

    formatTime(timestamp) {
        if (!timestamp) return '-';
        const date = new Date(timestamp);
        const now = new Date();
        const diff = now - date;

        if (diff < 60000) return 'Just now';
        if (diff < 3600000) return `${Math.floor(diff / 60000)} min ago`;
        if (diff < 86400000) return `${Math.floor(diff / 3600000)} hours ago`;

        return date.toLocaleString();
    }

    startAutoRefresh() {
        // Refresh camera frames every 2 seconds
        setInterval(() => {
            if (document.getElementById('view-dashboard').classList.contains('active')) {
                this.refreshCameraFrames();
            }
        }, 2000);

        // Refresh stats every 10 seconds
        setInterval(() => {
            if (document.getElementById('view-dashboard').classList.contains('active')) {
                this.updateStats();
            }
        }, 10000);

        // Refresh events every 5 seconds
        setInterval(() => {
            if (document.getElementById('view-dashboard').classList.contains('active')) {
                this.loadEvents();
            }
        }, 5000);
    }
}

// Initialize app
const app = new SentinelSightApp();
