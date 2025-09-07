"""
Pydantic models for request/response validation
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional


class InitGridRequest(BaseModel):
    bbox: List[float] = Field(..., description="[minLat, minLon, maxLat, maxLon]")
    resolution_m: float = Field(5.0, description="Grid cell size in meters")
    use_overpass: bool = Field(True, description="Fetch real OSM buildings via Overpass API")


class InitGridResponse(BaseModel):
    grid_id: str
    rows: int
    cols: int
    resolution_m: float
    bbox: List[float]
    buildings_geojson: Dict[str, Any]
    projection: str


class LatLon(BaseModel):
    lat: float
    lon: float


class RouteRequest(BaseModel):
    grid_id: str
    start: LatLon
    goal: LatLon
    speed_mps: float = Field(10.0, ge=0.5, le=50.0, description="Speed in meters per second")
    battery_wh: float = Field(160.0, ge=10.0, description="Battery capacity in Watt-hours")
    payload_kg: float = Field(0.5, ge=0.0, description="Payload weight in kilograms")
    wind_mps: float = Field(0.0, description="Wind speed in meters per second")
    height_penalty_per_m: float = Field(0.0, ge=0.0, description="Height penalty per meter")


class RouteResponse(BaseModel):
    path_geojson: Dict[str, Any]
    distance_m: float
    travel_time_s: float
    energy_wh: float
    battery_used_pct: float
    nodes_expanded: int
    search_time_ms: float