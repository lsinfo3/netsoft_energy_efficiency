import pandas as pd
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from path_loss_models import compute_path_loss

def check_gsm_coverage():
    print("Loading data...")
    df_b = pd.read_csv('geodata_buildings_wue_height.csv', encoding='latin1')
    df_s = pd.read_csv('base_station_wue.csv')
    
    df_gsm = df_s[df_s['radio'].str.upper() == 'GSM'].copy()
    print(f"Total GSM base stations: {len(df_gsm)}")
    
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32632", always_xy=True)
    
    b_utm = np.array([latlon_to_utm(r['@lat'], r['@lon'], transformer) for _, r in df_b.iterrows()])
    s_utm = np.array([latlon_to_utm(r['lat'], r['lon'], transformer) for _, r in df_gsm.iterrows()])
    
    tree = cKDTree(s_utm)
    distances_utm, indices = tree.query(b_utm, k=1)
    
    path_losses = []
    for i, dist in enumerate(distances_utm):
        if i % 5000 == 0:
            print(f"Processed {i}/{len(df_b)} buildings...")
        # compute Path Loss to nearest GSM BS
        pl_info = compute_path_loss(
            distance_m=dist,
            radio='GSM',
            h_bs_m=30.0,
            h_ue_m=1.5,
            environment='urban',
            model='auto'
        )
        path_losses.append(pl_info['model_db'])
    
    df_b['nearest_gsm_dist_m'] = distances_utm
    df_b['nearest_gsm_pl_db'] = path_losses
    
    # Analyze coverage
    # GSM uses ~900 MHz. It has better propagation than LTE (1800+ MHz). 
    # A typical threshold for GSM cell edge is 130-135 dB path loss (allowing for ~43 dBm TX, lower data rate requirements, and better sensitivity at lower frequencies).
    thresholds = [120, 125, 130, 135, 140]
    print("\nGSM Coverage Analysis:")
    for th in thresholds:
        uncovered = df_b[df_b['nearest_gsm_pl_db'] > th]
        print(f"Buildings with path loss > {th} dB: {len(uncovered)} / {len(df_b)} ({len(uncovered)/len(df_b)*100:.1f}%)")
        
    print(f"\nDistances to nearest GSM:")
    print(f"  median: {np.median(distances_utm):.1f} m")
    print(f"  mean: {np.mean(distances_utm):.1f} m")
    print(f"  max: {np.max(distances_utm):.1f} m")
    
    df_b.to_csv('buildings_gsm_coverage.csv', index=False)
    print("Saved buildings_gsm_coverage.csv for further use.")

def latlon_to_utm(lat, lon, transformer):
    return transformer.transform(lon, lat)

if __name__ == '__main__':
    check_gsm_coverage()
