"""
A* pathfinding algorithm implementation with 8-neighbor connectivity
"""

import numpy as np
import heapq
from typing import List, Tuple, Optional, Set
import math


class AStarPathfinder:
    def __init__(self, grid: np.ndarray, resolution_m: float, height_penalty_per_m: float = 0.0):
        """
        Initialize A* pathfinder
        grid: 2D numpy array (0 = free, 1 = obstacle)
        resolution_m: Grid cell size in meters
        height_penalty_per_m: Additional cost per meter of height
        """
        self.grid = grid
        self.rows, self.cols = grid.shape
        self.resolution_m = resolution_m
        self.height_penalty_per_m = height_penalty_per_m
        
        # 8-neighbor offsets: N, S, E, W, NE, NW, SE, SW
        self.neighbors = [
            (-1, 0),  # N
            (1, 0),   # S
            (0, 1),   # E
            (0, -1),  # W
            (-1, 1),  # NE
            (-1, -1), # NW
            (1, 1),   # SE
            (1, -1)   # SW
        ]
        
        # Cost multipliers (1 for orthogonal, sqrt(2) for diagonal)
        self.neighbor_costs = [1, 1, 1, 1, math.sqrt(2), math.sqrt(2), math.sqrt(2), math.sqrt(2)]
    
    def octile_distance(self, a: Tuple[int, int], b: Tuple[int, int]) -> float:
        """
        Calculate octile distance heuristic (admissible for 8-neighbor grid)
        Returns distance in meters
        """
        dx = abs(a[0] - b[0])
        dy = abs(a[1] - b[1])
        
        # Octile distance formula
        h = (dx + dy - min(dx, dy)) * 1 + min(dx, dy) * math.sqrt(2)
        
        # Convert to meters
        return h * self.resolution_m
    
    def get_step_cost(self, from_cell: Tuple[int, int], to_cell: Tuple[int, int], 
                      neighbor_idx: int) -> float:
        """
        Calculate cost to move from one cell to another
        Returns cost in meters
        """
        # Base movement cost
        base_cost = self.neighbor_costs[neighbor_idx] * self.resolution_m
        
        # Add height penalty if applicable (simplified - using 0 for now)
        height_cost = 0  # Could be extended to use actual elevation data
        if self.height_penalty_per_m > 0:
            height_cost = self.height_penalty_per_m * 0  # Placeholder for actual height
        
        return base_cost + height_cost
    
    def find_path(self, start: Tuple[int, int], goal: Tuple[int, int]) -> Tuple[Optional[List[Tuple[int, int]]], int]:
        """
        Find optimal path from start to goal using A* algorithm
        Returns: (path, nodes_expanded) or (None, nodes_expanded) if no path exists
        """
        # Priority queue: (f_score, counter, current_cell)
        # Counter ensures FIFO for ties
        open_set = []
        counter = 0
        heapq.heappush(open_set, (0, counter, start))
        
        # Track visited cells
        closed_set: Set[Tuple[int, int]] = set()
        
        # g_score: cost from start to each cell
        g_score = {start: 0}
        
        # f_score: g + h for each cell
        f_score = {start: self.octile_distance(start, goal)}
        
        # Parent tracking for path reconstruction
        parent = {}
        
        # Track nodes expanded for metrics
        nodes_expanded = 0
        
        while open_set:
            # Get cell with lowest f_score
            _, _, current = heapq.heappop(open_set)
            
            # Skip if already processed
            if current in closed_set:
                continue
            
            nodes_expanded += 1
            
            # Check if reached goal
            if current == goal:
                # Reconstruct path
                path = []
                while current in parent:
                    path.append(current)
                    current = parent[current]
                path.append(start)
                path.reverse()
                return path, nodes_expanded
            
            # Mark as visited
            closed_set.add(current)
            
            # Explore neighbors
            for i, (dr, dc) in enumerate(self.neighbors):
                neighbor = (current[0] + dr, current[1] + dc)
                
                # Check bounds
                if (neighbor[0] < 0 or neighbor[0] >= self.rows or 
                    neighbor[1] < 0 or neighbor[1] >= self.cols):
                    continue
                
                # Check if obstacle
                if self.grid[neighbor[0], neighbor[1]] == 1:
                    continue
                
                # Skip if already visited
                if neighbor in closed_set:
                    continue
                
                # Calculate tentative g_score
                tentative_g = g_score[current] + self.get_step_cost(current, neighbor, i)
                
                # Check if this path to neighbor is better (re-parenting)
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    # Update scores
                    g_score[neighbor] = tentative_g
                    h_score = self.octile_distance(neighbor, goal)
                    f_score[neighbor] = tentative_g + h_score
                    
                    # Update parent
                    parent[neighbor] = current
                    
                    # Add to open set
                    counter += 1
                    heapq.heappush(open_set, (f_score[neighbor], counter, neighbor))
        
        # No path found
        return None, nodes_expanded
    
    def calculate_path_distance(self, path: List[Tuple[int, int]]) -> float:
        """
        Calculate total distance of path in meters
        """
        if not path or len(path) < 2:
            return 0.0
        
        total_distance = 0.0
        
        for i in range(len(path) - 1):
            current = path[i]
            next_cell = path[i + 1]
            
            # Calculate step distance
            dr = abs(next_cell[0] - current[0])
            dc = abs(next_cell[1] - current[1])
            
            if dr == 1 and dc == 1:
                # Diagonal move
                total_distance += math.sqrt(2) * self.resolution_m
            else:
                # Orthogonal move
                total_distance += self.resolution_m
        
        return total_distance