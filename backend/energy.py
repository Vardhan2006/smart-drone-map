"""
Energy consumption model for drone flight
Physics-inspired model with quadratic drag component
"""

# Energy model constants
# Base energy consumption per meter (accounts for hovering/basic flight)
ENERGY_BASE_WH_PER_M = 0.015

# Drag coefficient for velocity-dependent energy (quadratic with speed)
ENERGY_DRAG_COEFFICIENT = 0.0004  # Wh·s²/m³

# Wind resistance factor
WIND_PENALTY_FACTOR = 0.02


def calculate_energy(distance_m: float, speed_mps: float, payload_kg: float = 0.0, 
                    wind_mps: float = 0.0) -> float:
    """
    Calculate energy consumption for drone flight
    
    Physics model: energy_per_meter = a + b * v²
    where:
    - a = base energy for hovering/maintaining altitude
    - b = drag coefficient (air resistance increases with v²)
    - v = velocity in m/s
    
    Args:
        distance_m: Total distance in meters
        speed_mps: Speed in meters per second
        payload_kg: Payload weight in kilograms (affects base consumption)
        wind_mps: Wind speed in meters per second
    
    Returns:
        Total energy consumption in Watt-hours
    """
    # Base energy per meter (increases slightly with payload)
    payload_factor = 1.0 + (payload_kg * 0.1)  # 10% increase per kg
    base_energy = ENERGY_BASE_WH_PER_M * payload_factor
    
    # Velocity-dependent energy (quadratic drag)
    drag_energy = ENERGY_DRAG_COEFFICIENT * (speed_mps ** 2)
    
    # Total energy per meter
    energy_per_meter = base_energy + drag_energy
    
    # Calculate total energy
    total_energy = distance_m * energy_per_meter
    
    # Apply wind penalty (headwind increases consumption)
    wind_factor = 1.0 + (WIND_PENALTY_FACTOR * abs(wind_mps))
    total_energy *= wind_factor
    
    return total_energy


def estimate_flight_time(distance_m: float, speed_mps: float) -> float:
    """
    Calculate flight time in seconds
    
    Args:
        distance_m: Total distance in meters
        speed_mps: Speed in meters per second
    
    Returns:
        Flight time in seconds
    """
    if speed_mps <= 0:
        return float('inf')
    
    return distance_m / speed_mps


def calculate_power_draw(speed_mps: float, payload_kg: float = 0.0) -> float:
    """
    Calculate instantaneous power draw in Watts
    
    Args:
        speed_mps: Current speed in meters per second
        payload_kg: Payload weight in kilograms
    
    Returns:
        Power draw in Watts
    """
    # Energy per meter at current speed
    payload_factor = 1.0 + (payload_kg * 0.1)
    base_energy = ENERGY_BASE_WH_PER_M * payload_factor
    drag_energy = ENERGY_DRAG_COEFFICIENT * (speed_mps ** 2)
    energy_per_meter = base_energy + drag_energy
    
    # Power = Energy per meter * Speed (meters per second)
    # Convert from Wh/m to W
    power_watts = energy_per_meter * speed_mps * 3600  # 3600 to convert hours to seconds
    
    return power_watts