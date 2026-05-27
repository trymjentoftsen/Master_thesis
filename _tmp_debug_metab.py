import traceback
from HPLC_results.Metabolite_processor import save_auto
try:
    save_auto(r"C:\Users\trymj\OneDrive - NTNU\Master_thesis\HPLC_results\TJ_Z.galactanivorans_reactor_2_results_030326.xlsx")
except Exception:
    with open("_tmp_debug_trace.txt", "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    raise
