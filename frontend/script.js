/**
 * Smart Drone Pathfinding - Frontend Application
 * Handles map interaction, pathfinding visualization, and drone animation
 */

// API Configuration
const API_BASE_URL = 'http://localhost:8000';

// Global State
let map = null;
let currentGridId = null;
let startMarker = null;
let goalMarker = null;
let droneMarker = null;
let pathLine = null;
let buildingLayers = [];
let animationState = {
    isAnimating: false,
    isPaused: false,
    currentSegment: 0,
    progress: 0,
    path: [],
    animationFrame: null,
    speed: 1.0
};

// Tool modes
let currentTool = null;

// Initialize map on page load
document.addEventListener('DOMContentLoaded', initializeApp);

function initializeApp() {
    // Initialize Leaflet map
    map = L.map('map').setView([37.7749, -122.4194], 13); // Default to San Francisco
    
    // Add OpenStreetMap tiles
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        maxZoom: 19
    }).addTo(map);
    
    // Setup event listeners
    setupEventListeners();
    
    // Show initial toast
    showToast('Click "Init Grid from View" to start', 'info');
}

function setupEventListeners() {
    // Tool buttons
    document.getElementById('setStartBtn').addEventListener('click', () => setTool('start'));
    document.getElementById('setGoalBtn').addEventListener('click', () => setTool('goal'));
    document.getElementById('randomObstaclesBtn').addEventListener('click', addRandomObstacles);
    document.getElementById('clearBtn').addEventListener('click', clearAll);
    
    // Action buttons
    document.getElementById('initGridBtn').addEventListener('click', initializeGrid);
    document.getElementById('runAStarBtn').addEventListener('click', runPathfinding);
    document.getElementById('pauseResumeBtn').addEventListener('click', togglePauseResume);
    document.getElementById('stepBtn').addEventListener('click', stepAnimation);
    document.getElementById('resetPathBtn').addEventListener('click', resetPath);
    
    // Speed slider
    const speedSlider = document.getElementById('speedSlider');
    speedSlider.addEventListener('input', (e) => {
        const speed = parseFloat(e.target.value);
        document.getElementById('speedValue').textContent = speed.toFixed(1) + '×';
        animationState.speed = speed;
    });
    
    // Map click handler
    map.on('click', handleMapClick);
}

function setTool(tool) {
    // Toggle tool selection
    if (currentTool === tool) {
        currentTool = null;
        document.querySelectorAll('.tool-btn').forEach(btn => btn.classList.remove('active'));
    } else {
        currentTool = tool;
        document.querySelectorAll('.tool-btn').forEach(btn => btn.classList.remove('active'));
        if (tool === 'start') {
            document.getElementById('setStartBtn').classList.add('active');
        } else if (tool === 'goal') {
            document.getElementById('setGoalBtn').classList.add('active');
        }
    }
}

function handleMapClick(e) {
    if (!currentTool) return;
    
    const { lat, lng } = e.latlng;
    
    if (currentTool === 'start') {
        setStartPosition(lat, lng);
    } else if (currentTool === 'goal') {
        setGoalPosition(lat, lng);
    }
    
    // Clear tool selection
    currentTool = null;
    document.querySelectorAll('.tool-btn').forEach(btn => btn.classList.remove('active'));
}

function setStartPosition(lat, lng) {
    // Remove existing start marker
    if (startMarker) {
        map.removeLayer(startMarker);
    }
    
    // Create custom drone icon
    const droneIcon = L.divIcon({
        html: '🚁',
        iconSize: [32, 32],
        className: 'drone-marker'
    });
    
    startMarker = L.marker([lat, lng], { icon: droneIcon }).addTo(map);
    startMarker.bindPopup('Start Position').openPopup();
    
    showToast('Start position set', 'success');
}

function setGoalPosition(lat, lng) {
    // Remove existing goal marker
    if (goalMarker) {
        map.removeLayer(goalMarker);
    }
    
    // Create custom goal icon
    const goalIcon = L.divIcon({
        html: '🎯',
        iconSize: [32, 32],
        className: 'goal-marker'
    });
    
    goalMarker = L.marker([lat, lng], { icon: goalIcon }).addTo(map);
    goalMarker.bindPopup('Goal Position').openPopup();
    
    showToast('Goal position set', 'success');
}

async function initializeGrid() {
    try {
        // Get current map bounds
        const bounds = map.getBounds();
        const bbox = [
            bounds.getSouth(),
            bounds.getWest(),
            bounds.getNorth(),
            bounds.getEast()
        ];
        
        const resolution = parseFloat(document.getElementById('resolution').value);
        
        // Show loading state
        const btn = document.getElementById('initGridBtn');
        btn.innerHTML = '<span class="spinner"></span> Initializing...';
        btn.disabled = true;
        
        // Call API
        const response = await fetch(`${API_BASE_URL}/init_grid`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                bbox: bbox,
                resolution_m: resolution,
                use_overpass: true
            })
        });
        
        if (!response.ok) {
            throw new Error(`API error: ${response.statusText}`);
        }
        
        const data = await response.json();
        currentGridId = data.grid_id;
        
        // Clear existing buildings
        buildingLayers.forEach(layer => map.removeLayer(layer));
        buildingLayers = [];
        
        // Add buildings to map
        if (data.buildings_geojson && data.buildings_geojson.features) {
            data.buildings_geojson.features.forEach(feature => {
                const layer = L.geoJSON(feature, {
                    style: {
                        fillColor: '#34495e',
                        fillOpacity: 0.6,
                        color: '#2c3e50',
                        weight: 1
                    }
                }).addTo(map);
                buildingLayers.push(layer);
            });
        }
        
        showToast(`Grid initialized: ${data.rows}×${data.cols} cells`, 'success');
        
    } catch (error) {
        console.error('Error initializing grid:', error);
        showToast('Failed to initialize grid: ' + error.message, 'error');
    } finally {
        const btn = document.getElementById('initGridBtn');
        btn.innerHTML = '🗺️ Init Grid from View';
        btn.disabled = false;
    }
}

async function runPathfinding() {
    try {
        // Validate prerequisites
        if (!currentGridId) {
            showToast('Please initialize grid first', 'error');
            return;
        }
        
        if (!startMarker || !goalMarker) {
            showToast('Please set both start and goal positions', 'error');
            return;
        }
        
        // Get parameters
        const startPos = startMarker.getLatLng();
        const goalPos = goalMarker.getLatLng();
        const speedMultiplier = parseFloat(document.getElementById('speedSlider').value);
        const speedMps = speedMultiplier * 10; // Base speed 10 m/s
        const battery = parseFloat(document.getElementById('battery').value);
        const wind = parseFloat(document.getElementById('wind').value);
        const heightPenalty = parseFloat(document.getElementById('heightPenalty').value);
        
        // Show loading state
        const btn = document.getElementById('runAStarBtn');
        btn.innerHTML = '<span class="spinner"></span> Finding Path...';
        btn.disabled = true;
        
        // Call API
        const response = await fetch(`${API_BASE_URL}/route`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                grid_id: currentGridId,
                start: { lat: startPos.lat, lon: startPos.lng },
                goal: { lat: goalPos.lat, lon: goalPos.lng },
                speed_mps: speedMps,
                battery_wh: battery,
                payload_kg: 0.5,
                wind_mps: wind,
                height_penalty_per_m: heightPenalty
            })
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Pathfinding failed');
        }
        
        const data = await response.json();
        
        // Update metrics
        updateMetrics(data);
        
        // Draw path
        drawPath(data.path_geojson);
        
        // Start animation
        startDroneAnimation(data.path_geojson.geometry.coordinates);
        
        showToast('Path found successfully!', 'success');
        
    } catch (error) {
        console.error('Error finding path:', error);
        showToast('Failed to find path: ' + error.message, 'error');
    } finally {
        const btn = document.getElementById('runAStarBtn');
        btn.innerHTML = '🚀 Run A*';
        btn.disabled = false;
    }
}

function updateMetrics(data) {
    document.getElementById('distance').textContent = `${data.distance_m.toFixed(1)} m`;
    document.getElementById('travelTime').textContent = `${data.travel_time_s.toFixed(1)} s`;
    document.getElementById('energy').textContent = `${data.energy_wh.toFixed(2)} Wh`;
    document.getElementById('batteryUsed').textContent = `${data.battery_used_pct.toFixed(1)}%`;
    document.getElementById('nodesExpanded').textContent = data.nodes_expanded;
    document.getElementById('searchTime').textContent = `${data.search_time_ms.toFixed(1)} ms`;
}

function drawPath(pathGeojson) {
    // Remove existing path
    if (pathLine) {
        map.removeLayer(pathLine);
    }
    
    // Draw new path
    pathLine = L.geoJSON(pathGeojson, {
        style: {
            color: '#8B5CF6',
            weight: 5,
            opacity: 0.8
        }
    }).addTo(map);
}

function startDroneAnimation(coordinates) {
    // Reset animation state
    animationState.path = coordinates.map(coord => L.latLng(coord[1], coord[0]));
    animationState.currentSegment = 0;
    animationState.progress = 0;
    animationState.isAnimating = true;
    animationState.isPaused = false;
    
    // Create drone marker if not exists
    if (!droneMarker) {
        const droneIcon = L.divIcon({
            html: '🚁',
            iconSize: [32, 32],
            className: 'drone-marker'
        });
        droneMarker = L.marker(animationState.path[0], { icon: droneIcon }).addTo(map);
    } else {
        droneMarker.setLatLng(animationState.path[0]);
    }
    
    // Update pause button
    const pauseBtn = document.getElementById('pauseResumeBtn');
    pauseBtn.textContent = '⏸️ Pause';
    
    // Start animation loop
    animateDrone();
}

function animateDrone() {
    if (!animationState.isAnimating || animationState.isPaused) {
        return;
    }
    
    if (animationState.currentSegment >= animationState.path.length - 1) {
        // Animation complete
        animationState.isAnimating = false;
        showToast('Drone reached destination!', 'success');
        return;
    }
    
    const from = animationState.path[animationState.currentSegment];
    const to = animationState.path[animationState.currentSegment + 1];
    
    // Calculate interpolated position with ease-in-out
    const t = easeInOutQuad(animationState.progress);
    const lat = from.lat + (to.lat - from.lat) * t;
    const lng = from.lng + (to.lng - from.lng) * t;
    
    droneMarker.setLatLng([lat, lng]);
    
    // Update progress
    animationState.progress += 0.02 * animationState.speed; // Adjust for 60 FPS
    
    if (animationState.progress >= 1) {
        animationState.currentSegment++;
        animationState.progress = 0;
    }
    
    // Continue animation
    animationState.animationFrame = requestAnimationFrame(animateDrone);
}

function easeInOutQuad(t) {
    return t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t;
}

function togglePauseResume() {
    if (!animationState.isAnimating) return;
    
    animationState.isPaused = !animationState.isPaused;
    const pauseBtn = document.getElementById('pauseResumeBtn');
    
    if (animationState.isPaused) {
        pauseBtn.textContent = '▶️ Resume';
        if (animationState.animationFrame) {
            cancelAnimationFrame(animationState.animationFrame);
        }
    } else {
        pauseBtn.textContent = '⏸️ Pause';
        animateDrone();
    }
}

function stepAnimation() {
    if (!animationState.isAnimating || !animationState.isPaused) return;
    
    // Move to next segment
    if (animationState.currentSegment < animationState.path.length - 1) {
        animationState.currentSegment++;
        animationState.progress = 0;
        droneMarker.setLatLng(animationState.path[animationState.currentSegment]);
    }
}

function resetPath() {
    // Stop animation
    animationState.isAnimating = false;
    animationState.isPaused = false;
    
    if (animationState.animationFrame) {
        cancelAnimationFrame(animationState.animationFrame);
    }
    
    // Remove path and drone
    if (pathLine) {
        map.removeLayer(pathLine);
        pathLine = null;
    }
    
    if (droneMarker) {
        map.removeLayer(droneMarker);
        droneMarker = null;
    }
    
    // Reset metrics
    document.getElementById('distance').textContent = '-';
    document.getElementById('travelTime').textContent = '-';
    document.getElementById('energy').textContent = '-';
    document.getElementById('batteryUsed').textContent = '-';
    document.getElementById('nodesExpanded').textContent = '-';
    document.getElementById('searchTime').textContent = '-';
    
    // Reset pause button
    document.getElementById('pauseResumeBtn').textContent = '⏸️ Pause';
    
    showToast('Path reset', 'info');
}

function clearAll() {
    // Reset everything
    resetPath();
    
    // Remove markers
    if (startMarker) {
        map.removeLayer(startMarker);
        startMarker = null;
    }
    
    if (goalMarker) {
        map.removeLayer(goalMarker);
        goalMarker = null;
    }
    
    // Remove buildings
    buildingLayers.forEach(layer => map.removeLayer(layer));
    buildingLayers = [];
    
    // Reset grid
    currentGridId = null;
    
    showToast('Map cleared', 'info');
}

function addRandomObstacles() {
    // This is a demo function for testing
    // In real implementation, this would add obstacles to the backend grid
    showToast('Random obstacles feature coming soon!', 'info');
}

function showToast(message, type = 'info') {
    const toastContainer = document.getElementById('toastContainer');
    
    // Create toast element
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    
    // Add icon based on type
    let icon = 'ℹ️';
    if (type === 'success') icon = '✅';
    if (type === 'error') icon = '❌';
    
    toast.innerHTML = `<span>${icon}</span><span>${message}</span>`;
    
    // Add to container
    toastContainer.appendChild(toast);
    
    // Auto remove after 3 seconds
    setTimeout(() => {
        toast.style.animation = 'slideIn 0.3s ease reverse';
        setTimeout(() => {
            toastContainer.removeChild(toast);
        }, 300);
    }, 3000);
}