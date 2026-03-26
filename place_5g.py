import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
import time

def place_5g_stations():
    print("Loading coverage data for 5G Baseline...")
    df_b = pd.read_csv('geodata_buildings_wue_height.csv', encoding='latin1')
    df_s = pd.read_csv('base_station_wue.csv')
    
    # Reset any previous generated 5G base stations
    df_s = df_s[~df_s['cell'].astype(str).str.startswith('NEW_5G_MACRO_')]
    
    # Based on 3GPP UMa at 3.5 GHz (115 dB threshold = 200m geometric constraint)
    MAX_RADIUS_M = 200.0
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True)
    
    b_utm = np.array([transformer.transform(r['@lon'], r['@lat']) for _, r in df_b.iterrows()])
    candidates_utm = b_utm.copy()
    
    df_5g = df_s[df_s['radio'].str.upper() == 'NR']
    if len(df_5g) > 0:
        s_utm = np.array([transformer.transform(r['lon'], r['lat']) for _, r in df_5g.iterrows()])
        tree_s = cKDTree(s_utm)
        distances_utm, _ = tree_s.query(b_utm, k=1)
        uncovered_idx = np.where(distances_utm > MAX_RADIUS_M)[0]
    else:
        # If there are no 5G stations at all, all buildings are uncovered
        uncovered_idx = np.arange(len(b_utm))
        
    num_uncovered = len(uncovered_idx)
    print(f"Buildings completely uncovered (> {MAX_RADIUS_M}m to nearest 5G): {num_uncovered} ({num_uncovered/len(df_b)*100:.1f}%)")
    
    if num_uncovered == 0:
        print("All buildings have sufficient 5G coverage!")
        df_s.to_csv('base_station_wue.csv', index=False)
        return
        
    print(f"Cellular coverage approach: Greedy Set Cover (Radius: {MAX_RADIUS_M}m) to guarantee 100% 5G baseline coverage.")
    
    is_uncovered = np.zeros(len(b_utm), dtype=bool)
    is_uncovered[uncovered_idx] = True
    
    print("Building spatial tree for candidate resolution...")
    tree = cKDTree(b_utm)
    candidate_covers = tree.query_ball_tree(cKDTree(candidates_utm), r=MAX_RADIUS_M)
    
    new_stations_utm = []
    
    print("Running greedy optimization loop...")
    start_time = time.time()
    
    while is_uncovered.any():
        best_candidate_idx = -1
        max_cover_count = -1
        
        # Check all candidates to see who covers the most remaining uncovered buildings
        for i, covered_indices in enumerate(candidate_covers):
            current_cover_count = np.sum(is_uncovered[covered_indices])
            if current_cover_count > max_cover_count:
                max_cover_count = current_cover_count
                best_candidate_idx = i
                
        if max_cover_count == 0:
            break
            
        new_stations_utm.append(candidates_utm[best_candidate_idx])
        is_uncovered[candidate_covers[best_candidate_idx]] = False
        
        if len(new_stations_utm) % 250 == 0:
            print(f"  Placed {len(new_stations_utm)} stations so far. Remaining uncovered: {is_uncovered.sum()}")

    elapsed = time.time() - start_time
    print(f"Greedy algorithm finished in {elapsed:.1f}s. Total new 5G Macro Cells: {len(new_stations_utm)}")
    
    new_stations = []
    for i, (ux, uy) in enumerate(new_stations_utm):
        lon, lat = inv_transformer.transform(ux, uy)
        new_stations.append({
            'radio': 'NR',
            'mcc': 262,
            'net': 1,
            'area': 0,
            'cell': f'NEW_5G_MACRO_{i+1}',
            'unit': 0,
            'lon': float(lon),
            'lat': float(lat),
            'range': 500,
            'samples': 100,
            'changeable': 1,
            'created': 0,
            'updated': 0,
            'averageSignal': 0
        })
    
    df_new_s = pd.DataFrame(new_stations)
    
    cols = df_s.columns
    for c in cols:
        if c not in df_new_s.columns:
            df_new_s[c] = np.nan
    df_new_s = df_new_s[cols]
    
    df_combined = pd.concat([df_s, df_new_s], ignore_index=True)
    df_combined.to_csv('base_station_wue.csv', index=False)
    print(f"\nSaved {len(new_stations_utm)} NEW baseline 5G stations.")

if __name__ == '__main__':
    place_5g_stations()
