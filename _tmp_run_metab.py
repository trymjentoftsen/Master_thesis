from HPLC_results.Metabolite_processor import extract_metabolites
p = r"C:\Users\trymj\OneDrive - NTNU\Master_thesis\HPLC_results\TJ_Z.galactanivorans_reactor_2_results_030326.xlsx"
try:
    df = extract_metabolites(p)
    with open('_tmp_metab_out.txt','w',encoding='utf-8') as f:
        f.write(f"shape={df.shape}\n")
        f.write(str(list(df.columns)) + "\n")
        f.write(df.head(12).to_string(index=False))
except Exception as e:
    import traceback
    with open('_tmp_metab_out.txt','w',encoding='utf-8') as f:
        f.write('ERROR\n')
        f.write(str(e) + '\n')
        f.write(traceback.format_exc())
