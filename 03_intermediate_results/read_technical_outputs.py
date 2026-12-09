# =============================================================================
# read_technical_outputs.py — reads the technical_output_<P>MW.py files of this folder
# =============================================================================
# The one reader used by 05_environmental (inventory_masses.py) and 06_economic
# (costs.py). The files are written by upscaled_parameters.py.
# =============================================================================

import glob
import importlib.util
import os

# This folder: where the technical_output_<P>MW.py files are
TECHNICAL_OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_technical_output(path):
    """
    Load one technical_output_<P>MW.py as a dict of its UPPERCASE names.
    Loaded by file path, so it works whatever the current working directory is.
    """
    spec = importlib.util.spec_from_file_location("_technical_output", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {k: getattr(module, k) for k in dir(module) if k.isupper()}


def load_technical_outputs(folder=None):
    """
    Every technical_output_<P>MW.py of the folder (default: this folder), by rated power.

    Returns:
        dict: {P_MW: technical output dict}, smallest P first
    """
    folder = folder or TECHNICAL_OUTPUT_DIR
    paths = glob.glob(os.path.join(folder, "technical_output_*MW.py"))
    if not paths:
        raise FileNotFoundError(f"No technical_output_<P>MW.py in {folder}: run 07_run_model/run_model.ipynb (part 2) first")
    techs = [load_technical_output(p) for p in paths]
    return {t["MW_PER_TURBINE"]: t for t in sorted(techs, key=lambda t: t["MW_PER_TURBINE"])}
