import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from path_loss_models import compute_path_loss
import time

def place_lte_stations():
    print("Loading coverage data...")
    df_b = pd.read_csv('enriched_buildings.csv')
    
    # We load base_station_wue.csv but we filter out ANY "NEW" generated stations to reset the grid
    df_old_s = pd.read_csv('base_station_wue.csv')
    df_old_s = df_old_s[~df_old_s['cell'].astype(str).str.startswith('NEW_')]
    
    THRESHOLD = 120.0
    LTE_MAX_RADIUS_M = 280.0  # Derived precisely from compute_path_loss for LTE at 120dB
    
    uncovered = df_b[df_b['bs1_pathloss_db'] > THRESHOLD].copy()
    num_uncovered = len(uncovered)
    print(f"Buildings completely uncovered or with poor signal (> {THRESHOLD} dB): {num_uncovered} ({num_uncovered/len(df_b)*100:.1f}%)")
    
    if num_uncovered == 0:
        print("All buildings have sufficient LTE coverage!")
        df_old_s.to_csv('base_station_wue.csv', index=False)
        return
        
    print(f"Cellular coverage approach: Greedy Set Cover (Radius: {LTE_MAX_RADIUS_M}m) to guarantee 100% coverage.")
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True)
    
    b_utm = np.array([transformer.transform(r['@lon'], r['@lat']) for _, r in uncovered.iterrows()])
    
    # For Greedy Set Cover, we need candidate locations. 
    # To keep the problem tractable but highly optimized, we use the locations of the 
    # uncovered buildings themselves as the candidate pool for placing base stations.
    candidates_utm = b_utm.copy()
    
    # We maintain a boolean array of uncovered status
    is_uncovered = np.ones(len(b_utm), dtype=bool)
    
    # Pre-compute neighbors for every candidate within the radius
    print("Building spatial tree for candidate resolution...")
    tree = cKDTree(b_utm)
    candidate_covers = tree.query_ball_tree(cKDTree(candidates_utm), r=LTE_MAX_RADIUS_M)
    # candidate_covers[i] is a list of building indices covered by candidate i
    
    new_stations_utm = []
    
    print("Running greedy optimization loop...")
    start_time = time.time()
    
    while is_uncovered.any():
        # Find candidate that covers the maximum number of STILL uncovered buildings
        best_candidate_idx = -1
        max_cover_count = -1
        
        for i, covered_indices in enumerate(candidate_covers):
            # Only count buildings that are still uncovered
            current_cover_count = np.sum(is_uncovered[covered_indices])
            if current_cover_count > max_cover_count:
                max_cover_count = current_cover_count
                best_candidate_idx = i
                
        if max_cover_count == 0:
            # Should theoretically never happen as long as there are uncovered buildings
            break
            
        # We found the best location!
        new_stations_utm.append(candidates_utm[best_candidate_idx])
        
        # Mark all buildings it covers as resolved
        is_uncovered[candidate_covers[best_candidate_idx]] = False
        
        if len(new_stations_utm) % 50 == 0:
            print(f"  Placed {len(new_stations_utm)} stations so far. Remaining uncovered: {is_uncovered.sum()}")

    elapsed = time.time() - start_time
    print(f"Greedy algorithm finished in {elapsed:.1f}s. Total new LTE Macro Cells: {len(new_stations_utm)}")
    
    # Convert centers back to lat/lon
    new_stations = []
    for i, (ux, uy) in enumerate(new_stations_utm):
        lon, lat = inv_transformer.transform(ux, uy)
        new_stations.append({
            'radio': 'LTE',
            'mcc': 262,
            'net': 1,
            'area': 0,
            'cell': f'NEW_LTE_MACRO_{i+1}',
            'unit': 0,
            'lon': float(lon),
            'lat': float(lat),
            'range': 1000,
            'samples': 100,
            'changeable': 1,
            'created': 0,
            'updated': 0,
            'averageSignal': 0
        })
    
    df_new_s = pd.DataFrame(new_stations)
    
    # Save combined base stations
    cols = df_old_s.columns
    for c in cols:
        if c not in df_new_s.columns:
            df_new_s[c] = np.nan
    df_new_s = df_new_s[cols]
    
    df_combined = pd.concat([df_old_s, df_new_s], ignore_index=True)
    df_combined.to_csv('base_station_wue.csv', index=False)
    print(f"\nSaved {len(new_stations_utm)} NEW base stations. Rescinded all old K-Means generated towers.")

if __name__ == '__main__':
    place_lte_stations()
