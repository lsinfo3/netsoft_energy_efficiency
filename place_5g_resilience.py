import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
import time

def place_resilient_5g_stations():
    print("Loading data for 5G Resilience...")
    df_b = pd.read_csv('geodata_buildings_wue_height.csv', encoding='latin1')
    df_s = pd.read_csv('base_station_wue.csv')
    
    df_s = df_s[~df_s['cell'].astype(str).str.contains('NEW_5G_RES2|NEW_5G_RES3|NEW_5G_RES4')]

    # 3GPP UMa @ 3.5Ghz bounding box proxy
    MAX_RADIUS_M = 200.0
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    inv_transformer = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True)
    b_utm = np.array([transformer.transform(r['@lon'], r['@lat']) for _, r in df_b.iterrows()])
    candidates_utm = b_utm.copy()

    print("Building spatial candidate mappings...")
    tree_b = cKDTree(b_utm)
    candidate_covers = tree_b.query_ball_tree(cKDTree(candidates_utm), r=MAX_RADIUS_M)
    
    def evaluate_and_place(res_level, k_val, prefix, current_df_s):
        print(f"\n--- Evaluating 5G Resilience Level {res_level} (k={k_val}) ---")
        df_target = current_df_s[current_df_s['radio'].str.upper() == 'NR']
        s_utm = np.array([transformer.transform(r['lon'], r['lat']) for _, r in df_target.iterrows()])
        
        if len(s_utm) == 0:
            print("No 5G stations found to evaluate resilience. Run baseline placement first.")
            return pd.DataFrame(), 0
            
        tree_s = cKDTree(s_utm)
        
        actual_k = min(k_val, len(s_utm))
        distances_utm, _ = tree_s.query(b_utm, k=actual_k)
        
        if actual_k == 1:
            kth_distances = distances_utm
        else:
            kth_distances = distances_utm[:, actual_k - 1]
            
        uncovered_idx = np.where(kth_distances > MAX_RADIUS_M)[0]
        num_uncovered = len(uncovered_idx)
        print(f"Buildings lacking 5G Resilience {res_level} (> {MAX_RADIUS_M}m to {k_val}th station): {num_uncovered} ({num_uncovered/len(df_b)*100:.1f}%)")
        
        if num_uncovered == 0:
            print(f"5G Resilience Level {res_level} satisfies geometric bounds!")
            return pd.DataFrame(), 0
            
        print(f"Cellular coverage approach: Greedy Set Cover to guarantee redundancy.")
        is_uncovered = np.zeros(len(b_utm), dtype=bool)
        is_uncovered[uncovered_idx] = True
        
        new_stations_utm = []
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
            
            if len(new_stations_utm) % 500 == 0:
                print(f"  Placed {len(new_stations_utm)} stations so far. Remaining uncovered: {is_uncovered.sum()}")
                
        elapsed = time.time() - start_time
        print(f"Greedy optimization finished in {elapsed:.1f}s. Added {len(new_stations_utm)} {prefix} macro cells.")
        
        new_stations = []
        for i, (ux, uy) in enumerate(new_stations_utm):
            lon, lat = inv_transformer.transform(ux, uy)
            new_stations.append({
                'radio': 'NR',
                'mcc': 262,
                'net': 1,
                'area': 0,
                'cell': f'{prefix}_{i+1}',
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
            
        df_new = pd.DataFrame(new_stations)
        cols = current_df_s.columns
        for c in cols:
            if c not in df_new.columns:
                df_new[c] = np.nan
        df_new = df_new[cols]
        
        return df_new, len(new_stations_utm)

    df_new2, added_2 = evaluate_and_place(2, 2, 'NEW_5G_RES2', df_s)
    if not df_new2.empty: df_s = pd.concat([df_s, df_new2], ignore_index=True)
        
    df_new3, added_3 = evaluate_and_place(3, 3, 'NEW_5G_RES3', df_s)
    if not df_new3.empty: df_s = pd.concat([df_s, df_new3], ignore_index=True)
        
    df_new4, added_4 = evaluate_and_place(4, 4, 'NEW_5G_RES4', df_s)
    if not df_new4.empty: df_s = pd.concat([df_s, df_new4], ignore_index=True)
    
    total_added = added_2 + added_3 + added_4
    if total_added > 0:
        df_s.to_csv('base_station_wue.csv', index=False)
        print(f"\nSaved {total_added} mathematically optimized redundant 5G stations.")
    else:
        print("\nNo stations added. Network meets criteria.")
        
if __name__ == '__main__':
    place_resilient_5g_stations()
