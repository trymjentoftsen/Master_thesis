#!/usr/bin/env python3
"""Plot bioreactor time-course data from a combined CSV export.

The script plots all numeric series found in the file and treats the
protein SD column as an error bar for the protein concentration points.
"""

from __future__ import annotations

import argparse
import math
import pathlib as pl
# Import tkinter lazily inside `pick_csv_file()` to avoid display-related
# crashes when running in headless environments (CI or automated runs).

import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd


DEFAULT_FILE = pl.Path(__file__).parent / "R2" / "A.limacinum_R2_2810_combined_0_22h.csv"


def pick_csv_file() -> pl.Path | None:
	try:
		from tkinter import Tk, filedialog
	except Exception as exc:
		raise RuntimeError("Tkinter is not available in this environment; pass a file path instead") from exc

	root = Tk()
	root.withdraw()
	root.attributes("-topmost", True)
	root.lift()
	root.focus_force()

	file_path = filedialog.askopenfilename(
		title="Select a bioreactor CSV file",
		filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
	)

	root.destroy()
	return pl.Path(file_path) if file_path else None






def read_csv_auto(path: pl.Path) -> pd.DataFrame:
	attempts = [
		{"sep": None, "engine": "python", "encoding": "utf-8-sig"},
		{"sep": None, "engine": "python", "encoding": "utf-8"},
		{"sep": None, "engine": "python", "encoding": "latin-1"},
		{"sep": ",", "encoding": "utf-8-sig"},
		{"sep": ";", "encoding": "utf-8-sig"},
	]

	last_error: Exception | None = None
	for params in attempts:
		try:
			df = pd.read_csv(path, **params)
			if len(df.columns) > 0:
				return df
		except Exception as exc:
			last_error = exc

	raise RuntimeError(f"Could not read CSV file {path}. Last error: {last_error}")


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
	df = df.copy()
	df.columns = [str(col).strip().strip('"').strip("'") for col in df.columns]
	return df


def to_numeric_series(series: pd.Series) -> pd.Series:
	return pd.to_numeric(
		series.astype(str)
		.str.strip()
		.str.replace("%", "", regex=False)
		.str.replace(",", ".", regex=False),
		errors="coerce",
	)


def get_time_series(df: pd.DataFrame) -> pd.Series:
	if "Hours after inoculation" in df.columns:
		return to_numeric_series(df["Hours after inoculation"])

	if "Time" in df.columns:
		time_values = pd.to_datetime(df["Time"], errors="coerce")
		if time_values.notna().any():
			start = time_values.dropna().iloc[0]
			return (time_values - start).dt.total_seconds() / 3600.0

	raise RuntimeError("No usable time column found. Expected 'Hours after inoculation' or 'Time'.")


def clean_plot_frame(df: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
	time = get_time_series(df)
	frame = df.copy()
	frame["_time_hours"] = time
	frame = frame.dropna(subset=["_time_hours"]).sort_values("_time_hours")
	return frame["_time_hours"], frame


def plot_line(
	ax: plt.Axes,
	time: pd.Series,
	values: pd.Series,
	label: str,
	color: str,
	marker: str | None = "o",
) -> None:
	valid = values.notna()
	if valid.sum() == 0:
		return
	ax.plot(
		time[valid],
		values[valid],
		marker=marker,
		markersize=4 if marker else 0,
		linewidth=1.8,
		label=label,
		color=color,
	)


def plot_errorbars(
	ax: plt.Axes,
	time: pd.Series,
	values: pd.Series,
	errors: pd.Series,
	label: str,
	color: str,
) -> None:
	valid = values.notna()
	if errors is not None:
		valid = valid & errors.notna()
	if valid.sum() == 0:
		return

	ax.errorbar(
		time[valid],
		values[valid],
		yerr=errors[valid],
		fmt="-o",
		markersize=4,
		linewidth=1.8,
		capsize=4,
		elinewidth=1.2,
		label=label,
		color=color,
	)


def representative_scale(values: pd.Series) -> float:
	clean = pd.to_numeric(values, errors="coerce").dropna().abs()
	clean = clean[clean > 0]
	if clean.empty:
		return 0.0
	return float(clean.median())


def scale_gap(left: float, right: float) -> float:
	if left <= 0 or right <= 0:
		return 0.0
	return abs(math.log10(right / left))


def first_present_column(frame: pd.DataFrame, candidates: list[str]) -> str | None:
	for candidate in candidates:
		if candidate in frame.columns:
			return candidate
	return None


def column_has_plottable_values(frame: pd.DataFrame, column_name: str) -> bool:
	if column_name not in frame.columns:
		return False
	values = to_numeric_series(frame[column_name]).dropna()
	return not values.empty




def resolve_series_entries(frame: pd.DataFrame) -> list[tuple[str, str]]:
	series_specs = [
		(["CPR_calc"], r"CO$_2$ mmol/L$\cdot$h"),
		(["mdo"], "DO %"),
		(["OD 600", "R1 OD", "OD R1", "OD R2", "OD R3", "OD R4"], r"OD$_{600}$"),
		(["R1 CDW g/L", "R2 CDW g/L", "R3 CDW g/L", "R4 CDW g/L", "CDW g/L"], "CDW g/L"),
		(["Glucose_Concentration", "Glucose concentration"], "Glucose g/L"),
		(["AceticAcid_Concentration", "Acetic acid concentration", "Acetic acid g/L"], "Acetic acid g/L"),
		(["Protein concentration mg/mL", "Protein concentration", "Protein g/L"], "Protein g/L"),
		(["TL %", "TL%"], "TL %"),
	]

	resolved: list[tuple[str, str]] = []
	for candidates, label in series_specs:
		column_name = first_present_column(frame, candidates)
		if column_name is not None and column_has_plottable_values(frame, column_name):
			resolved.append((column_name, label))

	return resolved


def build_axis_groups(
	frame: pd.DataFrame,
	series_entries: list[tuple[str, str]],
	max_axes: int = 3,
	gap_threshold: float = 0.7,
	) -> list[tuple[str, list[tuple[str, str]]]]:
	items: list[tuple[str, str, float]] = []
	for column_name, label in series_entries:
		if column_name not in frame.columns:
			continue
		scale = representative_scale(to_numeric_series(frame[column_name]))
		if scale <= 0:
			continue
		items.append((column_name, label, scale))

	if not items:
		return []

	items.sort(key=lambda item: item[2])
	groups: list[list[tuple[str, str, float]]] = [[items[0]]]
	for item in items[1:]:
		previous_scale = groups[-1][-1][2]
		if scale_gap(previous_scale, item[2]) > gap_threshold:
			groups.append([item])
		else:
			groups[-1].append(item)

	while len(groups) > max_axes:
		merge_index = 0
		merge_gap = None
		for index in range(len(groups) - 1):
			left_scales = [entry[2] for entry in groups[index]]
			right_scales = [entry[2] for entry in groups[index + 1]]
			left_rep = float(pd.Series(left_scales).median())
			right_rep = float(pd.Series(right_scales).median())
			current_gap = scale_gap(left_rep, right_rep)
			if merge_gap is None or current_gap < merge_gap:
				merge_gap = current_gap
				merge_index = index
		groups[merge_index] = groups[merge_index] + groups[merge_index + 1]
		del groups[merge_index + 1]

	axis_groups: list[tuple[str, list[tuple[str, str]]]] = []
	for group in groups:
		labels = [(column_name, label) for column_name, label, _ in group]
		axis_label = " / ".join(label for _, label in labels)
		axis_groups.append((axis_label, labels))

	return axis_groups


def build_plot(df: pd.DataFrame) -> plt.Figure:
	time, frame = clean_plot_frame(df)

	fig, ax1 = plt.subplots(figsize=(14, 8))

	palette = {
		# Legacy direct column colors (kept for backwards compatibility)
		"CPR_calc": "#1b4f72",
		"mdo": "#888888",
		"R1 OD": "#e45756",
		"R1 CDW g/L": "#f4a259",
		"Glucose_Concentration": "#2ca02c",
		"AceticAcid_Concentration": "#9467bd",
		"Protein concentration mg/mL": "#17becf",
	}

	protein_sd_col = "Protein SD mg/mL"

	series_entries = resolve_series_entries(frame)

	# Define a stable, strong color mapping for semantic series labels.
	semantic_colors = {
		"CO2": "#1f77b4",        # strong blue
		"OD": "#e45756",         # strong red
		"CDW g/L": "#ff7f0e",    # orange
		"TL %": "#2ca02c",      # green
		"Glucose g/L": "#9467bd",# purple
		"Acetic acid g/L": "#8c564b", # brown
		"Protein g/L": "#17becf",# cyan
	}

	left_entries = [(c, l) for c, l in series_entries if l in ("CDW g/L", r"OD$_{600}$")]
	right_entries = [(c, l) for c, l in series_entries if l not in ("CDW g/L", r"OD$_{600}$")]
	grouped_entries = []
	if left_entries:
		grouped_entries.append((" / ".join(l for _, l in left_entries), left_entries))
	if right_entries:
		grouped_entries.append((" / ".join(l for _, l in right_entries), right_entries))
	axes = [ax1]
	for index in range(1, len(grouped_entries)):
		axis = ax1.twinx()
		axis.spines["right"].set_position(("outward", 60 * (index - 1)))
		axis.spines["right"].set_visible(True)
		axis.set_frame_on(True)
		axis.patch.set_visible(False)
		axes.append(axis)

	for index, (axis, (axis_label, entries)) in enumerate(zip(axes, grouped_entries)):
		for column_name, label in entries:
			values = to_numeric_series(frame[column_name])
			# Choose color by semantic label if possible, otherwise fall back to
			# direct column palette or default gray.
			sem_label = None
			# Map some common column names to the semantic labels used by users
			if column_name in {"CPR_calc"} or "CO2" in column_name or label.startswith("CO"):
				sem_label = "CO2"
			elif "OD" in column_name or label.startswith("OD"):
				sem_label = "OD"
			elif "CDW" in column_name or "CDW" in label:
				sem_label = "CDW g/L"
			elif label == "TL %" or column_name.startswith("TL"):
				sem_label = "TL %"
			elif "Glucose" in column_name or "Glucose" in label:
				sem_label = "Glucose g/L"
			elif "Acetic" in column_name or "Acetic" in label:
				sem_label = "Acetic acid g/L"
			elif "Protein" in column_name or "Protein" in label:
				sem_label = "Protein g/L"

			color = None
			if sem_label and sem_label in semantic_colors:
				color = semantic_colors[sem_label]
			else:
				color = palette.get(column_name, "#333333")

			if column_name == "Protein concentration mg/mL":
				errors = to_numeric_series(frame[protein_sd_col]) if protein_sd_col in frame.columns else None
				plot_errorbars(axis, time, values, errors, label="Protein g/L (SD)", color=color)
			else:
				# Use no marker for continuous calculated traces (like CO2)
				if column_name in {"CPR_calc", "mdo"}:
					plot_line(axis, time, values, label=label, color=color, marker=None)
				else:
					plot_line(axis, time, values, label=label, color=color)

		axis.set_ylabel(axis_label, fontsize=15, labelpad=18)
		axis.tick_params(axis="y", labelsize=13)
		if index == 0:
			axis.tick_params(axis="x", labelsize=13)
			axis.set_xlabel("Hours after inoculation", fontsize=15)

	for axis in axes:
		axis.tick_params(axis="y", colors="black")
		if axis is not ax1:
			axis.spines["right"].set_color("black")

	ax1.set_xlim(left=0)
	for axis in axes:
		axis.set_ylim(bottom=0)


	handles: list = []
	labels: list = []
	for axis in axes:
		h, l = axis.get_legend_handles_labels()
		handles.extend(h)
		labels.extend(l)
	legend = fig.legend(
		handles,
		labels,
		loc="upper center",
		bbox_to_anchor=(0.5, 0.92),
		fontsize=15,
		ncol=max(1, len(labels)),
		frameon=True,
	)

	# Ensure legend label text uses the same color as the corresponding plot.
	def _extract_color(h):
		getter = getattr(h, "get_color", None)
		if callable(getter):
			try:
				return getter()
			except Exception:
				pass
		# If handle is a container or iterable, try to find a child with a color
		if hasattr(h, "__iter__"):
			for part in h:
				getter = getattr(part, "get_color", None)
				if callable(getter):
					try:
						return getter()
					except Exception:
						continue
		return None

	for text_obj, handle in zip(legend.get_texts(), handles):
		color = _extract_color(handle)
		if color:
			text_obj.set_color(color)

	fig.tight_layout(rect=[0.03, 0, 1, 0.80])
	return fig


def resolve_input_path(args: argparse.Namespace) -> pl.Path:
	if args.file:
		return pl.Path(args.file)
	return DEFAULT_FILE


def main() -> None:
	parser = argparse.ArgumentParser(description="Plot bioreactor CSV data.")
	parser.add_argument("file", nargs="?", help="Path to the CSV file to plot")
	parser.add_argument(
		"--save",
		action="store_true",
		help="Save the figure as a PNG next to the input file",
	)
	args = parser.parse_args()

	source = resolve_input_path(args)
	if not source.exists():
		raise SystemExit(f"File not found: {source}")

	df = normalize_columns(read_csv_auto(source))
	fig = build_plot(df)

	# Decide whether to save or show. If `--save` is provided, always save.
	# Additionally, if we're running with a non-interactive backend (e.g.
	# headless/CI) and the user didn't request `--save`, auto-save the figure
	# so a PNG is still produced.
	backend = mpl.get_backend().lower()
	non_interactive = ("agg", "pdf", "ps", "svg", "cairo")
	should_auto_save = args.save or any(n in backend for n in non_interactive)

	if should_auto_save:
		output_path = source.with_name(f"{source.stem}_plot.png")
		fig.savefig(output_path, dpi=300, bbox_inches="tight")
		print(f"Saved plot to {output_path}")
	else:
		plt.show()


if __name__ == "__main__":
	main()
