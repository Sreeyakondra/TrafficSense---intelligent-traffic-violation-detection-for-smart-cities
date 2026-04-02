const BASE_URL = 'http://127.0.0.1:8000';

// Chart instances
let violationChart = null;
let vehicleChart = null;
let timeChart = null;

// Initialize Chart defaults
Chart.defaults.color = '#94a3b8';
Chart.defaults.font.family = "'Inter', sans-serif";

// Format timestamp
function formatTimestamp(isoString) {
    if (!isoString) return '--';
    const date = new Date(isoString);
    return date.toLocaleString();
}

// Format violation types for display
function formatViolationDisplay(type) {
    if (!type) return 'Unknown';
    if (type === 'no_helmet_pillion') return 'No Helmet Pillion';
    if (type === 'no_helmet') return 'No Helmet';
    if (type === 'signal_jump') return 'Signal Jump';

    return type.split('_').map(word =>
        word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
    ).join(' ');
}

// Map of violation types to tags
function getViolationTag(type) {
    const formattedType = formatViolationDisplay(type);
    return `<span class="tag" data-type="${type}">${formattedType}</span>`;
}

async function fetchStats() {
    try {
        const response = await fetch(`${BASE_URL}/stats/summary`);
        if (!response.ok) throw new Error('Network response was not ok');
        const data = await response.json();

        // Update DOM with animation class
        updateStat('total-violations', data.total_violations !== undefined ? data.total_violations : '--');
        updateStat('helmet-violations', data.helmet_violations !== undefined ? data.helmet_violations : '--');
        updateStat('violations-today', data.violations_today !== undefined ? data.violations_today : '--');
    } catch (error) {
        console.error('Error fetching stats:', error);
    }
}

async function fetchSystemStatus() {
    try {
        const response = await fetch(`${BASE_URL}/system/status`);
        if (!response.ok) throw new Error('Network response was not ok');
        const data = await response.json();

        const statusBanner = document.getElementById('status-banner');
        const statusText = document.getElementById('status-text');
        const statusDot = document.getElementById('status-dot');

        if (statusBanner && statusText && statusDot) {
            if (data.status === 'OFFLINE') {
                statusBanner.className = 'status-indicator offline';
                statusText.innerText = '⚠ Edge Device Offline';
            } else {
                statusBanner.className = 'status-indicator online';
                statusText.innerText = 'System Healthy';
            }
        }
    } catch (error) {
        console.error('Error fetching system status:', error);
        const statusBanner = document.getElementById('status-banner');
        const statusText = document.getElementById('status-text');

        if (statusBanner && statusText) {
            statusBanner.className = 'status-indicator offline';
            statusText.innerText = '⚠ Cloud API Offline';
        }
    }
}

function updateStat(id, value) {
    const el = document.getElementById(id);
    if (!el) return;

    // Animate only if value changed
    if (el.innerText != value) {
        el.innerText = value;
        el.classList.remove('updated');
        // Trigger reflow
        void el.offsetWidth;
        el.classList.add('updated');
    }
}

async function fetchViolations() {
    try {
        const response = await fetch(`${BASE_URL}/violations`);
        if (!response.ok) throw new Error('Network response was not ok');
        const data = await response.json();

        // Support either an array of items or an object with an items array
        let violations = [];
        if (Array.isArray(data)) {
            violations = data;
        } else if (data && Array.isArray(data.items)) {
            violations = data.items;
        } else if (data && Array.isArray(data.violations)) {
            violations = data.violations;
        }

        // Sort by ID descending (most recently received first)
        violations.sort((a, b) => b.id - a.id);

        // Update Charts
        updateCharts(violations);

        // Display recent 15 violations
        const recentViolations = violations.slice(0, 15);

        const tbody = document.querySelector('#violations-table tbody');
        if (!tbody) return;

        if (recentViolations.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: var(--text-secondary);">No violations found</td></tr>';
            return;
        }

        // Get currently displayed IDs to figure out what's new
        const existingRows = Array.from(tbody.querySelectorAll('tr[data-id]'));
        const existingIds = existingRows.map(row => row.getAttribute('data-id'));

        // Identify new rows missing from DOM
        const newViolations = recentViolations.filter(v => !existingIds.includes(String(v.id)));

        // If nothing is new, do nothing to prevent flashing DOM
        if (newViolations.length === 0 && existingRows.length > 0) {
            return;
        }

        // We have changes. If it's the very first load or empty state, just build it fresh
        if (existingIds.length === 0) {
            tbody.innerHTML = '';
            recentViolations.forEach(v => {
                const tr = document.createElement('tr');
                tr.setAttribute('data-id', v.id);

                let evidenceHtml = '<span class="no-evidence">No Evidence</span>';
                if (v.evidence_id) {
                    evidenceHtml = `<button class="btn-evidence" onclick="showEvidenceModal('${v.evidence_id}')">View Evidence</button>`;
                }

                tr.innerHTML = `
                    <td>${v.id || '--'}</td>
                    <td>${formatTimestamp(v.timestamp)}</td>
                    <td>${getViolationTag(v.violation_type)}</td>
                    <td>${v.vehicle_type || '--'}</td>
                    <td>${evidenceHtml}</td>
                `;
                tbody.appendChild(tr);
            });
            return;
        }

        // Otherwise safely prepend new rows to the top
        newViolations.reverse().forEach(v => {
            const tr = document.createElement('tr');
            tr.setAttribute('data-id', v.id);
            tr.classList.add('fade-in-row');

            let evidenceHtml = '<span class="no-evidence">No Evidence</span>';
            if (v.evidence_id) {
                evidenceHtml = `<button class="btn-evidence" onclick="showEvidenceModal('${v.evidence_id}')">View Evidence</button>`;
            }

            tr.innerHTML = `
                <td>${v.id || '--'}</td>
                <td>${formatTimestamp(v.timestamp)}</td>
                <td>${getViolationTag(v.violation_type)}</td>
                <td>${v.vehicle_type || '--'}</td>
                <td>${evidenceHtml}</td>
            `;
            tbody.insertBefore(tr, tbody.firstChild);
        });

        // Trim off excess rows silently at the bottom
        const allRows = Array.from(tbody.querySelectorAll('tr[data-id]'));
        if (allRows.length > 15) {
            for (let i = 15; i < allRows.length; i++) {
                allRows[i].remove();
            }
        }

    } catch (error) {
        console.error('Error fetching violations:', error);
    }
}

function updateCharts(violations) {
    if (!violations || violations.length === 0) return;

    const violationCounts = {};
    const vehicleCounts = {};
    const timeCounts = {};

    violations.forEach(v => {
        // Violations count
        const vType = formatViolationDisplay(v.violation_type);
        violationCounts[vType] = (violationCounts[vType] || 0) + 1;

        // Vehicle count
        const vehType = v.vehicle_type || 'Unknown';
        vehicleCounts[vehType] = (vehicleCounts[vehType] || 0) + 1;

        // Time count (group by day and hour)
        if (v.received_at || v.timestamp) {
            const date = new Date(v.received_at || v.timestamp);
            const timeKey = `${date.getFullYear()}-${(date.getMonth() + 1).toString().padStart(2, '0')}-${date.getDate().toString().padStart(2, '0')} ${date.getHours().toString().padStart(2, '0')}:00`;
            timeCounts[timeKey] = (timeCounts[timeKey] || 0) + 1;
        }
    });

    renderViolationChart(violationCounts);
    renderVehicleChart(vehicleCounts);
    renderTimeChart(timeCounts);
}

function renderViolationChart(data) {
    const ctx = document.getElementById('violation-pie-chart').getContext('2d');
    const labels = Object.keys(data);
    const values = Object.values(data);

    if (violationChart) {
        violationChart.data.labels = labels;
        violationChart.data.datasets[0].data = values;
        violationChart.update();
        return;
    }

    violationChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: values,
                backgroundColor: ['#ef4444', '#f59e0b'],
                borderWidth: 0,
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'bottom' }
            },
            cutout: '70%'
        }
    });
}

function renderVehicleChart(data) {
    const ctx = document.getElementById('vehicle-bar-chart').getContext('2d');
    const labels = Object.keys(data);
    const values = Object.values(data);

    if (vehicleChart) {
        vehicleChart.data.labels = labels;
        vehicleChart.data.datasets[0].data = values;
        vehicleChart.update();
        return;
    }

    vehicleChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Vehicles',
                data: values,
                backgroundColor: '#3b82f6',
                borderRadius: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: { beginAtZero: true, grid: { color: 'rgba(255, 255, 255, 0.1)' } },
                x: { grid: { display: false } }
            }
        }
    });
}

function renderTimeChart(data) {
    const ctx = document.getElementById('time-line-chart').getContext('2d');

    // Sort time keys
    const rawLabels = Object.keys(data).sort();
    const values = rawLabels.map(key => data[key]);

    // Format visual labels to MM/DD HH:MM
    const labels = rawLabels.map(key => {
        const [datePart, timePart] = key.split(' ');
        if (!datePart || !timePart) return key;
        const parts = datePart.split('-');
        if (parts.length === 3) return `${parts[1]}/${parts[2]} ${timePart}`;
        return key;
    });

    if (timeChart) {
        timeChart.data.labels = labels;
        timeChart.data.datasets[0].data = values;
        timeChart.update();
        return;
    }

    timeChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: 'Violations',
                data: values,
                borderColor: '#10b981',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                borderWidth: 2,
                fill: true,
                tension: 0.4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: { beginAtZero: true, grid: { color: 'rgba(255, 255, 255, 0.1)' }, ticks: { precision: 0 } },
                x: { grid: { color: 'rgba(255, 255, 255, 0.05)' } }
            }
        }
    });
}

function updateDashboard() {
    fetchSystemStatus();
    fetchStats();
    fetchViolations();
}

// Evidence modal
function showEvidenceModal(evidenceId) {
    const modal = document.getElementById('evidence-modal');
    const img = document.getElementById('evidence-img');
    if (modal && img) {
        img.src = `${BASE_URL}/evidence/${evidenceId}`;
        modal.style.display = 'block';
    }
}

function closeEvidenceModal() {
    const modal = document.getElementById('evidence-modal');
    if (modal) {
        modal.style.display = 'none';
        document.getElementById('evidence-img').src = '';
    }
}

// Close modal when clicking outside
window.onclick = function (event) {
    const modal = document.getElementById('evidence-modal');
    if (event.target === modal) {
        closeEvidenceModal();
    }
}

// Initial fetch
document.addEventListener('DOMContentLoaded', () => {
    updateDashboard();

    // Auto-refresh every 5 seconds
    setInterval(updateDashboard, 5000);
});
