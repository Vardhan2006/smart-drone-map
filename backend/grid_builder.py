"""
Grid builder module for rasterizing map areas and marking obstacles
"""

import numpy as np
import requests
from typing import List, Tuple, Optional, Dict, Any
from shapely.geometry import Polygon, Point, box
from shapely.ops import transform
import pyproj
import json


class GridBuilder:
    def __init__(self, bbox: List[float], resolution_m: float = 5.0, use_overpass: bool = True):
        """
        Initialize grid builder
        bbox: [minLat, minLon, maxLat, maxLon]
        resolution_m: Grid cell size in meters
        """
        self.bbox = bbox
        self.resolution_m = resolution_m
        self.use_overpass = use_overpass
        
        # Setup projections
        self.proj_latlon = pyproj.Proj('epsg:4326')
        self.proj_mercator = pyproj.Proj('epsg:3857')
        self.transformer_to_mercator = pyproj.Transformer.from_proj(
            self.proj_latlon, self.proj_mercator, always_xy=True
        )
        self.transformer_to_latlon = pyproj.Transformer.from_proj(
            self.proj_mercator, self.proj_latlon, always_xy=True
        )
        
        # Grid properties (will be set in initialize)
        self.grid = None
        self.rows = 0
        self.cols = 0
        self.min_x = 0
        self.min_y = 0
        self.max_x = 0
        self.max_y = 0
        self.buildings = []
        
    def initialize(self) -> Dict[str, Any]:
        """Initialize grid and fetch building data"""
        # Convert bbox to mercator
        min_lon, min_lat = self.transformer_to_mercator.transform(self.bbox[1], self.bbox[0])
        max_lon, max_lat = self.transformer_to_mercator.transform(self.bbox[3], self.bbox[2])
        
        self.min_x = min_lon
        self.min_y = min_lat
        self.max_x = max_lon
        self.max_y = max_lat
        
        # Calculate grid dimensions
        width_m = self.max_x - self.min_x
        height_m = self.max_y - self.min_y
        
        self.cols = int(np.ceil(width_m / self.resolution_m))
        self.rows = int(np.ceil(height_m / self.resolution_m))
        
        # Initialize grid (0 = free, 1 = obstacle)
        self.grid = np.zeros((self.rows, self.cols), dtype=np.uint8)
        
        # Fetch and rasterize buildings
        if self.use_overpass:
            self.buildings = self.fetch_buildings_overpass()
        else:
            self.buildings = self.get_sample_buildings()
        
        self.rasterize_buildings()
        
        # Convert buildings to GeoJSON
        buildings_geojson = self.buildings_to_geojson()
        
        return {
            "rows": self.rows,
            "cols": self.cols,
            "resolution_m": self.resolution_m,
            "bbox": self.bbox,
            "buildings_geojson": buildings_geojson
        }
    
    def fetch_buildings_overpass(self) -> List[Polygon]:
        """Fetch building footprints from OpenStreetMap via Overpass API"""
        try:
            # Overpass query for buildings
            query = f"""
            [out:json][timeout:25];
            (
              way["building"]({self.bbox[0]},{self.bbox[1]},{self.bbox[2]},{self.bbox[3]});
              relation["building"]({self.bbox[0]},{self.bbox[1]},{self.bbox[2]},{self.bbox[3]});
            );
            out body;
            >;
            out skel qt;
            """
            
            response = requests.get(
                "https://overpass-api.de/api/interpreter",
                params={"data": query},
                timeout=30
            )
            
            if response.status_code != 200:
                print(f"Overpass API error: {response.status_code}, using sample data")
                return self.get_sample_buildings()
            
            data = response.json()
            
            # Parse nodes
            nodes = {}
            for element in data.get("elements", []):
                if element["type"] == "node":
                    nodes[element["id"]] = (element["lon"], element["lat"])
            
            # Parse ways and create polygons
            buildings = []
            for element in data.get("elements", []):
                if element["type"] == "way" and "nodes" in element:
                    coords = []
                    for node_id in element["nodes"]:
                        if node_id in nodes:
                            lon, lat = nodes[node_id]
                            # Convert to mercator
                            x, y = self.transformer_to_mercator.transform(lon, lat)
                            coords.append((x, y))
                    
                    if len(coords) >= 3:
                        buildings.append(Polygon(coords))
            
            if not buildings:
                print("No buildings found in Overpass response, using sample data")
                return self.get_sample_buildings()
                
            return buildings
            
        except Exception as e:
            print(f"Error fetching from Overpass: {e}, using sample data")
            return self.get_sample_buildings()
    
    def get_sample_buildings(self) -> List[Polygon]:
        """Generate sample building polygons as fallback"""
        buildings = []
        
        # Create some random buildings within the bbox
        np.random.seed(42)  # For reproducibility
        num_buildings = 15
        
        for _ in range(num_buildings):
            # Random center within bbox (in mercator)
            center_x = np.random.uniform(self.min_x + 50, self.max_x - 50)
            center_y = np.random.uniform(self.min_y + 50, self.max_y - 50)
            
            # Random size
            width = np.random.uniform(20, 60)
            height = np.random.uniform(20, 60)
            
            # Create rectangular building
            building = box(
                center_x - width/2,
                center_y - height/2,
                center_x + width/2,
                center_y + height/2
            )
            buildings.append(building)
        
        return buildings
    
    def rasterize_buildings(self):
        """Mark grid cells that intersect with buildings as obstacles"""
        for building in self.buildings:
            # Get building bounds
            minx, miny, maxx, maxy = building.bounds
            
            # Convert to grid indices
            min_col = max(0, int((minx - self.min_x) / self.resolution_m))
            max_col = min(self.cols - 1, int((maxx - self.min_x) / self.resolution_m))
            min_row = max(0, int((miny - self.min_y) / self.resolution_m))
            max_row = min(self.rows - 1, int((maxy - self.min_y) / self.resolution_m))
            
            # Check each cell in the bounding box
            for row in range(min_row, max_row + 1):
                for col in range(min_col, max_col + 1):
                    # Create cell polygon
                    cell_x = self.min_x + col * self.resolution_m
                    cell_y = self.min_y + row * self.resolution_m
                    cell = box(
                        cell_x,
                        cell_y,
                        cell_x + self.resolution_m,
                        cell_y + self.resolution_m
                    )
                    
                    # Mark as obstacle if intersects with building
                    if cell.intersects(building):
                        self.grid[row, col] = 1
    
    def buildings_to_geojson(self) -> Dict[str, Any]:
        """Convert buildings to GeoJSON format"""
        features = []
        
        for building in self.buildings:
            # Convert coordinates back to lat/lon
            coords_latlon = []
            for x, y in building.exterior.coords:
                lon, lat = self.transformer_to_latlon.transform(x, y)
                coords_latlon.append([lon, lat])
            
            feature = {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [coords_latlon]
                },
                "properties": {
                    "type": "building"
                }
            }
            features.append(feature)
        
        return {
            "type": "FeatureCollection",
            "features": features
        }
    
    def latlon_to_grid(self, lat: float, lon: float) -> Optional[Tuple[int, int]]:
        """Convert lat/lon to grid cell indices"""
        # Convert to mercator
        x, y = self.transformer_to_mercator.transform(lon, lat)
        
        # Check bounds
        if x < self.min_x or x > self.max_x or y < self.min_y or y > self.max_y:
            return None
        
        # Convert to grid indices
        col = int((x - self.min_x) / self.resolution_m)
        row = int((y - self.min_y) / self.resolution_m)
        
        # Ensure within bounds
        col = max(0, min(self.cols - 1, col))
        row = max(0, min(self.rows - 1, row))
        
        return (row, col)
    
    def grid_to_latlon(self, row: int, col: int) -> Tuple[float, float]:
        """Convert grid cell indices to lat/lon (center of cell)"""
        # Get center of cell in mercator
        x = self.min_x + (col + 0.5) * self.resolution_m
        y = self.min_y + (row + 0.5) * self.resolution_m
        
        # Convert to lat/lon
        lon, lat = self.transformer_to_latlon.transform(x, y)
        
        return (lat, lon)