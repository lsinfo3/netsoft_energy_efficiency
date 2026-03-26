import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from path_loss_models import compute_path_loss

def latlon_to_utm(lat, lon, transformer):
    return transformer.transform(lon, lat)

def check_coverage():
    print("Loading data...")
    df_b = pd.read_csv('geodata_buildings_wue_height.csv', encoding='latin1')
    df_s = pd.read_csv('base_station_wue.csv')
    
    df_lte = df_s[df_s['radio'].str.upper() == 'LTE'].copy()
    print(f"Total LTE base stations: {len(df_lte)}")
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    
    b_utm = np.array([latlon_to_utm(r['@lat'], r['@lon'], transformer) for _, r in df_b.iterrows()])
    s_utm = np.array([latlon_to_utm(r['lat'], r['lon'], transformer) for _, r in df_lte.iterrows()])
    
    tree = cKDTree(s_utm)
    distances_utm, indices = tree.query(b_utm, k=1)
    
    path_losses = []
    for i, dist in enumerate(distances_utm):
        if i % 5000 == 0:
            print(f"Processed {i}/{len(df_b)} buildings...")
        # compute Path Loss to nearest LTE BS
        pl_info = compute_path_loss(
            distance_m=dist,
            radio='LTE',
            h_bs_m=30.0,
            h_ue_m=1.5,
            environment='urban',
            model='auto'
        )
        path_losses.append(pl_info['model_db'])
    
    df_b['nearest_lte_dist_m'] = distances_utm
    df_b['nearest_lte_pl_db'] = path_losses
    
    # Analyze coverage
    thresholds = [100, 110, 115, 120, 125, 130]
    print("\nCoverage Analysis:")
    for th in thresholds:
        uncovered = df_b[df_b['nearest_lte_pl_db'] > th]
        print(f"Buildings with path loss > {th} dB: {len(uncovered)} / {len(df_b)} ({len(uncovered)/len(df_b)*100:.1f}%)")
        
    print(f"\nDistances:")
    print(f"  median: {np.median(distances_utm):.1f} m")
    print(f"  mean: {np.mean(distances_utm):.1f} m")
    print(f"  max: {np.max(distances_utm):.1f} m")
    
    df_b.to_csv('buildings_lte_coverage.csv', index=False)
    print("Saved buildings_lte_coverage.csv for further use.")

if __name__ == '__main__':
    check_coverage()
