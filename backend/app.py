"""
FastAPI server for Smart Drone Pathfinding
Handles grid initialization and pathfinding requests
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Optional
import uuid
import time
import numpy as np
from models import InitGridRequest, InitGridResponse, RouteRequest, RouteResponse
from grid_builder import GridBuilder
from a_star import AStarPathfinder
from energy import calculate_energy

app = FastAPI(title="Smart Drone Pathfinding API")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage for grids
grids: Dict[str, GridBuilder] = {}


@app.post("/init_grid", response_model=InitGridResponse)
async def init_grid(request: InitGridRequest):
    """
    Initialize a grid from a bounding box and fetch OSM building data
    """
    try:
        # Create unique grid ID
        grid_id = str(uuid.uuid4())
        
        # Build grid with building obstacles
        grid_builder = GridBuilder(
            bbox=request.bbox,
            resolution_m=request.resolution_m,
            use_overpass=request.use_overpass
        )
        
        # Initialize and fetch buildings
        grid_meta = grid_builder.initialize()
        
        # Store grid in memory
        grids[grid_id] = grid_builder
        
        return InitGridResponse(
            grid_id=grid_id,
            rows=grid_meta["rows"],
            cols=grid_meta["cols"],
            resolution_m=grid_meta["resolution_m"],
            bbox=grid_meta["bbox"],
            buildings_geojson=grid_meta["buildings_geojson"],
            projection="EPSG:3857 (Web Mercator)"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/route", response_model=RouteResponse)
async def find_route(request: RouteRequest):
    """
    Find optimal path using A* algorithm
    """
    try:
        # Get grid
        if request.grid_id not in grids:
            raise HTTPException(status_code=404, detail="Grid not found. Please initialize grid first.")
        
        grid_builder = grids[request.grid_id]
        
        # Convert lat/lon to grid coordinates
        start_cell = grid_builder.latlon_to_grid(request.start.lat, request.start.lon)
        goal_cell = grid_builder.latlon_to_grid(request.goal.lat, request.goal.lon)
        
        # Validate cells
        if start_cell is None:
            raise HTTPException(status_code=400, detail="Start point is outside grid bounds")
        if goal_cell is None:
            raise HTTPException(status_code=400, detail="Goal point is outside grid bounds")
        
        # Check if start/goal are not blocked
        if grid_builder.grid[start_cell[0], start_cell[1]] == 1:
            raise HTTPException(status_code=400, detail="Start point is blocked by a building")
        if grid_builder.grid[goal_cell[0], goal_cell[1]] == 1:
            raise HTTPException(status_code=400, detail="Goal point is blocked by a building")
        
        # Run A* pathfinding
        start_time = time.time()
        pathfinder = AStarPathfinder(
            grid=grid_builder.grid,
            resolution_m=grid_builder.resolution_m,
            height_penalty_per_m=request.height_penalty_per_m
        )
        
        path, nodes_expanded = pathfinder.find_path(start_cell, goal_cell)
        search_time_ms = (time.time() - start_time) * 1000
        
        if path is None:
            raise HTTPException(status_code=404, detail="No path found between start and goal")
        
        # Convert path to lat/lon coordinates
        path_coords = []
        for cell in path:
            lat, lon = grid_builder.grid_to_latlon(cell[0], cell[1])
            path_coords.append([lon, lat])  # GeoJSON uses [lon, lat]
        
        # Calculate path metrics
        distance_m = pathfinder.calculate_path_distance(path)
        travel_time_s = distance_m / request.speed_mps
        
        # Calculate energy consumption
        energy_wh = calculate_energy(
            distance_m=distance_m,
            speed_mps=request.speed_mps,
            payload_kg=request.payload_kg,
            wind_mps=request.wind_mps
        )
        
        battery_used_pct = min(100.0, (energy_wh / request.battery_wh) * 100)
        
        # Create GeoJSON LineString
        path_geojson = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": path_coords
            },
            "properties": {
                "distance_m": distance_m,
                "travel_time_s": travel_time_s
            }
        }
        
        return RouteResponse(
            path_geojson=path_geojson,
            distance_m=round(distance_m, 2),
            travel_time_s=round(travel_time_s, 2),
            energy_wh=round(energy_wh, 2),
            battery_used_pct=round(battery_used_pct, 2),
            nodes_expanded=nodes_expanded,
            search_time_ms=round(search_time_ms, 2)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "grids_in_memory": len(grids)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)