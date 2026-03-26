import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from path_loss_models import compute_path_loss
import time

def place_gsm_stations():
    print("Loading coverage data...")
    df_b = pd.read_csv('buildings_gsm_coverage.csv')
    df_old_s = pd.read_csv('base_station_wue.csv')
    
    # GSM threshold 130 dB
    THRESHOLD = 130.0
    GSM_MAX_RADIUS_M = 1260.0
    
    uncovered = df_b[df_b['nearest_gsm_pl_db'] > THRESHOLD].copy()
    num_uncovered = len(uncovered)
    print(f"Buildings completely uncovered or with poor GSM signal (> {THRESHOLD} dB): {num_uncovered} ({num_uncovered/len(df_b)*100:.1f}%)")
    
    if num_uncovered == 0:
        print("All buildings have sufficient GSM coverage!")
        return
        
    print(f"Cellular coverage approach: Greedy Set Cover (Radius: {GSM_MAX_RADIUS_M}m) to guarantee 100% GSM coverage.")
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True)
    
    b_utm = np.array([transformer.transform(r['@lon'], r['@lat']) for _, r in uncovered.iterrows()])
    candidates_utm = b_utm.copy()
    is_uncovered = np.ones(len(b_utm), dtype=bool)
    
    print("Building spatial tree for candidate resolution...")
    tree = cKDTree(b_utm)
    candidate_covers = tree.query_ball_tree(cKDTree(candidates_utm), r=GSM_MAX_RADIUS_M)
    
    new_stations_utm = []
    
    print("Running greedy optimization loop...")
    start_time = time.time()
    
    while is_uncovered.any():
        best_candidate_idx = -1
        max_cover_count = -1
        
        for i, covered_indices in enumerate(candidate_covers):
            current_cover_count = np.sum(is_uncovered[covered_indices])
            if current_cover_count > max_cover_count:
                max_cover_count = current_cover_count
                best_candidate_idx = i
                
        if max_cover_count == 0:
            break
            
        new_stations_utm.append(candidates_utm[best_candidate_idx])
        is_uncovered[candidate_covers[best_candidate_idx]] = False

    elapsed = time.time() - start_time
    print(f"Greedy algorithm finished in {elapsed:.1f}s. Total new GSM Macro Cells: {len(new_stations_utm)}")
    
    new_stations = []
    for i, (ux, uy) in enumerate(new_stations_utm):
        lon, lat = inv_transformer.transform(ux, uy)
        new_stations.append({
            'radio': 'GSM',
            'mcc': 262,
            'net': 1,
            'area': 0,
            'cell': f'NEW_GSM_MACRO_{i+1}',
            'unit': 0,
            'lon': float(lon),
            'lat': float(lat),
            'range': 2000,
            'samples': 100,
            'changeable': 1,
            'created': 0,
            'updated': 0,
            'averageSignal': 0
        })
    
    df_new_s = pd.DataFrame(new_stations)
    
    cols = df_old_s.columns
    for c in cols:
        if c not in df_new_s.columns:
            df_new_s[c] = np.nan
    df_new_s = df_new_s[cols]
    
    df_combined = pd.concat([df_old_s, df_new_s], ignore_index=True)
    df_combined.to_csv('base_station_wue.csv', index=False)
    print(f"\nSaved {len(new_stations_utm)} NEW base stations.")

if __name__ == '__main__':
    place_gsm_stations()
