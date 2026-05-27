import pandas as pd
import matplotlib.pyplot as plt
from tkinter import Tk, filedialog

# Create and configure the tkinter window to appear in front
root = Tk()
root.withdraw()
root.attributes('-topmost', True)
root.lift()
root.focus_force()

# Ask user to select the CSV file
print("Please select your CSV file...")
file_path = filedialog.askopenfilename(
    title="Select CSV file",
    filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
)

root.destroy()

if not file_path:
    print("No file selected. Exiting...")
    exit()

print(f"Selected file: {file_path}")

# Read the CSV file with semicolon delimiter
try:
    df = pd.read_csv(file_path, delimiter=';')
except Exception as e:
    print(f"Error reading file: {e}")
    exit()

print("\nAvailable columns in the dataset:")
print(df.columns.tolist())
print(f"Total rows: {len(df)}")
print(f"\nFirst few samples:")
print(df['Sample'].head(10).tolist())

# Collect datasets to plot
datasets = []
print("\n" + "="*60)
print("Enter sample identifiers to plot (e.g., R1, R2, R3)")
print("Press Enter without typing to finish")
print("="*60)

while True:
    dataset_name = input("\nEnter sample identifier: ").strip()
    
    if dataset_name == "":
        if len(datasets) == 0:
            print("No datasets selected. Please select at least one dataset.")
            continue
        else:
            print("Finished selecting datasets.")
            break
    
    # Find rows matching the dataset name in the Sample column
    matching_rows = df[df['Sample'].str.contains(dataset_name, case=False, na=False)]
    
    if len(matching_rows) == 0:
        print(f"No samples found containing '{dataset_name}'. Please try again.")
        print(f"Available samples: {df['Sample'].unique()[:5].tolist()} ...")
        continue
    
    datasets.append(dataset_name)
    print(f"✓ Added {dataset_name} ({len(matching_rows)} rows found)")

# Find the earliest time point across all selected datasets
earliest_time = None
for dataset_name in datasets:
    mask = df['Sample'].str.contains(dataset_name, case=False, na=False)
    subset = df[mask].copy()
    subset['Time&Date'] = pd.to_datetime(subset['Time&Date'])
    min_time = subset['Time&Date'].min()
    if earliest_time is None or min_time < earliest_time:
        earliest_time = min_time

print(f"\nEarliest time point (inoculation): {earliest_time}")

# Create the plot
plt.figure(figsize=(12, 7))

for dataset_name in datasets:
    # Find rows matching the dataset name
    mask = df['Sample'].str.contains(dataset_name, case=False, na=False)
    subset = df[mask].copy()
    
    # Convert comma to dot for decimal separator in glucose concentration
    subset['Glucose_Concentration'] = subset['Glucose_Concentration'].astype(str).str.replace(',', '.').astype(float)
    
    # Convert Time&Date to datetime
    subset['Time&Date'] = pd.to_datetime(subset['Time&Date'])
    
    # Calculate hours since earliest time point (inoculation)
    time_hours = (subset['Time&Date'] - earliest_time).dt.total_seconds() / 3600
    
    # Sort by time to ensure proper line plotting
    sort_idx = time_hours.argsort()
    time_hours = time_hours.iloc[sort_idx].values
    glucose = subset['Glucose_Concentration'].iloc[sort_idx].values
    
    # Plot the data
    plt.plot(time_hours, glucose, 
             marker='o', label=dataset_name, linewidth=2, markersize=5)
    
    print(f"\nPlotted {dataset_name}:")
    print(f"  Time range: {time_hours.min():.2f} - {time_hours.max():.2f} hours")
    print(f"  Glucose range: {glucose.min():.2f} - {glucose.max():.2f} g/L")

# Customize the plot
plt.xlabel('Time after inoculation (hours)', fontsize=12, fontweight='bold')
plt.ylabel('Glucose concentration (g/L)', fontsize=12, fontweight='bold')
plt.title('Glucose Concentration over Time', fontsize=14, fontweight='bold')
plt.legend(fontsize=10)
plt.grid(True, alpha=0.3)
plt.tight_layout()

# Show the plot
plt.show()

print("\nPlot completed successfully!")
