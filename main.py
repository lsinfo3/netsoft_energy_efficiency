
import pandas as pd
import folium
from folium.plugins import MarkerCluster
import os
import json
import random

def create_map(csv_file='geodata_buildings_wue.csv', output_file='bavaria_map.html', mode='file'):
    """
    Reads CSV data and generates a Folium map with MarkerCluster.
    If enriched_buildings.csv exists, uses it for distance/path loss filtering.
    """
    # ------------------------------------------------------------------
    # Prefer enriched CSV if available
    # ------------------------------------------------------------------
    enriched_file = 'enriched_buildings.csv'
    if os.path.exists(enriched_file):
        src_file = enriched_file
        has_analysis = True
    elif os.path.exists(csv_file):
        src_file = csv_file
        has_analysis = False
    else:
        print(f"Error: Neither {enriched_file} nor {csv_file} found.")
        return

    # Load data
    encodings = ['utf-8', 'latin1', 'cp1252']
    df = None
    for encoding in encodings:
        try:
            df = pd.read_csv(src_file, encoding=encoding)
            print(f"Successfully read CSV with encoding: {encoding}")
            break
        except UnicodeDecodeError:
            continue
        except Exception as e:
            print(f"Error reading CSV with encoding {encoding}: {e}")
            break

    if df is None:
        print("Failed to read CSV with tried encodings.")
        return

    # Check for required columns
    required_columns = ['@lat', '@lon']
    for col in required_columns:
        if col not in df.columns:
            print(f"Error: Missing required column '{col}' in CSV.")
            return

    df = df.dropna(subset=['@lat', '@lon'])

    if df.empty:
        print("No valid data points found.")
        return

    center_lat = df['@lat'].mean()
    center_lon = df['@lon'].mean()

    m = folium.Map(location=[center_lat, center_lon], zoom_start=15)

    # ------------------------------------------------------------------
    # Buildings: embed as JS data for client-side filtering
    # ------------------------------------------------------------------
    if has_analysis:
        # Build a compact JSON array of building data for JS
        building_records = []
        for _, row in df.iterrows():
            name = row['name'] if not pd.isna(row.get('name', float('nan'))) else "Unnamed"
            street = row.get('addr:street', '')
            number = row.get('addr:housenumber', '')
            postcode = row.get('addr:postcode', '')
            address_parts = [str(p) for p in [street, number, postcode] if not pd.isna(p) and str(p).strip()]
            address = " ".join(address_parts)

            dist = row.get('bs1_dist_m', None)
            pl = row.get('bs1_pathloss_db', None)
            radio = row.get('bs1_radio', '')

            # Dummy traffic load mapping (Mbps)
            traffic_iot = round(random.uniform(0.001, 0.1), 3)

            building_records.append({
                'lat': round(float(row['@lat']), 6),
                'lon': round(float(row['@lon']), 6),
                'name': str(name),
                'address': address,
                'dist': round(float(dist), 0) if dist is not None and not pd.isna(dist) else None,
                'pl': round(float(pl), 1) if pl is not None and not pd.isna(pl) else None,
                'radio': str(radio),
                'traffic': {'iot': traffic_iot},
                'rand': round(random.random(), 4)
            })

        buildings_json = json.dumps(building_records)
        print(f"Embedded {len(building_records)} buildings for JS filtering.")

        # Distance ranges (meters) — 7 bands
        dist_ranges = [
            (0,    50,   '0–50 m'),
            (50,   100,  '50–100 m'),
            (100,  200,  '100–200 m'),
            (200,  350,  '200–350 m'),
            (350,  500,  '350–500 m'),
            (500,  750,  '500–750 m'),
            (750,  99999,'750 m+'),
        ]
        # Path loss ranges (dB) — 7 bands
        pl_ranges = [
            (0,    80,   '<80 dB'),
            (80,   90,   '80–90'),
            (90,   100,  '90–100'),
            (100,  110,  '100–110'),
            (110,  120,  '110–120'),
            (120,  130,  '120–130'),
            (130,  99999,'130+ dB'),
        ]
        # Radio technologies present in data (excluding UMTS)
        radio_techs = sorted(set(
            str(r) for r in df['bs1_radio'].dropna().unique()
            if str(r).upper() != 'UMTS'
        ))

        def chip(id_prefix, val_lo, val_hi, label, extra_class=''):
            uid = f'{id_prefix}_{str(val_lo)}_{str(val_hi)}'
            cls = f'{id_prefix}-cb chip-cb {extra_class}'.strip()
            return (
                f'<input type="checkbox" id="{uid}" class="{cls}" '
                f'value="{val_lo},{val_hi}" onchange="applyFilters()" checked '
                f'style="display:none;">'
                f'<label for="{uid}" class="chip">{label}</label>'
            )

        def radio_chip(tech):
            uid = f'radio_{tech}'
            lbl = '5G' if tech == 'NR' else tech
            is_checked = 'checked ' if tech in ['GSM', 'LTE'] else ''
            return (
                f'<input type="checkbox" id="{uid}" class="radio-cb chip-cb" '
                f'value="{tech}" onchange="applyFilters()" {is_checked}'
                f'style="display:none;">'
                f'<label for="{uid}" class="chip">{lbl}</label>'
            )

        dist_checkboxes  = ''.join(chip('dist', lo, hi, lbl) for lo, hi, lbl in dist_ranges)
        pl_checkboxes    = ''.join(chip('pl',   lo, hi, lbl) for lo, hi, lbl in pl_ranges)
        radio_checkboxes = ''.join(radio_chip(t) for t in radio_techs)

        manual_tools_html = ""
        if mode == 'manual':
            manual_tools_html = """
<div id="manual_tools_panel" class="map-card" style="
    display: flex;
    position: fixed;
    top: 90px;
    right: 15px;
    transform: translateY(-50%);
    z-index: 1000;
    flex-direction: column;
    padding: 16px;
    gap: 16px;
    background: rgba(15, 23, 42, 0.95);
    border: 1px solid rgba(244, 63, 94, 0.4);
    box-shadow: 0 10px 30px rgba(0,0,0,0.5);
    pointer-events: auto;
    width: 200px;
">
    <div style="font-size: 14px; font-weight: 700; color: #f43f5e; text-transform: uppercase; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 8px;">🖱️ placement</div>
    
    <div>
        <div style="font-size: 10px; color: #94a3b8; font-weight: 600; text-transform: uppercase; margin-bottom: 6px;">Select Tool</div>
        <div style="display: flex; flex-direction: column; gap: 6px;">
            <input type="radio" id="tool_drop_2g" name="manual_tool" class="tool-cb chip-cb" value="GSM" style="display:none;">
            <label for="tool_drop_2g" class="chip" style="width: 100%; text-align: center;">👇 2G (GSM)</label>
            
            <input type="radio" id="tool_drop_4g" name="manual_tool" class="tool-cb chip-cb" value="LTE" checked style="display:none;">
            <label for="tool_drop_4g" class="chip" style="width: 100%; text-align: center;">👇 4G (LTE)</label>
            
            <input type="radio" id="tool_drop_5g" name="manual_tool" class="tool-cb chip-cb" value="NR" style="display:none;">
            <label for="tool_drop_5g" class="chip" style="width: 100%; text-align: center;">👇 5G (NR)</label>
        </div>
    </div>
    
    <div>
        <div style="font-size: 10px; color: #94a3b8; font-weight: 600; text-transform: uppercase; margin-bottom: 6px;">Coverage Goal</div>
        <div style="background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 8px; padding: 12px; text-align: center;">
            <div id="ui_bld_uncovered" style="font-size: 26px; font-weight: 700; color: #ef4444; line-height: 1;">—</div>
            <div style="font-size: 9px; color: #fca5a5; margin-top: 4px; text-transform: uppercase; font-weight: 600;">Buildings Uncovered</div>
        </div>
    </div>
    
    <button class="chip" style="width: 100%; margin-top: 4px; background: rgba(220, 38, 38, 0.2); border-color: #dc2626; color: #fca5a5; font-weight: 600; cursor: pointer; text-align: center;" onclick="clearManualPlacements()">🗑️ Clear Map</button>
</div>
"""

        # Elevation overlay toggle chip
        elev_chip_html = (
            '<input type="checkbox" id="elev_toggle" class="elev-cb chip-cb" '
            'value="elev" onchange="applyElevFilter()" checked style="display:none;">'
            '<label for="elev_toggle" class="chip">Heatmap</label>'
        )

        filter_panel_html = f"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">

<style>
  .map-card {{
    font-family: 'Inter', system-ui, sans-serif;
    background: rgba(15, 23, 42, 0.95);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
    color: #e2e8f0;
    border: 1px solid rgba(99,102,241,0.3);
    border-radius: 12px;
    box-shadow: 0 12px 40px rgba(0,0,0,0.5), 0 0 0 1px rgba(255,255,255,0.05) inset;
    font-size: 13px;
  }}
  #filter-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: stretch;
    gap: 12px;
    padding: 14px;
  }}
  .filter-col {{
    display: flex;
    flex-direction: column;
    min-width: 140px;
    flex: 1 1 auto;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.04);
    padding: 10px 12px;
  }}
  .section-title {{
    font-weight: 600;
    font-size: 10.5px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #94a3b8;
    margin-bottom: 8px;
    white-space: nowrap;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
  }}
  .chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}
  .chip {{
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    border: 1px solid rgba(99,102,241,0.35);
    background: rgba(99,102,241,0.1);
    color: #cbd5e1;
    font-size: 11.5px;
    cursor: pointer;
    user-select: none;
    transition: all 0.15s ease;
    white-space: nowrap;
  }}
  .chip:hover {{
    background: rgba(99,102,241,0.25);
    color: #e0e7ff;
    border-color: rgba(99,102,241,0.6);
  }}
  .chip-cb:checked + .chip {{
    background: rgba(99,102,241,0.85);
    color: #ffffff;
    border-color: #818cf8;
    box-shadow: 0 0 10px rgba(99,102,241,0.4);
    font-weight: 500;
  }}
  .toggle-link {{
    font-size: 9.5px;
    color: #818cf8;
    cursor: pointer;
    text-decoration: underline;
    text-underline-offset: 2px;
    margin-left: 8px;
    font-weight: 400;
    text-transform: none;
  }}
  .toggle-link:hover {{ color: #c7d2fe; }}
  #filter-count {{
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    font-size: 11px;
    color: #94a3b8;
    white-space: nowrap;
    min-width: 80px;
    background: rgba(16, 185, 129, 0.1);
    border: 1px solid rgba(16, 185, 129, 0.2);
    border-radius: 8px;
    padding: 10px;
    flex: 0 1 auto;
  }}
  #filter-count strong {{ color: #34d399; font-size: 16px; font-weight: 700; margin-bottom: 2px; }}
  
  /* Scrollbar styling for the overlay */
  #filter-bar::-webkit-scrollbar {{ width: 6px; height: 6px; }}
  #filter-bar::-webkit-scrollbar-thumb {{ background: rgba(255,255,255,0.2); border-radius: 3px; }}
  
  #filter-bar.collapsed {{
    max-height: 0 !important;
    padding-top: 0 !important;
    padding-bottom: 0 !important;
    margin: 0 !important;
    opacity: 0;
    overflow: hidden;
  }}
  #filter-toggle-icon.collapsed {{
    transform: rotate(-90deg);
  }}
  
  .advanced-section {{
    border-top: 1px solid rgba(255,255,255,0.05);
    margin-top: 8px;
    padding-top: 8px;
    display: none;
    flex-wrap: wrap;
    gap: 12px;
  }}
  .advanced-section.open {{
    display: flex;
  }}
  .advanced-toggle-btn {{
    width: 100%;
    text-align: center;
    padding: 8px;
    color: #94a3b8;
    background: rgba(255,255,255,0.02);
    border: none;
    border-radius: 6px;
    cursor: pointer;
    font-size: 11px;
    margin-top: 4px;
    transition: background 0.2s;
  }}
  .advanced-toggle-btn:hover {{
    background: rgba(255,255,255,0.05);
    color: #e2e8f0;
  }}

  /* Range Sliders */
  .energy-slider-container {{
      display: flex;
      flex-direction: column;
      margin-bottom: 8px;
  }}
  .energy-slider-header {{
      display: flex;
      justify-content: space-between;
      color: #94a3b8;
      font-size: 11px;
      margin-bottom: 4px;
  }}
  .energy-slider-val {{
      font-weight: 600;
      color: #e2e8f0;
  }}
  input[type=range].energy-slider {{
      -webkit-appearance: none;
      width: 100%;
      height: 4px;
      background: #334155;
      border-radius: 2px;
      outline: none;
  }}
  input[type=range].energy-slider::-webkit-slider-thumb {{
      -webkit-appearance: none;
      appearance: none;
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: #0ea5e9;
      cursor: pointer;
  }}
</style>

<div id="filter-wrapper" class="map-card" style="
    position: fixed;
    top: 10px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 1000;
    width: 95%;
    max-width: 1200px;
    transition: all 0.3s ease;
">
    <!-- Header / Toggle -->
    <div id="filter-header" style="
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 12px 16px;
        cursor: pointer;
        background: rgba(255,255,255,0.03);
        border-bottom: 1px solid rgba(255,255,255,0.05);
        border-radius: 12px 12px 0 0;
    " onclick="toggleOverlay()">
        <div style="display: flex; align-items: center; gap: 10px;">
            <span style="font-size: 18px; line-height: 1;">🏢</span>
            <span style="font-weight: 700; font-size: 12.5px; color: #e0e7ff; text-transform: uppercase; letter-spacing: 0.05em;">Coverage Controls</span>
        </div>
        <div id="filter-toggle-icon" class="collapsed" style="color: #94a3b8; font-size: 14px; transition: transform 0.3s ease;">▼</div>
    </div>

    <!-- Collapsible Content -->
    <div id="filter-bar" class="collapsed" style="
        max-height: 40vh;
        overflow-y: auto;
        transition: all 0.3s ease-out;
    ">
    <!-- Advanced Settings Toggle (Moved down to section 3) -->
    
    <!-- 1. SCENARIO SETUP -->
    <div style="flex: 1 1 100%; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 8px; margin-bottom: 4px; display: flex; flex-wrap: wrap; gap: 12px;">
        <div style="flex: 1 1 100%; font-size: 11px; font-weight: 700; color: #818cf8; text-transform: uppercase; letter-spacing: 0.05em;">Simulation Scenario</div>
        
        <!-- Building Sampling -->
        <div class="filter-col">
            <div class="section-title">Building Sampling</div>
            <div class="chips">
                <input type="radio" id="sample_100" name="bld_sampling" class="usecase-cb chip-cb" value="1.0" onchange="applyBsFilter()" checked style="display:none;">
                <label for="sample_100" class="chip">100%</label>
                <input type="radio" id="sample_50" name="bld_sampling" class="usecase-cb chip-cb" value="0.5" onchange="applyBsFilter()" style="display:none;">
                <label for="sample_50" class="chip">50%</label>
                <input type="radio" id="sample_25" name="bld_sampling" class="usecase-cb chip-cb" value="0.25" onchange="applyBsFilter()" style="display:none;">
                <label for="sample_25" class="chip">25%</label>
                <input type="radio" id="sample_10" name="bld_sampling" class="usecase-cb chip-cb" value="0.1" onchange="applyBsFilter()" style="display:none;">
                <label for="sample_10" class="chip">10%</label>
            </div>
        </div>

        <!-- Background Traffic -->
        <div class="filter-col">
            <div class="section-title">Background Traffic</div>
            <div class="chips">
                <input type="checkbox" id="use_iot" class="usecase-cb chip-cb" onchange="applyBsFilter()" style="display:none;">
                <label for="use_iot" class="chip">+ IoT (1-100 kbps)</label>
            </div>
        </div>

        <!-- Video Traffic Class -->
        <div class="filter-col">
            <div class="section-title">Video Traffic Class</div>
            <div class="chips">
                <input type="radio" id="use_none" name="use_case" class="usecase-cb chip-cb" value="none" onchange="applyBsFilter()" checked style="display:none;">
                <label for="use_none" class="chip">None</label>
                <input type="radio" id="use_vid_240" name="use_case" class="usecase-cb chip-cb" value="vid_240" onchange="applyBsFilter()" style="display:none;">
                <label for="use_vid_240" class="chip">240p (0.5 M)</label>
                <input type="radio" id="use_vid_360" name="use_case" class="usecase-cb chip-cb" value="vid_360" onchange="applyBsFilter()" style="display:none;">
                <label for="use_vid_360" class="chip">360p (1.0 M)</label>
                <input type="radio" id="use_vid_480" name="use_case" class="usecase-cb chip-cb" value="vid_480" onchange="applyBsFilter()" style="display:none;">
                <label for="use_vid_480" class="chip">480p (2.5 M)</label>
                <input type="radio" id="use_vid_720" name="use_case" class="usecase-cb chip-cb" value="vid_720" onchange="applyBsFilter()" style="display:none;">
                <label for="use_vid_720" class="chip">720p (5.0 M)</label>
                <input type="radio" id="use_vid_1080" name="use_case" class="usecase-cb chip-cb" value="vid_1080" onchange="applyBsFilter()" style="display:none;">
                <label for="use_vid_1080" class="chip">1080p (8.0 M)</label>
            </div>
        </div>

        <!-- Target Resolution & Penalty -->
        <div class="filter-col" style="flex: 2 1 auto;">
            <div class="section-title">Target Res. & Penalty</div>
            <div class="chips" style="margin-bottom: 8px;">
                <input type="radio" id="target_none" name="target_use_case" class="usecase-cb chip-cb" value="none" onchange="applyBsFilter()" style="display:none;">
                <label for="target_none" class="chip">None</label>
                <input type="radio" id="target_vid_240" name="target_use_case" class="usecase-cb chip-cb" value="vid_240" onchange="applyBsFilter()" style="display:none;">
                <label for="target_vid_240" class="chip">240p</label>
                <input type="radio" id="target_vid_360" name="target_use_case" class="usecase-cb chip-cb" value="vid_360" onchange="applyBsFilter()" style="display:none;">
                <label for="target_vid_360" class="chip">360p</label>
                <input type="radio" id="target_vid_480" name="target_use_case" class="usecase-cb chip-cb" value="vid_480" onchange="applyBsFilter()" style="display:none;">
                <label for="target_vid_480" class="chip">480p</label>
                <input type="radio" id="target_vid_720" name="target_use_case" class="usecase-cb chip-cb" value="vid_720" onchange="applyBsFilter()" style="display:none;">
                <label for="target_vid_720" class="chip">720p</label>
                <input type="radio" id="target_vid_1080" name="target_use_case" class="usecase-cb chip-cb" value="vid_1080" onchange="applyBsFilter()" checked style="display:none;">
                <label for="target_vid_1080" class="chip">1080p</label>
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header">
                    <span>Penalty (Actual &lt; Target)</span>
                    <span class="energy-slider-val" id="val_target_penalty">50%</span>
                </div>
                <input type="range" id="target_penalty" class="energy-slider" min="0" max="100" step="10" value="50" oninput="updatePenaltyLabel(); applyBsFilter()">
            </div>
        </div>
        
        <!-- Default Technology Baseline -->
        <div class="filter-col">
            <div class="section-title">CrEE Baseline Tech</div>
            <div class="chips">
                <input type="radio" id="def_tech_lte" name="default_tech" class="tech-cb chip-cb" value="LTE" onchange="applyBsFilter()" checked style="display:none;">
                <label for="def_tech_lte" class="chip">4G (LTE)</label>
                <input type="radio" id="def_tech_nr" name="default_tech" class="tech-cb chip-cb" value="NR" onchange="applyBsFilter()" style="display:none;">
                <label for="def_tech_nr" class="chip">5G (NR)</label>
            </div>
        </div>
    </div> <!-- SCENARIO SETUP END -->


    <!-- 2. HARDWARE PROFILES -->
    <div style="flex: 1 1 100%; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 8px; margin-bottom: 4px; display: flex; flex-wrap: wrap; gap: 12px;">
        <div style="flex: 1 1 100%; font-size: 11px; font-weight: 700; color: #10b981; text-transform: uppercase; letter-spacing: 0.05em;">Hardware Energy Profiles</div>
        
        <!-- 2G (GSM) Profile -->
        <div class="filter-col">
            <div class="section-title">2G (GSM)</div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Max Power</span><span class="energy-slider-val" id="val_kw_gsm">1.0 kW</span></div>
                <input type="range" id="kw_gsm" class="energy-slider" min="0.5" max="2.0" step="0.1" value="1.0" oninput="updateKwLabel('gsm'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Idle Energy</span><span class="energy-slider-val" id="val_idle_gsm">50%</span></div>
                <input type="range" id="idle_gsm" class="energy-slider" min="10" max="100" step="10" value="50" oninput="updateIdlePctLabel('gsm'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Capacity</span><span class="energy-slider-val" id="val_cap_gsm">1.0 Mbps</span></div>
                <input type="range" id="cap_gsm" class="energy-slider" min="0.1" max="5.0" step="0.1" value="1.0" oninput="updateCapacityLabel('gsm'); applyBsFilter()">
            </div>
        </div>

        <!-- 4G (LTE) Profile -->
        <div class="filter-col">
            <div class="section-title">4G (LTE)</div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Max Power</span><span class="energy-slider-val" id="val_kw_lte">2.0 kW</span></div>
                <input type="range" id="kw_lte" class="energy-slider" min="1.0" max="4.0" step="0.1" value="2.0" oninput="updateKwLabel('lte'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Idle Energy</span><span class="energy-slider-val" id="val_idle_lte">50%</span></div>
                <input type="range" id="idle_lte" class="energy-slider" min="10" max="100" step="10" value="50" oninput="updateIdlePctLabel('lte'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Capacity</span><span class="energy-slider-val" id="val_cap_lte">150 Mbps</span></div>
                <input type="range" id="cap_lte" class="energy-slider" min="10" max="500" step="10" value="150" oninput="updateCapacityLabel('lte'); applyBsFilter()">
            </div>
        </div>

        <!-- 5G (NR) Profile -->
        <div class="filter-col">
            <div class="section-title">5G (NR)</div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Max Power</span><span class="energy-slider-val" id="val_kw_nr">4.0 kW</span></div>
                <input type="range" id="kw_nr" class="energy-slider" min="2.0" max="8.0" step="0.5" value="4.0" oninput="updateKwLabel('nr'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Idle Energy</span><span class="energy-slider-val" id="val_idle_nr">50%</span></div>
                <input type="range" id="idle_nr" class="energy-slider" min="10" max="100" step="10" value="50" oninput="updateIdlePctLabel('nr'); applyBsFilter()">
            </div>
            <div class="energy-slider-container">
                <div class="energy-slider-header"><span>Capacity</span><span class="energy-slider-val" id="val_cap_nr">1000 Mbps</span></div>
                <input type="range" id="cap_nr" class="energy-slider" min="100" max="5000" step="100" value="1000" oninput="updateCapacityLabel('nr'); applyBsFilter()">
            </div>
        </div>
        
        <!-- Device Tx/Rx Power -->
        <div class="filter-col" style="flex: 2 1 auto;">
            <div class="section-title">End-User Devices</div>
            <div class="energy-slider-container">
                <div class="energy-slider-header">
                    <span>IoT Tx (Baseline)</span>
                    <span class="energy-slider-val" id="val_iot_tx">0.5 J</span>
                </div>
                <input type="range" id="iot_tx" class="energy-slider" min="0.1" max="5.0" step="0.1" value="0.5" oninput="updateIotTxLabel(); applyBsFilter()">
            </div>
            <div class="energy-slider-container" style="margin-top: 6px;">
                <div class="energy-slider-header">
                    <span>Stream Rx (Baseline)</span>
                    <span class="energy-slider-val" id="val_stream_rx">1.5 J</span>
                </div>
                <input type="range" id="stream_rx" class="energy-slider" min="0.1" max="10.0" step="0.1" value="1.5" oninput="updateStreamRxLabel(); applyBsFilter()">
            </div>
        </div>
    </div> <!-- HARDWARE PROFILES END -->


    <!-- 3. ADVANCED DISPLAY & FILTERS SETTINGS -->
    <div style="flex: 1 1 100%; display: flex; flex-direction: column;">
        <button class="advanced-toggle-btn" onclick="toggleAdvanced(this)" style="margin-bottom: 8px;">
            ⚙️ Show Advanced Map Display Filters
        </button>
        <div id="advanced-settings-container" class="advanced-section">
            <div style="flex: 1 1 100%; font-size: 11px; font-weight: 700; color: #f59e0b; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 4px;">Map Display Details</div>
            
            <!-- Match Logic -->
            <div class="filter-col">
                <div class="section-title">Logic</div>
                <div class="chips">
                    <input type="radio" id="logic_and" name="logic_op" class="logic-cb chip-cb" value="AND" onchange="applyFilters()" checked style="display:none;">
                    <label for="logic_and" class="chip">AND</label>
                    <input type="radio" id="logic_or" name="logic_op" class="logic-cb chip-cb" value="OR" onchange="applyFilters()" style="display:none;">
                    <label for="logic_or" class="chip">OR</label>
                </div>
            </div>

            <!-- Distance -->
            <div class="filter-col">
                <div class="section-title">
                    Distance
                    <span class="toggle-link" onclick="toggleAll('dist-cb',this)">none</span>
                </div>
                <div class="chips">{dist_checkboxes}</div>
            </div>

            <!-- Path Loss -->
            <div class="filter-col">
                <div class="section-title">
                    Path loss (dB)
                    <span class="toggle-link" onclick="toggleAll('pl-cb',this)">none</span>
                </div>
                <div class="chips">{pl_checkboxes}</div>
            </div>

            <!-- Radio Technology (buildings) -->
            <div class="filter-col">
                <div class="section-title">
                    Radio tech
                    <span class="toggle-link" onclick="toggleAll('radio-cb',this)">none</span>
                </div>
                <div class="chips">{radio_checkboxes}</div>
            </div>

            <!-- Base Stations -->
            <div class="filter-col">
                <div class="section-title" style="color:#f59e0b;">
                    ⚡ Base Stations
                    <span class="toggle-link" onclick="toggleAll('bs-cb',this)">none</span>
                </div>
                <div class="chips" id="bs-chips"><!-- filled by JS --></div>
            </div>

            <!-- Base Stations Source -->
            <div class="filter-col">
                <div class="section-title">
                    BS Source
                    <span class="toggle-link" onclick="toggleAll('bs-src-cb',this)">none</span>
                </div>
                <div class="chips">
                    <input type="checkbox" id="bs_src_open" class="bs-src-cb chip-cb" value="OpenCellID" checked style="display:none;" onchange="applyBsFilter()">
                    <label for="bs_src_open" class="chip">OpenCellID</label>
                    <input type="checkbox" id="bs_src_gen" class="bs-src-cb chip-cb" value="Generated" checked style="display:none;" onchange="applyBsFilter()">
                    <label for="bs_src_gen" class="chip">Generated</label>
                </div>
            </div>
            
            <!-- Resilience Level -->
            <div class="filter-col">
                <div class="section-title">
                    Resilience
                </div>
                <div class="chips">
                    <input type="radio" id="res_1" name="resilience_level" class="res-cb chip-cb" value="1" checked style="display:none;" onchange="applyBsFilter()">
                    <label for="res_1" class="chip">Base (1x)</label>
                    <input type="radio" id="res_2" name="resilience_level" class="res-cb chip-cb" value="2" style="display:none;" onchange="applyBsFilter()">
                    <label for="res_2" class="chip">Double (2x)</label>
                    <input type="radio" id="res_3" name="resilience_level" class="res-cb chip-cb" value="3" style="display:none;" onchange="applyBsFilter()">
                    <label for="res_3" class="chip">Triple (3x)</label>
                    <input type="radio" id="res_4" name="resilience_level" class="res-cb chip-cb" value="4" style="display:none;" onchange="applyBsFilter()">
                    <label for="res_4" class="chip">Quad (4x)</label>
                </div>
            </div>

            <!-- Toggle Coverage Heatmap -->
            <div class="filter-col">
                <div class="section-title" style="color:#34d399;">
                    ⛰ Elevation
                </div>
                <div class="chips">{elev_chip_html}</div>
            </div>
            
            <!-- Count (Moved inside advanced) -->
            <div id="filter-count">
                <strong id="ui_bld_total" style="color: #34d399;">—</strong>
                <span style="margin-bottom: 4px;">buildings complete</span>
            </div>
        </div> <!-- End advanced-section -->
    </div>

    </div> <!-- End filter-bar collapsible -->
    
    <!-- Footer / Sticky Energy Banner -->
    <div style="border-top: 1px solid rgba(255,255,255,0.05); padding: 10px 16px; background: rgba(0,0,0,0.2); border-radius: 0 0 12px 12px;">
        <div id="network-energy-banner" style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; text-align: center;">
            
            <!-- Column 1: Base Stations -->
            <div style="border-right: 1px solid rgba(255,255,255,0.1); padding-right: 10px;">
                <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#94a3b8; margin-bottom:4px;">📡 Base Stations</div>
                <div id="bs-energy-display" style="font-weight: 700; color: #facc15; font-size: 14px;">0.0 kWh</div>
                <div id="bs-eff-display" style="font-weight: 600; color: #10b981; font-size: 12px; margin-top:2px;">0.00 J/MB</div>
                <div id="bs-cree-display" style="font-style: italic; color: #cbd5e1; font-size: 11px; margin-top:2px;">CrEE: 100%</div>
            </div>

            <!-- Column 2: IoT Devices -->
            <div style="border-right: 1px solid rgba(255,255,255,0.1); padding-right: 10px;">
                <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#94a3b8; margin-bottom:4px;">📱 IoT Devices</div>
                <div id="iot-energy-display" style="font-weight: 700; color: #38bdf8; font-size: 14px;">0.00 Wh</div>
                <div id="iot-eff-display" style="font-weight: 600; color: #10b981; font-size: 12px; margin-top:2px;">0.00 J/MB</div>
                <div id="iot-cree-display" style="font-style: italic; color: #cbd5e1; font-size: 11px; margin-top:2px;">CrEE: --</div>
            </div>

            <!-- Column 3: Streaming Devices -->
            <div style="border-right: 1px solid rgba(255,255,255,0.1); padding-right: 10px;">
                <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#94a3b8; margin-bottom:4px;">📺 Stream Devices</div>
                <div id="stream-energy-display" style="font-weight: 700; color: #c084fc; font-size: 14px;">0.00 Wh</div>
                <div id="stream-eff-display" style="font-weight: 600; color: #10b981; font-size: 12px; margin-top:2px;">0.00 J/MB</div>
                <div id="stream-cree-display" style="font-style: italic; color: #cbd5e1; font-size: 11px; margin-top:2px;">CrEE: --</div>
                <div id="stream-cree-user-display" style="font-weight: 600; color: #a78bfa; font-size: 11px; margin-top:2px;">CrEE (User): --</div>
            </div>

            <!-- Column 4: Total System -->
            <div>
                <div style="font-size:11px; font-weight:600; text-transform:uppercase; color:#94a3b8; margin-bottom:4px;">🌍 Total System</div>
                <div id="total-energy-display" style="font-weight: 700; color: #f87171; font-size: 14px;">0.0 kWh</div>
                <div id="total-eff-display" style="font-weight: 600; color: #10b981; font-size: 12px; margin-top:2px;">0.00 J/MB</div>
                <div id="total-cree-display" style="font-style: italic; color: #cbd5e1; font-size: 11px; margin-top:2px;">CrEE: --</div>
                <div id="total-cree-user-display" style="font-weight: 600; color: #a78bfa; font-size: 11px; margin-top:2px;">CrEE (User): --</div>
            </div>

        </div>
    </div>
</div> <!-- End filter-wrapper -->

<!-- Floating Manual Placement Tools (Right Side) -->
{manual_tools_html}

<script>
window.onerror = function(msg, url, lineNo, columnNo, error) {{ var el = document.createElement("div"); el.style = "position:absolute;top:100px;left:100px;z-index:9999999;background:red;color:white;padding:30px;font-size:24px;"; el.innerHTML = "JS ERROR: " + msg + " line " + lineNo; document.body.appendChild(el); }};
// Data sources (allBS defined separately)
var allBuildings  = {buildings_json};
var buildingLayer = null;
var bsLayerGroup  = null;
window._elevLayer = null;

// Manual Placement State
var manualBsArray = [];
var isManualMode = {str(mode == 'manual').lower()};

function togglePlacementMode() {{
    var modeEl = document.querySelector('input[name="placement_mode"]:checked');
    isManualMode = (modeEl && modeEl.value === 'manual');
    
    var toolsPanel = document.getElementById('manual_tools_panel');
    if (toolsPanel) {{
        toolsPanel.style.display = isManualMode ? 'flex' : 'none';
    }}
    
    // Disable/Enable the visual BS checkboxes from the file
    var bsCheckboxes = document.querySelectorAll('.bs-cb');
    var bsSrcCheckboxes = document.querySelectorAll('.bs-src-cb');
    var resCheckboxes = document.querySelectorAll('.res-cb');
    
    var applyDisabled = function(cb) {{ cb.disabled = isManualMode; }};
    bsCheckboxes.forEach(applyDisabled);
    bsSrcCheckboxes.forEach(applyDisabled);
    resCheckboxes.forEach(applyDisabled);

    applyBsFilter();
}}

function clearManualPlacements() {{
    manualBsArray = [];
    applyBsFilter();
}}

// Hook map clicks
function setupMapClick() {{
    if (!window._leaflet_map) return;
    window._leaflet_map.on('click', function(e) {{
        if (!isManualMode) return;
        
        var toolEl = document.querySelector('input[name="manual_tool"]:checked');
        var selectedRadio = toolEl ? toolEl.value : 'LTE';
        
        var newBs = {{
            bs: "Custom_Manual_" + (manualBsArray.length + 1),
            lat: e.latlng.lat,
            lon: e.latlng.lng,
            radio: selectedRadio,
            source: "Manual",
            resilience: 1
        }};
        
        manualBsArray.push(newBs);
        applyBsFilter(); // Instantly update simulation
    }});
}}

function toggleOverlay() {{
    var bar = document.getElementById('filter-bar');
    var icon = document.getElementById('filter-toggle-icon');
    bar.classList.toggle('collapsed');
    icon.classList.toggle('collapsed');
}}

function toggleAdvanced(btn) {{
    var container = document.getElementById('advanced-settings-container');
    container.classList.toggle('open');
    if (container.classList.contains('open')) {{
        btn.innerHTML = '⚙️ Hide Advanced Settings';
    }} else {{
        btn.innerHTML = '⚙️ Show Advanced Settings';
    }}
}}

// --- DYNAMIC PATH LOSS MATH ---
function haversineDistM(lat1, lon1, lat2, lon2) {{
    var R = 6371e3;
    var phi1 = lat1 * Math.PI/180, phi2 = lat2 * Math.PI/180;
    var dPhi = (lat2-lat1) * Math.PI/180, dLam = (lon2-lon1) * Math.PI/180;
    var a = Math.sin(dPhi/2) * Math.sin(dPhi/2) +
            Math.cos(phi1) * Math.cos(phi2) *
            Math.sin(dLam/2) * Math.sin(dLam/2);
    var c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
    return R * c;
}}

function fspl(distance_m, frequency_mhz) {{
    if (distance_m <= 0) distance_m = 0.1;
    var d_km = distance_m / 1000.0;
    return 20 * Math.log10(d_km) + 20 * Math.log10(frequency_mhz) + 32.45;
}}

function los_probability_uma(distance_2d_m, h_ue_m) {{
    if (distance_2d_m <= 18) return 1.0;
    var p = ((18 / distance_2d_m) + Math.exp(-distance_2d_m / 63) * (1 - 18 / distance_2d_m));
    var C = h_ue_m > 13 ? Math.pow((h_ue_m - 13) / 10, 1.5) : 0.0;
    return p * (1 + C * (5 / 4) * Math.pow(distance_2d_m / 100, 3) * Math.exp(-distance_2d_m / 150));
}}

function path_loss_3gpp_uma(distance_2d_m, frequency_mhz, los) {{
    if (distance_2d_m <= 0) distance_2d_m = 0.1;
    var f_ghz = frequency_mhz / 1000.0;
    var h_bs = 25.0, h_ue = 1.5, h_e = 1.0;
    var h_bs_eff = h_bs - h_e;
    var h_ue_eff = h_ue - h_e;
    var d_bp = 4 * h_bs_eff * h_ue_eff * (f_ghz * 1e9) / 3e8;
    var d_3d = Math.sqrt(Math.pow(distance_2d_m, 2) + Math.pow(h_bs - h_ue, 2));

    var pl_los;
    if (distance_2d_m <= d_bp) pl_los = 28.0 + 22 * Math.log10(d_3d) + 20 * Math.log10(f_ghz);
    else pl_los = (28.0 + 40 * Math.log10(d_3d) + 20 * Math.log10(f_ghz) - 9 * Math.log10(Math.pow(d_bp, 2) + Math.pow(h_bs - h_ue, 2)));

    if (los) return pl_los;
    var pl_nlos = 13.54 + 39.08 * Math.log10(d_3d) + 20 * Math.log10(f_ghz) - 0.6 * (h_ue - 1.5);
    return Math.max(pl_los, pl_nlos);
}}

function okumura_hata(distance_m, frequency_mhz) {{
    if (distance_m <= 0) distance_m = 0.1;
    var d_km = Math.max(distance_m / 1000.0, 0.001);
    var f = frequency_mhz;
    var h_b = 30.0;
    var h_m = 1.5;
    var a_hm = (1.1 * Math.log10(f) - 0.7) * h_m - (1.56 * Math.log10(f) - 0.8);
    return 69.55 + 26.16 * Math.log10(f) - 13.82 * Math.log10(h_b) - a_hm + (44.9 - 6.55 * Math.log10(h_b)) * Math.log10(d_km);
}}

function cost231_hata(distance_m, frequency_mhz) {{
    if (distance_m <= 0) distance_m = 0.1;
    var d_km = Math.max(distance_m / 1000.0, 0.001);
    var f = frequency_mhz;
    var h_b = 30.0;
    var h_m = 1.5;
    var a_hm = (1.1 * Math.log10(f) - 0.7) * h_m - (1.56 * Math.log10(f) - 0.8);
    var cm = 3.0;
    return 46.3 + 33.9 * Math.log10(f) - 13.82 * Math.log10(h_b) - a_hm + (44.9 - 6.55 * Math.log10(h_b)) * Math.log10(d_km) + cm;
}}

function computeDynamicPathLoss(distance_m, radio) {{
    var freq = radio === 'GSM' ? 900.0 : (radio === 'LTE' ? 1800.0 : (radio === 'NR' ? 3500.0 : 900.0));
    var model_db;
    if (radio === 'NR') {{
        var los = los_probability_uma(distance_m, 1.5) > 0.5;
        model_db = path_loss_3gpp_uma(distance_m, freq, los);
    }} else if (radio === 'LTE') {{
        model_db = cost231_hata(distance_m, freq);
    }} else {{
        model_db = okumura_hata(distance_m, freq);
    }}
    return Math.round(model_db * 10) / 10;
}}
// Define global variable to track streaming devices
var totalStreamingRxPowerW = 0;
var totalStreamingRxPowerBaselineW = 0; // New: pure baseline draw for CrEE math
var totalStreamingRxPowerUserBaselineW = 0; // New: user perspective baseline factoring target resolution
var streamRxWattsPerMbps = 0;

var totalIotTxPowerW = 0; // Track the global Tx energy separately
var totalIotTxPowerBaselineW = 0; // New: pure baseline draw for CrEE math
var iotTxWattsPerMbps = 0;

function recalculateDynamicCoverage(activeBS) {{
    if (typeof allBuildings === 'undefined') return;
    
    if (activeBS.length === 0) {{
        allBuildings.forEach(function(b) {{
            b.dynamic_dist = null;
            b.dynamic_pl = null;
            b.dynamic_radio = null;
        }});
        return;
    }}
    
    var useCaseEl = document.querySelector('input[name="use_case"]:checked');
    var useCase = useCaseEl ? useCaseEl.value : 'none';
    
    var targetUseCaseEl = document.querySelector('input[name="target_use_case"]:checked');
    var targetUseCase = targetUseCaseEl ? targetUseCaseEl.value : 'vid_1080';
    
    var penaltyEl = document.getElementById('target_penalty');
    var penaltyPct = penaltyEl ? parseFloat(penaltyEl.value) / 100.0 : 0.5;
    
    // Check if background IoT is toggled
    var useIotEl = document.getElementById('use_iot');
    var useIot = useIotEl ? useIotEl.checked : false;

    // Map video resolutions to fixed throughput speeds in Mbps
    var videoBitrates = {{
        'vid_240': 0.5,
        'vid_360': 1.0,
        'vid_480': 2.5,
        'vid_720': 5.0,
        'vid_1080': 8.0
    }};
    
    
    totalIotTxPowerW = 0;
    totalIotTxPowerBaselineW = 0; // Reset baseline for each recalculation
    iotTxWattsPerMbps = parseFloat(document.getElementById('iot_tx').value);

    totalStreamingRxPowerW = 0;
    totalStreamingRxPowerBaselineW = 0; // Reset baseline for each recalculation
    totalStreamingRxPowerUserBaselineW = 0;
    streamRxWattsPerMbps = parseFloat(document.getElementById('stream_rx').value);

    // Reset load counters on all active BS
    activeBS.forEach(function(bs) {{
        bs.aggregated_traffic = {{total: 0}};
    }});
    
    // Cache radians for speed over 120M iterations
    var asRad = activeBS.map(bs => ({{
        latRad: bs.lat * Math.PI/180,
        lonRad: bs.lon * Math.PI/180,
        radio: bs.radio,
        orig: bs
    }}));

        // Scale exact physical demands by inverse math so missing buildings are absorbed by survivors
    var bIotLoadBase = 0;
    if (useIot) bIotLoadBase = 0.05; // 50 kbps baseline per house
    
    var bVideoLoadBase = 0;
    if (useCase === 'vid_240') bVideoLoadBase = 0.5;
    else if (useCase === 'vid_360') bVideoLoadBase = 1.0;
    else if (useCase === 'vid_480') bVideoLoadBase = 2.5;
    else if (useCase === 'vid_720') bVideoLoadBase = 5.0;
    else if (useCase === 'vid_1080') bVideoLoadBase = 8.0;

    var bTargetVideoLoadBase = 0;
    if (targetUseCase === 'vid_240') bTargetVideoLoadBase = 0.5;
    else if (targetUseCase === 'vid_360') bTargetVideoLoadBase = 1.0;
    else if (targetUseCase === 'vid_480') bTargetVideoLoadBase = 2.5;
    else if (targetUseCase === 'vid_720') bTargetVideoLoadBase = 5.0;
    else if (targetUseCase === 'vid_1080') bTargetVideoLoadBase = 8.0;

    allBuildings.forEach(function(b) {{
        var bLat = b.lat * Math.PI/180;
        var bLon = b.lon * Math.PI/180;
        
        var bsDistances = [];

        // Find distances to all active BS (Equirectangular approximation is insanely fast)
        for (var i=0; i<asRad.length; i++) {{
            var bs = asRad[i];
            var x = (bs.lonRad - bLon) * Math.cos((bLat + bs.latRad) / 2);
            var y = bs.latRad - bLat;
            var dSq = x*x + y*y;
            var dKm = Math.sqrt(dSq) * 6371; // radius of Earth in km
            bsDistances.push({{ bs: bs.orig, dSq: dSq, dKm: dKm }});
        }}
        
        // Sort by distance ascending
        bsDistances.sort(function(a, b) {{ return a.dSq - b.dSq; }});
        
        // Calculate IoT background load
        var bIotLoad = 0;
        if (useIot && b.traffic && typeof b.traffic.iot === 'number') {{
            bIotLoad = b.traffic.iot * window.demand_multiplier;
        }}
        
        // Calculate dynamic Video Active load
        var bVideoLoad = 0;
        if (useCase !== 'none' && videoBitrates[useCase]) {{
            bVideoLoad = videoBitrates[useCase] * window.demand_multiplier;
        }}
        
        var bTargetVideoLoad = 0;
        if (targetUseCase !== 'none' && videoBitrates[targetUseCase]) {{
            bTargetVideoLoad = videoBitrates[targetUseCase] * window.demand_multiplier;
        }}
        
        // --- RANDOM THINNING LOGIC ---
        // If the building's random float falls outside the sampling rate, it skips processing
        if (b.rand > window.sampling_rate) {{
            b.dynamic_dist = null;
            b.dynamic_pl = null;
            b.dynamic_radio = null;
            return;
        }}
        
        // bLoad comment removed — routing now uses bIotLoad and bVideoLoad directly
        b.covered = false;
        
        if (bIotLoad === 0 && bVideoLoad === 0) {{
            // No traffic requested natively
            bestBS = bsDistances[0].bs;
            b.covered = true;
        }} else {{
            var iotRouted = (bIotLoad === 0);
            var streamRouted = (bVideoLoad === 0);
            var bestIotBS = null;
            var bestStreamBS = null;

            // Route IoT — prefer 2G, fall back to 4G/5G
            if (!iotRouted) {{
                var iotRadioPriority = ['GSM', 'LTE', 'NR'];
                outer_iot:
                for (var ri = 0; ri < iotRadioPriority.length; ri++) {{
                    for (var i = 0; i < bsDistances.length; i++) {{
                        var candidate = bsDistances[i].bs;
                        if (candidate.radio === iotRadioPriority[ri]) {{
                            var currentLoad = candidate.aggregated_traffic.total;
                            if (currentLoad + bIotLoad <= candidate.capacity_mbps) {{
                                bestIotBS = candidate;
                                iotRouted = true;
                                bestIotBS.aggregated_traffic.total += bIotLoad;
                                // Baseline load accumulation (CrEE Math)
                                var baselineIotW = bIotLoad * iotTxWattsPerMbps;
                                totalIotTxPowerBaselineW += baselineIotW;
                                // Actual load with distance penalty
                                var dKm = bsDistances[i].dKm;
                                totalIotTxPowerW += baselineIotW * Math.min(Math.exp(dKm * 1.5), 50.0);
                                break outer_iot;
                            }}
                        }}
                    }}
                }}
            }}

            // Route Streaming
            if (!streamRouted) {{
                // Video ONLY tries 4G/5G pipeline
                for (var i=0; i<bsDistances.length; i++) {{
                    var candidate = bsDistances[i].bs;
                    if (candidate.radio === 'LTE' || candidate.radio === 'NR') {{
                        var currentLoad = candidate.aggregated_traffic.total;
                        if (currentLoad + bVideoLoad <= candidate.capacity_mbps) {{
                            bestStreamBS = candidate;
                            streamRouted = true;
                            bestStreamBS.aggregated_traffic.total += bVideoLoad;
                            
                            // Baseline load accumulation (CrEE Math)
                            var baselineStreamW = bVideoLoad * streamRxWattsPerMbps;
                            totalStreamingRxPowerBaselineW += baselineStreamW;
                            
                            var targetBaselineW = bTargetVideoLoad * streamRxWattsPerMbps;
                            if (bVideoLoad >= bTargetVideoLoad) {{
                                totalStreamingRxPowerUserBaselineW += targetBaselineW;
                            }} else {{
                                var vLevels = {{
                                    'none': 0, 'vid_240': 1, 'vid_360': 2, 'vid_480': 3, 'vid_720': 4, 'vid_1080': 5
                                }};
                                var actualLevel = vLevels[useCase] || 0;
                                var targetLevel = vLevels[targetUseCase] || 0;
                                var levelDiff = Math.max(1, targetLevel - actualLevel);
                                totalStreamingRxPowerUserBaselineW += baselineStreamW * Math.pow(1.0 - penaltyPct, levelDiff);
                            }}
                            
                            // Actual load distance scaling
                            var dKm = bsDistances[i].dKm;
                            var multiplierStream = 1.0 + (dKm * 0.8);
                            totalStreamingRxPowerW += baselineStreamW * multiplierStream;
                            break;
                        }}
                    }}
                }}
            }}
            // Apply Maximum Distance Penalty for Unrouted Traffic (CrEE Overload mechanic)
            if (bsDistances.length > 0) {{
                var maxD = bsDistances[bsDistances.length - 1].dKm;
                
                if (!iotRouted && bIotLoad > 0) {{
                    var multiplierIot = Math.exp(maxD * 1.5);
                    totalIotTxPowerW += (bIotLoad * iotTxWattsPerMbps) * Math.min(multiplierIot, 50.0);
                }}
                
                if (!streamRouted && bVideoLoad > 0) {{
                    var multiplierStream = 1.0 + (maxD * 0.8);
                    totalStreamingRxPowerW += (bVideoLoad * streamRxWattsPerMbps) * multiplierStream;
                }}
            }}

            b.covered = (iotRouted && streamRouted);
            bestBS = bestStreamBS ? bestStreamBS : (bestIotBS ? bestIotBS : null);
        }}
        
        // If still no BS (out of capacity everywhere), lock onto the absolute closest for visualization math
        if (!bestBS && bsDistances.length > 0) {{
            bestBS = bsDistances[0].bs;
        }}
        
        // Exact distance and Path Loss for purely the chosen node
        if (bestBS) {{
            var exactDist = haversineDistM(b.lat, b.lon, bestBS.lat, bestBS.lon);
            var pl = computeDynamicPathLoss(exactDist, bestBS.radio);
            
            b.dynamic_dist = Math.round(exactDist);
            b.dynamic_pl = pl;
            b.dynamic_radio = bestBS.radio;
            
            // Physical out-of-range limits (hard cutoffs)
            var maxDistForTech = (bestBS.radio === 'NR') ? 500 : (bestBS.radio === 'LTE' ? 2000 : 5000);
            if (exactDist > maxDistForTech) {{
                b.covered = false;
            }}
        }} else {{
            b.dynamic_dist = null;
            b.dynamic_pl = null;
            b.dynamic_radio = null;
            b.covered = false; // No base stations exist at all
        }}
    }});
}}

function getCheckedRanges(cls) {{
    var boxes = document.querySelectorAll('.' + cls);
    var ranges = [];
    boxes.forEach(function(cb) {{
        if (cb.checked) {{
            var parts = cb.value.split(',');
            ranges.push([parseFloat(parts[0]), parseFloat(parts[1])]);
        }}
    }});
    return ranges;
}}

function getCheckedValues(cls) {{
    return Array.from(document.querySelectorAll('.' + cls))
        .filter(cb => cb.checked).map(cb => cb.value);
}}

function inRanges(val, ranges) {{
    if (ranges.length === 0) return false;
    if (val === null || val === undefined) return true;
    for (var i = 0; i < ranges.length; i++) {{
        if (val >= ranges[i][0] && val < ranges[i][1]) return true;
    }}
    return false;
}}

function toggleAll(cls, btn) {{
    var boxes = document.querySelectorAll('.' + cls);
    var anyChecked = Array.from(boxes).some(cb => cb.checked);
    boxes.forEach(cb => cb.checked = !anyChecked);
    btn.textContent = anyChecked ? 'all' : 'none';
    if (cls === 'bs-cb' || cls === 'bs-src-cb' || cls === 'res-cb') applyBsFilter();
    else applyFilters();
}}

function updateKwLabel(k) {{
    var el = document.getElementById('kw_'+k);
    if (el) {{
        var val = el.value;
        document.getElementById('val_kw_'+k).innerText = val + ' kW';
    }}
}}
function updateIdlePctLabel(k) {{
    var el = document.getElementById('idle_'+k);
    if (el) {{
        var val = el.value;
        document.getElementById('val_idle_'+k).innerText = val + '%';
    }}
}}
function updateIotTxLabel() {{
    var el = document.getElementById('iot_tx');
    if (el) {{
        document.getElementById('val_iot_tx').innerText = el.value + ' J';
    }}
}}
function updateStreamRxLabel() {{
    var el = document.getElementById('stream_rx');
    if (el) {{
        document.getElementById('val_stream_rx').innerText = el.value + ' J';
    }}
}}
function updatePenaltyLabel() {{
    var el = document.getElementById('target_penalty');
    if (el) {{
        document.getElementById('val_target_penalty').innerText = el.value + '%';
    }}
}}


function applyElevFilter() {{
    var map = window._leaflet_map;
    if (!map) return;
    var cb = document.getElementById('elev_toggle');
    var isChecked = cb ? cb.checked : false;
    
    if (!window._elevLayer) {{
        map.eachLayer(function(layer) {{
            if (layer instanceof L.ImageOverlay) {{
                window._elevLayer = layer;
            }}
        }});
    }}
    
    if (window._elevLayer) {{
        if (isChecked) {{
            if (!map.hasLayer(window._elevLayer)) map.addLayer(window._elevLayer);
        }} else {{
            if (map.hasLayer(window._elevLayer)) map.removeLayer(window._elevLayer);
        }}
    }}
    
    var legend = document.getElementById('elevation-legend');
    if (legend) {{
        legend.style.display = isChecked ? 'block' : 'none';
    }}
}}

function updateCapacityLabel(type) {{
    var val = document.getElementById('cap_' + type).value;
    document.getElementById('val_cap_' + type).innerText = parseFloat(val).toFixed(1) + ' Mbps';
}}

function applyBsFilter() {{
    var map = window._leaflet_map;
    if (!map) return;
    
    var checkedTechs = getCheckedValues('bs-cb');
    var checkedSrcs  = getCheckedValues('bs-src-cb');
    var checkedRes   = getCheckedValues('res-cb').map(Number); // Convert to numbers

    if (bsLayerGroup) map.removeLayer(bsLayerGroup);
    bsLayerGroup = L.layerGroup();
    
    if (typeof allBS === 'undefined' || !allBS) return;

    var activeBSList = [];

    // 1. Identify active base stations based on filters & slider capacities/parameters
    var pwrGsm = parseFloat(document.getElementById('kw_gsm').value);
    var pwrLte = parseFloat(document.getElementById('kw_lte').value);
    var pwrNr  = parseFloat(document.getElementById('kw_nr').value);
    
    var idleGsm = parseFloat(document.getElementById('idle_gsm').value) / 100.0;
    var idleLte = parseFloat(document.getElementById('idle_lte').value) / 100.0;
    var idleNr  = parseFloat(document.getElementById('idle_nr').value) / 100.0;
    
    var capGsm = parseFloat(document.getElementById('cap_gsm').value);
    var capLte = parseFloat(document.getElementById('cap_lte').value);
    var capNr  = parseFloat(document.getElementById('cap_nr').value);

    var defaultTechEl = document.querySelector('input[name="default_tech"]:checked');
    var defaultTech = defaultTechEl ? defaultTechEl.value : 'LTE';
    
    var defPwr = defaultTech === 'NR' ? pwrNr : pwrLte;
    var defCap = defaultTech === 'NR' ? capNr : capLte;
    var defIdle = defaultTech === 'NR' ? idleNr : idleLte;

    var maxResLevel = checkedRes.length > 0 ? checkedRes[0] : 1;
    
    // Globally scrape sampling for this math rotation
    var samplingEl = document.querySelector('input[name="bld_sampling"]:checked');
    window.sampling_rate = samplingEl ? parseFloat(samplingEl.value) : 1.0;
    window.demand_multiplier = 1.0 / window.sampling_rate;
    
    if (isManualMode) {{
        manualBsArray.forEach(function(bs) {{
            activeBSList.push(bs);
            
            var towerMaxPwr = 0;
            var towerIdlePct = 0.5;
            var towerCap = 0;
            
            if (bs.radio === 'GSM') {{
                towerMaxPwr = pwrGsm;
                towerCap = capGsm;
                towerIdlePct = idleGsm;
            }} else if (bs.radio === 'LTE') {{
                towerMaxPwr = pwrLte;
                towerCap = capLte;
                towerIdlePct = idleLte;
            }} else if (bs.radio === 'NR') {{
                towerMaxPwr = pwrNr;
                towerCap = capNr;
                towerIdlePct = idleNr;
            }}
            
            bs.max_power_draw = towerMaxPwr;
            bs.idle_pct = towerIdlePct;
            bs.capacity_mbps = towerCap;
            bs.power_draw = 0; 
        }});
    }} else {{
        allBS.forEach(function(bs) {{
            var resOk = (bs.resilience || 1) <= maxResLevel;
            if (checkedTechs.indexOf(bs.radio) >= 0 && 
                checkedSrcs.indexOf(bs.source) >= 0 &&
                resOk) {{
                activeBSList.push(bs);
                
                // Add custom slider parameters to this active tower
                var towerMaxPwr = 0;
                var towerIdlePct = 0.5;
                var towerCap = 0;
                
                if (bs.radio === 'GSM') {{
                    towerMaxPwr = pwrGsm;
                    towerCap = capGsm;
                    towerIdlePct = idleGsm;
                }} else if (bs.radio === 'LTE') {{
                    towerMaxPwr = pwrLte;
                    towerCap = capLte;
                    towerIdlePct = idleLte;
                }} else if (bs.radio === 'NR') {{
                    towerMaxPwr = pwrNr;
                    towerCap = capNr;
                    towerIdlePct = idleNr;
                }}
                
                bs.max_power_draw = towerMaxPwr;
                bs.idle_pct = towerIdlePct;
                bs.capacity_mbps = towerCap;
                bs.power_draw = 0; // Will be set after load calculation
            }}
        }});
    }}

    // 2. Simulate load across to active base stations
    recalculateDynamicCoverage(activeBSList);

    // 3. Compute Energy and Render Base Stations
    var totalNetworkLoadMbps = 0;
    var totalNetworkPowerKW = 0;
    var totalBaselinePowerKW = 0;
    var totalUserBaselinePowerKW = 0;
    
    // totalIotTxPowerW, totalIotTxPowerBaselineW, totalStreamingRxPowerW, totalStreamingRxPowerBaselineW
    // are now global variables and are reset in recalculateDynamicCoverage()

    activeBSList.forEach(function(bs) {{
        var totalLoad = bs.aggregated_traffic ? bs.aggregated_traffic.total : 0;
        totalLoad = Math.round(totalLoad * 100) / 100; // Round to 2 decimal places
        totalNetworkLoadMbps += totalLoad;
        
        // Linear Energy Distribution based on exact load
        var idlePower = bs.max_power_draw * bs.idle_pct;
        var utilFract = (bs.capacity_mbps > 0) ? Math.min(1.0, totalLoad / bs.capacity_mbps) : 0;
        bs.power_draw = idlePower + ((bs.max_power_draw - idlePower) * utilFract);
        totalNetworkPowerKW += bs.power_draw;
        
        // Baseline Theoretical Tech Power (Only active for towers routing useful work)
        var defBsPower = 0;
        if (totalLoad > 0) {{
            var defIdlePower = defPwr * defIdle;
            var defUtilFract = (defCap > 0) ? Math.min(1.0, totalLoad / defCap) : 0;
            defBsPower = defIdlePower + ((defPwr - defIdlePower) * defUtilFract);
        }}
        totalBaselinePowerKW += defBsPower;
        
        // User CrEE: scale BS baseline by streaming penalty ratio
        var streamingRatioOnTower = totalStreamingRxPowerBaselineW > 0
            ? (totalStreamingRxPowerUserBaselineW / totalStreamingRxPowerBaselineW)
            : 1.0;
        totalUserBaselinePowerKW += defBsPower * streamingRatioOnTower;

        var capStr = bs.capacity_mbps ? bs.capacity_mbps.toFixed(1) : 0;
        var utilPct = Math.round(utilFract * 100);
        
        // Efficiency Calc J/MB
        var bsPowerJoules = bs.power_draw * 1000;
        var loadMBps = totalLoad / 8.0;
        var bsEff = (loadMBps > 0) ? (bsPowerJoules / loadMBps) : 0;
        
        var loadColor = '#0ea5e9'; // Blue Base
        var flagStr   = '';
        
        if (utilPct >= 100) {{
            loadColor = '#dc2626'; // Red Alert
            flagStr   = ' <b>[OVERLOADED]</b>';
        }} else if (utilPct >= 80) {{
            loadColor = '#eab308'; // Yellow Warning
        }} else if (utilPct === 0) {{
            loadColor = '#94a3b8'; // Grey Idle
        }}
        
        var loadString = '<span style="color:' + loadColor + '; font-weight:600;">☁️ Load: ' 
            + totalLoad + ' / ' + capStr + ' Mbps (' + utilPct + '%)' + flagStr + '</span>';
            
        var effString = '<span style="color:#10b981; font-weight:600;">📈 Efficiency: ' + bsEff.toFixed(2) + ' J/MB</span>';
        
        var popupContent = '<div style="font-family:Inter,sans-serif;font-size:13px;">'
            + '<b style="color:#1e293b;">⚡ Base Station</b>'
            + '<br><span style="color:#64748b;">Tech: ' + bs.radio + '</span>'
            + '<br><span style="color:#64748b;">Source: ' + bs.source + '</span>'
            + '<br><span style="color:#64748b;">Resilience Level: ' + (bs.resilience || 1) + '</span>'
            + (bs.cell ? '<br>Cell: ' + bs.cell : '')
            + '<br><span style="color:#f59e0b;">Tower Power: ' + bs.power_draw.toFixed(1) + ' kW</span>'
            + '<br>' + effString
            + '<hr style="margin: 6px 0; border: none; border-top: 1px solid #e2e8f0;" />'
            + loadString
            + '</div>';

        var markerColor = '#334155'; // default dark: OpenCellID
        if (bs.source === 'Generated') {{
            if (bs.radio === 'NR') {{
                if (bs.resilience === 4) markerColor = '#4c1d95'; // Dark Violet
                else if (bs.resilience === 3) markerColor = '#6d28d9'; // Violet
                else if (bs.resilience === 2) markerColor = '#8b5cf6'; // Purple
                else markerColor = '#c4b5fd'; // Light Purple
            }} else {{
                if (bs.resilience === 4) markerColor = '#dc2626'; // Red
                else if (bs.resilience === 3) markerColor = '#ea580c'; // Dark Orange
                else if (bs.resilience === 2) markerColor = '#d97706'; // Orange
                else markerColor = '#f59e0b'; // Amber (Base LTE/GSM)
            }}
        }}

        L.circleMarker([bs.lat, bs.lon], {{
            pane: 'bsPane',
            radius: bs.resilience > 1 ? 3.5 : 4,
            color: '#1e293b',
            fillColor: markerColor,
            fillOpacity: 0.9,
            weight: 1,
        }}).bindPopup(popupContent, {{maxWidth:180}}).addTo(bsLayerGroup);
    }});
    
    applyFilters();

    // Render map visualization lines for base stations
    bsLayerGroup.addTo(map);

    // 1. BASE STATIONS
    var bsEnergyStr = totalNetworkPowerKW.toLocaleString(undefined, {{minimumFractionDigits: 1, maximumFractionDigits: 1}}) + ' kWh';
    if (totalNetworkPowerKW >= 1000) {{
        bsEnergyStr = (totalNetworkPowerKW / 1000).toLocaleString(undefined, {{minimumFractionDigits: 2, maximumFractionDigits: 2}}) + ' MWh';
    }}
    var elBsEnergy = document.getElementById('bs-energy-display');
    if (elBsEnergy) elBsEnergy.innerHTML = bsEnergyStr;

    var bsPowerJoules = totalNetworkPowerKW * 1000;
    var loadMBps = totalNetworkLoadMbps / 8.0;
    var bsEff = (loadMBps > 0) ? (bsPowerJoules / loadMBps) : 0;
    var elBsEff = document.getElementById('bs-eff-display');
    if (elBsEff) elBsEff.innerHTML = bsEff.toFixed(2) + ' J/MB';

    // 2. IOT DEVICES
    // 1W over 1 hr = 1 Wh
    var iotTxKW = totalIotTxPowerW / 1000;
    var elIotEnergy = document.getElementById('iot-energy-display');
    if (elIotEnergy) {{
        if (totalIotTxPowerW >= 1000) {{
            elIotEnergy.innerHTML = iotTxKW.toLocaleString(undefined, {{minimumFractionDigits: 2, maximumFractionDigits: 2}}) + ' kWh';
        }} else {{
            elIotEnergy.innerHTML = totalIotTxPowerW.toLocaleString(undefined, {{minimumFractionDigits: 1, maximumFractionDigits: 1}}) + ' Wh';
        }}
    }}
    
    var elIotEff = document.getElementById('iot-eff-display');
    if (elIotEff) {{
        if (totalIotTxPowerW > 0) {{
            var iotEff = (loadMBps > 0) ? (totalIotTxPowerW / loadMBps) : 0;
            elIotEff.innerHTML = iotEff.toFixed(2) + ' J/MB';
        }} else {{
            elIotEff.innerHTML = '0.00 J/MB';
        }}
    }}

    // 3. STREAMING DEVICES
    var streamRxKW = totalStreamingRxPowerW / 1000;
    var elStreamEnergy = document.getElementById('stream-energy-display');
    if (elStreamEnergy) {{
        if (totalStreamingRxPowerW >= 1000) {{
            elStreamEnergy.innerHTML = streamRxKW.toLocaleString(undefined, {{minimumFractionDigits: 2, maximumFractionDigits: 2}}) + ' kWh';
        }} else {{
            elStreamEnergy.innerHTML = totalStreamingRxPowerW.toLocaleString(undefined, {{minimumFractionDigits: 1, maximumFractionDigits: 1}}) + ' Wh';
        }}
    }}
    
    var elStreamEff = document.getElementById('stream-eff-display');
    if (elStreamEff) {{
        if (totalStreamingRxPowerW > 0) {{
            var streamEff = (loadMBps > 0) ? (totalStreamingRxPowerW / loadMBps) : 0;
            elStreamEff.innerHTML = streamEff.toFixed(2) + ' J/MB';
        }} else {{
            elStreamEff.innerHTML = '0.00 J/MB';
        }}
    }}

    // 4. TOTAL SYSTEM
    var totalSystemKw = totalNetworkPowerKW + iotTxKW + streamRxKW;
    var totalEnergyStr = totalSystemKw.toLocaleString(undefined, {{minimumFractionDigits: 1, maximumFractionDigits: 1}}) + ' kWh';
    if (totalSystemKw >= 1000) {{
        totalEnergyStr = (totalSystemKw / 1000).toLocaleString(undefined, {{minimumFractionDigits: 2, maximumFractionDigits: 2}}) + ' MWh';
    }}
    var elTotalEnergy = document.getElementById('total-energy-display');
    if (elTotalEnergy) elTotalEnergy.innerHTML = totalEnergyStr;

    var totalSystemJoules = totalSystemKw * 1000;
    var totalEff = (loadMBps > 0) ? (totalSystemJoules / loadMBps) : 0;
    var elTotalEff = document.getElementById('total-eff-display');
    if (elTotalEff) elTotalEff.innerHTML = totalEff.toFixed(2) + ' J/MB';

    // 5. CrEE CALCULATIONS
    var elIotCree = document.getElementById('iot-cree-display');
    if (elIotCree) {{
        if (totalNetworkLoadMbps > 0 && totalNetworkPowerKW > 0 && totalIotTxPowerW > 0) {{
            // Scale baseline power relative to IoT fraction of total traffic
            var iotFract = ((totalIotTxPowerBaselineW / iotTxWattsPerMbps) / totalNetworkLoadMbps);
            var iotNumerator = (totalBaselinePowerKW * iotFract) + (totalIotTxPowerBaselineW / 1000);
            var iotDenominator = (totalNetworkPowerKW * iotFract) + (totalIotTxPowerW / 1000);
            var iotCreePct = (iotNumerator / iotDenominator) * 100;
            if (isNaN(iotCreePct)) iotCreePct = 0;
            elIotCree.innerHTML = 'CrEE: ' + iotCreePct.toFixed(1) + '%';
        }} else {{
            elIotCree.innerHTML = 'CrEE: --';
        }}
    }}

    var elStreamCree = document.getElementById('stream-cree-display');
    if (elStreamCree) {{
        if (totalNetworkLoadMbps > 0 && totalNetworkPowerKW > 0 && totalStreamingRxPowerW > 0) {{
            var streamFract = ((totalStreamingRxPowerBaselineW / streamRxWattsPerMbps) / totalNetworkLoadMbps);
            var streamNumerator = (totalBaselinePowerKW * streamFract) + (totalStreamingRxPowerBaselineW / 1000);
            var streamDenominator = (totalNetworkPowerKW * streamFract) + (totalStreamingRxPowerW / 1000);
            var streamCreePct = (streamNumerator / streamDenominator) * 100;
            if (isNaN(streamCreePct)) streamCreePct = 0;
            elStreamCree.innerHTML = 'CrEE: ' + streamCreePct.toFixed(1) + '%';
        }} else {{
            elStreamCree.innerHTML = 'CrEE: --';
        }}
    }}

    var elStreamCreeUser = document.getElementById('stream-cree-user-display');
    if (elStreamCreeUser) {{
        if (totalNetworkLoadMbps > 0 && totalNetworkPowerKW > 0 && totalStreamingRxPowerW > 0) {{
            var streamFract = ((totalStreamingRxPowerBaselineW / streamRxWattsPerMbps) / totalNetworkLoadMbps);
            var streamNumeratorUser = (totalUserBaselinePowerKW * streamFract) + (totalStreamingRxPowerUserBaselineW / 1000);
            var streamDenominator = (totalNetworkPowerKW * streamFract) + (totalStreamingRxPowerW / 1000);
            var streamCreeUserPct = (streamNumeratorUser / streamDenominator) * 100;
            if (isNaN(streamCreeUserPct)) streamCreeUserPct = 0;
            elStreamCreeUser.innerHTML = 'CrEE (User): ' + streamCreeUserPct.toFixed(1) + '%';
        }} else {{
            elStreamCreeUser.innerHTML = 'CrEE (User): --';
        }}
    }}

    var elTotalCree = document.getElementById('total-cree-display');
    if (elTotalCree) {{
        if (totalSystemKw > 0 && totalNetworkLoadMbps > 0) {{
            var totalNumerator = totalBaselinePowerKW + (totalIotTxPowerBaselineW / 1000) + (totalStreamingRxPowerBaselineW / 1000);
            var totalCreePct = (totalNumerator / totalSystemKw) * 100;
            elTotalCree.innerHTML = 'CrEE: ' + totalCreePct.toFixed(1) + '%';
        }} else {{
            elTotalCree.innerHTML = 'CrEE: --';
        }}
    }}
    
    var elTotalCreeUser = document.getElementById('total-cree-user-display');
    if (elTotalCreeUser) {{
        if (totalSystemKw > 0 && totalStreamingRxPowerW > 0) {{
            var totalNumeratorUser = totalUserBaselinePowerKW + (totalIotTxPowerBaselineW / 1000) + (totalStreamingRxPowerUserBaselineW / 1000);
            var totalCreeUserPct = (totalNumeratorUser / totalSystemKw) * 100;
            elTotalCreeUser.innerHTML = 'CrEE (User): ' + totalCreeUserPct.toFixed(1) + '%';
        }} else {{
            elTotalCreeUser.innerHTML = 'CrEE (User): --';
        }}
    }}
}}

function initBsLayers(map) {{
    if (typeof allBS === 'undefined' || !allBS) return;

    // 1. Identify unique techs and create chips
    var techSet = [];
    allBS.forEach(function(bs) {{
        if (techSet.indexOf(bs.radio) < 0) techSet.push(bs.radio);
    }});
    techSet.sort();

    var container = document.getElementById('bs-chips');
    if (!container) return;
    container.innerHTML = ''; // clear placeholder

    techSet.forEach(function(tech) {{
        var uid = 'bs_' + tech;
        var inp = document.createElement('input');
        inp.type='checkbox'; inp.id=uid; inp.className='bs-cb chip-cb';
        inp.value=tech; inp.checked=(tech === 'GSM' || tech === 'LTE'); inp.style.display='none';
        inp.onchange = applyBsFilter;

        var lbl = document.createElement('label');
        lbl.htmlFor=uid; lbl.className='chip'; lbl.textContent = tech === 'NR' ? '5G' : tech;

        container.appendChild(inp);
        container.appendChild(lbl);
    }});

    applyBsFilter();
}}

function applyFilters() {{
    var map = window._leaflet_map;
    if (!map) return;

    var distRanges   = getCheckedRanges('dist-cb');
    var plRanges     = getCheckedRanges('pl-cb');
    var radioValues  = getCheckedValues('radio-cb');
    
    var logicOpEl = document.querySelector('input[name="logic_op"]:checked');
    var logicOp = logicOpEl ? logicOpEl.value : 'AND';

    var useCaseEl = document.querySelector('input[name="use_case"]:checked');
    var useCase = useCaseEl ? useCaseEl.value : 'none';

    if (buildingLayer) map.removeLayer(buildingLayer);
    buildingLayer = L.layerGroup();
    var count = 0;
    var uncoveredCount = 0;

    allBuildings.forEach(function(b) {{
        // We now use b.dynamic_radio, b.dynamic_dist, and b.dynamic_pl
        var bRadio = b.dynamic_radio || b.radio;
        var radioOk = radioValues.length === 0 ? false
            : (bRadio && radioValues.indexOf(bRadio) >= 0);

        var distOk = inRanges(b.dynamic_dist, distRanges);
        var plOk   = inRanges(b.dynamic_pl, plRanges);
        var distPlOk = (logicOp === 'OR') ? (distOk || plOk) : (distOk && plOk);

        if (distPlOk && radioOk) {{
            // --- RANDOM THINNING LOGIC ---
            // If the building's random float falls outside the sampling rate, it skips visualization
            if (b.rand > window.sampling_rate) {{
                return;
            }}
        
            // A building is uncovered if it's explicitly marked as out-of-capacity/range structurally,
            // OR if there are literally zero base stations on the board (rendering bestBS = null).
            var isUncovered = (b.covered === false);
            
            // If they aren't simulating any traffic, and we just want to see raw reachability
            if (useCase === 'none' && !isManualMode && b.dynamic_dist !== null) {{
                isUncovered = false; // default visual for CSV when no load
            }}
            
            if (isUncovered) uncoveredCount++;
            
            var bColor = isUncovered ? '#dc2626' : '#4f46e5';
            var bFill = isUncovered ? '#ef4444' : '#6366f1';
            var warningHtml = isUncovered ? '<br><span style="color:#ef4444;font-weight:700;">❌ No Coverage / Reachability</span>' : '';

            var popupText = '<div style="font-family:Inter,sans-serif;font-size:13px;">'
                + '<b style="color:#1e293b;">' + b.name + '</b>'
                + (b.address ? '<br><span style="color:#64748b;">' + b.address + '</span>' : '')
                + warningHtml
                + (b.dynamic_dist != null ? '<br>📡 <b>' + b.dynamic_dist + ' m</b> to active BS' : '')
                + (b.dynamic_pl   != null ? '<br>📶 <b>' + b.dynamic_pl + ' dB</b> path loss' : '')
                + (bRadio ? '<br>📻 ' + bRadio : '')
                + '</div>';

            L.circleMarker([b.lat, b.lon], {{
                radius: isUncovered ? 6 : 5,
                color: bColor,
                fillColor: bFill,
                fillOpacity: 0.8,
                weight: isUncovered ? 2 : 1.5,
            }}).bindPopup(popupText, {{maxWidth: 220}}).addTo(buildingLayer);
            count++;
        }}
    }});

    buildingLayer.addTo(map);
    
    // Scale UI output text proportionally so the user isn't confused by raw thin counts
    var visualCount = Math.round(count * window.demand_multiplier);
    var visualUncoveredCount = Math.round(uncoveredCount * window.demand_multiplier);
    
    var targetTotal = document.getElementById('ui_bld_total');
    if (targetTotal) targetTotal.innerHTML = visualCount.toLocaleString();
    
    var targetUncovered = document.getElementById('ui_bld_uncovered');
    if (targetUncovered) targetUncovered.innerHTML = visualUncoveredCount.toLocaleString();
}}

window.addEventListener('load', function() {{
    setTimeout(function() {{
        // Locate map instance
        var mapEl = document.querySelector('.folium-map');
        var map = (mapEl && mapEl._leaflet_map) || Object.values(window).find(v => v && v._leaflet_id && v.getCenter);
        window._leaflet_map = map;

        if (map) {{
            if (!map.getPane('bsPane')) {{
                map.createPane('bsPane');
                map.getPane('bsPane').style.zIndex = 650;
            }}
            setupMapClick();
            initBsLayers(map);
            applyFilters();
        }}
    }}, 600);
}});
</script>
"""
        m.get_root().html.add_child(folium.Element(filter_panel_html))

    else:
        # Fallback: plain MarkerCluster (no analysis data)
        marker_cluster = MarkerCluster().add_to(m)
        for _, row in df.iterrows():
            name = row['name'] if not pd.isna(row.get('name', float('nan'))) else "Unnamed Building"
            folium.Marker(
                location=[row['@lat'], row['@lon']],
                tooltip=name
            ).add_to(marker_cluster)

    # ---------------------------------------------------------
    # Add Base Stations — embedded as JS data, rendered client-side
    # ---------------------------------------------------------
    base_station_file = 'base_station_wue.csv'
    bs_json = 'null'  # fallback
    if mode == 'file' and os.path.exists(base_station_file):
        try:
            df_bs = pd.read_csv(base_station_file)
            print(f"Loaded {len(df_bs)} base stations.")

            # Filter out UMTS — no longer deployed in Germany
            if 'radio' in df_bs.columns:
                df_bs = df_bs[df_bs['radio'].str.upper() != 'UMTS']
                print(f"  After removing UMTS: {len(df_bs)} base stations.")

            bs_records = []
            for _, row in df_bs.iterrows():
                tech = str(row['radio']).upper() if pd.notna(row['radio']) else 'UNKNOWN'
            
                # Determine source
                source = 'OpenCellID'
                cell_id = str(row['cell']) if pd.notna(row['cell']) else ''
                if str(cell_id).startswith('NEW_'):
                    source = 'Generated'
                    
                # Determine resilience layer
                res_level = 1
                if 'RES2' in cell_id: res_level = 2
                elif 'RES3' in cell_id: res_level = 3
                elif 'RES4' in cell_id: res_level = 4
                
                bs_records.append({
                    'lat':   round(float(row['lat']), 6),
                    'lon':   round(float(row['lon']), 6),
                    'radio': tech,
                    'cell':  cell_id,
                    'source': source,
                    'resilience': res_level
                })    
            bs_json = json.dumps(bs_records)
            print(f"  Embedded {len(bs_records)} base stations as JS data.")

        except Exception as e:
            print(f"Error loading base stations: {e}")
    else:
        print(f"Base station file {base_station_file} not found. Skipping.")

    # Inject BS JSON into the already-built filter panel HTML by replacing the placeholder
    if has_analysis:
        # The filter_panel_html element was already added; we need to patch the placeholder
        # Re-inject: retrieve and patch the HTML element
        pass  # BS JSON is injected below via a separate script element

    # Add a tiny script that defines allBS and patches the placeholder
    bs_script = f"""
    <script>
    var allBS = {bs_json};
    </script>
    """
    m.get_root().html.add_child(folium.Element(bs_script))

    # Elevation heatmap — store layer ref as JS global for the elev toggle chip
    elevation_image = 'elevation_heatmap.png'
    elevation_bounds_file = 'elevation_bounds.json'

    if os.path.exists(elevation_image) and os.path.exists(elevation_bounds_file):
        try:
            with open(elevation_bounds_file, 'r') as f:
                bounds = json.load(f)

            # Add directly to map (not FeatureGroup) so we can control it via JS
            folium.raster_layers.ImageOverlay(
                image=elevation_image,
                bounds=bounds,
                opacity=0.6,
                name='elev_overlay',
            ).add_to(m)

            min_elev, max_elev = 162, 394
            height_csv = 'geodata_buildings_wue_height.csv'
            if os.path.exists(height_csv):
                df_h = pd.read_csv(height_csv)
                valid = df_h['elevation'][df_h['elevation'] > -999]
                if not valid.empty:
                    min_elev = int(valid.min())
                    max_elev = int(valid.max())

            mid_elev = (min_elev + max_elev) // 2

            mid_elev = (min_elev + max_elev) // 2
            legend_html = f"""
            <div id="elevation-legend" class="map-card" style="
                position: fixed;
                bottom: 28px; right: 10px; z-index: 1000;
                padding: 12px 14px;
                font-family: 'Inter', system-ui, sans-serif;
            ">
                <div style="font-weight:600;font-size:11px;letter-spacing:0.08em;
                            text-transform:uppercase;color:#94a3b8;margin-bottom:10px;">
                    ⛰ Elevation
                </div>
                <div style="display:flex;align-items:stretch;gap:10px;">
                    <div style="
                        width:14px;
                        background: linear-gradient(to top,
                            #0000ff 0%, #00ffff 25%, #00ff00 50%, #ffff00 75%, #ff0000 100%);
                        border-radius: 6px;
                        border: 1px solid rgba(255,255,255,0.12);
                        box-shadow: 0 0 8px rgba(99,102,241,0.2);
                    "></div>
                    <div style="display:flex;flex-direction:column;justify-content:space-between;
                                font-size:11.5px;color:#94a3b8;height:120px;">
                        <span style="color:#fca5a5;font-weight:500;">{max_elev} m</span>
                        <span>{mid_elev} m</span>
                        <span style="color:#93c5fd;font-weight:500;">{min_elev} m</span>
                    </div>
                </div>
            </div>
            """
            m.get_root().html.add_child(folium.Element(legend_html))
            print("Added elevation heatmap layer with legend.")

        except Exception as e:
            print(f"Error loading elevation heatmap: {e}")

    # No LayerControl — everything is managed by the custom top bar

    # Save map
    m.save(output_file)
    print(f"Map saved to {output_file}")

if __name__ == "__main__":
    def generate_index():
        html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bavaria 5G Planning Tool</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
        body { margin: 0; padding: 0; font-family: 'Inter', sans-serif; background: #0f172a; color: #f8fafc; display: flex; align-items: center; justify-content: center; height: 100vh; }
        .container { text-align: center; max-width: 800px; padding: 40px; }
        h1 { font-size: 2.5rem; margin-bottom: 10px; color: #38bdf8; }
        p { font-size: 1.1rem; color: #94a3b8; margin-bottom: 40px; line-height: 1.6; }
        .btn-container { display: flex; gap: 20px; justify-content: center; flex-wrap: wrap; }
        .btn { display: flex; align-items: center; justify-content: center; min-width: 200px; padding: 20px 40px; font-size: 1.2rem; font-weight: 600; text-decoration: none; border-radius: 16px; transition: all 0.3s ease; }
        .btn-primary { background: #3b82f6; color: white; box-shadow: 0 10px 20px rgba(59, 130, 246, 0.3); }
        .btn-primary:hover { background: #2563eb; transform: translateY(-3px); box-shadow: 0 15px 25px rgba(59, 130, 246, 0.4); }
        .btn-secondary { background: rgba(56, 189, 248, 0.1); color: #38bdf8; border: 2px solid rgba(56, 189, 248, 0.4); }
        .btn-secondary:hover { background: rgba(56, 189, 248, 0.2); transform: translateY(-3px); box-shadow: 0 15px 25px rgba(56, 189, 248, 0.2); }
    </style>
</head>
<body>
    <div class="container">
        <h1>Bavaria 5G Planning Network</h1>
        <p>Explore the existing telecommunication network architecture loaded directly from empirical data, or launch a blank interactive sandbox to mathematically model custom base station deployments against Bavarian households.</p>
        <div class="btn-container">
            <a href="bavaria_map.html" class="btn btn-primary">📂 Placement from File</a>
            <a href="manual_placement.html" class="btn btn-secondary">🖱️ Manual Placement</a>
        </div>
    </div>
</body>
</html>"""
        with open('index.html', 'w') as f:
            f.write(html)
            
    print("Generating File mode map...")
    create_map(output_file='bavaria_map.html', mode='file')
    print("Generating Manual Placement map...")
    create_map(output_file='manual_placement.html', mode='manual')
    print("Generating index.html...")
    generate_index()
    print("Done!")

