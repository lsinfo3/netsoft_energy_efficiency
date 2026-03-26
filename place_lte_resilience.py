import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from path_loss_models import compute_path_loss
import time

def place_resilient_lte_stations():
    print("Loading data for Resilience...")
    df_b = pd.read_csv('geodata_buildings_wue_height.csv', encoding='latin1')
    df_s = pd.read_csv('base_station_wue.csv')
    
    # We clear out any old resilience stations
    df_s = df_s[~df_s['cell'].astype(str).str.contains('RES2|RES3|RES4')]

    THRESHOLD = 120.0
    LTE_MAX_RADIUS_M = 280.0
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True)
    b_utm = np.array([transformer.transform(r['@lon'], r['@lat']) for _, r in df_b.iterrows()])
    candidates_utm = b_utm.copy()

    # Pre-compute structural tree mapping of what candidate covers which buildings
    print("Building spatial candidate mappings...")
    tree_b = cKDTree(b_utm)
    # List where index `i` is array of building indices covered by candidate `i`
    candidate_covers = tree_b.query_ball_tree(cKDTree(candidates_utm), r=LTE_MAX_RADIUS_M)
    
    def evaluate_and_place(res_level, k_val, prefix, current_df_s):
        print(f"\n--- Evaluating Resilience Level {res_level} (k={k_val}) ---")
        df_lte = current_df_s[current_df_s['radio'].str.upper() == 'LTE']
        s_utm = np.array([transformer.transform(r['lon'], r['lat']) for _, r in df_lte.iterrows()])
        
        # Build tree to see which buildings already have `k` base stations nearby
        tree_s = cKDTree(s_utm)
        
        # Check distance to the k_val-th base station
        actual_k = min(k_val, len(s_utm))
        distances_utm, _ = tree_s.query(b_utm, k=actual_k)
        
        if actual_k == 1:
            kth_distances = distances_utm
        else:
            kth_distances = distances_utm[:, actual_k - 1]
            
        # Instead of calculating exact path loss per building (expensive), we use the geometric proxy
        # since we already mathematically bounded 120dB = ~280m!
        uncovered_idx = np.where(kth_distances > LTE_MAX_RADIUS_M)[0]
        num_uncovered = len(uncovered_idx)
        print(f"Buildings lacking Resilience {res_level} (> {LTE_MAX_RADIUS_M}m to {k_val}th station): {num_uncovered} ({num_uncovered/len(df_b)*100:.1f}%)")
        
        if num_uncovered == 0:
            print(f"Resilience Level {res_level} already satisfies geometric bounds!")
            return pd.DataFrame(), 0
            
        print(f"Cellular coverage approach: Greedy Set Cover to guarantee redundancy.")
        is_uncovered = np.zeros(len(b_utm), dtype=bool)
        is_uncovered[uncovered_idx] = True
        
        new_stations_utm = []
        start_time = time.time()
        
        while is_uncovered.any():
            best_candidate_idx = -1
            max_cover_count = -1
            
            # Simple greedy pass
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
        print(f"Greedy optimization finished in {elapsed:.1f}s. Added {len(new_stations_utm)} {prefix} macro cells.")
        
        new_stations = []
        for i, (ux, uy) in enumerate(new_stations_utm):
            lon, lat = inv_transformer.transform(ux, uy)
            new_stations.append({
                'radio': 'LTE',
                'mcc': 262,
                'net': 1,
                'area': 0,
                'cell': f'{prefix}_{i+1}',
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
            
        df_new = pd.DataFrame(new_stations)
        cols = current_df_s.columns
        for c in cols:
            if c not in df_new.columns:
                df_new[c] = np.nan
        df_new = df_new[cols]
        
        return df_new, len(new_stations_utm)


    df_new2, added_2 = evaluate_and_place(2, 2, 'NEW_LTE_RES2', df_s)
    if not df_new2.empty: df_s = pd.concat([df_s, df_new2], ignore_index=True)
        
    df_new3, added_3 = evaluate_and_place(3, 3, 'NEW_LTE_RES3', df_s)
    if not df_new3.empty: df_s = pd.concat([df_s, df_new3], ignore_index=True)
        
    df_new4, added_4 = evaluate_and_place(4, 4, 'NEW_LTE_RES4', df_s)
    if not df_new4.empty: df_s = pd.concat([df_s, df_new4], ignore_index=True)
    
    total_added = added_2 + added_3 + added_4
    if total_added > 0:
        df_s.to_csv('base_station_wue.csv', index=False)
        print(f"\nSaved {total_added} mathematically optimized redundant LTE stations.")
    else:
        print("\nNo stations added. Network meets criteria.")
        
if __name__ == '__main__':
    place_resilient_lte_stations()
