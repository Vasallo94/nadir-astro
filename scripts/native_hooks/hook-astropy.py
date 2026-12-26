"""Keep astronomy data and dynamic parsers without importing optional plotting tests."""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

datas = collect_data_files("astropy", excludes=["**/tests/**"])
datas += collect_data_files(
    "astropy", include_py_files=True, includes=["**/*_parsetab.py", "**/*_lextab.py"],
)
datas += copy_metadata("astropy") + copy_metadata("numpy")
hiddenimports = ["numpy.lib.recfunctions"]
for component in ("coordinates", "constants", "units", "time", "io.fits", "utils.iers"):
    hiddenimports.extend(
        collect_submodules(f"astropy.{component}", filter=lambda name: ".tests" not in name)
    )
